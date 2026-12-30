"""Use only public German shoe concepts derived from this batch to find candidate queries."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import json

from . import de_search, de_slots, de_suggestions, de_traffic
from .pair_contract import precise_tail

CACHE = 'de_shoe_related_queries_v2'
MAX_SEEDS = 6
# Query fragments. Neither these fragments nor a related-search response is
# sufficient evidence for a title. The original must pass the weekly report gate.
FRAGMENTS = {
    'lift': ('erhöhung', 'größer machen'),
    'chunky': ('sohle', 'chunky', 'dick'), 'flat': ('flach',), 'mesh': ('mesh',),
    'laces': ('schnürung', 'zum schnüren', 'mit schnür'), 'elastic_laces': ('elastisch',),
    'tread': ('profil',), 'padded': ('gepolstert',), 'canvas': ('canvas',),
    'slip': ('ohne schnür', 'slip', 'reinschlüpfen'), 'light': ('leicht',),
    'breathable': ('atmungsaktiv', 'luftig'), 'zip': ('reißverschluss',),
    'summer': ('sommer',), 'autumn': ('herbst',), 'spring': ('frühling',),
    'winter': ('winter',), 'lined': ('gefüttert',), 'running': ('zum laufen',),
    'hiking': ('wandern', 'trekking'), 'high': ('hoch', 'hoher schaft', 'high top'),
    'low': ('low top',), 'casual': ('lifestyle', 'freizeit'),
}
HEADS = {**{h: h.lower() for h in de_search.SEASON_HEADS}, 'Schuhe': 'schuhe', 'Sneaker': 'sneaker', 'Wanderschuhe': 'wanderschuhe',
         'Outdoorschuhe': 'outdoorschuhe', 'Trekkingschuhe': 'trekkingschuhe',
         'Halbschuhe': 'halbschuhe',
         'Laufschuhe': 'laufschuhe', 'Sportschuhe': 'sportschuhe',
         'Turnschuhe': 'turnschuhe', 'Freizeitschuhe': 'freizeitschuhe',
         'Schnürschuhe': 'schnürschuhe', 'Schlupfschuhe': 'schlupfschuhe'}


def period():
    end = date.today().replace(day=1) - timedelta(days=1)
    start = (end.replace(year=end.year-1, day=1) + timedelta(days=32)).replace(day=1)
    return dict(cycle='monthly', startDate=start.isoformat(), endDate=end.isoformat())


def supports_head(facts, head):
    if head not in facts['core_heads']:
        return False
    if facts['category'] != 'outdoor':
        return True
    return (head in ('Schuhe', 'Wanderschuhe', 'Outdoorschuhe', 'Trekkingschuhe', *de_search.SEASON_HEADS)
            or (head == 'Sneaker' and facts.get('reviewed_sneaker') is True))


def priorities(facts):
    """Prefer missing nouns, especially when split nouns all reuse Schuhe."""
    anchors = facts['search_anchors']
    spec = facts['slots']
    solid = [q for q in anchors if precise_tail(q['phrase']) and not de_traffic.sparse(q)]
    if spec['type_conflict']:
        return {} if anchors else {'Schuhe': 1}
    diagnosis = de_slots.pair_diagnosis(dict(spec, queries=solid))
    if diagnosis['strict']:
        return {}
    weight = 1 if diagnosis['support'] else 4 if solid else 3
    weights = {}
    for head in facts['core_heads']:
        if head not in HEADS or not supports_head(facts, head):
            continue
        # A spaced alias may share Schuhe with the other tail. Try the
        # compound form as a new spelling, but never rewrite the original.
        if any(q['head'] == head and HEADS[head] in q['phrase'].lower().split() for q in solid):
            continue
        if head == 'Schuhe' and solid and all('schuhe' in q['phrase'].lower().split() for q in solid):
            continue
        weights[head] = weight
    return weights


def requests(profiles, gaps):
    demand = Counter()
    needs = defaultdict(Counter)
    for facts, weights in zip(profiles, gaps):
        points = set(facts['selling_points'])
        matched = {k for q in facts['search_anchors'] if not de_traffic.sparse(q) for k in q['attrs']}
        for head, weight in weights.items():
            demand[head] += weight
            for attr, fragments in FRAGMENTS.items():
                if attr in facts['features']:
                    for fragment in fragments:
                        needs[head][fragment] += weight if attr in points - matched else 1
    for head in sorted(needs, key=lambda h: (-demand[h], h)):
        yield HEADS[head] + ' herren', sorted(w for w, _ in needs[head].most_common(30))


def fetch(url, seed, fragments, cycle):
    from .xiyou_keywords import mcp_call
    if not url:
        raise ValueError('西柚连接未配置')
    response = mcp_call(url, 'find_related_keywords', dict(
        country='DE', keyword=seed, page=1, pageSize=100, cycleFilter=cycle,
        filters=[dict(field='searchTerm', type='or', filter=fragments)],
        orders=[dict(field='searchFrequencyRank', direction='asc')],
        user_task='用户勾选西柚补词时，核验合格的外部词可以直接用',
        intent_summary=f'按本批德国男鞋的商品卖点查找 {seed} 相关主副长尾原词，供网页下拉和原词周报核验'))
    data = response.get('data') or {}
    if response.get('status') != 200 or not isinstance(data.get('list'), list):
        raise ValueError('西柚关联词未正常返回')
    terms = set()
    for item in data['list']:
        term = de_suggestions.key(item['searchTerm'])
        if (item.get('country') == 'DE' and de_search.candidate(term)
                and de_search.parse_query(term, slots=True)):
            terms.add(term)
    return sorted(terms), response.get('cost_credits')


def find(store, repo, profiles, gaps, cancelled, log):
    cycle = period()
    cache = json.loads(store.setting(CACHE, '{}'))
    if cache.get('cycle') != cycle:
        cache = dict(cycle=cycle, searches={})
    queries = cache['searches']
    found_by = defaultdict(list)
    online = hasattr(repo, 'related_de_terms')
    # Reuse previous pages as leads, including differently filtered pages.
    # The current batch still rechecks the report, dropdown and product.
    covered = defaultdict(set)
    for key, terms in queries.items():
        seed, *pieces = key.split('|')
        covered[seed].update(pieces)
        for term in terms:
            if seed not in found_by[term]:
                found_by[term].append(seed)
    pending = []
    for seed, pieces in requests(profiles, gaps):
        missing = sorted(set(pieces) - covered[seed])
        if missing:
            pending.append((bool(covered[seed]), seed, missing))
    # New nouns first. A partially covered seed needs only new filters.
    for _, seed, pieces in sorted(pending, key=lambda x: x[0])[:MAX_SEEDS]:
        if cancelled.is_set() or not online:
            break
        key = '|'.join([seed, *pieces])
        try:
            found, cost = repo.related_de_terms(seed, pieces, cycle)
        except Exception:
            log('西柚关联查询不可用，停止新增查询，继续核验已有原词。')
            break
        queries[key] = found
        store.save_setting(CACHE, json.dumps(cache, ensure_ascii=False))
        log(f'西柚关联查询 {seed}，识别 {len(found)} 条主副长尾候选，消耗额度 {cost}。')
        for term in queries[key]:
            if seed not in found_by[term]:
                found_by[term].append(seed)
    return dict(found_by)


def complements(facts, candidate):
    spec = facts['slots']
    if spec['type_conflict']:
        return False
    if facts['category'] == 'outdoor' and candidate['head'] not in (
            'Wanderschuhe', 'Outdoorschuhe', 'Trekkingschuhe'):
        candidate = dict(candidate, secondary_only=True)
    check = dict(spec, tier='short' if de_search.short_tail(candidate['phrase']) else 'support')
    return any(de_slots.matching_needs(check, a, b)
               for q in facts['search_anchors'] if not de_traffic.sparse(q)
               for a, b in ((q, candidate), (candidate, q)))


def fit(term, profiles):
    """Prioritize candidates covering a missing selling point on an actual item."""
    parsed = de_search.parse_query(term, slots=True)
    if not parsed or not parsed[1]:
        return 0
    head, attrs = parsed
    score = 0
    for facts in profiles:
        if not supports_head(facts, head) or not set(attrs) <= facts['features'].keys():
            continue
        if head == 'Halbschuhe' and not set(attrs).intersection(de_slots.LOW_SHOE_DETAILS):
            continue
        points = set(facts['selling_points']).intersection(attrs)
        covered = {k for q in facts['search_anchors'] for k in q['attrs']}
        score += 1 + len(points) + 3 * len(points - covered)
        if complements(facts, dict(phrase=term, head=head, attrs=attrs)):
            score += 20
    return score
