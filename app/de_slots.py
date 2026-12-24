"""Two independently verified German queries, optional details and highlight groups."""
import re
from itertools import combinations, product
from . import de_search, de_shoes, de_suggestions, slot_writer
from .keywords import normalized
from .llm import AIError
from .pair_contract import precise_tail

# Title slot, inflected plural adjective (if possible), noun detail for a group.
WORDS = {
    'mesh': ('Mesh', 'Netzartige', 'Mesh-Struktur'),
    'slip': ('Ohne Schnürung', 'Schnürsenkellose', 'Schlupfeinstieg'),
    'high': ('High-Top', 'Hoch Geschnittene', 'Hohem Schaft'),
    'low': ('Low-Top', 'Niedrig Geschnittene', 'Niedrigem Schaft'),
    'laces': ('Schnürung', 'Geschnürte', 'Schnürsenkeln'),
    'zip': ('Reißverschluss', '', 'Reißverschluss'),
    'chunky': ('Dicke Sohle', '', 'Dicker Sohle'),
    'tread': ('Profilsohle', '', 'Profilierter Laufsohle'),
    'flat': ('Flache Sohle', 'Flache', 'Flacher Sohle'),
    'perforations': ('Lochmuster', 'Perforierte', 'Perforiertem Obermaterial'),
    'padded': ('Gepolsterter Schaftrand', 'Am Einstieg Gepolsterte', 'Gepolstertem Schaftrand'),
    'textile': ('Textiloptik', '', 'Textiler Struktur'),
    'heel_contrast': ('Kontrastferse', '', 'Farblich Abgesetzter Fersenpartie'),
    'heel_loop': ('Fersenschlaufe', '', 'Zuglasche An Der Ferse'),
    'elastic_inserts': ('Elastische Einsätze', '', 'Seitlichen Elastikeinsätzen'),
    'side_panels': ('Seitliche Einsätze', '', 'Seitlichen Einsätzen'),
    'toe_cap': ('Zehenkappe', '', 'Aufgesetzter Zehenkappe'),
    'round': ('', 'Vorn Abgerundete', 'Abgerundeter Schuhspitze'),
    'smooth': ('', 'Glatte', 'Glatter Oberfläche'),
    'grooves': ('', '', 'Seitlich Gerillter Sohle'),
    'eyelets': ('', '', 'Ringösen'),
    'heel_panel': ('', '', 'Abgesetzter Fersenpartie'),
    'tongue': ('', '', 'Separater Schuhzunge'),
    'stitching': ('', '', 'Sichtbaren Nähten'),
    'light': ('Leicht', 'Leichte', ''),
    'summer': ('Sommer', 'Sommerliche', ''),
    'casual': ('Freizeit', '', ''),
    'hiking': ('Wandern', '', ''),
    'breathable': ('Atmungsaktiv', 'Atmungsaktive', ''),
    'canvas': ('Canvas', '', ''),
    'autumn': ('Herbst', 'Herbstliche', ''),
    'elastic_laces': ('Elastische Schnürsenkel', '', ''),
}

# Product name evidence must come from the current supplier name. The old
# German title is only a tie-breaker among independently attested queries.
NAMED = {
    'summer': '夏季|夏日|春夏|夏款', 'light': '轻便|轻盈|轻量',
    'casual': '休闲', 'hiking': '徒步|登山', 'mesh': '网面|网布|网眼',
    'breathable': '透气', 'canvas': '帆布', 'autumn': '秋季|秋款',
}

# Only features useful for choosing a shoe belong in the title. Decorative
# seams, eyelets, toe shape etc. remain available for the highlight.
TITLE_FORMS = {
    'mesh': ('Mesh', 'Mesh-Obermaterial'), 'canvas': ('Canvas',),
    'slip': ('Ohne Schnürsenkel', 'Ohne Schnürung'),
    'elastic_laces': ('Elastische Schnürsenkel',),
    'breathable': ('Atmungsaktiv',), 'light': ('Leicht',),
    'laces': ('Schnürung', 'Schnürsenkel'), 'zip': ('Reißverschluss',),
    'high': ('High-Top',), 'low': ('Low-Top',),
    'chunky': ('Dicke Sohle',), 'flat': ('Flache Sohle',),
    'tread': ('Profilsohle', 'Profilierte Sohle'),
    'perforations': ('Lochmuster',), 'elastic_inserts': ('Elastische Einsätze',),
    'padded': ('Gepolsterter Schaftrand',),
    'summer': ('Sommer',), 'autumn': ('Herbst',),
    'hiking': ('Wandern',), 'casual': ('Freizeit',),
}


# Dative forms for two details attached to a single highlight noun. These
# consume the same evidence keys as the existing compact forms.
LONG_DETAILS = {
    'elastic_laces': 'elastischen Schnürsenkeln',
    'flat': 'einer flachen Sohle', 'tread': 'einer profilierten Laufsohle',
    'round': 'einer abgerundeten Schuhspitze', 'heel_loop': 'einer Zuglasche an der Ferse',
    'padded': 'einem gepolsterten Schaftrand', 'tongue': 'einer separaten Schuhzunge',
    'heel_panel': 'einer abgesetzten Fersenpartie', 'smooth': 'einer glatten Oberfläche',
    'textile': 'einer textilen Struktur', 'toe_cap': 'einer aufgesetzten Zehenkappe',
}


def point_locations(spec, leads, keys, groups=()):
    """Credit the specific fact, not another claim in its exclusion family."""
    locations = {}

    def record(head, attrs, label):
        for key in (*attrs, spec['implicit'].get(head)):
            if key in spec['selling_points']:
                locations.setdefault(key, label)

    for i, lead in enumerate(leads):
        record(lead['head'], lead['attrs'], '副长尾' if i else '主长尾')
    record(None, keys, '标题属性')
    for i, (_, head, _, attrs, _) in enumerate(groups, 1):
        record(head, attrs, f'亮点 {i}')
    return locations


def repeated_terms(first, second):
    # Compound head aliases alone miss the shared word in Outdoor Schuhe + Schuhe.
    return (set(normalized(first['phrase']).split()) &
            set(normalized(second['phrase']).split())) - {'herren'}


def compatible_pair(spec, first, second):
    """Require distinct applicable noun families and non-overlapping benefits."""
    if first['head'] == second['head'] or any(h['head'] not in spec['nouns'] for h in (first, second)):
        return False
    families = []
    for hit in (first, second):
        if not de_suggestions.verified(hit) or not precise_tail(hit['phrase']):
            return False
        keys = slot_writer.claims(spec, hit['attrs'], hit['head'])
        if not keys:
            return False
        families.append(keys)
    return families[0].isdisjoint(families[1]) and not repeated_terms(first, second)


def rejection_reason(spec, had_pair_title):
    if spec.get('type_conflict'):
        return '品名与识图鞋型不一致，无法组成双长尾，请核对鞋型'
    hits = spec['queries']
    if len(hits) < 2:
        return f'需补词，仅「{hits[0]["phrase"]}」同时匹配商品、上传词表和下拉记录，缺另一品类词的四词长尾'
    if len({q['head'] for q in hits}) == 1:
        return f'需补词，{len(hits)} 条已核实长尾都使用 {hits[0]["head"]}，缺另一品类词的四词长尾'
    if not any(compatible_pair(spec, a, b) for a, b in combinations(hits, 2)):
        repeated = sorted({w for a, b in combinations(hits, 2) if a['head'] != b['head']
                           for w in repeated_terms(a, b)})
        return f'需补词，{len(hits)} 条候选无法独立配对，存在重复用词或卖点' + ('（' + ' / '.join(repeated) + '）' if repeated else '')
    if not had_pair_title:
        return '双长尾无法同时满足首要卖点和标题长度要求'
    return '双长尾未能同时通过亮点长度、证据和跨款去重检查'


ENDINGS = {'summer', 'autumn', 'hiking', 'casual'}


def sample_layout(reference, features):
    """A parent title can order verified slots, never supply missing facts."""
    sample = ' ' + ' '.join(reference.lower().split()) + ' '
    variants = {'chunky': 'Mit Dicker Sohle', 'casual': 'Casual'}
    forms, preferred, positions = {}, {}, {}
    for k, choices in TITLE_FORMS.items():
        if k not in features:
            continue
        forms[k] = choices
        for part in (*choices, *([variants[k]] if k in variants else [])):
            pos = sample.find(' ' + part.lower() + ' ')
            if pos >= 0:
                preferred[k] = part
                positions[k] = pos
                forms[k] = (part, *(v for v in choices if v != part))
                break
    # Preserve the sample's relative order within the body. Place a factual
    # usage or season last even when the sample's own ending is unsupported.
    order = sorted(forms, key=lambda k: (k in ENDINGS, k in ('hiking', 'casual'),
                                         positions.get(k, len(sample))))
    ending = next((v for k, v in preferred.items() if k in ENDINGS and
                   sample.endswith(' ' + v.lower() + ' ')), '')
    return {k: forms[k] for k in order}, dict(preferred=preferred, ending=ending)


def sample_fit(spec, title, keys):
    sample = spec['sample_layout']
    ending = sample['ending']
    same = bool(ending and keys and keys[-1] in ENDINGS and title.endswith(' ' + ending))
    count = sum(' ' + part + ' ' in ' ' + title + ' ' for k, part in sample['preferred'].items() if k in keys)
    return int(same), int(bool(keys) and keys[-1] in ENDINGS), count, -int('padded' in keys)


def _complete(spec, hit, start, prefix):
    available = [k for k in spec['title_forms'] if spec['families'].get(k, k) not in start]
    for size in range(min(5, len(available)) + 1):
        for keys in combinations(available, size):
            extra = slot_writer.claims(spec, keys)
            if extra is None or not set(spec['required']) <= start | extra:
                continue
            if 'low' in keys or ('laces' in keys and 'elastic_laces' in spec['title_forms']):
                continue
            if 'summer' in keys and ('hiking' in keys or 'casual' in keys):
                continue
            for parts in product(*(spec['title_forms'][k] for k in keys)):
                title = ' '.join([prefix, *parts])
                if 65 <= len(title) <= 75:
                    yield title, hit, keys, start | extra


def keyword_titles(spec, hit, start):
    if hit.get('secondary_only') or not de_suggestions.verified(hit):
        return
    for other in spec['queries']:
        if not compatible_pair(spec, hit, other):
            continue
        prefix = hit['phrase'] + ' ' + other['phrase']
        if len(prefix) > 75:
            continue
        occupied = start | slot_writer.claims(spec, other['attrs'], other['head'])
        yield from _complete(spec, dict(hit, secondary=other), occupied, prefix)


def title_forms(spec, hit, start):
    if spec.get('verified_keywords'):
        yield from keyword_titles(spec, hit, start)
        return
    # Reconstruct v0.10.61 drafts from their original snapshots for edit/export.
    available = [k for k in spec['title_forms'] if spec['families'].get(k, k) not in start]
    for size in range(1, min(5, len(available)) + 1):
        for keys in combinations(available, size):
            used = slot_writer.claims(spec, [*hit['attrs'], *keys], hit['head'])
            if used is None or not set(spec['required']) <= used:
                continue
            if 'summer' in keys and ('hiking' in keys or 'casual' in keys):
                continue
            if 'low' in keys and len(available) > 4:
                continue
            for parts in product(*(spec['title_forms'][k] for k in keys)):
                material, benefits, construction, scene = [], [], [], []
                for key, part in zip(keys, parts):
                    if key in ('summer', 'casual', 'hiking'):
                        scene.append(part)
                    elif key in ('breathable', 'light'):
                        benefits.append(part)
                    elif part.startswith('mit '):
                        construction.append(part[4:])
                    else:
                        material.append(part)
                if len(construction) > 2 or len(material) > 2:
                    continue
                suffix = material + (['Atmungsaktiv und leicht'] if len(benefits) == 2 else benefits)
                if construction:
                    suffix.append('mit ' + ' und '.join(construction))
                title = ' '.join([hit['phrase'], *suffix, *scene])
                if 65 <= len(title) <= 75:
                    yield title, hit, keys, used


def named_features(name, obs):
    blocked = set(obs.get('absent', ()))
    found = {}
    for key, pattern in NAMED.items():
        if key in blocked or (key == 'hiking' and obs['category'] != 'outdoor'):
            continue
        if re.search(r'(?:不|非|无|没有|并非|不是|仿|不含|不带)(?:' + pattern + ')', name):
            continue
        if match := re.search(pattern, name):
            found[key] = match.group()
    return found


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = de_shoes.facts_for(product, rows, obs)
    name = product.get('name') or ''
    conflict = obs['category'] != 'outdoor' and bool(re.search(r'登山鞋|徒步鞋|wanderschuh', name, re.I))
    if conflict:
        facts['review_notes'].insert(0, '需复核：品名指向登山或徒步鞋，识图未确认户外鞋型。请核对主图和品名。')
        for head in ('Sneaker', 'Sportschuhe', 'Turnschuhe'):
            if head in facts['core_heads']:
                facts['core_heads'].remove(head)
                facts['head_grades'][head].update(grade='C', reason='鞋型待核实，不使用运动款称呼')
    features = facts['features']
    # These are explicit words in the supplier's product name, never inferred
    # from appearance or harvested from a previous German title.
    named = named_features(name, obs)
    if 'slip' in features and re.search('系带|鞋带', name) and not re.search('无鞋带|免系带', name):
        raise AIError('需复核：品名提及鞋带，图片识别为无系带，未使用冲突的穿脱方式')
    if 'laces' in features and '松紧系带' in name and '非松紧系带' not in name:
        named['elastic_laces'] = '松紧系带'
    if 'chunky' in features and '厚底' in name and not re.search('(?:非|不|无|并非|不是|没有)厚底', name):
        named['chunky'] = '厚底'
    for k in named:
        features.setdefault(k, WORDS[k][0])
    facts['named_evidence'] = named
    grades = facts['head_grades']
    ref = product.get('search_reference', '')
    # Permit the generic noun only inside a complete query backed by these facts.
    shoe_sets = []
    if {'summer', 'light'} <= named.keys():
        shoe_sets.append({'summer', 'light'})
    if {'breathable', 'light'} <= named.keys() and 'mesh' in features:
        shoe_sets.append({'breathable', 'light'})
    if 'slip' in features and not {'laces', 'elastic_laces', 'zip'} & features.keys():
        shoe_sets.append({'slip'})
    if shoe_sets and 'Schuhe' in grades:
        grades['Schuhe'].update(grade='B', reason='仅用于核实过的季节、透气轻便或免系带完整长尾')
        if 'Schuhe' not in facts['core_heads']:
            facts['core_heads'].append('Schuhe')
    if ('Trekkingschuhe' in grades and obs['category'] == 'outdoor'
            and 'hiking' in named and 'tread' in features):
        grades['Trekkingschuhe'].update(grade='A', reason='徒步或登山品名、户外鞋型及纹路底同时确认')
        facts['core_heads'].append('Trekkingschuhe')
    hits = de_search.anchors(rows, facts, ref, slots=True)
    weights = {k: v['score'] for k, v in facts['attribute_grades'].items()}
    weights.update({k: max(weights.get(k, 0), v) for k, v in {
        'canvas': 101, 'mesh': 95, 'breathable': 87, 'light': 81,
        'summer': 74, 'casual': 56, 'hiking': 90, 'autumn': 68, 'elastic_laces': 93, 'chunky': 96,
    }.items() if k in named})
    if 'low' in weights:
        weights['low'] = 32
    families = {**de_shoes.FAMILY, 'canvas': 'mesh', 'casual': 'occasion', 'hiking': 'occasion',
                'elastic_laces': 'laces', 'autumn': 'summer'}
    selling, seen = [], set()
    for k in sorted(weights, key=lambda key: -weights[key]):
        score = weights[k]
        info = facts['attribute_grades'].setdefault(k, {'keywords': []})
        info.update(score=score, grade='S' if score >= 85 else 'A' if score >= 70 else 'B' if score >= 40 else 'C')
        if k in named:
            info['supplier'] = named[k]
        if k not in TITLE_FORMS or families.get(k, k) in seen or len(selling) == 3:
            continue
        if score >= 40:
            selling.append(k)
            seen.add(families.get(k, k))
    facts['selling_points'] = selling
    required = [families.get(k, k) for k in selling[:1]]
    queries, keywords, pending = [], [], []
    uploaded = de_suggestions.uploaded(rows)
    for q in hits:
        h = q['head']
        if h == 'Schuhe' and set(q['attrs']) not in shoe_sets:
            continue
        if precise_tail(q['phrase']):
            if h == 'Halbschuhe':
                continue
            if obs['category'] == 'outdoor' and h not in ('Wanderschuhe', 'Outdoorschuhe', 'Trekkingschuhe'):
                if h != 'Schuhe':
                    continue
                q['secondary_only'] = True
            if {'luftig', 'luftige'} & set(normalized(q['phrase']).split()) and 'mesh' not in features:
                continue
            term = de_suggestions.key(q['original'])
            if not q['attrs'] or term not in uploaded:
                continue
            q['sources'] = q['uploaded_sources'] = uploaded[term]
            q['suggestion'] = product.get('de_suggestions', {}).get(term)
            if not de_suggestions.verified(q):
                pending.append(q['original'])
                continue
            board = product.get('de_aba', {}).get(term)
            if board and board['phrase'] == term:
                q['aba_board'] = board
            traffic = product.get('de_traffic', {}).get(term)
            if traffic and traffic['country'] == 'DE' and traffic['phrase'] == term:
                q['traffic'] = traffic
            fit = sum(3 - i for i, k in enumerate(selling) if k in q['attrs'])
            q['relevance'] = (int(q['head_first']), int(q['head_audience']),
                              int(h != 'Schuhe'), int(q['reference']), fit, int(grades[h]['grade'] == 'S'),
                              int(bool(q['position'])), len(q['phrase'].split()))
            for k in q['attrs']:
                info = facts['attribute_grades'][k]
                if len(info['keywords']) < 3:
                    info['keywords'].append(dict(phrase=q['original'], sources=q['sources'][:3]))
            queries.append(q)
        elif h not in ('Schuhe', 'Trekkingschuhe'):
            keywords.append(q)
    if not any(not q.get('secondary_only') for q in queries):
        if pending:
            raise AIError('需查验 Amazon.de 下拉原词：' + ' / '.join(pending[:6]))
        raise AIError('需复核：没有符合商品依据的四词以上主长尾，请补充对应词库和下拉记录')
    facts['pending_suggestions'] = pending
    facts['search_anchors'] = queries
    forms, layout = sample_layout(ref or '', features)
    facts['slots'] = dict(
        nouns={h: h for h in facts['core_heads']}, implicit=de_shoes.IMPLIED,
        families=families, locale='DE', verified_keywords=True, dual_first=True, type_conflict=conflict,
        extended_details={k: v for k, v in LONG_DETAILS.items() if k in features},
        title_forms=forms, sample_layout=layout,
        qualifiers={'Schnürschuhe': 'elastic_laces'} if 'elastic_laces' in features else {},
        details={k: WORDS[k][0] for k in TITLE_FORMS if k in features},
        modifiers={k: [v[1]] for k, v in WORDS.items() if k in features and v[1]},
        postfix={k: 'mit ' + v[2][0].lower() + v[2][1:] if ' ' in v[2] and k != 'heel_loop'
                 else 'mit ' + v[2].replace(' An Der ', ' an der ')
                 for k, v in WORDS.items() if k in features and v[2]},
        queries=queries, keywords=keywords, weights=weights, required=required,
        title_only=['Schuhe', 'Trekkingschuhe'], check_shared_words=True, selling_points=selling)
    return slot_writer.compose(product, rows, obs, meta, reserved, highlights, backend, facts)
