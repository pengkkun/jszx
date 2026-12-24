"""Evidence-based German modifiers for one search lead and variable highlight groups."""
import re
from itertools import combinations, product
from . import de_search, de_shoes, slot_writer
from .keywords import normalized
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
}

# Product name evidence must come from the current supplier name. The old
# German title is only a tie-breaker among independently attested queries.
NAMED = {
    'summer': '夏季|夏日|春夏|夏款', 'light': '轻便|轻盈|轻量',
    'casual': '休闲', 'hiking': '徒步|登山', 'mesh': '网面|网布|网眼',
    'breathable': '透气', 'canvas': '帆布',
}

# Only features useful for choosing a shoe belong in the title. Decorative
# seams, eyelets, toe shape etc. remain available for the highlight.
TITLE_FORMS = {
    'mesh': ('Mesh', 'mit Mesh-Obermaterial'),
    'canvas': ('Canvas', 'aus Canvas'),
    'high': ('High-Top',), 'low': ('Low-Top',),
    'slip': ('ohne Schnürsenkel', 'zum Hineinschlüpfen'),
    'breathable': ('Atmungsaktiv',), 'light': ('Leicht',),
    'laces': ('zum Schnüren', 'mit Schnürung'),
    'zip': ('mit Reißverschluss',),
    'chunky': ('mit dicker Sohle',), 'flat': ('mit flacher Sohle',),
    'tread': ('mit Profilsohle', 'mit profilierter Laufsohle'),
    'perforations': ('mit Lochmuster',), 'elastic_inserts': ('mit Elastikeinsätzen',),
    'padded': ('mit gepolstertem Einstieg', 'mit gepolstertem Schaftrand'),
    'heel_loop': ('mit Fersenschlaufe',),
    'summer': ('Sommer', 'für den Sommer'),
    'hiking': ('zum Wandern',), 'casual': ('Freizeit', 'für die Freizeit'),
}


def title_forms(spec, hit, start):
    """Render the verified lead untouched. Inflect the details, joining two mit phrases."""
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
    if obs['category'] != 'outdoor' and re.search(r'登山鞋|徒步鞋|wanderschuh', name, re.I):
        facts['review_notes'].insert(0, '需复核：品名指向登山或徒步鞋，识图未确认户外鞋型。请核对主图和品名。')
    features = facts['features']
    # These are explicit words in the supplier's product name, never inferred
    # from appearance or harvested from a previous German title.
    named = named_features(name, obs)
    if 'slip' in features and re.search('系带|鞋带', name) and not re.search('无鞋带|免系带', name):
        from .llm import AIError
        raise AIError('需复核：品名提及鞋带，图片识别为无系带，未使用冲突的穿脱方式')
    for k in named:
        features.setdefault(k, WORDS[k][0])
    facts['named_evidence'] = named
    grades = facts['head_grades']
    ref = product.get('search_reference', '')
    if {'summer', 'light'} <= named.keys() and 'Schuhe' in grades:
        grades['Schuhe'].update(grade='B', reason='品名明确夏季和轻便，仅作精确长尾')
        if 'Schuhe' not in facts['core_heads']:
            facts['core_heads'].append('Schuhe')
    hits = de_search.anchors(rows, facts, ref, slots=True)
    weights = {k: v['score'] for k, v in facts['attribute_grades'].items()}
    weights.update({k: max(weights.get(k, 0), v) for k, v in {
        'canvas': 101, 'mesh': 95, 'breathable': 87, 'light': 81,
        'summer': 74, 'casual': 56, 'hiking': 90,
    }.items() if k in named})
    if 'low' in weights:
        weights['low'] = 32
    families = {**de_shoes.FAMILY, 'canvas': 'mesh', 'casual': 'occasion', 'hiking': 'occasion'}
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
    queries, keywords = [], []
    for q in hits:
        h = q['head']
        if h == 'Schuhe' and set(q['attrs']) != {'summer', 'light'}:
            continue
        if precise_tail(q['phrase']):
            if h == 'Halbschuhe':
                continue
            if obs['category'] == 'outdoor' and h not in ('Wanderschuhe', 'Outdoorschuhe'):
                continue
            if 'luftig' in normalized(q['phrase']).split() and 'mesh' not in features:
                continue
            if not q['attrs'] or not q['sources']:
                continue
            fit = sum(3 - i for i, k in enumerate(selling) if k in q['attrs'])
            q['relevance'] = (int(q['head_first']), int(q['head_audience']),
                              int(q['reference']), fit, int(grades[h]['grade'] == 'S'),
                              int(bool(q['position'])), len(q['phrase'].split()))
            for k in q['attrs']:
                info = facts['attribute_grades'][k]
                if len(info['keywords']) < 3:
                    info['keywords'].append(dict(phrase=q['original'], sources=q['sources'][:3]))
            queries.append(q)
        elif h != 'Schuhe':
            keywords.append(q)
    facts['search_anchors'] = queries
    facts['slots'] = dict(
        nouns={h: h for h in facts['core_heads']}, implicit=de_shoes.IMPLIED,
        families=families, locale='DE',
        title_forms={k: v for k, v in TITLE_FORMS.items() if k in features},
        details={k: WORDS[k][0] for k in TITLE_FORMS if k in features},
        modifiers={k: [v[1]] for k, v in WORDS.items() if k in features and v[1]},
        postfix={k: 'mit ' + v[2][0].lower() + v[2][1:] if ' ' in v[2] and k != 'heel_loop'
                 else 'mit ' + v[2].replace(' An Der ', ' an der ')
                 for k, v in WORDS.items() if k in features and v[2]},
        queries=queries, keywords=keywords, weights=weights, required=required,
        title_only=['Schuhe'])
    return slot_writer.compose(product, rows, obs, meta, reserved, highlights, backend, facts)
