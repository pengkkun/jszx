"""Stage 1 universal keyword derivation: evidence-aware deletion of unverified modifiers.

This is a reusable, opt-in utility.  It does NOT alter the existing production
writer in v0.10.0 phase 1. Stage 2 must feed vetted vision/supplier facts into
this function and independently check final title/role conflicts.

Never use the original seller title, a keyword, or search popularity as product
fact. Do not remove a garment identity to turn a contradictory term into a match.
"""
from __future__ import annotations
import hashlib
import json
import re

# Longest/most specific alternatives before shorter ones.  The canonical label
# must match an affirmative observation/supplier fact supplied by the caller.
MODIFIERS = (
    ('pack_count', 'multipack', r'\b(?:multi[ -]?pack|[2-9]\s*(?:packs?|pairs?)|pack\s+of\s+[2-9]|[2-9]\s*pieces?\s+pack)\b'),
    ('size', 'size', r'\b(?:uk\s*)?size\s*\d{1,2}(?:\s*[-/]\s*\d{1,2})?\b'),
    ('size', 'plus size', r'\b(?:plus[ -]?size|petite|extra[ -]?tall|tall[ -]?size|tall|maternity|pregnancy)\b'),
    ('size', 'alpha size', r'(?<![a-z0-9])(?:[2-9]xl|xxxl|xxl|xl|xs|xxs|s/m|l/xl)(?![a-z0-9])'),
    ('material', 'fleece lined', r'\b(?:fleece[ -]?lined|thermal[ -]?fleece[ -]?lined|fleece\s+lining)\b'),
    ('material', 'cotton', r'\b(?:100%\s*)?cotton\b'),
    ('material', 'polyester', r'\bpolyester\b'),
    ('material', 'wool', r'\b(?:merino\s+)?wool\b'),
    ('material', 'silk', r'\bsilk\b'),
    ('material', 'satin', r'\bsatin\b'),
    ('material', 'denim', r'\bdenim\b'),
    ('material', 'corduroy', r'\bcorduroy\b'),
    ('material', 'flannel', r'\bflannel\b'),
    ('material', 'velvet', r'\bvelvet\b'),
    ('colour', 'black', r'\bblack\b'), ('colour', 'white', r'\bwhite\b'),
    ('colour', 'grey', r'\b(?:grey|gray)\b'), ('colour', 'brown', r'\bbrown\b'),
    ('colour', 'red', r'\bred\b'), ('colour', 'pink', r'\bpink\b'),
    ('colour', 'green', r'\bgreen\b'), ('colour', 'blue', r'\bblue\b'),
    ('colour', 'navy', r'\bnavy\b'), ('colour', 'beige', r'\bbeige\b'),
    ('colour', 'cream', r'\bcream\b'), ('colour', 'purple', r'\bpurple\b'),
    ('colour', 'orange', r'\borange\b'), ('colour', 'khaki', r'\bkhaki\b'),
    ('colour', 'yellow', r'\byellow\b'), ('colour', 'ivory', r'\bivory\b'),
    ('colour', 'peach', r'\bpeach\b'), ('colour', 'lilac', r'\blilac\b'),
    ('colour', 'teal', r'\bteal\b'), ('colour', 'charcoal', r'\bcharcoal\b'),
    ('colour', 'taupe', r'\btaupe\b'), ('colour', 'camel', r'\bcamel\b'),
    ('colour', 'burgundy', r'\bburgundy\b'), ('colour', 'tan', r'\btan\b'),
    ('colour', 'gold', r'\bgold\b'), ('colour', 'silver', r'\bsilver\b'),
    ('colour', 'multicolour', r'\bmulti[ -]?colou?r\b'),
    ('theme', 'christmas', r'\b(?:christmas|xmas)\b'),
    ('theme', 'halloween', r'\bhalloween\b'),
    ('theme', 'valentines', r"\bvalentine'?s?\b"),
    ('theme', 'floral', r'\b(?:floral|flower[ -]?print(?:ed)?|flower[ -]?pattern)\b'),
    ('theme', 'striped', r'\b(?:striped|stripe[sd]?|stripe[ -]?print)\b'),
    ('theme', 'leopard', r'\b(?:leopard[ -]?print|animal[ -]?print)\b'),
    ('theme', 'cheetah', r'\bcheetah(?:[ -]?print|[ -]?pattern)?\b'),
    ('theme', 'tiger', r'\btiger(?:[ -]?print|[ -]?pattern)?\b'),
    ('theme', 'zebra', r'\bzebra(?:[ -]?print|[ -]?pattern)?\b'),
    ('theme', 'snake', r'\b(?:snake[ -]?skin|snake)(?:[ -]?print|[ -]?pattern)?\b'),
    ('theme', 'camouflage', r'\b(?:camouflage|camo)(?:[ -]?print|[ -]?pattern)?\b'),
    # v0.10.3 image-grounded surface/pattern phrases; permit safe deletion
    # when the photo has no corroborating checked or fluffy appearance.
    ('theme', 'checked', r'\b(?:checked|checkered|plaid|gingham|tartan)(?:[ -]?(?:print|pattern))?\b'),
    ('surface', 'cloud-like', r'\b(?:cloud[ -]?like|pillowy|cloudy)\b'),
    ('surface', 'plush', r'\b(?:plush|plush[ -]?look)\b'),
    ('surface', 'fluffy', r'\b(?:fluffy|fuzzy|shaggy)\b'),
    ('fit', 'high waist', r'\b(?:high[ -]?waist(?:ed)?|high[ -]?rise)\b'),
    ('fit', 'low waist', r'\b(?:low[ -]?waist(?:ed)?|low[ -]?rise)\b'),
    ('fit', 'wide leg', r'\bwide[ -]?leg(?:ged)?\b'),
    ('fit', 'flared', r'\b(?:flared|flare|bootcut)\b'),
    ('fit', 'skinny', r'\bskinny\b'),
    ('fit', 'relaxed', r'\brelaxed[ -]?fit\b'),
    ('fit', 'tummy control', r'\b(?:tummy[ -]?control|tummy[ -]?support|shaping)\b'),
    ('fit', 'stretch', r'\b(?:stretchy|stretch|elasticated)\b'),
    ('detail', 'pockets', r'\b(?:with[ -]+)?(?:side[ -]+|phone[ -]+|zip[ -]+)?pockets?\b'),
    ('detail', 'drawstring', r'\b(?:with[ -]+)?drawstring\b'),
    ('function', 'waterproof', r'\bwaterproof\b'),
    ('function', 'windproof', r'\bwindproof\b'),
    ('function', 'thermal', r'\bthermal\b'),
    ('function', 'insulated', r'\binsulated\b'),
    ('function', 'winter', r'\bwinter\b'),
    ('function', 'warm', r'\bwarm\b'),
    ('function', 'running', r'\brunning\b'),
    ('function', 'yoga', r'\byoga\b'),
    ('function', 'gym', r'\bgym\b'),
    ('function', 'ski', r'\b(?:ski|skiing|snowboard(?:ing)?)\b'),
)
PATTERNS = [(dimension, key, re.compile(pattern, re.I)) for dimension, key, pattern in MODIFIERS]

# These are alternative product identities, not deletable attributes.
IDENTITIES = {
    'tights': re.compile(r'\b(?:tights?|pantyhose|hosiery|stockings?)\b', re.I),
    'leggings': re.compile(r'\b(?:leggings?|jeggings?)\b', re.I),
    'joggers': re.compile(r'\b(?:joggers?|sweatpants?)\b', re.I),
    'ski_trousers': re.compile(r'\b(?:ski[ -]?pants?|ski[ -]?trousers?|snow[ -]?pants?|overtrousers?)\b', re.I),
    'jumpsuit': re.compile(r'\b(?:jumpsuits?|dungarees?|overalls?)\b', re.I),
    'jeans': re.compile(r'\bjeans?\b', re.I),
}
CONFLICTS = {
    'tights': {'leggings', 'joggers', 'ski_trousers', 'jumpsuit', 'jeans'},
    'leggings': {'tights', 'joggers', 'ski_trousers', 'jumpsuit', 'jeans'},
    'thermal_trousers': {'tights', 'ski_trousers', 'jumpsuit', 'jeans'},
}
NEGATION = re.compile(r'\b(?:not|no|without|non[ -])\b', re.I)


def _norm(text):
    return ' '.join(str(text or '').casefold().replace('-', ' ').split())


def _clean(text):
    """Remove punctuation artifacts; never insert factual/descriptive tokens."""
    text = re.sub(r'\s+', ' ', text).strip(' \t,;|-/')
    text = re.sub(r'^(?:with|and|for|in|of)\s+', '', text, flags=re.I)
    text = re.sub(r'\b(?:with|and|for|in|of)\s*$', '', text, flags=re.I).strip(' \t,;|-/')
    text = re.sub(r'\s+([,;])', r'\1', text)
    text = re.sub(r'\s{2,}', ' ', text).strip(' ,;')
    return text


def derive_keyword_phrase(original, *, source_ref='', target_kind=None,
                          verified_features=(), verified_colours=(),
                          verified_sizes=(), verified_pack_counts=(),
                          variant_shared=False, variant_consensus=False,
                          explicit_unverified=()):
    """Delete only *identified* unsupported modifiers, never garment nouns.

    Return immutable-source provenance.  `usable=False` means a prohibited
    identity/conflict or an unsafe deletion, not permission to skip review.
    An explicit user category is allowed but never fabricates feature facts.
    `verified_features` are normalized canonical feature names from the visual
    model / trusted merchant fields, NOT from seller titles or keyword text.
    """
    original = ' '.join(str(original or '').split())
    features = {_norm(x) for x in verified_features}
    colours = {_norm(x) for x in verified_colours}
    sizes = {_norm(x) for x in verified_sizes}
    packs = {_norm(x) for x in verified_pack_counts}
    record = {'original': original, 'source_ref': source_ref,
              'target_kind': target_kind, 'derived': original,
              'deleted': [], 'retained_confirmed': [], 'status': 'unchanged',
              'usable': False, 'issues': []}
    if not original or len(original) > 180 or NEGATION.search(original):
        record['issues'].append('词组为空/过长，或包含否定语义，不得以删词翻转原意')
        return record
    observed = {name for name, rx in IDENTITIES.items() if rx.search(original)}
    if (target_kind=='thermal_trousers' and 'ski_trousers' in observed
        and re.search(r'(?i)\bsnow[ -]?(?:pants?|trousers?)\b',original)
        and ('snow trousers' in features or 'snow_trousers_visual' in features)):
        observed.remove('ski_trousers')  # only visible snow-trouser wording; NOT ski/snowboard activity
    if target_kind in CONFLICTS and observed & CONFLICTS[target_kind]:
        record['issues'].append('商品类别词冲突，禁止通过删除品类词伪造适用性：' + ','.join(sorted(observed & CONFLICTS[target_kind])))
        return record

    # Specific tokens win over overlapping shorter tokens; keep offsets exact.
    proposals=[]
    for dimension, key, pattern in PATTERNS:
        for m in pattern.finditer(original):
            if any(not (m.end() <= a or m.start() >= b) for a,b,*_ in proposals):
                continue
            proposals.append((m.start(), m.end(), dimension, key, m.group()))
    proposals.sort(key=lambda x: (x[0], -(x[1]-x[0])))
    nonoverlap=[]
    for prop in proposals:
        if any(not (prop[1] <= a or prop[0] >= b) for a,b,*_ in nonoverlap):
            continue
        nonoverlap.append(prop)
    spans=[]
    for a,b,dimension,key,fragment in nonoverlap:
        nkey=_norm(key);nfrag=_norm(fragment)
        if dimension=='colour':
            approved = ((not variant_shared or variant_consensus)
                        and (nkey in colours or nfrag in colours))
            reason=('主体变体颜色未全部一致核实' if variant_shared and not variant_consensus
                    else '颜色未核实')
        elif dimension=='size':
            approved = ((not variant_shared or variant_consensus)
                        and (nkey in sizes or nfrag in sizes))
            reason=('主体变体尺码不一致' if variant_shared and not variant_consensus
                    else '尺码未核实')
        elif dimension=='pack_count':
            approved = nkey in packs or nfrag in packs
            reason='包装件数未得到可信字段核实'
        else:
            approved = nkey in features or nfrag in features
            reason='缺少可信商品证据：'+dimension
        if approved:
            record['retained_confirmed'].append({'fragment':fragment,'dimension':dimension,'feature':key})
        else:
            spans.append((a,b))
            record['deleted'].append({'fragment':fragment,'dimension':dimension,'feature':key,'reason':reason})

    # Caller can mark other *whole*, unsupported descriptors (not arbitrary
    # textual substrings) for removal.  Refuse product-category or negation edits.
    for term in explicit_unverified:
        term=' '.join(str(term).split())
        if not term or len(term)<3 or NEGATION.search(term):
            record['issues'].append('显式删词含非法/否定项')
            return record
        if any(rx.search(term) for rx in IDENTITIES.values()):
            record['issues'].append('显式删词涉及商品类别，不允许删除：'+term)
            return record
        rx=re.compile(r'(?<![a-z0-9])'+re.escape(term)+r'(?![a-z0-9])',re.I)
        matches=list(rx.finditer(original))
        if not matches:continue
        for m in matches:
            if any(not (m.end()<=a or m.start()>=b) for a,b in spans):continue
            spans.append((m.start(),m.end()))
            record['deleted'].append({'fragment':m.group(),'dimension':'explicit','feature':term,
                         'reason':'人工/外部审核标记为不适用；保留完整删改记录'})
    spans.sort()
    output=original
    for a,b in reversed(spans):output=output[:a]+output[b:]
    output=_clean(output)
    record['derived']=output
    record['status']='derived' if record['deleted'] else 'unchanged'
    if not output or not re.search(r'[a-z]', output, re.I):
        record['issues'].append('删减后无有效英文词组')
    if target_kind in {'leggings','tights','thermal_trousers'}:
        anchor = {
            'leggings':r'\b(?:leggings?|jeggings?|trousers?|pants?|bottoms?)\b',
            'tights':r'\b(?:tights?|pantyhose|hosiery)\b',
            'thermal_trousers':r'\b(?:trousers?|pants?|joggers?|sweatpants?|leggings?|bottoms?)\b',
        }[target_kind]
        if not re.search(anchor,output,re.I):
            record['issues'].append('删减后缺少与目标类目相符的商品名词')
    if len(output.split()) > 24:
        record['issues'].append('删减后仍过长')
    # A dangling connector could silently change a compound modifier's meaning.
    if re.search(r'(?i)\b(?:without|not|no)\b', output):
        record['issues'].append('保留否定语义的文本需要人工审核')
    record['usable']=not record['issues']
    immutable={'original': original,'source_ref':source_ref,'derived':output,
               'deleted':record['deleted'],'target_kind':target_kind}
    record['audit_sha256']=hashlib.sha256(json.dumps(immutable,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return record
