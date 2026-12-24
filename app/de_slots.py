"""Evidence-based German modifiers for one search lead and variable highlight groups."""
import re
from . import de_search, de_shoes, slot_writer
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
}


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = de_shoes.facts_for(product, rows, obs)
    name = product.get('name') or ''
    if obs['category'] != 'outdoor' and re.search(r'登山鞋|徒步鞋|wanderschuh', name, re.I):
        facts['review_notes'].insert(0, '需复核：品名指向登山或徒步鞋，识图未确认户外鞋型。请核对主图和品名。')
    features = facts['features']
    # These are explicit words in the supplier's product name, never inferred
    # from appearance or harvested from a previous German title.
    named = {}
    for k, pattern in (('summer', '夏季|夏日|春夏|夏款'), ('light', '轻便|轻盈|轻量'),
                       ('casual', '休闲'), ('hiking', '徒步|登山')):
        if (m := re.search(pattern, name)) and (k != 'hiking' or obs['category'] == 'outdoor'):
            named[k] = m.group()
            features[k] = WORDS[k][0]
    facts['named_evidence'] = named
    grades = facts['head_grades']
    ref = product.get('search_reference', '')
    if {'summer', 'light'} <= named.keys() and 'Schuhe' in grades:
        grades['Schuhe'].update(grade='B', reason='品名明确夏季和轻便，仅作精确长尾')
        if 'Schuhe' not in facts['core_heads']:
            facts['core_heads'].append('Schuhe')
    hits = de_search.anchors(rows, facts, ref, slots=True)
    selling = facts['selling_points']
    weights = {k: v['score'] for k, v in facts['attribute_grades'].items()}
    weights.update({k: 65 for k in named})
    required = [de_shoes.FAMILY.get(k, k) for k in selling[:1]]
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
            fit = sum(3 - i for i, k in enumerate(selling) if k in q['attrs'])
            q['relevance'] = (fit + 2 * (grades[h]['grade'] == 'S'), int(q['reference']),
                              int(bool(q['position'])), len(q['phrase'].split()))
            queries.append(q)
        elif h != 'Schuhe':
            keywords.append(q)
    facts['search_anchors'] = queries
    order = sorted(features, key=lambda k: (k in ('summer', 'hiking', 'casual'), -weights[k]))
    facts['slots'] = dict(
        nouns={h: h for h in facts['core_heads']}, implicit=de_shoes.IMPLIED,
        families={**de_shoes.FAMILY, 'casual': 'occasion', 'hiking': 'occasion'},
        details={k: WORDS[k][0] for k in order if k in WORDS and WORDS[k][0]},
        modifiers={k: [v[1]] for k, v in WORDS.items() if k in features and v[1]},
        postfix={k: 'Mit ' + v[2] for k, v in WORDS.items() if k in features and v[2]},
        queries=queries, keywords=keywords, weights=weights, required=required,
        title_only=['Schuhe'])
    return slot_writer.compose(product, rows, obs, meta, reserved, highlights, backend, facts)
