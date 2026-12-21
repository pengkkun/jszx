"""v150 tag-driven controlled composition.

Shift the model's job from *choosing phrases* to *reading closed-envelope
visual tags*; the local side retrieves slots from the uploaded bank and
assembles the 65–75 char title + 110–120 (max 125) char highlight deterministically.

The bank is uploaded per user and differs between accounts, so feature
classification here is done at run time with a generic English feature lexicon
(material / fit / pattern / length / holiday roots) — no fixed per-bank tag
table is assumed.

Layers
------
1. Vision tag call (the only model call): closed-envelope tags + confidence,
   no phrases, no sentences, no full bank in the prompt.
2. Local bank slotting: every uploaded row is bucketed into attribute /
   longtail slots and tagged with the features it carries.
3. Deterministic assembly: fill slots, control character length, dedup roots,
   verify holiday facts and source ids locally.
4. Review fallback: low confidence / empty slot / length that cannot land in
   band goes to human review; the local side never pads a generic filler.
"""
from __future__ import annotations

import hashlib
import re
import time
from functools import lru_cache

from .keywords import tokens, normalized, stem, STOP
from .llm import chat, extract_json, AIError
from .image_transport_v121 import prepare_images_for_vision
from .title_v063 import banks_by_role
from .prefilter_v078 import shortlist
from .ai_experiment_v136 import snapshot, stable_json
from .experiment_usage_v136 import collect, summarize
from . import RELEASE_VERSION

TITLE_LO, TITLE_HI = 65, 75
# Highlights are dynamic rounds of "Attr1 Attr2 Keyword" joined by commas.
# Append rounds until 110-120 chars; 125 is the Amazon hard ceiling. This
# replaces the old fixed two-group / 120-125 assembly.
HL_LO, HL_TARGET_HI, HL_HI = 110, 120, 125
HL_MAX_ROUNDS = 4
V150_REVISION = 'v150_dynamic_keyword_rounds'

# Highlight keyword slot: a short precise search term (core / hot / traffic
# or a short tail), NOT a 36-44 char longtail carrying "for women uk".
KW_MIN_LEN, KW_TARGET_LEN, KW_MAX_LEN = 5, 19, 34
# Search caps keep the per-SKU bounded enumeration fast over the full bank.
# Pair candidates are diversity-sampled across attribute anchors (see
# compose_highlight), so a larger cap does not re-concentrate on the top attrs.
KW_PAIR_CAP = 24
KW_SINGLE_CAP = 24
SEARCH_NODE_BUDGET = 6000
# A keyword whose non-category/audience/site modifier roots are at most this
# many is treated as a shared demand word (christmas leggings / high waisted
# leggings / fleece lined leggings) that many same-theme parents may reuse.
# Longer multi-modifier precise tails are exclusively reserved per parent.
SHARED_KW_MOD_ROOT_MAX = 3
# Max occurrences of the same garment centre noun (leggings / trousers / ...)
# inside ONE highlight keyword slot sequence. The title keeps its own single
# noun; this stops "X leggings, Y leggings, Z leggings" stuffing across rounds.
HL_CATEGORY_NOUN_CAP = 2
# Per-attribute character cap: long attributes push a round over budget.
ATTR_MAX_LEN = 26

# --- Closed-envelope visual tags (bottoms first; sleepwear/outerwear extend) ---

CATEGORY = ('leggings', 'trousers', 'joggers', 'pyjama', 'shorts', 'other')
FIT = ('skinny', 'regular', 'loose', 'baggy', 'stirrup', 'footed', 'ankle', 'other')
MATERIAL = ('fleece', 'knit', 'denim', 'cotton', 'sherpa', 'velvet', 'plush', 'other')
PATTERN = ('plain', 'floral', 'stripe', 'printed', 'fair_isle', 'checkered', 'other')
LENGTH = ('full', 'ankle', 'stirrup', 'footed', 'other')
HOLIDAY = ('none', 'christmas', 'halloween', 'other')

TAG_ENUMS = {
    'category': CATEGORY, 'fit': FIT, 'material': MATERIAL, 'pattern': PATTERN,
    'length': LENGTH, 'holiday': HOLIDAY,
}

# --- Generic English feature lexicon (independent of any uploaded bank) ---
# feature_key -> token roots and/or multi-word phrase markers found in a bank phrase.
FEATURE_LEXICON: dict[str, dict] = {
    'material': {
        'fleece': {'tokens': {'fleece', 'lined', 'lining', 'fluffy', 'plush', 'pile', 'brushed', 'thermal'}},
        'knit': {'tokens': {'knit', 'knitted', 'knitwear', 'ribbed', 'rib'}},
        'denim': {'tokens': {'denim', 'jean', 'jegging', 'jeggings'}},
        'cotton': {'tokens': {'cotton', 'cottony'}},
        'sherpa': {'tokens': {'sherpa', 'sheepskin', 'teddy'}},
        'velvet': {'tokens': {'velvet', 'velvety', 'velour'}},
        'plush': {'tokens': {'plush', 'shaggy'}},
        'wool': {'tokens': {'wool', 'merino', 'woolen', 'woollen', 'woolly', 'woolies'}},
    },
    'fit': {
        'skinny': {'tokens': {'skinny', 'tight', 'slim', 'jegging'}},
        'loose': {'tokens': {'loose', 'baggy', 'relaxed', 'wide', 'oversized'}},
        'stirrup': {'tokens': {'stirrup'}},
        'footed': {'tokens': {'footed'}},
        'ankle': {'tokens': {'ankle', 'capri', 'cropped'}},
        'tapered': {'tokens': {'tapered', 'bootcut'}},
    },
    'pattern': {
        'floral': {'tokens': {'floral', 'flower', 'floralprint'}},
        'stripe': {'tokens': {'stripe', 'striped', 'stripes'}},
        'checkered': {'tokens': {'checkered', 'checker', 'plaid', 'tartan', 'checked', 'gingham'}},
        'fair_isle': {'phrases': {'fair isle', 'fairisle', 'fair-isle'}},
        'leopard': {'tokens': {'leopard', 'animal', 'cheetah', 'camo', 'camouflage', 'geometric'}},
        'printed': {'tokens': {'print', 'printed', 'patterned', 'graphic'}},
    },
    'length': {
        'full': {'phrases': {'full length', 'full-length', 'long length'}},
        'ankle': {'tokens': {'ankle'}},
        'stirrup': {'tokens': {'stirrup'}},
        'footed': {'tokens': {'footed'}},
    },
    'holiday': {
        'christmas': {'tokens': {'christmas', 'xmas', 'snowflake', 'reindeer', 'festive'},
                      'phrases': {'christmas'}},
        'halloween': {'tokens': {'halloween', 'pumpkin', 'spooky', 'witch', 'bat'},
                      'phrases': {'halloween'}},
    },
    'feature': {
        'pocket': {'tokens': {'pocket', 'pockets'}},
        'high_waist': {'phrases': {'high waisted', 'high waist', 'high-waisted'},
                       'tokens': {'waisted'}},
        'stretch': {'tokens': {'stretch', 'stretchy', 'elastic'}},
        'plus_size': {'tokens': {'plus', 'size', 'curvy', 'curves'}},
        'thermal': {'tokens': {'thermal', 'warm', 'thick', 'winter'}},
        'booty_lift': {'tokens': {'booty', 'butt', 'push', 'lifting'}},
    },
}

# Audience roots are preserved on the first longtail only.
AUDIENCE_ROOTS = {'women', 'woman', 'womens', 'ladies', 'lady', 'female'}

# Intent direction groups for diversifying the two highlight keywords. Two groups
# should target different search intent; the groups are derived from the phrase roots.
DIRECTION_ROOTS = {
    'warm': {'fleece', 'thermal', 'fluffy', 'warm', 'thick', 'sherpa', 'plush',
             'cosy', 'cozy', 'insulated', 'brushed'},
    'sport': {'yoga', 'gym', 'running', 'sport', 'sports', 'fitness', 'workout',
              'active', 'athletic', 'cycling', 'exercise'},
    'lounge': {'lounge', 'pyjama', 'pajama', 'sleep', 'nightwear', 'nightwear', 'homewear'},
    'pattern': {'floral', 'flower', 'stripe', 'striped', 'check', 'checked', 'plaid',
                'leopard', 'animal', 'cheetah', 'print', 'printed', 'patterned',
                'fair', 'geometric', 'polka', 'camo'},
    'holiday': {'christmas', 'halloween', 'snowflake', 'reindeer', 'pumpkin', 'festive', 'xmas'},
    'length': {'ankle', 'stirrup', 'footed', 'capri', 'cropped', 'tapered', 'bootcut'},
}

# Bottoms category roots by closed tag; union = acceptable garment nouns here.
CATEGORY_ROOTS = {
    'leggings': {'legging', 'leggings'},
    'trousers': {'trouser', 'trousers', 'pants', 'jean', 'jegging', 'jeggings'},
    'joggers': {'jogger', 'joggers'},
    'pyjama': {'pyjama', 'pajama', 'lounge', 'nightwear'},
    'shorts': {'short', 'shorts'},
}
BOTTOMS_ROOTS = set().union(*CATEGORY_ROOTS.values())
# Opposing garment classes that must never enter a bottoms title/highlight.
EXCLUDE_ROOTS = {'coat', 'jacket', 'gilet', 'parka', 'puffer', 'outerwear',
                 'hoodie', 'sweatshirt', 'sweater', 'jumper', 'dress', 'shirt',
                 'skirt', 'blouse', 'shoe', 'sandal', 'boot', 'sock', 'hat', 'bag'}

# Tags that map onto a feature group the local side can match inside a phrase.
_TAG_FEATURE_GROUP = {
    'material': 'material', 'fit': 'fit', 'pattern': 'pattern',
    'length': 'length', 'holiday': 'holiday',
}

# Core garment nouns recur in both fields; they are not cross-field feature repetition.
SHARED_ROOTS = {'legging', 'leggings', 'trouser', 'trousers', 'pant', 'pants', 'pyjama',
                'bottom', 'bottoms', 'jogger', 'joggers', 'tights', 'sweatshirt', 'jumper',
                'top', 'coat', 'jacket', 'hood', 'woman', 'female'}

# Audience and site-marker roots are exempt from every cross-field/root dedup, in
# both original and stemmed form. The stem of "women" is not "woman", so relying on
# SHARED_ROOTS alone wrongly flags every audience-carrying tail as a root clash.
EXEMPT_ROOTS = SHARED_ROOTS | {stem(w) for w in AUDIENCE_ROOTS} | {'uk'}

# Attribute-level roots that may be emphasised in both the title and the
# highlight. Amazon listings routinely repeat core fabric/fit/function words
# across these fields; only the two highlight groups themselves must avoid
# root overlap. Scene/motif/holiday intent roots are NOT shared, so the highlight
# still expands on a different search intent rather than copying the title.
_CROSS_TITLE_WORDS = (
    'fleece thermal warm lined lining thick winter cosy cozy insulated brushed '
    'sherpa fluffy plush cotton wool soft lightweight denim knitted knit ribbed',
    'high waisted waist slim fit loose wide leg straight skinny stretch stretchy '
    'elastic relaxed flared bootcut tapered baggy',
    'pocket pockets tummy control butt lifting push scrunch lift',
    'plus size petite tall length ankle cropped stirrup footed cuffed capri',
    'black white grey gray navy blue pink green red beige brown purple yellow '
    'nude cream khaki',
)
CROSS_TITLE_SHARED = ({stem(w) for w in ' '.join(_CROSS_TITLE_WORDS).split()}
                      | set(' '.join(_CROSS_TITLE_WORDS).split()))


def _phrase_tokens(phrase: str) -> set[str]:
    return set(tokens(phrase))


def features_of(phrase: str) -> dict[str, set[str]]:
    """Return the feature buckets a bank phrase carries, grouped by feature group."""
    toks = _phrase_tokens(phrase)
    norm = normalized(phrase)
    found: dict[str, set[str]] = {}
    for group, entries in FEATURE_LEXICON.items():
        hits: set[str] = set()
        for key, spec in entries.items():
            if toks & set(spec.get('tokens', set())):
                hits.add(key)
            if any(marker in norm for marker in spec.get('phrases', set())):
                hits.add(key)
        if hits:
            found[group] = hits
    return found


def parse_tags(raw: dict) -> dict:
    """Normalize model tag output to the closed enums; unknown values fall back to other."""
    raw = raw if isinstance(raw, dict) else {}
    tags: dict[str, str] = {}
    for key, enum in TAG_ENUMS.items():
        value = str(raw.get(key, '') or '').strip().lower().replace('-', '_')
        tags[key] = value if value in enum else 'other'
    confidence = str(raw.get('confidence', '') or '').strip().lower()
    tags['confidence'] = confidence if confidence in ('high', 'medium', 'low') else 'medium'
    tags['evidence'] = str(raw.get('evidence', '') or '')
    tags['category'] = tags['category'] if tags['category'] in CATEGORY else 'other'
    return tags


def slot_bank(rows: list[dict]) -> dict:
    """Bucket uploaded bank rows into slots with feature tags.

    Returns::
        {
          'attributes': [ {id, phrase, norm, features}, ... ],
          'tails':      [ {id, phrase, norm, features, role}, ... ],
        }
    Rows are not reordered by model scoring here; ordering is a local concern.
    """
    attributes: list[dict] = []
    tails: list[dict] = []
    for row in rows:
        phrase = str(row.get('phrase') or '').strip()
        if not phrase:
            continue
        role = str(row.get('role') or row.get('kind') or 'other').lower()
        entry = {
            'id': row.get('id'),
            'phrase': phrase,
            'norm': normalized(phrase),
            'features': features_of(phrase),
            'role': role,
            'sources': row.get('sources') or [],
            'xiyou_system': _xiyou_boost(row) == 0,
            'synthetic': bool(row.get('synthetic')),
            'fact': row.get('fact', ''),
        }
        if role == 'attribute':
            attributes.append(entry)
        elif role in ('longtail', 'core', 'hot', 'traffic', 'amazon_suggest', 'other'):
            tails.append(entry)
    return {'attributes': attributes, 'tails': tails}


@lru_cache(maxsize=20000)
def _roots(text: str) -> frozenset:
    # Cached: the local search calls root extraction millions of times over a
    # finite phrase bank. Returned sets are only read by callers.
    return frozenset(stem(w) for w in tokens(text or '') if w not in STOP)


def _stem_seq(text: str) -> list[str]:
    return [stem(w) for w in tokens(text or '') if w not in STOP]


def phrase_is_verbatim_run(phrase: str, title_seq: list[str]) -> bool:
    """Whether ``phrase`` (>=2 content tokens) is an exact contiguous stem run
    inside the title.

    A lone garment noun such as ``leggings`` is intentionally not blocked: the
    same category root inside a newly modified phrase (e.g. a different
    modifier combination) is allowed. Only a multi-word keyword copied whole
    from the title counts as forbidden reuse.
    """
    ks = _stem_seq(phrase)
    if len(ks) < 2 or not title_seq:
        return False
    n = len(ks)
    for i in range(0, len(title_seq) - n + 1):
        if title_seq[i:i + n] == ks:
            return True
    return False


def _keyword_distinct_roots(phrase: str) -> set:
    """Keyword roots that carry a distinct intent/motif/category identity.

    Shared garment/audience/site roots and reusable attribute words (warmth,
    fit, waist, pockets, colours, ...) are removed, so two phrases that differ
    only by those modifiers are recognised as the same keyword cluster.
    """
    return _roots(phrase) - EXEMPT_ROOTS - CROSS_TITLE_SHARED


def keyword_cluster_conflict(phrase_a: str, phrase_b: str) -> bool:
    """Whether two highlight keywords reuse the same search cluster.

    Exact phrase uniqueness alone misses ``christmas printed leggings women``
    vs ``christmas printed leggings for women uk``. We block:
    * a shared distinctive intent/motif/scene root (christmas / yoga / floral);
    * two generic same-category keywords with no distinct intent on either
      side (e.g. ``thermal leggings`` vs ``fleece lined leggings women``).
    A shared garment root plus a *different* intent is allowed (yoga leggings
    vs lounge pyjama bottoms).
    """
    ra, rb = _roots(phrase_a), _roots(phrase_b)
    da = ra - EXEMPT_ROOTS - CROSS_TITLE_SHARED
    db = rb - EXEMPT_ROOTS - CROSS_TITLE_SHARED
    if da and db:
        inter = da & db
        # Block re-skinned copies: identical intent sets, one set contained in
        # the other (only reusable modifiers/audience differ), or near-total
        # overlap. A shared theme with its own distinct modifier/scene
        # (christmas print vs christmas yoga) is allowed as a different keyword.
        if inter and (da <= db or db <= da or
                      len(inter) / len(da | db) >= 0.6):
            return True
    ca = ra & BOTTOMS_ROOTS
    cb = rb & BOTTOMS_ROOTS
    if ca & cb and not da and not db:
        return True
    return False


def _keyword_mod_roots(phrase: str) -> frozenset:
    """Keyword roots excluding the unavoidable garment/audience/site skeleton.

    Everything left is a selling modifier (motif, holiday, material, fit,
    waist, pocket, scene, ...) that measures how specific the search term is.
    """
    return _roots(phrase) - EXEMPT_ROOTS - BOTTOMS_ROOTS


# Concrete bottom garment centre nouns counted by the in-highlight repetition
# cap. Kept separate from BOTTOMS_ROOTS so ambiguous length words such as
# "short" (short sleeve) or lounge markers do not inflate the noun count.
_HL_NOUN_STEMS = frozenset(stem(w) for w in (
    'legging', 'leggings', 'jegging', 'jeggings', 'tight', 'tights',
    'trouser', 'trousers', 'pant', 'pants', 'jean', 'jeans',
    'jogger', 'joggers', 'pyjama', 'pyjamas', 'pajama', 'pajamas',
))


def highlight_category_nouns(phrase: str) -> frozenset:
    """Stemmed garment centre nouns carried by one highlight keyword phrase."""
    return frozenset(r for r in _roots(phrase) if r in _HL_NOUN_STEMS)


def cross_sku_is_shared_keyword(phrase: str, role: str = '') -> bool:
    """Whether a highlight keyword is a reusable core demand word (#49).

    User-confirmed policy: short single/few-intent terms such as
    ``leggings``, ``high waisted leggings`` or ``christmas leggings`` are
    shared across same-theme parent products and are NOT exclusively locked.
    Only longer multi-modifier precise tails / conversion terms take part in
    cross-parent reservation. Whole keyword-combo signatures are still unique
    via ``reserved_combos`` even when every individual word is shared.
    """
    if str(role or '').lower() == 'core':
        return True
    return len(_keyword_mod_roots(phrase)) <= SHARED_KW_MOD_ROOT_MAX


def _highlight_feature_roots(phrase: str) -> frozenset:
    """Within-highlight reusable modifier roots.

    Unlike title-vs-highlight sharing (which allows functional words via
    CROSS_TITLE_SHARED), rounds inside one highlight must not repeat the same
    concrete modifier, so only garment/audience/site roots are exempted here.
    """
    return _roots(phrase) - EXEMPT_ROOTS


@lru_cache(maxsize=20000)
def _specific_feature_keys(phrase: str) -> frozenset[str]:
    """Concrete parsed feature identities (``feature:high_waist`` ...).

    Finer than the composition slot: fleece (material) and stretch (feature)
    both serve the fabric slot but are different selling points and may occur
    in different rounds, whereas two high-waist surface forms share one key.
    Cached because the DFS evaluates the same phrases at many nodes.
    """
    return frozenset(f'{group}:{key}'
                     for group, keys in features_of(phrase).items()
                     for key in keys)


def repetition_cost(round_phrases: list[list[str]]) -> int:
    """Soft cross-round modifier repetition cost (lower is more diverse).

    Hard-blocking every shared selling dimension starves the search: short
    keywords are themselves "modifier + garment" phrases and one garment only
    has a finite set of independent dimensions, so forcing every round to use
    disjoint modifiers drops most SKUs to a single ~50-char round. Instead the
    assembler keeps length reachable and uses this cost to prefer diverse
    builds whenever alternatives exist. Parsed feature keys (synonym
    normalised) weigh more than bare repeated stems.
    """
    sig_count: dict[str, int] = {}
    root_count: dict[str, int] = {}
    cost = 0
    for phrases in round_phrases:
        for phrase in phrases:
            for key in _specific_feature_keys(phrase):
                if sig_count.get(key):
                    cost += 2
                sig_count[key] = sig_count.get(key, 0) + 1
            for root in _highlight_feature_roots(phrase):
                if root_count.get(root):
                    cost += 1
                root_count[root] = root_count.get(root, 0) + 1
    return cost


def keyword_stuff_bucket(row: dict) -> int:
    """Lower is better: short clean keywords first, audience/UK tail-stuffed
    phrases and long multi-modifier tails last (but still within KW_MAX)."""
    phrase = row['phrase']
    rs = _roots(phrase)
    content_n = len([w for w in tokens(phrase) if w not in STOP])
    audience = bool(rs & AUDIENCE_ROOTS)
    uk_tail = ('uk' in rs) or bool(re.search(r'\bfor\b', phrase.lower()))
    if len(phrase) <= 24 and content_n <= 4 and not (audience and uk_tail):
        return 0
    if len(phrase) <= 29 and content_n <= 5:
        return 1
    return 2


def direction_of(phrase: str) -> set[str]:
    rs = _roots(phrase)
    dirs = {d for d, roots in DIRECTION_ROOTS.items() if rs & roots}
    return dirs or {'general'}


# Scene phrases are use-case / occasion fillers, not garment descriptors; they are
# kept as a fallback slot so two long scene phrases do not pad a group together.
SCENE_ROOTS = {'hiking', 'outdoor', 'camping', 'walk', 'ski', 'cycling', 'spring',
               'fall', 'winter', 'autumn', 'summer', 'travel', 'daily', 'holiday',
               'work', 'office', 'commute', 'recreation', 'recreational', 'indoor',
               'outerwear', 'sports', 'sport'}


def attr_kind(phrase: str) -> str:
    p = str(phrase).strip().lower()
    if p.startswith('for ') or _roots(p) & SCENE_ROOTS:
        return 'scene'
    return 'descriptor'


def attr_slot(phrase: str) -> str:
    """Bucket a descriptor attribute into a non-overlapping composition slot."""
    if attr_kind(phrase) == 'scene':
        return 'scene'
    f = features_of(phrase)
    if f.get('fit'):
        return 'fit'
    if f.get('material'):
        return 'fabric'
    if f.get('pattern'):
        return 'pattern'
    feat = f.get('feature', set())
    if feat & {'high_waist', 'booty_lift'}:
        return 'waist'
    if feat & {'stretch'}:
        return 'fabric'
    if feat & {'pocket'}:
        return 'detail'
    return 'other'


def is_bottoms(phrase: str) -> bool:
    """Category gate: garment noun in the bottoms set, no opposing class noun."""
    rs = _roots(phrase)
    return bool(rs & BOTTOMS_ROOTS) and not (rs & EXCLUDE_ROOTS)


# Attribute roots that can stand alone as a closing highlight phrase without a
# following garment noun. Bare fabric/pattern modifiers (fleece lined, printed,
# thermal) are NOT here: in a keyword-less fill group they dangle at the comma
# boundary ("..., elasticated waist printed"). A noun-led feature (waist,
# pocket, control, length, hem, fabric, ...) closes cleanly.
FILL_STANDALONE_ROOTS = frozenset(stem(w) for w in (
    'waist', 'waistband', 'waistline', 'pocket', 'control', 'tummy', 'lift',
    'butt', 'booty', 'leg', 'length', 'ankle', 'hem', 'cuff', 'drawstring',
    'fit', 'rise', 'seam', 'fabric', 'material', 'lining', 'liner', 'band',
    'size', 'closure', 'stirrup', 'footed', 'crop', 'cropped',
))


def fill_attr_standalone(phrase: str) -> bool:
    """Whether an attribute phrase can close a keyword-less fill group."""
    return bool(_roots(phrase) & FILL_STANDALONE_ROOTS)


def _material_conflict(phrase: str, tag_material: str) -> bool:
    """True when the model identified a concrete material but the phrase carries
    only a different material. A generic (other) tag never excludes fabric phrases
    except a pure wool/merino phrase: wool is a specific fabric, so an unseen
    item must not be assumed woolly."""
    pm = features_of(phrase).get('material', set())
    if not pm:
        return False
    if not tag_material or tag_material == 'other':
        return pm == {'wool'}
    return tag_material not in pm


def _holiday_conflict(phrase: str, tags: dict) -> bool:
    """Holiday gate. A non-holiday item rejects every seasonal phrase; a
    christmas item rejects halloween phrases (and vice versa) while keeping
    its own festival's words."""
    h = tags.get('holiday')
    found = features_of(phrase).get('holiday', set())
    if h in ('christmas', 'halloween'):
        return bool(found - {h})
    return bool(found)


def holiday_present(text: str, tags: dict) -> bool:
    """Whether the text carries the festival required by the closed tag."""
    h = tags.get('holiday')
    if h not in ('christmas', 'halloween'):
        return True
    return h in features_of(text or '').get('holiday', set())


def _category_conflict(phrase: str, tags: dict) -> bool:
    """True when a concrete category tag does not match the phrase's garment noun
    and the phrase instead names a different bottoms category. A phrase with no
    garment noun, or an other category tag, is not excluded."""
    cat = tags.get('category')
    if not cat or cat == 'other' or cat not in CATEGORY_ROOTS:
        return False
    rs = _roots(phrase)
    if rs & CATEGORY_ROOTS[cat]:
        return False
    other = set()
    for other_cat, roots in CATEGORY_ROOTS.items():
        if other_cat != cat:
            other |= roots
    return bool(rs & other)


def _pattern_conflict(phrase: str, tags: dict) -> bool:
    """True when the identified pattern disagrees with the phrase's motif.
    A plain item never takes a printed/animal motif; a concrete motif item does
    not take a different concrete motif. An other/unknown pattern never excludes."""
    pt = tags.get('pattern')
    if not pt or pt == 'other':
        return False
    pm = features_of(phrase).get('pattern', set())
    if not pm:
        return False
    if pt == 'plain':
        return True
    return bool(pm - {pt, 'printed'})


def _color_conflict(phrase: str, policy: dict | None) -> bool:
    """Block concrete colour words the product facts do not support.

    Unknown colour (policy known=False) excludes every colour phrase so the
    composer never invents one; a known colour only allows its own family.
    A None policy disables the gate (back-compat for direct unit calls).
    """
    if not policy:
        return False
    from .fact_compose_v150 import ALL_COLOR_WORDS
    present = set(tokens(phrase)) & ALL_COLOR_WORDS
    if not present:
        return False
    if policy.get('known'):
        return not (present & set(policy.get('allow', ())))
    return True


# Opposing leg-shape words. ``wide`` only counts as wide-leg when paired with
# leg/legged so a "wide waistband" detail is not mistaken for a loose fit.
_FIT_LOOSE_WORDS = {'loose', 'baggy', 'relaxed', 'oversized', 'oversize',
                    'flare', 'flared', 'bootcut', 'boyfriend'}
_FIT_SLIM_WORDS = {'skinny', 'tight', 'slim', 'jegging', 'jeggings'}
_PLUS_WORDS = {'plus', 'curvy', 'curves'}
_DANGLING_TAIL = {'with', 'and', 'or', 'of', 'the', 'a', 'an', 'to', 'in',
                  'for', 'on', 'by'}
_SIZE_TOKENS = {'xs', 's', 'm', 'l', 'xl', 'xxl', 'xxxl'}


def _fit_conflict(phrase: str, policy: dict | None) -> bool:
    """Block unsupported plus-size wording and opposing leg-shape claims.

    A None policy disables the gate (direct unit calls / legacy entries).
    """
    if not policy:
        return False
    toks = set(tokens(phrase))
    if not policy.get('allow_plus', False) and (toks & _PLUS_WORDS):
        return True
    if policy.get('block_loose'):
        if toks & _FIT_LOOSE_WORDS:
            return True
        # "wide leg" / "straight fit" are leg-shape claims; the bare adjectives
        # alone (e.g. a "wide waistband" detail) are not.
        if ({'wide', 'straight'} & toks) and (
                {'leg', 'legged', 'fit'} & toks):
            return True
    if policy.get('block_slim') and (toks & _FIT_SLIM_WORDS):
        return True
    return False


def _claim_conflict(phrase: str, policy: dict | None) -> bool:
    """Block strong functional claims without matching product evidence.

    The policy carries unsupported multi-word terms; each term matches only
    when all of its content stems occur in the phrase, so a shared generic
    token cannot trigger a false block.
    """
    if not policy:
        return False
    terms = policy.get('unsupported_terms') or ()
    if not terms:
        return False
    roots = _roots(phrase)
    for term in terms:
        term_roots = _roots(term)
        if term_roots and term_roots <= roots:
            return True
    return False


def _dangling_phrase(phrase: str) -> bool:
    """True for bank phrases cut off at a connector or a bare trailing 'size'.

    ``plus size`` and explicit size tokens are complete and must survive.
    """
    ws = re.findall(r'[a-z0-9]+', str(phrase).lower())
    if not ws:
        return True
    last = ws[-1]
    if last in _DANGLING_TAIL:
        return True
    if last == 'size':
        prev = ws[-2] if len(ws) > 1 else ''
        if prev == 'plus' or prev in _SIZE_TOKENS or re.fullmatch(r'\d+', prev):
            return False
        return True
    return False


# Exact garment size codes belong to the size/variation column, not shared
# title/highlight copy. Multi-letter codes only, so possessive "women's" or a
# standalone "m" token can never trip the filter; plus/petite/tall stay.
_EXACT_SIZE_RE = re.compile(
    r'\b(?:xxxxl|xxxl|xxl|xxs|xs|xl|[2-9]\s*x\s*l)\b'
    r'|\bsize\s+(?:xxs|xs|s|m|l|xl|xxl)\b')


def _exact_size_phrase(phrase: str) -> bool:
    return bool(_EXACT_SIZE_RE.search(str(phrase).lower()))


def tag_match_score(row: dict, tags: dict) -> int:
    """How strongly a bank phrase matches the model's closed-envelope tags.

    Feature tags (material/fit/pattern/length/holiday) match the phrase's
    detected features. The category tag is the strongest split signal
    (pyjama vs yoga vs denim vs jogger): a phrase carrying the tagged garment
    noun is boosted; a phrase belonging to a different bottoms category is
    penalised, so a sleepwear item is not assembled from yoga/denim tails.
    """
    feats = row.get('features', {})
    score = 0
    for tag, group in _TAG_FEATURE_GROUP.items():
        val = tags.get(tag)
        if val and val != 'other':
            if val in feats.get(group, set()):
                score += 2
    cat = tags.get('category')
    if cat and cat != 'other' and cat in CATEGORY_ROOTS:
        rs = _roots(row.get('phrase', ''))
        if rs & CATEGORY_ROOTS[cat]:
            score += 3
        else:
            for other_cat, roots in CATEGORY_ROOTS.items():
                if other_cat != cat and rs & roots:
                    score -= 2
                    break
    return score


def fact_roots_from_terms(terms) -> set[str]:
    """Stemmed root set of fact-backed English modifier phrases."""
    roots: set[str] = set()
    for term in terms or ():
        roots |= _roots(str(term))
    return roots


def _fact_hits(phrase: str, fact_roots: set[str] | None) -> int:
    """Count distinct supported fact roots present in a candidate phrase."""
    if not fact_roots:
        return 0
    return len(_roots(phrase) & fact_roots)


def _xiyou_boost(row: dict) -> int:
    """Tie-break flag for the supplemental Xiyou system library.

    0 sorts before 1. It is applied only after tag/fact relevance keys, so an
    irrelevant xiyou term can never outrank a product-backed local term.
    """
    if row.get('xiyou_system'):
        return 0
    srcs = row.get('sources') or []
    return 0 if any('xiyou' in str(s) for s in srcs) else 1


def _tail_rank(row: dict, tags: dict, fact_roots: set[str] | None = None,
               target_len: int | None = None) -> tuple:
    """Sort key for title/highlight longtails.

    Strong closed-tag match first, then overlap with this product's observed
    facts, then real bank rows over synthetic fallbacks. Length preference is
    last: longest for title tails, distance-to-target for highlight keywords.
    """
    length_key = (abs(len(row['phrase']) - target_len) if target_len is not None
                  else -len(row['phrase']))
    return (-tag_match_score(row, tags),
            -_fact_hits(row['phrase'], fact_roots),
            _xiyou_boost(row), 1 if row.get('synthetic') else 0, length_key)


def _attr_rank(row: dict, tags: dict, fact_roots: set[str] | None = None) -> tuple:
    """Sort key for highlight attribute phrases."""
    return (0 if attr_kind(row['phrase']) == 'descriptor' else 1,
            -len([w for w in tokens(row['phrase']) if w not in STOP]),
            -tag_match_score(row, tags),
            -_fact_hits(row['phrase'], fact_roots),
            _xiyou_boost(row),
            1 if row.get('synthetic') else 0,
            len(row['phrase']))


def _holiday_roots(tags: dict) -> set[str]:
    if tags.get('holiday') == 'christmas':
        return {'christmas', 'xmas', 'snowflake', 'reindeer', 'festive'}
    if tags.get('holiday') == 'halloween':
        return {'halloween', 'pumpkin', 'spooky', 'witch', 'bat'}
    return set()


# Chinese name -> closed-envelope tag fallback. The model's visual tag wins
# whenever it is not "other"; this only fills a missing signal from facts that
# are already recorded on the product name (no external facts are invented).
_NAME_TAG_RULES: dict[str, dict[str, list[str]]] = {
    'category': {
        'leggings': ['打底裤', '打底', '一体裤'],
        'joggers': ['瑜伽', '健身', '运动', '跑步', '骑行', '训练'],
        'pyjama': ['睡裤', '暖暖裤', '家居裤', '睡衣', '家居服'],
        'trousers': ['长裤', '裤子', '休闲裤'],
    },
    'fit': {
        'skinny': ['紧身', '修身', '弹力', '显瘦', '提臀'],
        'loose': ['宽松', '大码', '阔腿'],
        'stirrup': ['踩脚'],
    },
    'material': {
        'fleece': ['珊瑚绒', '羊羔绒', '加绒', '绒', '加厚', '暖暖'],
        'denim': ['牛仔', '仿牛仔'],
        'cotton': ['棉'],
    },
    'pattern': {
        'fair_isle': ['费尔岛', '费尔'],
        'stripe': ['条纹'],
        'floral': ['花卉', '花朵', '花束'],
        'checkered': ['格纹', '格子', '格'],
        'printed': ['印花', '图案', '卡通'],
        'plain': ['纯色'],
    },
    'length': {
        'ankle': ['九分', '七分', '五分'],
        'stirrup': ['踩脚'],
    },
    'holiday': {
        'christmas': ['圣诞', '雪人', '雪花'],
        'halloween': ['万圣节', '南瓜', '鬼'],
    },
}


def _local_name_tags(product: dict) -> dict:
    """Parse closed-envelope tags from the recorded Chinese product name."""
    text = ' '.join(str(product.get(k) or '') for k in ('name', 'original_title', 'source_title_hints'))
    tags: dict[str, str] = {}
    for key, rules in _NAME_TAG_RULES.items():
        for value, needles in rules.items():
            if any(n in text for n in needles):
                tags[key] = value
                break
    return tags


def _merge_tags(local: dict, visual: dict) -> dict:
    """Visual tag wins; local name clue only fills a missing (other) signal."""
    merged = dict(visual)
    for key in TAG_ENUMS:
        if (merged.get(key) in (None, 'other')) and local.get(key):
            merged[key] = local[key]
    return parse_tags(merged)


# Closed-class title words that every sourced longtail repeats. On joining two
# tails the garment noun / audience / site marker is kept only at first occurrence.
_TITLE_DROP_STEMS = ({stem(w) for w in BOTTOMS_ROOTS}
                     | {stem(w) for w in AUDIENCE_ROOTS} | {'uk'})
_TRAILING_GLUE = {'with', 'for', 'and', 'of', 'in', 'on', 'the', 'a', 'an', 'to'}


def dedupe_title_phrase(t1: str, t2: str = '') -> str:
    """Remove repeated category/audience/site words across (and within) tails.

    Only closed-class roots are de-duplicated, so factual modifiers such as
    fleece / pockets / tummy control are never deleted. Original token casing is
    preserved. Dangling joiners left at the very end are trimmed.
    """
    seen: set[str] = set()
    kept: list[str] = []
    for phrase in (t1 or '', t2 or ''):
        for raw in str(phrase).split():
            core = raw.strip(' ,.;:()[]"\'')
            st = stem(core.lower()) if core else ''
            if st and st in _TITLE_DROP_STEMS:
                if st in seen:
                    continue
                seen.add(st)
            kept.append(raw)
    while kept:
        tail = stem(kept[-1].strip(' ,.;:()[]"\'').lower())
        if tail in _TRAILING_GLUE:
            kept.pop()
        else:
            break
    return ' '.join(' '.join(kept).split())


def compose_title(tails: list[dict], tags: dict, color_policy: dict | None = None,
                  fact_roots: set[str] | None = None,
                  fit_policy: dict | None = None, claim_policy: dict | None = None,
                  reserved_titles=None) -> dict:
    """Pick two complementary sourced longtails and join into the 65–75 title.

    First longtail carries the female audience word; the second targets a
    distinct feature/core and must not share roots. No local filler is added.
    """
    issues: list[str] = []
    review = False
    tails = [r for r in tails if not _material_conflict(r['phrase'], tags.get('material'))
             and not _holiday_conflict(r['phrase'], tags)
             and not _category_conflict(r['phrase'], tags)
             and not _pattern_conflict(r['phrase'], tags)
             and not _color_conflict(r['phrase'], color_policy)
             and not _fit_conflict(r['phrase'], fit_policy)
             and not _claim_conflict(r['phrase'], claim_policy)
             and not _dangling_phrase(r['phrase'])
             and not _exact_size_phrase(r['phrase'])]
    audience = [r for r in tails if _roots(r['phrase']) & AUDIENCE_ROOTS]
    other = [r for r in tails if not (_roots(r['phrase']) & AUDIENCE_ROOTS)]
    # Relevance first (a fact-matching local phrase beats an unrelated bank
    # generic); among equally relevant phrases the sourced bank row wins.
    audience.sort(key=lambda r: _tail_rank(r, tags, fact_roots))
    other.sort(key=lambda r: _tail_rank(r, tags, fact_roots))

    if not audience:
        issues.append('标题首条长尾缺少女性受众词（women/ladies），需人工复核')
        return {'ok': False, 'title': '', 't1': '', 't2': '', 'chars': 0,
                'roots': set(), 'issues': issues, 'review': True}

    holiday = _holiday_roots(tags)
    holiday_required = tags.get('holiday') in ('christmas', 'halloween')
    mid = (TITLE_LO + TITLE_HI) // 2
    near = None       # closest raw pair to the length band (review fallback)
    raw_fit = None    # raw pair in band whose de-duplicated form is too short

    def _holiday_ok(text: str) -> bool:
        if reserved_titles and normalized(text) in reserved_titles:
            return False
        # Pure selection predicate. Do NOT append issues while scanning
        # candidates: a rejected intermediate phrase that lacks the festival
        # must not leave a stale "missing holiday" issue on a later valid title.
        if not holiday_required:
            return True
        return holiday_present(text, tags)

    # Single precise longtail: allowed when one sourced audience phrase alone
    # fills 65-75; a second complementary tail is only joined when needed.
    single_raw_fit = None
    for t in audience:
        dt = dedupe_title_phrase(t['phrase'], '')
        dn = len(dt)
        if TITLE_LO <= dn <= TITLE_HI and _holiday_ok(dt):
            return {'ok': True, 'title': dt, 't1': t['phrase'], 't2': '',
                    'chars': dn, 'roots': _roots(dt), 'issues': issues,
                    'review': False, 'composition': 'single_longtail'}
        if single_raw_fit is None and TITLE_LO <= len(t['phrase']) <= TITLE_HI \
                and _holiday_ok(t['phrase']):
            single_raw_fit = t
    if single_raw_fit is not None:
        t = single_raw_fit
        return {'ok': True, 'title': t['phrase'], 't1': t['phrase'], 't2': '',
                'chars': len(t['phrase']), 'roots': _roots(t['phrase']),
                'issues': issues, 'review': False,
                'composition': 'single_longtail_raw'}

    for t1 in audience:
        r1 = _roots(t1['phrase'])
        for t2 in other:
            r2 = _roots(t2['phrase'])
            if (r1 & r2) - EXEMPT_ROOTS:
                continue
            raw_title = t1['phrase'] + ' ' + t2['phrase']
            raw_n = len(raw_title)
            dedup_title = dedupe_title_phrase(t1['phrase'], t2['phrase'])
            dn = len(dedup_title)

            # Removing the second garment noun must not leave a dangling modifier.
            if (TITLE_LO <= dn <= TITLE_HI and _holiday_ok(dedup_title)
                    and (dn == raw_n or is_bottoms(dedup_title[len(dedupe_title_phrase(t1['phrase'])):]))):
                return {'ok': True, 'title': dedup_title, 't1': t1['phrase'],
                        't2': t2['phrase'], 'chars': dn,
                        'roots': _roots(dedup_title), 'issues': issues,
                        'review': False, 'composition': 'two_longtails'}

            if TITLE_LO <= raw_n <= TITLE_HI and raw_fit is None \
                    and _holiday_ok(raw_title):
                raw_fit = (t1, t2, raw_title, raw_n)

            if near is None or abs(raw_n - mid) < near[0]:
                near = (abs(raw_n - mid), t1, t2, raw_title, raw_n)

    # De-duplication cut every in-band pair below 65 chars; keep a sourced
    # length-passing raw title rather than shipping an under-length one.
    if raw_fit is not None:
        t1, t2, title, n = raw_fit
        return {'ok': True, 'title': title, 't1': t1['phrase'], 't2': t2['phrase'],
                'chars': n, 'roots': _roots(title), 'issues': issues,
                'review': False, 'composition': 'two_longtails_raw'}

    # No combination landed in band. Surface the closest sourced pair for review.
    review = True
    if near:
        _, t1, t2, title, n = near
        issues.append(f'标题本地拼装 {n} 字符，要求 {TITLE_LO}–{TITLE_HI}；无落区间组合，需人工复核')
        if holiday_required and not holiday_present(title, tags):
            issues.append('节日款标题缺少节日词（' + ', '.join(sorted(holiday))
                          + '），需人工复核')
        return {'ok': False, 'title': title, 't1': t1['phrase'], 't2': t2['phrase'],
                'chars': n, 'roots': _roots(title), 'issues': issues, 'review': review}
    issues.append('标题不足两条互补长尾，需人工复核；本地不凑通用词')
    if holiday_required:
        issues.append('节日款标题缺少节日词（' + ', '.join(sorted(holiday))
                      + '），需人工复核')
    return {'ok': False, 'title': '', 't1': '', 't2': '', 'chars': 0,
            'roots': set(), 'issues': issues, 'review': True}


def compose_highlight(attrs: list[dict], tails: list[dict],
                     title_roots: set | None = None,
                     tags: dict | None = None, attr_cap: int = 18, kw_cap: int = 24,
                     color_policy: dict | None = None,
                     fact_roots: set[str] | None = None,
                     fit_policy: dict | None = None,
                     claim_policy: dict | None = None,
                     title_text: str = '',
                     reserved_keywords: list[str] | set[str] | tuple[str, ...] | None = None,
                     reserved_combos: list | set | tuple | None = None,
                     category_noun_cap: int | None = HL_CATEGORY_NOUN_CAP) -> dict:
    """Assemble dynamic "Attr1 Attr2 Keyword" rounds joined by commas.

    The keyword slot is a short precise search term (core / hot / traffic or a
    short tail), not a long "for women uk" phrase. Rounds are appended until
    the highlight reaches 110-120 chars (hard ceiling 125); the number of rounds
    is not fixed. A keyword phrase is never reused across rounds, and a
    multi-word keyword copied verbatim from the title is blocked. A shared
    garment/feature root inside a newly modified phrase remains allowed.
    """
    tags = tags or {}
    issues: list[str] = []
    review = False

    def _phrase_ok(r: dict) -> bool:
        phrase = r['phrase']
        return (not _material_conflict(phrase, tags.get('material'))
                and not _holiday_conflict(phrase, tags)
                and not _category_conflict(phrase, tags)
                and not _pattern_conflict(phrase, tags)
                and not _color_conflict(phrase, color_policy)
                and not _fit_conflict(phrase, fit_policy)
                and not _claim_conflict(phrase, claim_policy)
                and not _dangling_phrase(phrase)
                and not _exact_size_phrase(phrase))

    def _kw_tier(r: dict) -> int:
        role = str(r.get('role') or r.get('kind') or '').lower()
        if role == 'core':
            return 0
        if role in ('traffic', 'hot', 'amazon_suggest'):
            return 1
        content_words = [w for w in tokens(r['phrase']) if w not in STOP]
        if len(r['phrase']) <= 28 and len(content_words) <= 5:
            return 2
        return 3

    # Keyword pool: length-gated, fact/tag gated, de-duplicated by normalized
    # phrase. Strong tag/fact relevance wins; at equal relevance a short
    # core/hot/traffic keyword outranks a long stuffed tail.
    kws: list[dict] = []
    seen_kw: set[str] = set()
    for r in tails:
        phrase = r['phrase']
        if not (KW_MIN_LEN <= len(phrase) <= KW_MAX_LEN) or not _phrase_ok(r):
            continue
        kn = r.get('norm') or normalized(phrase)
        if kn in seen_kw:
            continue
        seen_kw.add(kn)
        kws.append(r)

    holiday_required = tags.get('holiday') in ('christmas', 'halloween')
    holiday_roots_set = _holiday_roots(tags) if holiday_required else set()

    def _kw_key(r: dict) -> tuple:
        tr = _tail_rank(r, tags, fact_roots, KW_TARGET_LEN)
        # Festive SKUs prioritise a holiday keyword even when it is slightly
        # longer; otherwise short clean keywords outrank tail-stuffed phrases.
        festive = 0 if holiday_present(r['phrase'], tags) else 1
        return (festive, keyword_stuff_bucket(r), tr[0], tr[1], tr[2], _kw_tier(r), tr[3], tr[4])

    kws.sort(key=_kw_key)
    kws = kws[:kw_cap]

    # Multi-word keywords already used verbatim (as a contiguous stem run) in
    # the title cannot be copied into a highlight round. Single garment nouns
    # and newly modified combinations are not blocked.
    title_seq = _stem_seq(title_text)
    blocked_title_norms = {
        (r.get('norm') or normalized(r['phrase']))
        for r in kws if phrase_is_verbatim_run(r['phrase'], title_seq)
    }

    # --- Cross-parent strict keyword uniqueness (#49) ---
    # ``reserved_keywords`` holds keyword phrases already committed by other
    # parent products in the same batch. ``None`` disables the cross-SKU gate
    # (single-SKU callers and legacy tests keep their behaviour); passing a
    # collection — even an empty one — enables strict mode. Exact norms and
    # re-skinned same-cluster phrases are both blocked.
    strict_cross_sku = reserved_keywords is not None
    # Only precise multi-modifier longtails are exclusively reserved. Shared
    # core demand words (christmas / high waisted / fleece / ...) are filtered
    # out of the reservation set so they never trigger cross-parent clustering.
    reserved_norm: set[str] = set()
    reserved_phrases: list[str] = []
    if strict_cross_sku:
        for _p in reserved_keywords:
            _p = str(_p or '').strip()
            if _p and not cross_sku_is_shared_keyword(_p):
                reserved_phrases.append(_p)
                reserved_norm.add(normalized(_p))

    # Whole keyword-set signatures already committed by other parents. Unlike
    # single-word reservation these still apply when every word is a shared
    # core term, preventing identical multi-round combos across SKUs.
    combo_lock_enabled = reserved_combos is not None
    reserved_combo_sets: set[frozenset] = set()
    if combo_lock_enabled:
        for _c in reserved_combos or ():
            try:
                _fs = frozenset(str(x) for x in _c if x)
            except TypeError:
                continue
            if _fs:
                reserved_combo_sets.add(_fs)

    def _cross_reserved(phrase: str, kn: str, role: str = '') -> bool:
        if not strict_cross_sku:
            return False
        # Shared core words are reusable across parents and never cluster-locked.
        if cross_sku_is_shared_keyword(phrase, role):
            return False
        if kn in reserved_norm:
            return True
        return any(keyword_cluster_conflict(phrase, old) for old in reserved_phrases)

    cross_blocked_norms: set[str] = set()
    if strict_cross_sku:
        for _r in kws:
            _kn = _r.get('norm') or normalized(_r['phrase'])
            if _cross_reserved(_r['phrase'], _kn, _r.get('role')):
                cross_blocked_norms.add(_kn)

    def _kw_unavailable(_r: dict) -> bool:
        _kn = _r.get('norm') or normalized(_r['phrase'])
        return _kn in cross_blocked_norms or _kn in blocked_title_norms

    available_kw_n = sum(1 for _r in kws if not _kw_unavailable(_r))
    shared_pool_n = sum(
        1 for _r in kws
        if cross_sku_is_shared_keyword(_r['phrase'], _r.get('role')))
    longtail_pool_n = len(kws) - shared_pool_n
    longtail_available_n = sum(
        1 for _r in kws
        if not _kw_unavailable(_r)
        and not cross_sku_is_shared_keyword(_r['phrase'], _r.get('role')))
    shared_available_n = sum(
        1 for _r in kws
        if not _kw_unavailable(_r)
        and cross_sku_is_shared_keyword(_r['phrase'], _r.get('role')))

    # Descriptor / word-count / tag / observed-fact ranking lives in
    # `_attr_rank`; fact-backed specific phrases outrank generic fillers while
    # length and slot budget stay deterministic.
    attrs = [a for a in attrs
             if len(a['phrase']) <= ATTR_MAX_LEN and _phrase_ok(a)]
    attrs = sorted(attrs, key=lambda a: _attr_rank(a, tags, fact_roots))[:attr_cap]

    if len(attrs) < 2 or not kws:
        issues.append('亮点无法组成轮次（每轮两属性+一关键词），需人工复核；本地不凑通用词')
        if strict_cross_sku and kws and longtail_available_n == 0:
            issues.append('跨稿长尾唯一：本款多修饰精准长尾均被本批其他父体占用或属同一换皮词簇，需按本款标签补充独立长尾关键词')
        return {'ok': False, 'highlight': '', 'groups': [], 'chars': 0,
                'issues': issues, 'review': True, 'composition': 'dynamic_rounds',
                'strict_cross_sku': strict_cross_sku, 'keyword_pool': len(kws),
                'keyword_available': available_kw_n,
                'longtail_available': longtail_available_n,
                'shared_available': shared_available_n,
                'combo_signature': (),
                'cross_sku_blocked': len(cross_blocked_norms)}

    def _norm(r: dict) -> str:
        return r.get('norm') or normalized(r['phrase'])

    # Legal attribute combinations per keyword. Standard rounds carry two
    # attributes; a single-attribute short round is only used as the final
    # length-fill round to land 110-125. Within a round attributes occupy
    # different concrete slots, share no root, and do not repeat keyword roots.
    pair_pool: dict[str, list[tuple[dict, dict]]] = {}
    single_pool: dict[str, list[dict]] = {}

    def _diverse_pairs(by_anchor: dict[str, list], cap: int) -> list:
        # Round-robin across first-attribute anchors. Taking the top N pairs
        # otherwise keeps the highest-ranked attr in nearly every pair, so once
        # round one consumes it later rounds find no legal pair and builds
        # collapse to a single short group.
        anchors = list(by_anchor)
        progress = {a: 0 for a in anchors}
        out: list = []
        while len(out) < cap:
            moved = False
            for a in anchors:
                lst = by_anchor[a]
                j = progress[a]
                if j < len(lst):
                    out.append(lst[j])
                    progress[a] = j + 1
                    moved = True
                    if len(out) >= cap:
                        break
            if not moved:
                break
        return out

    for kw in kws:
        kr = _roots(kw['phrase'])
        singles: list[dict] = []
        by_anchor: dict[str, list[tuple[dict, dict]]] = {}
        for i, a1 in enumerate(attrs):
            r1 = _roots(a1['phrase'])
            if r1 & kr:
                continue
            singles.append(a1)
            bucket = by_anchor.setdefault(_norm(a1), [])
            for a2 in attrs[i + 1:]:
                r2 = _roots(a2['phrase'])
                if r2 & kr or (r1 & r2):
                    continue
                s1, s2 = attr_slot(a1['phrase']), attr_slot(a2['phrase'])
                if s1 == s2 and s1 != 'other':
                    continue
                bucket.append((a1, a2))
        kn = _norm(kw)
        pair_pool[kn] = _diverse_pairs(by_anchor, KW_PAIR_CAP)
        single_pool[kn] = singles[:KW_SINGLE_CAP]

    # Keyword-less attribute fill pairs. Once the garment-noun cap / keyword
    # supply leaves a two-round build a few chars short of 110, one final
    # "Attr Attr" group (no keyword, hence no repeated centre noun) closes the
    # length. Same root/slot compatibility as keyword rounds; dynamically
    # filtered against used_attr at search time.
    fill_singles = [a for a in attrs if fill_attr_standalone(a['phrase'])]
    fill_by_anchor: dict[str, list[tuple[dict, dict]]] = {}
    for i, a1 in enumerate(fill_singles):
        r1 = _roots(a1['phrase'])
        fill_bucket = fill_by_anchor.setdefault(_norm(a1), [])
        for a2 in fill_singles[i + 1:]:
            if r1 & _roots(a2['phrase']):
                continue
            s1, s2 = attr_slot(a1['phrase']), attr_slot(a2['phrase'])
            if s1 == s2 and s1 != 'other':
                continue
            fill_bucket.append((a1, a2))
    attr_fill_pairs = _diverse_pairs(fill_by_anchor, KW_PAIR_CAP)

    def _round_len(a1: dict, a2: dict | None, kw: dict, joined: bool) -> int:
        words = [a1['phrase']]
        if a2 is not None:
            words.append(a2['phrase'])
        words.append(kw['phrase'])
        return len(' '.join(words)) + (2 if joined else 0)

    def _fill_len(a1: dict, a2: dict | None, joined: bool) -> int:
        n = len(a1['phrase'])
        if a2 is not None:
            n += 1 + len(a2['phrase'])
        return n + (2 if joined else 0)

    best_in_band: tuple[list, int] | None = None   # 110-120
    best_ceiling: tuple[list, int] | None = None   # 121-125 (still valid)
    best_near: list | None = None                  # longest build below 110
    best_near_len = 0
    nodes = 0
    stop = False
    combo_rejected = 0
    mid_target = (HL_LO + HL_TARGET_HI) // 2

    def _rank_quality(chosen: list) -> tuple:
        # Lower is better: stronger tag/fact match, real rows over synthetic,
        # then lower cross-round modifier repetition, then keyword length
        # closeness to target. All compared builds are already in the same
        # accepted length band, so diversity wins over small length deltas.
        tag_score = fact_score = syn = kw_len = 0
        round_phrases: list[list[str]] = []
        for a1, a2, kw in chosen:
            phrases = []
            for a in (a1, a2):
                if a is None:
                    continue
                phrases.append(a['phrase'])
                tag_score += tag_match_score(a, tags)
                fact_score += _fact_hits(a['phrase'], fact_roots)
                syn += 1 if a.get('synthetic') else 0
            if kw is not None:
                phrases.append(kw['phrase'])
                tag_score += tag_match_score(kw, tags)
                fact_score += _fact_hits(kw['phrase'], fact_roots)
                syn += 1 if kw.get('synthetic') else 0
                kw_len += abs(len(kw['phrase']) - KW_TARGET_LEN)
            round_phrases.append(phrases)
        rep = repetition_cost(round_phrases)
        # Relevance/fact correctness first; among equally grounded builds
        # prefer the diverse one, then real rows over synthetic, then length.
        preferred = sum(_xiyou_boost(r) == 0 for group in chosen for r in group if r)
        return (-tag_score, -fact_score, rep, syn, -preferred, kw_len)

    def _consider(chosen: list, length: int):
        nonlocal best_in_band, best_ceiling, best_near, best_near_len, combo_rejected
        # Whole keyword-set uniqueness across parents: an in-length build whose
        # keyword set was already committed is not accepted; DFS keeps searching
        # other attribute/keyword combinations.
        if combo_lock_enabled and HL_LO <= length <= HL_HI:
            _combo = frozenset(_norm(kw) for _a1, _a2, kw in chosen
                               if kw is not None)
            if _combo in reserved_combo_sets:
                combo_rejected += 1
                return
        if HL_LO <= length <= HL_TARGET_HI:
            key = (abs(length - mid_target), _rank_quality(chosen))
            if best_in_band is None or \
                    key < (abs(best_in_band[1] - mid_target),
                           _rank_quality(best_in_band[0])):
                best_in_band = (list(chosen), length)
        elif HL_TARGET_HI < length <= HL_HI:
            key = (length, _rank_quality(chosen))
            if best_ceiling is None or \
                    key < (best_ceiling[1], _rank_quality(best_ceiling[0])):
                best_ceiling = (list(chosen), length)
        elif 0 < length < HL_LO and length > best_near_len:
            best_near = list(chosen)
            best_near_len = length

    def _kw_blocked(kw: dict, chosen: list, used_kw: set,
                    noun_counts: dict) -> str | None:
        kn = _norm(kw)
        if kn in used_kw or kn in blocked_title_norms:
            return None
        # Strict cross-parent uniqueness: a precise longtail already committed
        # by another parent SKU (or its re-skinned same-cluster form) cannot be
        # selected. Shared core words are exempt inside _cross_reserved.
        if _cross_reserved(kw['phrase'], kn, kw.get('role')):
            return None
        # No same keyword cluster across rounds (different surface forms of
        # the same intent + garment, e.g. "...leggings women" vs
        # "...leggings for women uk", count as reuse).
        if any(keyword_cluster_conflict(kw['phrase'], old[2]['phrase'])
               for old in chosen):
            return None
        # In-highlight garment-noun cap: once legging(s) has filled its keyword
        # slots, later rounds must use a different centre noun (tights/pants/
        # joggers/...) or no noun; they cannot repeat the same noun a 3rd time.
        if category_noun_cap:
            for noun in highlight_category_nouns(kw['phrase']):
                if noun_counts.get(noun, 0) >= category_noun_cap:
                    return None
        # Modifier overlap with earlier attribute rounds is scored softly by
        # repetition_cost during candidate ranking, not hard-blocked.
        return kn

    def dfs(used_attr: set, used_kw: set, chosen: list, length: int,
            noun_counts: dict):
        nonlocal nodes, stop
        nodes += 1
        if stop or nodes > SEARCH_NODE_BUDGET:
            return
        if HL_LO <= length <= HL_HI:
            _consider(chosen, length)
            # Candidates are visited in rank order; after some exploration a
            # legal in-band build is good enough and bounds per-SKU latency.
            if best_in_band is not None and nodes > 1500:
                stop = True
            return
        if chosen:
            # Every under-length prefix is also a near candidate when no
            # further legal round can be appended.
            _consider(chosen, length)
        if len(chosen) >= HL_MAX_ROUNDS:
            return

        # Keyword-less final attribute fill group: at most one, only after a
        # keyword round, and only when it lands the build inside 110-125. It
        # closes a small length gap without repeating a capped garment noun and
        # without introducing an off-category replacement keyword. It is a
        # terminal candidate, so it does not recurse or mutate used_attr.
        if (chosen and length < HL_LO
                and not any(old_kw is None for _x, _y, old_kw in chosen)):
            for fa1, fa2 in attr_fill_pairs:
                fn1, fn2 = _norm(fa1), _norm(fa2)
                if fn1 in used_attr or fn2 in used_attr:
                    continue
                fl = length + _fill_len(fa1, fa2, True)
                if HL_LO <= fl <= HL_HI:
                    _consider(chosen + [(fa1, fa2, None)], fl)
            for fa1 in fill_singles:
                fn1 = _norm(fa1)
                if fn1 in used_attr:
                    continue
                fl = length + _fill_len(fa1, None, True)
                if HL_LO <= fl <= HL_HI:
                    _consider(chosen + [(fa1, None, None)], fl)

        for kw in kws:
            if stop:
                return
            kn = _kw_blocked(kw, chosen, used_kw, noun_counts)
            if kn is None:
                continue
            knouns = (highlight_category_nouns(kw['phrase'])
                      if category_noun_cap else frozenset())

            # Standard rounds: two attributes + one keyword.
            for a1, a2 in pair_pool.get(kn, ()):
                n1, n2 = _norm(a1), _norm(a2)
                if n1 in used_attr or n2 in used_attr:
                    continue
                nl = length + _round_len(a1, a2, kw, bool(chosen))
                if nl > HL_HI:
                    continue
                chosen.append((a1, a2, kw))
                used_attr.update((n1, n2))
                used_kw.add(kn)
                for noun in knouns:
                    noun_counts[noun] = noun_counts.get(noun, 0) + 1
                dfs(used_attr, used_kw, chosen, nl, noun_counts)
                for noun in knouns:
                    noun_counts[noun] -= 1
                    if noun_counts[noun] <= 0:
                        del noun_counts[noun]
                used_kw.discard(kn)
                used_attr.discard(n1)
                used_attr.discard(n2)
                chosen.pop()

            # One-attribute finishing round: only accepted when it lands the
            # current prefix inside 110-125. Short rounds never chain, so the
            # main structure stays "attr attr keyword" per round.
            if chosen and length < HL_LO:
                for a1 in single_pool.get(kn, ()):
                    n1 = _norm(a1)
                    if n1 in used_attr:
                        continue
                    nl = length + _round_len(a1, None, kw, True)
                    if HL_LO <= nl <= HL_HI:
                        _consider(chosen + [(a1, None, kw)], nl)

    dfs(set(), set(), [], 0, {})

    def _emit(chosen: list, composition: str, ok: bool,
              extra_issue: str = '') -> dict:
        groups = []
        for a1, a2, kw in chosen:
            groups.append({
                'attributes': [a['phrase'] for a in (a1, a2) if a is not None],
                'keyword': kw['phrase'] if kw is not None else '',
            })

        def _group_text(g: dict) -> str:
            parts = list(g['attributes'])
            if g.get('keyword'):
                parts.append(g['keyword'])
            return ' '.join(parts)

        highlight = ', '.join(_group_text(g) for g in groups)
        attr_fill_rounds = sum(1 for g in groups if not g.get('keyword'))
        if attr_fill_rounds and ok:
            composition = composition + '_attr_fill'
        out = {'ok': ok, 'highlight': highlight, 'groups': groups,
               'chars': len(highlight), 'issues': list(issues), 'review': review,
               'composition': composition, 'rounds': len(groups),
               'attr_fill_rounds': attr_fill_rounds}
        if extra_issue:
            out['issues'].append(extra_issue)
        if holiday_required and highlight and not holiday_present(highlight, tags):
            out['ok'] = False
            out['review'] = True
            out['composition'] += '_missing_holiday'
            out['issues'].append(
                '亮点缺少节日词（' + ', '.join(sorted(holiday_roots_set))
                + '），需人工复核')
        _noun_counts: dict = {}
        for g in groups:
            for _noun in highlight_category_nouns(g.get('keyword', '')):
                _noun_counts[_noun] = _noun_counts.get(_noun, 0) + 1
        # Under-length / no-group builds. Attribute the failure precisely:
        # only a true lack of an available distinctive longtail is a replenish
        # signal; remaining short builds are multi-round length/pair search
        # interruptions and must not be reported as keyword exhaustion.
        if strict_cross_sku and (not groups or out['chars'] < HL_LO) \
                and (not out['ok'] or out['review']):
            # Only a real cross-parent block is a reservation shortage. An empty
            # precise-longtail pool (all shared core words) or a large DFS
            # combo-rejection enumeration count must NOT be reported as words
            # occupied by other parents; those are length/pair/noun-cap
            # orchestration limits already covered by the short-build issue.
            if cross_blocked_norms and longtail_available_n == 0:
                out['issues'].append(
                    f'跨稿长尾唯一：{len(cross_blocked_norms)} 个精准长尾与本批其他父体同簇，'
                    f'已无未占用长尾（公共大词 {shared_available_n} 个可复用但不足以独立区分）；'
                    f'需按本款图案/节日/材质/版型补充独立长尾关键词后人工复核')
            elif available_kw_n == 0:
                out['issues'].append(
                    '跨稿唯一/标题去重后当前没有可用关键词，需补充关键词后人工复核')
            elif category_noun_cap and groups and any(
                    c >= category_noun_cap for c in _noun_counts.values()):
                out['issues'].append(
                    f'稿内品类中心词上限 {category_noun_cap} 次后缺少不同中心词，'
                    '且可独立收尾的名词性属性/合法配对不足以补足长度；'
                    '需补充相关差异化关键词或腰头/口袋/裤长等名词性卖点后人工复核')
        _combo_sig = tuple(sorted(
            normalized(g['keyword']) for g in groups if g.get('keyword')))
        out.update({
            'strict_cross_sku': strict_cross_sku,
            'category_noun_cap': category_noun_cap,
            'category_noun_counts': _noun_counts,
            'keyword_pool': len(kws),
            'keyword_available': available_kw_n,
            'longtail_pool': longtail_pool_n,
            'shared_pool': shared_pool_n,
            'longtail_available': longtail_available_n,
            'shared_available': shared_available_n,
            'combo_rejected': combo_rejected,
            'combo_signature': _combo_sig,
            'cross_sku_blocked': len(cross_blocked_norms),
        })
        return out

    if best_in_band is not None:
        chosen, _length = best_in_band
        return _emit(chosen, 'dynamic_rounds', True)
    if best_ceiling is not None:
        chosen, _length = best_ceiling
        return _emit(chosen, 'dynamic_rounds_ceiling', True)
    if best_near is not None:
        review = True
        return _emit(
            best_near, 'dynamic_rounds_short', False,
            f'亮点本地拼装 {best_near_len} 字符，目标 {HL_LO}–{HL_TARGET_HI}'
            f'（硬顶 {HL_HI}）；可用不重复关键词/属性不足，需人工复核')
    review = True
    issues.append('亮点无法组成至少一轮合法的“两属性+关键词”，需人工复核')
    if strict_cross_sku and longtail_available_n == 0 and cross_blocked_norms:
        issues.append(
            f'跨稿长尾唯一：被其他父体占用/同簇拦截 {len(cross_blocked_norms)} 个精准长尾，'
            f'剩余可用约 {available_kw_n} 个（其中公共大词 {shared_available_n} 个）；'
            '需补充独立长尾后人工复核')
    return {'ok': False, 'highlight': '', 'groups': [], 'chars': 0,
            'issues': issues, 'review': True, 'composition': 'dynamic_rounds',
            'strict_cross_sku': strict_cross_sku, 'keyword_pool': len(kws),
            'keyword_available': available_kw_n,
            'longtail_available': longtail_available_n,
            'shared_available': shared_available_n,
            'combo_signature': (),
            'cross_sku_blocked': len(cross_blocked_norms)}


CAP_TAIL, CAP_ATTR, CAP_CORE = 20, 30, 10

_TAG_SYSTEM = (
    'You are a precise UK womenswear bottoms visual analyst. Inspect the photo and '
    'report ONLY closed-envelope tags that the photograph visibly supports. Do not '
    'write phrases, sentences or search terms; do not invent fabric, motif, colour or '
    'season. If a tag is not visible, use "other". Return one JSON object.'
)


def _pool(rows: list[dict], product: dict) -> tuple[list[dict], list[dict], dict]:
    """Local slot retrieval over the full bank, gated to bottoms.

    The v150 tag call never sends the bank to the model, so the slot pool is
    local-only: there is no prompt-size budget to enforce here. Keeping the
    whole bank avoids the context-scored shortlist squeezing out complementary
    longtails of a different search intent (sport / lounge / pattern / length)
    that the second highlight group needs. The local `is_bottoms` gate still
    rejects opposing garment classes and non-bottoms terms.
    """
    snap = snapshot(rows)
    pool: list[dict] = []
    for r in snap:
        role = r.get('role') or r.get('kind') or 'other'
        phrase = r['phrase']
        if role == 'attribute':
            pool.append(r)
        elif role in ('longtail', 'core', 'hot', 'traffic', 'amazon_suggest', 'other'):
            if is_bottoms(phrase):
                # Preserve the real role so the highlight can prefer short
                # core/hot/traffic keywords over long precise tails.
                pool.append(r)
    return pool, snap, {}


# High-risk claims need positive evidence. Mere presence in either bank is insufficient.
_CLAIMS = {
    '防水': (r'\bwater[ -]?(?:proof|resistant|repellent)\b', r'防水|防雨|防泼水|拒水|泼水'),
    '抽绳': (r'\bdrawstring\b', r'抽绳|抽带|束绳'),
    '蕾丝': (r'\blace(?:d)?\b', r'蕾丝|花边|\blace(?:d)?\b'),
    '小个子': (r'\bpetite\b', r'小个子|矮个|\bpetite\b'),
    '阔腿': (r'\bwide[ -]?leg(?:ged|s)?\b', r'阔腿|宽腿|\bwide[ -]?leg(?:ged|s)?\b'),
    '口袋': (r'\bpockets?\b', r'口袋|带兜|有兜|\bpockets?\b'),
    '收腹': (r'\btummy[ -]control\b', r'收腹|束腹|\btummy[ -]control\b'),
    '提臀': (r'\b(?:butt|booty)[ -]lift(?:ing)?\b', r'提臀|翘臀|\b(?:butt|booty)[ -]lift(?:ing)?\b'),
}


def claim_evidence(product):
    fields = product.get('attributes') or {}
    text = ' '.join(str(v or '') for v in [product.get('name'), product.get('original_title'),
                    product.get('source_title_hints'), *[fields.get(k) for k in ('style', 'fit', 'pattern', 'material', 'features')]])
    evidence = {}
    for name, (_, pattern) in _CLAIMS.items():
        hit = re.search(pattern, text, re.I)
        if hit and not re.search(r'(?:不|没有|无|非|未|not |no |without |non-)$', text[:hit.start()], re.I):
            evidence[name] = hit.group()
    return evidence


def unsupported_claims(text, evidence):
    return [name for name, (pattern, _) in _CLAIMS.items()
            if name not in evidence and re.search(pattern, text, re.I)]


def build_slots(rows: list[dict], product: dict, tags: dict,
                category: str = '') -> tuple[dict, list, dict]:
    """Bank slots plus fact-backed local translation fallback rows.

    Real bank rows are returned first; synthetic rows carry ``synthetic=True``
    and are ranked behind sourced phrases by the composers.
    """
    pool, snap, stats = _pool(rows, product)
    from .fact_compose_v150 import (extract_extended_facts, build_synthetic_rows,
                                    color_policy, fit_policy, claim_policy,
                                    fact_english_terms)
    facts = extract_extended_facts(product, category)
    syn = build_synthetic_rows(tags, facts)
    pool = pool + syn['attributes'] + syn['tails']
    evidence = claim_evidence(product)
    # Keep the original name-based evidence as well as the extra review fields.
    facts['evidence']['claims'] = {**facts.get('claims', {}), **evidence}
    pool = [r for r in pool if not unsupported_claims(r['phrase'], evidence)]
    slots = slot_bank(pool)
    fact_roots = fact_roots_from_terms(fact_english_terms(tags, facts))
    return slots, snap, {'facts': facts, 'synthetic': syn, 'pool': pool,
                         'color_policy': color_policy(facts),
                         'fit_policy': fit_policy(facts),
                         'claim_policy': claim_policy(facts),
                         'fact_roots': fact_roots}


def _tag_vision(cfg, product: dict, pictures: list, branch: str) -> dict:
    """The only model call: closed-envelope visual tags, no bank, no phrases."""
    payload = stable_json({
        'product': {'sku': product.get('sku'), 'name': product.get('name'),
                    'category': product.get('category'),
                    'hints': product.get('source_title_hints')},
        'branch': branch,
        'enums': {
            'category': list(CATEGORY), 'fit': list(FIT), 'material': list(MATERIAL),
            'pattern': list(PATTERN), 'length': list(LENGTH), 'holiday': list(HOLIDAY),
            'confidence': ['high', 'medium', 'low'],
        },
    })
    messages = [
        {'role': 'system', 'content': _TAG_SYSTEM},
        {'role': 'user', 'content': [{'type': 'text', 'text': payload}] + pictures},
    ]
    raw = chat(cfg, messages, model=cfg.vision_model or cfg.model,
               max_tokens=300, json_mode=True)
    return parse_tags(extract_json(raw))


def prepare_tags(cfg, product, branch=None):
    """Perform image I/O and the paid call before entering the allocation lock."""
    from .learning_memory_v135 import branch_for
    category = product.get('selected_keyword_category') or product.get('category') or ''
    branch = branch or branch_for(category) or 'sweatshirt'
    locale = (product.get('attributes') or {}).get('site_locale', 'en_GB')

    pictures, used, failed = prepare_images_for_vision(
        product.get('image_candidates') or product.get('images'), target=1)
    if not pictures:
        raise AIError('没有有效商品图片，未发送 AI 请求')

    start = time.monotonic()
    with collect() as usage:
        visual = _tag_vision(cfg, product, pictures, branch)
        tags = _merge_tags(_local_name_tags(product), visual)
    return category, branch, locale, tags, used, failed, start, usage


def run_tagged_pair(cfg, product: dict, rows: list, *, backend: str = 'deepseek',
                    store=None, branch: str | None = None,
                    reserved_keywords: list[str] | set[str] | tuple[str, ...] | None = None,
                    reserved_combos: list | set | tuple | None = None,
                    prepared=None, reserved_titles=None) -> dict:
    """v150 entry: one vision tag call, local slot retrieval and controlled compose."""
    if not rows:
        raise AIError('当前选择词库为空')
    category, branch, locale, tags, used, failed, start, usage = prepared or prepare_tags(cfg, product, branch)
    slots, snap, extra = build_slots(rows, product, tags, category)
    pool = extra['pool']
    facts = extra['facts']
    color_policy = extra['color_policy']
    fit_policy = extra['fit_policy']
    claim_policy = extra['claim_policy']
    fact_roots = extra['fact_roots']
    tcomp = compose_title(slots['tails'], tags, color_policy, fact_roots,
                         fit_policy=fit_policy, claim_policy=claim_policy,
                         reserved_titles=reserved_titles)
    hcomp = compose_highlight(slots['attributes'], slots['tails'], tcomp['roots'],
                              tags, color_policy=color_policy, fact_roots=fact_roots,
                              fit_policy=fit_policy, claim_policy=claim_policy,
                              title_text=tcomp.get('title', ''),
                              reserved_keywords=reserved_keywords,
                              reserved_combos=reserved_combos)

    issues = list(dict.fromkeys(tcomp['issues'] + hcomp['issues']))
    if reserved_titles and normalized(tcomp['title']) in reserved_titles:
        issues.append('错误：标题与同类目其他父体重复，需改用有事实依据的不同长尾')
    if tags['confidence'] == 'low':
        issues.append('图片标签置信度低，需人工复核')
    review = bool(issues or tcomp['review'] or hcomp['review'] or tags['confidence'] == 'low')

    selected = [x for x in (tcomp['t1'], tcomp['t2']) if x]
    for g in hcomp['groups']:
        selected.append(g['keyword'])
        selected.extend(g['attributes'])
    snap_by_norm = {normalized(r['phrase']): r for r in snap}
    syn_fact_by_norm = {}
    for r in slots['attributes'] + slots['tails']:
        if r.get('synthetic'):
            syn_fact_by_norm[r['norm']] = r.get('fact', '')
    source_notes: list[dict] = []
    for phrase in selected:
        phrase = str(phrase or '').strip()
        if not phrase:
            continue
        norm = normalized(phrase)
        if norm in syn_fact_by_norm and norm not in snap_by_norm:
            source_notes.append({'id': None, 'phrase': phrase,
                                 'operation': 'local_translation',
                                 'fact_basis': syn_fact_by_norm[norm]})
            continue
        row = snap_by_norm.get(norm)
        source_notes.append({'id': row['id'] if row else None,
                             'phrase': phrase,
                             'sources': row['sources'] if row else [],
                             'operation': 'exact' if row else 'self_written'})

    result = {
        'title': tcomp['title'], 'highlight': hcomp['highlight'], 'issues': issues,
        'mechanical_pass': not issues, 'needs_human_review': review,
        'characters': tcomp['chars'], 'highlight_characters': hcomp['chars'],
        'tags': tags,
        'title_groups': [x for x in (tcomp['t1'], tcomp['t2']) if x],
        'highlight_groups': hcomp['groups'],
        'keyword_available': hcomp.get('keyword_available'),
        'longtail_available': hcomp.get('longtail_available'),
        'combo_signature': hcomp.get('combo_signature'),
        'cross_sku_blocked': hcomp.get('cross_sku_blocked'),
        'strict_cross_sku': hcomp.get('strict_cross_sku'),
    }
    assigned = {
        'writer_rule_version': V150_REVISION,
        'selected_keyword_category': category,
        'selected_site_locale': locale,
        'backend': backend,
        'selected_composition': {'tails': [tcomp['t1'], tcomp['t2']],
                                 'cycle_groups': hcomp['groups']},
        'source_notes': source_notes,
        'vision_tags': tags,
        'fact_evidence': facts.get('evidence', {}),
        'synthetic_candidate_count': len(extra['synthetic']['attributes']) + len(extra['synthetic']['tails']),
        'candidate_count': len(pool),
        'bank_count': len(snap),
        'bank_sha256': hashlib.sha256(stable_json(snap).encode()).hexdigest(),
        'release_version': RELEASE_VERSION,
        'usage': summarize(usage),
        'needs_human_review': review,
        'image_count': len(used), 'failed_image_count': len(failed),
    }
    return {
        'sku': product.get('sku'), 'mode': 'v150标签受控组装', 'backend': backend,
        'branch': branch, 'category': category, 'locale': locale,
        'result': result, 'assigned': assigned, 'candidates': pool,
        'elapsed_seconds': round(time.monotonic() - start, 2),
    }



