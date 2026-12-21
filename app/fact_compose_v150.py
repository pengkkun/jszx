"""v150 fact-backed local translation fallback.

The uploaded keyword bank does not cover every motif / fabric / holiday for
every SKU.  When bank phrases cannot fill a slot, this module turns facts that
are already recorded on the product (Chinese name / original title / chosen
category) into controlled English attribute and long-tail phrases.

Hard rules
----------
* Every generated phrase must trace to an observed Chinese clue or the chosen
  womenswear category; we never invent pockets, fabric, motif or function.
* Generated rows are marked ``synthetic=True`` so the composer can rank real
  bank phrases first and source notes can label them ``local_translation``.
* The phrases are ordinary English, so they flow through the existing feature
  detection, consistency gates, root de-duplication and length solver.
"""
from __future__ import annotations

import json
import re

# --- Chinese clue -> English value. Specific clues precede generic ones. ---

COLOR_RULES = [
    ('black', 'black', ('黑',)),
    ('white', 'white', ('白',)),
    ('grey', 'grey', ('灰',)),
    ('navy', 'navy', ('藏青', '藏蓝', '深蓝')),
    ('blue', 'blue', ('蓝',)),
    ('pink', 'pink', ('粉',)),
    ('green', 'green', ('绿',)),
    ('red', 'red', ('红',)),
    ('beige', 'beige', ('米白', '米色', '杏色', '杏', '香槟')),
    ('brown', 'brown', ('咖啡', '咖色', '咖', '棕色', '棕', '驼色', '驼')),
    ('purple', 'purple', ('紫',)),
    ('yellow', 'yellow', ('黄',)),
    ('orange', 'orange', ('橙',)),
    ('nude', 'nude', ('肤色', '肉色')),
]

# Warmth / fabric is a single fabric slot: pick the most specific match only.
WARMTH_RULES = [
    ('sherpa', 'sherpa fleece lined', ('羊羔绒', '羊羔毛', '羊羔')),
    ('coral', 'fluffy fleece lined', ('珊瑚绒', '法兰绒', '暖暖')),
    ('fleece', 'fleece lined thermal', ('德绒', '抓绒', '薄绒', '加绒', '绒里', '绒')),
]

# Each functional / fit clue maps to one short attribute and one tail modifier.
FEATURE_RULES = [
    ('high_waist', 'high waisted', ('高腰', '收腰', '束腰')),
    ('tummy', 'tummy control', ('收腹', '束腹')),
    ('butt', 'butt lifting', ('提臀', '翘臀')),
    ('slim', 'slim fit', ('显瘦', '修身', '紧身', '小脚', '铅笔')),
    ('pockets', 'side pockets', ('口袋', '有兜', '带兜')),
    ('stirrup', 'stirrup', ('踩脚', '蹬脚')),
    ('cropped', 'cropped length', ('九分', '七分')),
    ('wide_leg', 'wide leg', ('阔腿', '宽腿')),
    ('cuffed', 'cuffed ankles', ('束脚', '锁口', '收口', '束口')),
    ('loose', 'loose fit', ('宽松')),
    ('plus', 'plus size', ('大码', '加大', '加肥', '胖mm', '胖妹妹', 'plus size', 'plus-size', 'curvy')),
    ('stretch', 'stretchy fit', ('高弹', '弹力', '高弹力')),
    ('gym', 'gym yoga', ('瑜伽', '健身', '运动', '跑步', '训练')),
]

SEASON_RULES = [
    ('winter', 'winter thermal', ('冬季', '秋冬', '冬天', '加厚', '保暖', '防寒')),
]

PATTERN_EN = {
    'floral': 'floral print',
    'stripe': 'striped',
    'checkered': 'plaid',
    'fair_isle': 'fair isle print',
    'printed': 'printed',
}

HOLIDAY_EN = {
    'christmas': 'christmas',
    'halloween': 'halloween',
}

CATEGORY_NOUN = {
    'leggings': 'leggings',
    'trousers': 'trousers',
    'joggers': 'joggers',
    'pyjama': 'pyjama bottoms',
    'shorts': 'shorts',
}

WOMEN_HINTS = ('女', 'women', 'woman', 'ladies', 'lady')

# English colour families used both for generation and for blocking unrelated
# colour phrases. Keys match the canonical values emitted by COLOR_RULES.
COLOR_FAMILIES = {
    'black': {'black'},
    'white': {'white', 'ivory'},
    'grey': {'grey', 'gray', 'charcoal'},
    'navy': {'navy'},
    'blue': {'blue'},
    'pink': {'pink', 'rose'},
    'green': {'green', 'khaki', 'olive'},
    'red': {'red', 'burgundy', 'wine'},
    'beige': {'beige', 'cream', 'ivory', 'apricot', 'champagne', 'nude'},
    'brown': {'brown', 'chocolate', 'coffee', 'camel', 'tan', 'caramel'},
    'purple': {'purple', 'violet', 'lilac'},
    'yellow': {'yellow', 'mustard'},
    'orange': {'orange'},
    'nude': {'nude', 'skin', 'flesh'},
}
ALL_COLOR_WORDS = set().union(*COLOR_FAMILIES.values())


def color_policy(facts: dict) -> dict | None:
    """Build the composer colour policy from parsed facts.

    Returns None only when colour gating is disabled; an unknown colour is an
    explicit empty allow-set so the composer avoids inventing one.
    """
    value = facts.get('color')
    if value and value in COLOR_FAMILIES:
        return {'known': True, 'allow': set(COLOR_FAMILIES[value])}
    return {'known': False, 'allow': set()}


# A leggings category name defaults to a fitted leg shape even when it does
# not literally say 紧身/修身. This is only a conflict-blocking prior: it never
# generates a "slim fit" phrase by itself. Any explicit loose/straight/wide cut
# in the name disables the default.
FITTED_CATEGORY_HINTS = (
    '打底裤', '紧身裤', '小脚裤', '铅笔裤', '鲨鱼裤', '芭比裤',
    '瑜伽裤', '连裤袜', '裤袜', '一体裤',
)
# "打底" separated from 裤 by warmth words (打底保暖裤/打底长裤) still names a
# fitted legging; it only counts when a trouser/legging noun is also present so
# a base-layer top (打底衫) in another category is not affected.
FITTED_BASE_HINT = '打底'
TROUSER_NOUN_HINTS = ('裤', 'legging', 'tight')
LOOSE_SHAPE_HINTS = (
    '阔腿', '宽腿', '直筒', '喇叭', '微喇', '宽松', '哈伦', '老爹裤',
)

# Claims / distinctive details that bank phrases must not assert unless the
# Chinese product name carries matching evidence. Generic bank keywords must
# not make a thermal legging waterproof, lace-trimmed or drawstring-waisted.
CLAIM_RULES = [
    ('waterproof',
     ('防水', '防雨', '防泼水', '拒水', '泼水'),
     ('waterproof', 'water resistant', 'water-resistant',
      'water repellent', 'water-repellent')),
    ('lace',
     ('蕾丝', '花边', '镂花边'),
     ('lace',)),
    ('drawstring',
     ('抽绳', '抽带', '束绳'),
     ('drawstring',)),
]


def fit_policy(facts: dict) -> dict:
    """Fit / plus-size consistency policy from observed name + size facts.

    Opposing leg shapes are blocked only when the item commits to one side
    (slim XOR loose), or when it belongs to a fitted-by-default leggings
    category with no loose-shape counter-evidence. A name mentioning both
    keeps both. Plus-size wording is allowed only with a Chinese plus clue or
    an observed XXL-and-up size run, so regular-size items never pick an
    unsupported ``plus size`` phrase.
    """
    feats = {f.get('value') for f in facts.get('features', [])
             if isinstance(f, dict)}
    slim = 'slim' in feats
    loose = (('loose' in feats) or ('wide_leg' in feats)
             or bool(facts.get('loose_shape')))
    fitted_default = bool(facts.get('fitted_default'))
    allow_plus = ('plus' in feats) or bool(facts.get('size_plus'))
    return {
        'slim': slim,
        'loose': loose,
        'fitted_default': fitted_default,
        'block_loose': (slim or fitted_default) and not loose,
        'block_slim': loose and not slim,
        'allow_plus': allow_plus,
    }


def claim_policy(facts: dict) -> dict:
    """English claim phrases blocked without matching Chinese evidence.

    ``unsupported_terms`` are multi-word surface forms; the composer matches
    them as complete stem subsets so a shared generic word (e.g. ``water``)
    alone never trips the gate.
    """
    supported = set((facts.get('claims') or {}))
    unsupported: list[str] = []
    for cid, _zh, english_terms in CLAIM_RULES:
        if cid not in supported:
            unsupported.extend(english_terms)
    return {'supported': sorted(supported),
            'unsupported_terms': tuple(dict.fromkeys(unsupported))}


def _hit(text: str, needles) -> str:
    for n in needles:
        if n and n in text:
            return n
    return ''


def extract_extended_facts(product: dict, category_name: str = '') -> dict:
    """Parse slots not covered by v150's six closed tags, with evidence."""
    text = ' '.join(str(product.get(k) or '')
                    for k in ('name', 'original_title', 'source_title_hints'))
    text_l = text.lower()
    evidence: dict[str, str] = {}
    facts: dict[str, object] = {}

    for value, en, needles in COLOR_RULES:
        hit = _hit(text, needles)
        if hit:
            facts['color'] = value
            evidence['color'] = hit
            break

    for value, en, needles in WARMTH_RULES:
        hit = _hit(text, needles)
        if hit:
            facts['warmth'] = value
            facts['warmth_en'] = en
            evidence['warmth'] = hit
            break

    feats: list[dict] = []
    for value, en, needles in FEATURE_RULES:
        hit = _hit(text, needles)
        if hit:
            feats.append({'value': value, 'en': en, 'hit': hit})
    if feats:
        facts['features'] = feats
        evidence['features'] = ','.join(f['hit'] for f in feats)

    for value, en, needles in SEASON_RULES:
        hit = _hit(text, needles)
        if hit:
            facts['season'] = value
            facts['season_en'] = en
            evidence['season'] = hit
            break

    loose_shape_hit = _hit(text, LOOSE_SHAPE_HINTS)
    if loose_shape_hit:
        facts['loose_shape'] = True
        evidence['loose_shape'] = loose_shape_hit
    fitted_hit = _hit(text, FITTED_CATEGORY_HINTS)
    if not fitted_hit and FITTED_BASE_HINT in text and (
            '裤' in text or any(h in text_l for h in ('legging', 'tight'))):
        fitted_hit = FITTED_BASE_HINT
    if fitted_hit and not loose_shape_hit:
        facts['fitted_default'] = True
        evidence['fitted_default'] = fitted_hit

    claims: dict[str, str] = {}
    for cid, needles, _en in CLAIM_RULES:
        hit = _hit(text, needles)
        if hit:
            claims[cid] = hit
    if claims:
        facts['claims'] = claims
        evidence['claims'] = ','.join(claims.values())

    # Structured size run is independent of the Chinese name. XXL / 2XL and up
    # is observed evidence for plus-size wording; a lone XL stays regular.
    attrs = product.get('attributes')
    if isinstance(attrs, str):
        try:
            attrs = json.loads(attrs)
        except (ValueError, TypeError):
            attrs = {}
    size_text = ''
    if isinstance(attrs, dict):
        size_text = str(attrs.get('size') or attrs.get('sizes')
                        or attrs.get('size_name') or '')
    if size_text.strip():
        facts['size_text'] = size_text.strip()
    # XXL / 2XL and up in either the size field or the name's trailing size
    # token is observed plus evidence; a lone XL/S/M/L never matches.
    if re.search(r'x{2,}l|[2-9]\s*x\s*l', (size_text + ' ' + text).lower()):
        facts['size_plus'] = True
        evidence['size_plus'] = (size_text.strip()
                                 or text.strip()[-40:])

    is_women = any(h in text_l for h in WOMEN_HINTS) or ('女' in category_name)
    if is_women:
        facts['gender'] = 'women'
        evidence['gender'] = '女' if '女' in (text + category_name) else 'women'

    facts['evidence'] = evidence
    return facts


def _modifier_clusters(tags: dict, facts: dict) -> list[list[str]]:
    """Group English modifiers into intent clusters so the two highlight
    keywords target different aspects (warmth / fit-leg / detail-scene)."""
    pattern = PATTERN_EN.get(tags.get('pattern') if tags.get('pattern') != 'plain' else '')
    holiday = HOLIDAY_EN.get(tags.get('holiday') if tags.get('holiday') not in ('none', 'other') else '')
    color = facts.get('color')
    warmth_en = facts.get('warmth_en')
    season_en = facts.get('season_en')

    by_value = {f['value']: f['en'] for f in facts.get('features', [])}

    clusters: list[list[str]] = []

    style = [m for m in (holiday, pattern, color, warmth_en, season_en) if m]
    if style:
        clusters.append(style)

    fit_keys = ['high_waist', 'tummy', 'butt', 'slim', 'wide_leg', 'cropped',
                'cuffed', 'stirrup', 'loose']
    fit = [by_value[k] for k in fit_keys if k in by_value]
    if fit:
        clusters.append(fit)

    detail_keys = ['pockets', 'stretch', 'plus', 'gym']
    detail = [by_value[k] for k in detail_keys if k in by_value]
    if detail:
        clusters.append(detail)

    # Plus size can accompany any cluster; add as its own light cluster only if
    # there are not enough distinct aspects yet.
    if 'plus' in by_value and len(clusters) < 3:
        clusters.append([by_value['plus']])

    return clusters


def _tail_candidates(noun: str, clusters: list[list[str]]):
    """Build sourced-length women's longtails from modifier clusters.

    Enumerates short prefixes (1-3 modifiers) and keeps phrases inside the
    highlight keyword budget; the deterministic composer does final pairing.
    Yields ``(phrase, modifiers)`` so callers can attach per-word evidence.
    """
    suffixes = [f'{noun} for women uk', f'{noun} women']
    out: list[tuple[str, tuple[str, ...]]] = []
    seen: set[str] = set()

    def add(mods: list[str], suffix: str):
        phrase = ' '.join(mods + [suffix])
        if 22 <= len(phrase) <= 44 and phrase not in seen:
            seen.add(phrase)
            out.append((phrase, tuple(mods)))

    for suffix in suffixes:
        add([], suffix)
    for cluster in clusters:
        # Prefer 2-modifier combinations, then single modifiers; cap so a long
        # clue list does not produce stuffed >44 char phrases.
        for suffix in suffixes:
            for m in cluster[:3]:
                add([m], suffix)
            for i in range(len(cluster)):
                for j in range(i + 1, min(i + 3, len(cluster))):
                    add([cluster[i], cluster[j]], suffix)
    return out


def _modifier_basis(facts: dict, tags: dict) -> dict[str, str]:
    """Map each generated English modifier to its human-checkable source."""
    ev = facts.get('evidence', {})
    basis: dict[str, str] = {}
    if facts.get('warmth_en'):
        basis[facts['warmth_en']] = f"保暖词「{ev.get('warmth', '')}」"
    if facts.get('season_en'):
        basis[facts['season_en']] = f"季节词「{ev.get('season', '')}」"
    if facts.get('color'):
        basis[facts['color']] = f"颜色词「{ev.get('color', '')}」"
    for f in facts.get('features', []):
        basis[f['en']] = f"功能词「{f['hit']}」"
    holiday = HOLIDAY_EN.get(tags.get('holiday') if tags.get('holiday') not in ('none', 'other') else '')
    if holiday:
        basis[holiday] = f"节日标签 {tags.get('holiday')}"
    pattern = PATTERN_EN.get(tags.get('pattern') if tags.get('pattern') != 'plain' else '')
    if pattern:
        basis[pattern] = f"图案标签 {tags.get('pattern')}"
    return basis


def build_synthetic_rows(tags: dict, facts: dict) -> dict:
    """Return attribute / longtail candidate rows derived only from facts."""
    cat = tags.get('category')
    noun = CATEGORY_NOUN.get(cat) if cat and cat != 'other' else None
    if not noun or facts.get('gender') != 'women':
        # Without a known garment noun or audience we cannot form a safe tail.
        return {'attributes': [], 'tails': []}

    attrs: list[dict] = []
    seen_a: set[str] = set()

    def add_attr(en: str, basis: str):
        en = en.strip()
        if not en or en in seen_a or len(en) > 26:
            return
        seen_a.add(en)
        attrs.append({'id': None, 'phrase': en, 'role': 'attribute',
                      'synthetic': True, 'fact': basis})

    if facts.get('warmth_en'):
        add_attr(facts['warmth_en'], facts['evidence'].get('warmth', ''))
    if facts.get('season_en') and not facts.get('warmth_en'):
        add_attr(facts['season_en'], facts['evidence'].get('season', ''))
    for f in facts.get('features', []):
        add_attr(f['en'], f['hit'])

    clusters = _modifier_clusters(tags, facts)
    mod_basis = _modifier_basis(facts, tags)
    gender_basis = f"性别「{facts['evidence'].get('gender', '')}」" if facts.get('gender') else ''
    noun_basis = f"品类 {noun}"
    tails: list[dict] = []
    for phrase, mods in _tail_candidates(noun, clusters):
        hits = [mod_basis[m] for m in mods if m in mod_basis]
        basis = '；'.join(dict.fromkeys([gender_basis, noun_basis] + hits))
        tails.append({'id': None, 'phrase': phrase, 'role': 'longtail',
                      'synthetic': True, 'fact': basis})

    return {'attributes': attrs, 'tails': tails}


def fact_english_terms(tags: dict, facts: dict) -> set[str]:
    """Distinct English modifier phrases supported by observed facts/tags.

    Used by the composer as a relevance signal: a bank phrase whose roots match
    one of these terms is more specific to this product than a generic
    descriptor with no evidence, even when the specific phrase is synthetic.
    """
    return set(_modifier_basis(facts, tags).keys())
