"""Allocate verified German search terms and remaining facts to the item highlight."""
from itertools import combinations

from . import de_suggestions, de_traffic, slot_writer
from .keywords import normalized

# Datives after 'mit'. Claim keys are inherited from the current product.
DETAILS = {
    'elastic_laces': 'elastischen Schnürsenkeln', 'slip': 'Schlupfeinstieg',
    'zip': 'Reißverschluss', 'laces': 'Schnürung', 'mesh': 'Mesh-Struktur',
    'perforations': 'perforiertem Obermaterial', 'padded': 'gepolstertem Schaftrand',
    'tread': 'profilierter Laufsohle', 'flat': 'flacher Sohle', 'chunky': 'einer dicken Laufsohle',
    'elastic_inserts': 'elastischen Einsätzen', 'high': 'hohem Schaft', 'low': 'niedrigem Schaft',
    'heel_loop': 'Zuglasche an der Ferse', 'toe_cap': 'aufgesetzter Zehenkappe',
}
ENDINGS = {'spring': 'für den Frühling', 'summer': 'für den Sommer',
           'autumn': 'für den Herbst', 'winter': 'für den Winter'}
FUNCTIONAL = set(DETAILS) | set(ENDINGS) | {
    'lined', 'warm', 'running', 'light', 'canvas', 'breathable', 'hiking', 'lift'}
VENT = {'mesh', 'breathable', 'perforations'}


def anchors(spec):
    """Only verified complete queries or an uploaded core. Never infer traffic for an expansion."""
    blocked = set(spec['title_only'])
    if not spec['type_conflict']:
        for q in spec['queries']:
            if (q['head'] not in blocked and de_suggestions.verified(q)
                    and ('external' not in q or spec['allow_xiyou'])):
                yield q
    for row in spec['keywords']:
        if (row['head'] not in blocked and not row['attrs'] and row.get('sources')
                and len(row['phrase'].split()) == 2):
            yield row


def expanded(spec, heads, used, expected=None):
    """Same enumeration for generation and review. At most one search anchor per phrase."""
    details = {k: v for k, v in DETAILS.items() if k in spec['details']}
    if 'elastic_laces' in details:
        details.pop('laces', None)
    details = {**details, **spec['extended_details']}
    endings = [(None, '')] + [(k, ' ' + v) for k, v in ENDINGS.items()
                              if k in spec['details'] and 'summer' not in used]
    for row in anchors(spec):
        h, opening = row['head'], row['phrase']
        if h in heads or (expected and not expected.startswith(opening + ' mit ')):
            continue
        start = slot_writer.claims(spec, row['attrs'], h)
        if start is None or used & start:
            continue
        free = [k for k in details if spec['families'].get(k, k) not in (used | start)
                and (not expected or details[k] in expected)]
        for n in (2, 3):
            for parts in combinations(free, n):
                a, b, *rest = (details[k] for k in parts)
                body = f'{opening} mit {a} und {b}' + (f' sowie {rest[0]}' if rest else '')
                for season, ending in endings:
                    text = body + ending
                    if not 110 <= len(text) <= 125 or (expected and text != expected):
                        continue
                    attrs = (*row['attrs'], *parts, *((season,) if season else ()))
                    claims = slot_writer.claims(spec, attrs, h)
                    if claims is None or used & claims:
                        continue
                    if len((used | claims) & VENT) > max(1, len(used & VENT)):
                        continue
                    yield text, [(text, h, claims, attrs, row)]


def attributes(spec, groups):
    return list(dict.fromkeys(k for _, h, _, attrs, _ in groups
                              for k in (spec['implicit'].get(h), *attrs) if k))


def query(groups):
    source = groups[0][4]
    return source if source and de_suggestions.verified(source) else None


def rank(spec, used, option):
    text, groups = option
    attrs = attributes(spec, groups)
    q = query(groups)
    direct = bool(q and not de_traffic.sparse(q) and q['profile']['demand'])
    # A shared family is not a new benefit (e.g. mesh followed by ventilation).
    extra = set(attrs) & FUNCTIONAL
    overlap = bool(VENT & used and VENT & extra)
    return (len(set(attrs) & set(spec['selling_points'])), not overlap, direct,
            bool(q and not de_traffic.sparse(q)), len(groups) == 1, len(extra), -len(groups),
            bool(attrs and attrs[0] in FUNCTIONAL), bool(groups[0][4]),
            sum(spec['weights'].get(k, 0) for k in extra), -abs(116 - len(text)))


def choose(spec, heads, used, reserved, combos, legacy):
    def options():
        for text, groups in expanded(spec, heads, used):
            if normalized(text) in reserved:
                continue
            signature = slot_writer.group_signature(spec, ((g[1], g[3]) for g in groups))
            if signature not in combos:
                yield text, groups
        yield from legacy

    best = max(options(), key=lambda option: rank(spec, used, option), default=None)
    return [best] if best else []


def explain(spec, groups):
    from .de_slots import NEEDS
    attrs = attributes(spec, groups)
    q = query(groups)
    return dict(needs=[NEEDS[k] for k in attrs if k in NEEDS and k in FUNCTIONAL],
                phrase=q['phrase'] if q else '', source=groups[0][4]['phrase'] if groups[0][4] else '',
                text=', '.join(g[0] for g in groups))
