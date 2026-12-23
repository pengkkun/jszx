"""Translate writing categories to the small, closed set of billable MCP searches."""
import re

from . import xiyou_keywords as xk

# One page per seed. No user-provided search strings cross the LAN boundary.
SEEDS = {
    'UK': {
        '裤子': ('leggings for women uk', 'thermal leggings women', 'trousers for women', 'joggers women',
               'fleece lined tights for women'),
        '上衣': ('tops for women', 'womens sweatshirts', 'women blouses'),
        '外套': ('coats for women', 'womens jackets'),
        '鞋子': ('shoes for women', 'womens trainers', 'boots for women'),
        '家居服': ('pyjamas for women', 'womens nightwear'),
    },
    'DE': {
        '裤子': ('thermo leggings damen', 'hosen damen', 'jogginghose damen'),
        '上衣': ('oberteile damen', 'sweatshirt damen'),
        '外套': ('jacken damen', 'mantel damen'),
        '鞋子': ('schuhe damen', 'stiefel damen'),
        '男士运动鞋': ('sneaker herren', 'slip on sneaker herren'),
        '家居服': ('schlafanzug damen', 'nachtwäsche damen'),
    },
    'FR': {
        '裤子': ('legging thermique femme', 'pantalon femme'),
        '上衣': ('haut femme', 'sweat femme'),
        '外套': ('manteau femme', 'veste femme'),
        '鞋子': ('chaussures femme', 'bottes femme'),
        '家居服': ('pyjama femme', 'chemise de nuit femme'),
    },
    'IT': {
        '裤子': ('leggings termici donna', 'pantaloni donna'),
        '上衣': ('maglie donna', 'felpe donna'),
        '外套': ('giacca donna', 'cappotto donna'),
        '鞋子': ('scarpe donna', 'stivali donna'),
        '家居服': ('pigiama donna', 'camicia da notte donna'),
    },
}
MAJORS = {
    '家居服': r'睡衣|睡裤|家居服|睡裙|pyjamas?|pajamas?|nightwear|robes?',
    '鞋子': r'鞋|靴|shoes?|boots?|sneakers?|trainers?',
    '外套': r'外套|夹克|风衣|大衣|羽绒服|棉服|马甲|jackets?|coats?|parkas?|gilets?|blazers?|waistcoats?|windbreakers?|cardigans?|ponchos?|shrugs?|boleros?|\bvests?\b|out(?:er)?wear',
    '裤子': r'裤|连袜|leggings?|trousers?|joggers?|tights?|pants?|jeans|bottoms',
    '上衣': r'上衣|卫衣|衬衫|毛衣|针织衫|T恤|背心|短袖|长袖|tops?|shirts?|hoodies?|jumpers?|blouses?|sweaters?|activewear|pullovers?|cover[ -]?ups?',
}
COUNTRY_NAMES = {'英国':'UK', '德国':'DE', '法国':'FR', '意大利':'IT'}
LOCALES = {'en_GB':'UK', 'de_DE':'DE', 'fr_FR':'FR', 'it_IT':'IT'}


def bank_category(category, fallback='en_GB'):
    text = str(category or '').strip()
    match = re.match(r'^(英国|德国|法国|意大利|[a-z]{2})(?=[^a-z]|$)', text, re.I)
    if match:
        prefix = match[1].upper()
        country = COUNTRY_NAMES.get(prefix, prefix)
        text = text[match.end():].lstrip(' ·/-_')
    elif re.match(r'美国|日本|加拿大|西班牙|澳大利亚|amazon\.', text, re.I):
        raise ValueError('西柚暂未配置该站点')
    else:
        country = LOCALES.get(fallback)
    if country not in SEEDS:
        raise ValueError('西柚暂未配置该站点')
    if country == 'DE' and text == '男士运动鞋':
        return 'DE男士运动鞋'
    if re.search(r'男士|男装|儿童|童装|女童|男童|\b(?:mens?|boys?|girls?|kids?)\b', text, re.I):
        raise ValueError('西柚当前仅配置女装和德国男士运动鞋找词')
    for major, pattern in MAJORS.items():
        if re.search(pattern, text, re.I):
            return country + major
    raise ValueError('未识别西柚大类，请检查商品类目')


def seeds_for(key):
    if key[:2] not in SEEDS or key[2:] not in SEEDS[key[:2]]:
        raise ValueError('无效的西柚站点或大类')
    return SEEDS[key[:2]][key[2:]]


# A seed alone does not prove relevance. Require a matching noun for each group.
NOUNS = {
    '上衣': 'top tops tee tees shirt shirts t-shirt t-shirts blouse blouses sweater sweaters jumper jumpers hoodie hoodies sweatshirt sweatshirts pullover oberteil oberteile bluse blusen haut hauts sweat sweats maglia maglie felpa felpe',
    '外套': 'coat coats jacket jackets puffer puffers parka parkas gilet gilets outerwear raincoat raincoats jacke jacken mantel mäntel winterjacke winterjacken manteau manteaux veste vestes giacca giacche cappotto cappotti',
    '鞋子': 'shoe shoes boot boots trainer trainers sneaker sneakers sandal sandals loafer loafers schuh schuhe stiefel chaussure chaussures bottes scarpa scarpe stivali',
    '家居服': 'pyjama pyjamas pajama pajamas nightwear loungewear sleepwear nightdress schlafanzug schlafanzüge nachtwäsche nuisette pigiama pigiami',
    '裤子': 'legging leggings trouser trousers pants jogginghose hose hosen legging pantalon pantalons pantaloni joggers tights',
}
NOUNS = {k: set(v.split()) for k, v in NOUNS.items()}


UK_NOUNS = {k: set(v) for k, v in NOUNS.items()}
UK_NOUNS['上衣'].update('pullovers tunic tunics knitwear activewear cardigan cardigans shrug shrugs bolero boleros coverup coverups'.split())
UK_NOUNS['外套'].update('blazer blazers cardigan cardigans waistcoat waistcoats vest vests outwear bodywarmer bodywarmers windbreaker windbreakers poncho ponchos shrug shrugs bolero boleros bomber bombers'.split())
UK_NOUNS['家居服'].update(('robe', 'robes'))


def bucket(phrase, country, major):
    from . import xiyou_system as xs
    p = phrase.casefold()
    words = set(re.findall(r'\w+', p))
    if (country, major) == ('DE', '男士运动鞋'):
        from .de_search import parse_query
        if (len(p) > 80 or not re.fullmatch(r'[a-zäöüß -]+', p)
                or any(b in p for b in (*xk.BRAND_PHRASES, *xs.KV_BLOCK_BRANDS))
                or words & {'damen', 'frauen', 'kinder', 'jungen', 'mädchen', 'baby', 'junge', 'unisex'}
                or not parse_query(p)):
            return None
        return 'longtail' if len(p.split()) >= 4 else 'keyword'
    if (len(p) > 80 or len(p) < 5 or xk._CJK_RE.search(p) or xk._NON_WORD_RE.search(p)
            or any(b in p for b in (*xk.BRAND_PHRASES, *xs.KV_BLOCK_BRANDS))
            or words & (set('men mens man boys boy girls girl kids kid baby toddler children maternity'.split())
                        | xs._LOCAL_EXCLUDE.get(country, set()))):
        return None
    nouns = UK_NOUNS if country == 'UK' else NOUNS
    if country == 'UK':
        words = set(re.findall(r'\w+', re.sub(r'\b(cover|body)[ -](ups?|warmers?)\b', r'\1\2', p)))
    if any(words & (names - nouns[major]) for kind, names in nouns.items() if kind != major):
        return None
    if major == '裤子':
        return xs.classify_word(phrase, country) if xs.kv_accepted(phrase, country)[0] else None
    if not words & nouns[major]:
        # Never treat an unknown product noun as an attribute.
        allowed = set('warm thermal cotton soft fleece lined thick long short sleeve sleeves slim fit breathable lightweight'.split())
        if country == 'UK' and words and words <= allowed:
            return 'attribute'
        return None
    return 'keyword' if len(p) <= 34 and len(p.split()) <= 4 else 'longtail'
