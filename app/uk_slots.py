"""UK bank phrases and evidence-backed vocabulary for the shared slot writer."""
import re

from . import slot_writer, uk_facts, uk_grammar, uk_head_grades, uk_heads, uk_upper, uk_upper_pair
from .keywords import normalized
from .pair_contract import precise_tail
from .policy_v080 import violating_brands


BOTTOM_NOUN = re.compile(r'\b(?:' + '|'.join(sorted(uk_heads.HEADS)) + r')\b')
AUDIENCE = re.compile(r'\b(?:for women|for ladies|women s|womens|women|ladies|uk)\b')
ALIASES = {
    'fleece': ('fleece',), 'thermal': ('warm', 'winter'), 'high_waist': ('high waist', 'high rise'),
    'skinny': ('skinny', 'tight'), 'knit': ('knit',), 'flared': ('flare',),
    'elastic_waist': ('elasticated waist',), 'wide': ('wide legged',),
    'pockets': ('with pockets',), 'hood': ('with hood', 'with a hood'),
    'full_zip': ('zip up', 'full zip up'), 'zip': ('zip',),
    'long_sleeve': ('long sleeve',), 'short_sleeve': ('short sleeve',),
    'longline': ('long',), 'crew_neck': ('round neck',), 'checked': ('check',),
    'relaxed': ('relaxed',), 'side_pockets': ('with pockets',),
}

DETAILS = {
    'footed': 'fully enclosed feet', 'footless': 'a footless cut',
    'full': 'full-length legs', 'ankle': 'ankle-length hems',
    'plain': 'a plain design', 'skinny': 'a close fit through the leg',
    'tapered': 'tapered legs', 'smooth': 'a smooth outer finish',
    'wide_band': 'a wide waistband', 'pull_on': 'a pull-on design',
    'thick': 'thick fabric', 'plush': 'a plush lining',
    'flared': 'flared hems', 'loose': 'a relaxed fit',
}


def natural_order(phrase, upper):
    """Keep sourced word order intact. Filter reversed audience and trailing modifiers."""
    term = phrase.lower().replace('’', "'").removesuffix(' uk')
    term = re.sub(r"^(?:ladies|women's|womens) ", '', term)
    term = re.sub(r' for (?:women|ladies)$', '', term)
    if re.search(r"\b(?:women|womens|ladies|uk)\b", term):
        return False
    term = normalized(term)
    root = (uk_upper.HEAD_RE if upper else BOTTOM_NOUN).search(term)
    return bool(root and (root.end() == len(term) or term[root.end():].startswith(' with ')))


def display(raw):
    return ' '.join(w if w in ('for', 'with', 'a') else 'UK' if w == 'uk' else
                    '-'.join(x.capitalize() for x in w.split('-')) for w in raw.lower().split())


def matches(rows, heads, features, vocab, upper):
    # Mask the head before matching. Never join fragments across the noun or
    # discard an unknown word to manufacture a match.
    forms = {}
    for key in sorted(features):
        for label in (vocab[key][0], *ALIASES.get(key, ())):
            if label:
                forms[normalized(label)] = key
    labels = sorted(forms, key=len, reverse=True)
    nouns = uk_upper.HEAD_RE if upper else BOTTOM_NOUN
    hits = {}
    for row in rows:
        if row.get('kind') in ('attribute', 'other') or row.get('matched_alias'):
            continue
        raw = ' '.join(str(row.get('phrase') or '').split())
        if len(raw) > 69 or not re.fullmatch(r"[a-zA-Z]+(?:[ '’-][a-zA-Z]+)*", raw):
            continue
        phrase = normalized(raw)
        found = nouns.findall(phrase)
        if len(found) != 1:
            continue
        head = uk_upper.ALIASES[found[0]] if upper else found[0]
        if head not in heads:
            continue
        rest = AUDIENCE.sub(' # ', nouns.sub(' # ', phrase))
        attrs = []
        for label in labels:
            rest, n = re.subn(r'\b' + label + r'\b', '#', rest, count=1)
            if n:
                attrs.append(forms[label])
        if rest.replace('#', '').strip() or len(set(attrs)) != len(attrs) or violating_brands(raw):
            continue
        name = display(raw)
        record = hits.setdefault(name, dict(phrase=name, original=raw, head=head, attrs=attrs, sources=[]))
        for source in row.get('sources') or row.get('library_names') or []:
            if source not in record['sources']:
                record['sources'].append(source)
    return list(hits.values())


def specifications(product, rows, obs):
    upper = product['selected_keyword_category'] in uk_upper.CATEGORIES
    if upper:
        facts = uk_upper.facts_for(product, obs)
        uk_upper.match_heads(rows, facts)
        vocab = uk_upper.FEATURES
        hero = uk_upper_pair.DISTINCTIVE
        hits = matches(rows, facts['core_heads'], facts['features'], vocab, True)
    else:
        facts = uk_facts.facts_for(product, obs)
        vocab = uk_facts.LEXICON
        hero = uk_facts.HERO | {'thermal', 'high_waist'}
        heads = {uk_heads.family(uk_heads.head_of(h)) for h in uk_heads.select_heads(facts, rows)}
        hits = matches(rows, heads, facts['features'], vocab, False)
        sources = {}
        for row in sorted(hits, key=lambda r: len(r['phrase'])):
            sources.setdefault(row['head'], row)
        facts['head_sources'] = sources
        facts['core_heads'] = sorted(sources, key=lambda h: (h != facts['category'], h))
        facts['head_grades'] = uk_head_grades.bottoms(
            facts, {uk_heads.head_of(r.get('phrase', '')) for r in rows} - {''},
            {h: r['phrase'] for h, r in sources.items()})

    keys = facts['features']
    weights = {k: 55 if k in hero else 30 if k not in {'plain', 'smooth', 'pull_on'} else 10 for k in keys}
    order = sorted(keys, key=lambda k: (-weights[k], k))
    queries, keywords = [], []
    for hit in hits:
        h, attrs = hit['head'], hit['attrs']
        grade = facts['head_grades'][h]['grade']
        if not natural_order(hit['phrase'], upper):
            continue
        if not precise_tail(hit['phrase']):
            if len(hit['phrase'].split()) >= 2:
                keywords.append(hit)
            continue
        if not attrs or grade == 'C' or (grade == 'B' and h not in ('top', 'jacket')):
            continue
        if facts['category'] == 'gilet' and h == 'jacket' and 'sleeveless' not in attrs:
            continue
        if 'denim' in keys and upper and 'denim' not in attrs:
            continue
        natural = bool(re.search(r' for Women$|^(?:Ladies|Women[’\']s) ', hit['phrase']))
        # Separate use, cut and lining carry more information than several
        # ways of saying that a garment is warm.
        benefit = sum(weights[k] for k in attrs)
        if 'thermal' in attrs and {'fleece', 'plush'} & set(attrs):
            benefit -= weights['thermal']
        if 'yoga' in attrs:
            benefit += 35
        hit['relevance'] = (int(grade == 'S'), benefit, int(natural),
                            int('UK' not in hit['phrase'].split()))
        queries.append(hit)

    details, modifiers, postfix, descriptions = {}, {}, {}, {}
    for k in order:
        modifier, desc = vocab[k]
        if not upper:
            modifier = uk_grammar.MODIFIERS.get(k, modifier).title()
            desc = DETAILS.get(k, uk_grammar.DESCRIPTIONS[k])
        if modifier and k not in {'wide_band', 'pockets', 'elastic_waist'}:
            modifiers[k] = [modifier]
        if k not in {'winter', 'thermal', 'denim', 'yoga'}:
            details[k] = uk_upper_pair.title_detail(desc)
        if k in details and k != 'sleeveless':
            postfix[k] = 'with ' + desc
            descriptions[k] = desc
    if not upper:
        postfix['everyday'] = 'for Everyday Wear'
        if 'thermal' in keys:
            postfix['layering'] = 'for Layering'
    holidays = sorted(uk_facts.HOLIDAYS.intersection(keys))
    # Waist height, waistband construction and lining thickness are independent.
    families = {'zip': 'fastening', 'full_zip': 'fastening', 'diamond': 'quilting',
                'quilted': 'quilting', 'plush': 'lining', 'fleece': 'lining'}
    if not upper:
        for group in uk_facts.GROUPS:
            if not group & {'high_waist', 'thermal', 'plain'}:
                families.update({k: min(group) for k in group})
    facts['search_anchors'] = queries
    facts['slots'] = dict(
        locale='UK', nouns={h: uk_upper_pair.noun(h) if upper else h.title() for h in facts['core_heads']},
        implicit={'hoodie': 'hood', 'thermals': 'thermal', 'base layers': 'layering'},
        families=families, requires={'jacket': ['sleeveless']} if facts['category'] == 'gilet' else {},
        details=details, modifiers=modifiers, postfix=postfix, queries=queries, keywords=keywords,
        weights=weights, required=holidays, shared=holidays, descriptions=descriptions)
    return facts


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = specifications(product, rows, obs)
    return slot_writer.compose(product, rows, obs, meta, reserved, highlights, backend, facts)
