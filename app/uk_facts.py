"""Positive evidence and bounded English vocabulary for UK women's bottoms."""
import re
from .llm import AIError
from .short_pair_v150 import claim_evidence

REVISION = 'v150_uk_joint_4'
FIXED_HEADS_REVISION = 'v150_uk_joint_3'
REVISIONS = {'v150_uk_joint_1', 'v150_uk_joint_2', FIXED_HEADS_REVISION, REVISION}
CATEGORIES = {'UK女士保暖裤', 'UK女士紧身裤', 'UK女士连裤袜', 'UK女士保暖长裤'}

# One semantic key per attribute. Variants under a key cannot occupy two slots.
# Values are a title modifier and a noun phrase for the highlight.
LEXICON = {
    'plus_size': ('Plus Size', 'Plus-Size Fit'),
    'fleece': ('Fleece Lined', 'Fleece Lining'),
    'plush': ('Plush Lined', 'Plush Interior'),
    'knit': ('Knitted', 'Knitted Texture'),
    'denim': ('Denim Look', 'Denim Look Finish'),
    'thermal': ('Thermal', 'Cold Weather Styling'),
    'thick': ('Thick', 'Thick Fabric'),
    'high_waist': ('High Waisted', 'High-Rise Waistband'),
    'wide_band': ('Wide Waistband', 'Wide Waistband'),
    'elastic_waist': ('Elastic Waist', 'Elasticated Waistband'),
    'skinny': ('Slim Fit', 'Close-Fitting Cut'),
    'regular': ('Regular Fit', 'Regular Fit'),
    'loose': ('Loose Fit', 'Relaxed Fit'),
    'wide': ('Wide Leg', 'Wide Leg Cut'),
    'flared': ('Flared', 'Flared Hems'),
    'full': ('Full Length', 'Full-Length Legs'),
    'ankle': ('Ankle Length', 'Ankle Length Hems'),
    'cropped': ('Cropped', 'Cropped Length'),
    'stirrup': ('Stirrup', 'Stirrup Straps'),
    'footed': ('Footed', 'Enclosed Feet'),
    'footless': ('Footless', 'Footless Design'),
    'smooth': ('Smooth Finish', 'Smooth Outer Finish'),
    'pull_on': ('Pull On', 'Pull-On Style'),
    'tapered': ('Tapered', 'Tapered Legs'),
    'ribbed': ('Ribbed', 'Ribbed Texture'),
    'plain': ('Plain', 'Plain Finish'),
    'checkered': ('Checked', 'Check Pattern'),
    'floral': ('Floral', 'Floral Print'),
    'leopard': ('Leopard Print', 'Leopard Pattern'),
    'stripe': ('Striped', 'Stripe Pattern'),
    'fair_isle': ('Fair Isle', 'Fair Isle Pattern'),
    'dots': ('Polka Dot', 'Polka Dot Print'),
    'printed': ('Printed', 'Printed Pattern'),
    'faux_sheer': ('Faux Sheer', 'Sheer Look Finish'),
    'bow': ('Bow Detail', 'Bow Detail'),
    'heart': ('Heart Print', 'Heart Motif'),
    'wings': ('Wing Print', 'Wing Motif'),
    'snowflake': ('Snowflake', 'Snowflake Pattern'),
    'reindeer': ('Reindeer', 'Reindeer Motif'),
    'logo_patch': ('Patch Detail', 'Decorative Patch'),
    'pockets': ('Pocket', 'Pockets'),
    'christmas': ('Christmas', 'Christmas Motif'),
    'halloween': ('Halloween', 'Halloween Motif'),
    'yoga': ('Yoga', 'Yoga Style'),
}
PATTERNS = {'checkered','floral','stripe','fair_isle','dots','leopard','printed','bow',
            'wings','heart','snowflake','reindeer'}
HOLIDAYS = {'christmas', 'halloween'}
HERO = PATTERNS | HOLIDAYS | {'faux_sheer','yoga','fleece','plush','knit','flared','stirrup','ribbed'}
GROUPS = [
    {'wide_band','elastic_waist','high_waist'}, {'length','full','ankle','cropped'},
    {'smooth','ribbed','plain'}, {'skinny','regular','loose','flared','wide','tapered'},
    {'footless','footed','stirrup'}, {'plush','fleece'}, {'thermal','thick'}, PATTERNS,
]


def compatible(keys):
    return all(len(keys.intersection(group)) <= 1 for group in GROUPS)


def family_sizes(members, parent):
    """Keep missing sizes explicit. SKU codes and old listing titles are not evidence."""
    children = [m for m in members if m.get('sku') != parent]
    return [str(a.get('size') or a.get('size_name') or '').strip()
            for a in (m.get('attributes') or {} for m in children or members)]


def _check_specs(product, obs, name, evidence):
    notes = []
    sizes = product.get('family_sizes') or family_sizes([product], product.get('sku'))
    if re.search(r'大码|\bplus[ -]size\b', name, re.I) and not re.search(
            r'(?:非|无|不是|没有|not |no |non-)(?:大码|plus[ -]size)', name, re.I):
        if sizes and all(re.fullmatch(r'plus[ -]size|大码|X{2,6}L|[2-6]XL|[1-6]X', s, re.I) for s in sizes):
            evidence['plus_size'] = '大码品名及全组尺码'
        else:
            notes.append('品名含大码，缺少全组大码尺码依据，未使用 Plus Size')
    # Compare explicit garment weights only. Never turn an image number into a claim.
    def grams(text):
        return set(re.findall(r'(?<![\d.])(\d{2,4})\s*(?:grams?|g(?![a-z])|克)', text, re.I))
    stated, shown = grams(name), grams(str(obs.get('evidence') or ''))
    if len(stated | shown) > 1:
        raise AIError('商品资料或图片中存在多个克重，请核对商品规格')
    if stated or shown:
        notes.append('需核实克重，未将克重写入文案')
    return notes


def facts_for(product, obs):
    """Visual evidence wins. Names may supply explicit details, never a default sport or size."""
    if obs.get('confidence') not in ('high','medium') or obs.get('category') not in ('leggings','trousers','joggers','tights'):
        raise AIError('图片无法可靠确认裤装类型，请核对主图后重试')
    name = str(product.get('name') or '')
    if re.search(r'男士|男童|女童|儿童|童装|男装|男款|男式|\b(?:mens?|male|boys?|girls?|kids?|children|toddler)\b', name, re.I):
        raise AIError('品名与 UK 女士裤装受众冲突')
    evidence = {}
    for field in ('material','fit','length','pattern','holiday'):
        value = obs.get(field)
        if value in LEXICON:
            evidence[value] = '图片 · ' + field
    evidence.update({k:'图片 · visible' for k in obs.get('visible', []) if k in LEXICON})
    evidence.pop('plus_size', None)
    notes = _check_specs(product, obs, name, evidence)
    absent = set(obs.get('absent', []))
    for key, regex in {
        'fleece': r'抓绒|加绒|内绒|复合北极绒|fleece[ -]lined',
        'thermal': r'保暖|thermal',
        'thick': r'加厚|厚款',
        'high_waist': r'高腰|high[ -]waist',
        'yoga': r'瑜伽|\byoga\b',
        'knit': r'针织',
        'ankle': r'九分',
    }.items():
        match = re.search(regex, name, re.I)
        if not match:
            continue
        if re.search(r'(?:不|无|非|未|没有|not |no |without )$', name[:match.start()], re.I):
            absent.add(key)
            continue
        if key in ('knit','fleece') and obs.get('material') not in (None,'other',key):
            continue
        if key == 'ankle' and obs.get('length') not in (None,'other','ankle'):
            continue
        evidence.setdefault(key,'商品名 · ' + match.group())
    if 'plain' in evidence and (PATTERNS & evidence.keys()):
        evidence.pop('plain')
    for key in absent:
        evidence.pop(key, None)
    if ('fleece' in evidence or 'plush' in evidence) and 'thermal' not in absent:
        evidence.setdefault('thermal','绒里 · 保暖用途')
    # A dark outer surface with exposed lining is often mistagged as faux sheer.
    if 'faux_sheer' in evidence and not re.search(
            r'假透肉|透肤|透肉|sheer[ -]?(?:looking|look|effect)|faux[ -]sheer',
            name+' '+obs.get('evidence',''), re.I):
        evidence.pop('faux_sheer')
    if product.get('selected_keyword_category') == 'UK女士连裤袜' and obs['category'] != 'tights':
        raise AIError('识图类型与所选连裤袜类目不符，请人工核实')
    if obs.get('pattern') == 'checkered' and re.search('雪花|小鹿|波点|豹纹',name):
        raise AIError('图片为格纹，品名指向其他图案，请核对商品与图片')
    if 'footless' in evidence and ('footed' in evidence or 'stirrup' in evidence):
        raise AIError('图片中的裤脚结构冲突，请人工核实')
    open_foot = re.search('不包脚|不连脚|无脚|露脚|踩脚', name)
    closed_foot = re.search('连脚|包脚', name) and not open_foot
    if obs['category'] in ('leggings','trousers','joggers') and (
            'footed' in evidence or closed_foot or ('连裤袜' in name and not open_foot)):
        raise AIError('识别裤型与包脚结构不符，请核实裤装类型')
    if (closed_foot and {'footless', 'stirrup'} & evidence.keys()) or (open_foot and 'footed' in evidence):
        raise AIError('图片与品名的包脚结构冲突，请核实裤装类型')
    # A small badge is not proof of a brand. Pockets require both signals.
    claims = claim_evidence({'name': name, 'attributes': product.get('attributes') or {}})
    if '口袋' not in claims:
        evidence.pop('pockets', None)
    if '阔腿' not in claims:
        evidence.pop('wide',None)
    return {'category': obs['category'], 'features': evidence, 'claims': claims, 'revision': REVISION,
            'named_trousers': bool(re.search(r'长裤|\btrousers\b', name, re.I)),
            'review_notes': notes, 'absent': sorted(absent), 'observation': obs.get('evidence','')}


def nouns(facts):
    if 'core_heads' in facts:
        return set(facts['core_heads'])
    primary = facts['category']
    allowed = {primary}
    keys = facts['features']
    if primary != 'tights':
        allowed.add('bottoms')
    if primary in ('leggings','trousers') and 'yoga' in keys:
        allowed.add('yoga pants')
    # Only reparse the mixed noun form for previously saved drafts.
    if (not facts.get('revision') and primary == 'leggings'
            and 'faux_sheer' in keys and 'footless' in keys):
        allowed.add('tights')
    return allowed
