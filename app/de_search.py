"""German catalogue titles. A complete, verified query precedes any local expansion."""
import re
from itertools import combinations, product

from . import de_shoes as shoes
from .de_shoe_bank import ALIASES
from .keywords import normalized
from .pair_contract import precise_tail

# Whole modifiers only. Unknown words (including brands, colours, sizes and
# performance claims) reject the entire query, never just its modifier.
MODIFIERS = {
    'ohne schnürsenkel': 'slip', 'ohne schnürung': 'slip', 'slip on': 'slip',
    'low top': 'low', 'high top': 'high', 'low': 'low', 'high': 'high',
    'sommer': 'summer', 'leicht': 'light', 'mesh': 'mesh', 'flach': 'flat', 'chunky': 'chunky', 'mit dicker sohle': 'chunky',
    'mit profilsohle': 'tread', 'mit schnürung': 'laces', 'mit reißverschluss': 'zip',
}
NOUNS = {'outdoor schuhe', 'outdoorschuhe', 'sneaker', 'sneakers', 'sportschuhe',
         'turnschuhe', 'wanderschuhe', 'schnürschuhe', 'schlupfschuhe', 'freizeitschuhe',
         'halbschuhe', 'schuhe'}
PREFIX = {'mesh': 'Mesh', 'low': 'Low-Top', 'high': 'High-Top', 'chunky': 'Chunky',
          'slip': 'Slip On', 'flat': 'Flache Sohle', 'laces': 'Mit Schnürung',
          'zip': 'Mit Reißverschluss', 'tread': 'Mit Profilsohle', 'textile': 'Textiloptik'}
WORDS = sorted(NOUNS | MODIFIERS.keys() | {'herren'}, key=len, reverse=True)
CATALOG_MODIFIERS = {**MODIFIERS, 'leichte': 'light', 'atmungsaktiv': 'breathable',
                     'hoch': 'high', 'gefütterte': 'lined', 'gefüttert': 'lined', 'warm': 'warm', 'slip in': 'slip', 'slipper': 'slip',
                     'frühling': 'spring', 'herbst': 'autumn', 'winter': 'winter',
                     'luftig': 'breathable', 'luftige': 'breathable', 'atmungsaktive': 'breathable',
                     'zum schnüren': 'laces', 'mit schnürsenkeln': 'laces',
                     'zum reinschlüpfen': 'slip', 'ohne schnüren': 'slip',
                     'dicke sohle': 'chunky', 'mit flacher sohle': 'flat', 'flache sohle': 'flat',
                     'mit profil': 'tread', 'mit elastische schnürsenkel': 'elastic_laces',
                     'mit erhöhung': 'lift', 'die größer machen': 'lift',
                     'mit hoher sohle': 'chunky', 'hohe sohle': 'chunky',
                     'hoher schaft': 'high', 'mit hohem schaft': 'high',
                     'lifestyle': 'casual', 'gepolstert': 'padded', 'canvas': 'canvas',
                     'zum wandern': 'hiking', 'für winter': 'winter', 'zum laufen': 'running'}
SEASON_HEADS = {'Sommerschuhe': 'summer', 'Winterschuhe': 'winter'}
CATALOG_NOUNS = {**{h.lower(): h for h in SEASON_HEADS}, **{n: ALIASES[n] for n in NOUNS}, 'trekking schuhe': 'Trekkingschuhe',
                 'lauf schuhe': 'Laufschuhe', 'laufschuhe': 'Laufschuhe',
                 'trekkingschuhe': 'Trekkingschuhe'}
CATALOG_WORDS = sorted(CATALOG_NOUNS.keys() | CATALOG_MODIFIERS.keys() | {'herren'}, key=len, reverse=True)


def parse_query(phrase, *, slots=False):
    if not re.fullmatch(r'[a-zA-ZäöüÄÖÜß]+(?:[ -][a-zA-ZäöüÄÖÜß]+)*', phrase):
        return None
    rest = normalized(phrase)
    words = CATALOG_WORDS if slots else WORDS
    modifiers = CATALOG_MODIFIERS if slots else MODIFIERS
    head, attrs, audience = '', [], 0
    while rest:
        term = next((w for w in words if (rest + ' ').startswith(w + ' ')), None)
        if term is None:
            return None
        rest = rest[len(term):].strip()
        if term == 'herren':
            audience += 1
        elif term in CATALOG_NOUNS:
            if head:
                return None
            head = CATALOG_NOUNS[term]
            if head in SEASON_HEADS:
                attrs.append(SEASON_HEADS[head])
        else:
            attrs.append(modifiers[term])
    if not head or audience != 1 or len(shoes._keys(head, attrs)) != len(attrs) + int(head in shoes.IMPLIED):
        return None
    return head, attrs


def short_tail(phrase):
    # German compounds can carry a specific need in three words. A bare
    # season or comfort adjective with Schuhe is still too broad.
    if len(phrase.split()) != 3 or not all(any(c.isalpha() for c in w) for w in phrase.split()):
        return False
    parsed = parse_query(phrase, slots=True)
    if not parsed or not parsed[1]:
        return False
    head, attrs = parsed
    return head != 'Schuhe' or bool(set(attrs) - {'summer', 'winter', 'autumn', 'spring',
                                                'light', 'breathable', 'casual'})


def candidate(phrase):
    return precise_tail(phrase) or short_tail(phrase)


def anchors(rows, facts, reference, slots=False):
    prior = normalized(reference) + ' '
    found = {}
    for row in rows:
        if row.get('kind') == 'attribute':
            continue
        phrase = ' '.join(row['phrase'].split())
        parsed = parse_query(phrase, slots=slots)
        if not parsed:
            continue
        head, attrs = parsed
        if head not in facts['core_heads'] or not set(attrs) <= facts['features'].keys():
            continue
        if not slots and (head == 'Schuhe' or facts['head_grades'][head]['grade'] == 'B'):
            continue
        # Preserve actual word boundaries. Low-Top counts as one, Low Top as two.
        source = phrase.title()
        key = source.lower()
        sources = row.get('sources') or []
        hit = found.setdefault(key, dict(phrase=source, head=head, attrs=attrs,
                                         reference=prior.startswith(normalized(phrase) + ' '),
                                         sources=[], position=None))
        if slots:
            hit['original'] = phrase
            # Multi-word product names such as Outdoor Schuhe count as a single
            # head. A modifier preceding the noun is never a head-first hit.
            terms = normalized(phrase) + ' '
            opening = next((n for n, h in CATALOG_NOUNS.items() if h == head and terms.startswith(n + ' ')), '')
            hit['head_first'] = bool(opening)
            hit['head_audience'] = bool(opening and terms.startswith(opening + ' herren '))
        hit['sources'] = list(dict.fromkeys([*hit['sources'], *sources]))
        if row.get('xiyou_position'):
            hit['position'] = row['xiyou_position']
    return list(found.values())


def forms(hit, facts):
    head = hit['head']
    attrs = hit['attrs']
    base = hit['phrase']
    available = facts['attribute_grades']
    selling = facts['selling_points']
    taken = shoes._keys(head, attrs)
    # A short source can seed the opening but cannot count as a full long tail.
    if precise_tail(base):
        openings = [(base, attrs)]
    else:
        keys = [k for k in available if k in PREFIX and not taken & shoes._keys('', [k])]
        openings = []
        for n in (1, 2):
            for extra in combinations(keys, n):
                if len(shoes._keys('', extra)) != n or (n == 2 and len(base.split()) > 2):
                    continue
                if any(PREFIX[k].startswith('Mit ') for k in extra[:-1]):
                    continue
                openings.append((' '.join([base, *(PREFIX[k] for k in extra)]), [*attrs, *extra]))
    for left, keys in openings:
        if not precise_tail(left):
            continue
        occupied = shoes._keys(head, keys)
        choices = [k for k, info in available.items() if info['grade'] != 'C'
                   and not occupied & shoes._keys('', [k])]
        for a, b in combinations(choices, 2):
            if len(shoes._keys('', [a, b])) != 2:
                continue
            covered = {shoes.IMPLIED.get(head), *keys, a, b}
            if selling[0] not in covered:
                continue
            endings = []
            if ' Mit ' not in left:
                endings.extend(f'Mit {x} Und {y}' for x, y in
                               product(shoes.DESCRIPTIONS[a], shoes.DESCRIPTIONS[b]))
                for mod, key in ((a, b), (b, a)):
                    if mod in PREFIX and not PREFIX[mod].startswith('Mit '):
                        endings.extend(f'{PREFIX[mod]} Mit {y}' for y in shoes.DESCRIPTIONS[key])
            else:
                endings.extend(f'{x} Und {y}' for x, y in
                               product(shoes.DESCRIPTIONS[a], shoes.DESCRIPTIONS[b]))
            for ending in endings:
                right = ending.title()
                left_part = left + ',' if ' Mit ' in left else left
                title = left_part + ' ' + right
                if 65 <= len(title) <= 75 and precise_tail(right):
                    yield title, [left_part, right], [*keys, a, b]


def candidates(facts, titles):
    """Consider full four-word queries before shorter seeds and noun coverage."""
    selling = facts['selling_points']
    seen = set()
    plans = []
    for hit in facts['search_anchors']:
        head = hit['head']
        for title, tails, attrs in forms(hit, facts):
            if normalized(title) in titles:
                continue
            coverage = {shoes.IMPLIED.get(head), *attrs} & set(selling)
            tier = min(4, len(hit['phrase'].split()))
            rank = (tier, hit['reference'], bool(hit['position']), len(coverage),
                    facts['head_grades'][head]['grade'] == 'S', -(hit['position'] or 100000),
                    sum(facts['attribute_grades'][k]['score'] for k in attrs), -abs(len(title)-70))
            plans.append((rank, title, tails, attrs, hit))
    for plan in sorted(plans, key=lambda p: p[0], reverse=True):
        if plan[1] not in seen:
            seen.add(plan[1])
            yield plan


def resolve(title, facts):
    for hit in facts.get('search_anchors', ()):
        if not title.startswith(hit['phrase'] + ' '):
            continue
        for value, tails, attrs in forms(hit, facts):
            if title == value:
                return hit['head'], attrs
    return None


def offer(contest, facts, titles, highlights):
    grades = facts['head_grades']
    ranked = facts['attribute_grades']
    tier = None
    reviewed = {}
    for rank, title, tails, attrs, hit in candidates(facts, titles):
        # Inside the top tier, prefer the merchant's own attested prefix,
        # then a confirmed Xiyou match, before optimising noun count.
        level = rank[:3] if rank[0] == 4 else rank[:1]
        if contest.choices and level != tier:
            break
        tier = level
        first = hit['head']
        used = shoes._keys(first, attrs)
        remaining = [h for h in facts['core_heads'] if h != first and h != 'Schuhe'
                     and not shoes._keys(h, []) & used]
        remaining.sort(key=lambda h: grades[h]['grade'])
        state = (first, frozenset(used))
        if state not in reviewed:
            reviewed[state] = list(shoes._highlights(remaining, ranked, used, highlights))
        for text, slots in reviewed[state]:
            heads = [first] + [h for h, _, _ in slots]
            priority = (len(heads), int(bool(hit['position'])), grades[first]['grade'] == 'S',
                        sum(grades[h]['grade'] == 'A' for h in heads))
            base = dict(search=13 + 2 * rank[0] + 2 * bool(hit['position']) + 2 * hit['reference'],
                        distinctive=8 + 4 * rank[3], novelty=10 - contest.history.title_penalty(title),
                        natural=15 - 2 * max(0, text.count(' mit ') - 2))
            contest.offer(priority, title, text, base, rank, (heads, slots, tails, hit))
