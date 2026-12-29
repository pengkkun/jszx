"""Use only public German shoe concepts derived from this batch to find candidate queries."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import json

from . import de_search, de_suggestions
from .pair_contract import precise_tail

CACHE = 'de_shoe_related_queries_v1'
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
         'Outdoorschuhe': 'outdoor schuhe', 'Trekkingschuhe': 'trekking schuhe',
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


def requests(profiles):
    demand = Counter()
    needs = defaultdict(Counter)
    for facts in profiles:
        points = set(facts['selling_points'])
        matched = {k for q in facts['search_anchors'] for k in q['attrs']}
        for head in facts['core_heads']:
            if head not in HEADS:
                continue
            if not supports_head(facts, head):
                continue
            weight = 1 + len(points - matched)
            demand[head] += weight
            for attr in FRAGMENTS:
                if attr in facts['features']:
                    for fragment in FRAGMENTS[attr]:
                        needs[head][fragment] += weight if attr in points - matched else 1
    # Reserve space for actual outdoor styles alongside more frequent sneakers.
    order = sorted(needs, key=lambda h: (h != 'Schuhe', h not in ('Sneaker','Outdoorschuhe','Wanderschuhe'),
                                         -demand[h], h))
    # Keep four core searches and reserve the remaining slots for compound
    # nouns backed by a supplier season. The six-page batch cap is unchanged.
    seasonal = [h for h in order if h in de_search.SEASON_HEADS]
    core = [h for h in order if h not in seasonal]
    for head in core[:MAX_SEEDS - len(seasonal)] + seasonal:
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
        intent_summary=f'按本批德国男鞋的商品卖点查找 {seed} 相关四词原词，供网页下拉和原词周报核验'))
    data = response.get('data') or {}
    if response.get('status') != 200 or not isinstance(data.get('list'), list):
        raise ValueError('西柚关联词未正常返回')
    terms = set()
    for item in data['list']:
        term = de_suggestions.key(item['searchTerm'])
        if (item.get('country') == 'DE' and precise_tail(term)
                and de_search.parse_query(term, slots=True)):
            terms.add(term)
    return sorted(terms), response.get('cost_credits')


def find(store, repo, profiles, cancelled, log):
    cycle = period()
    cache = json.loads(store.setting(CACHE, '{}'))
    if cache.get('cycle') != cycle:
        cache = dict(cycle=cycle, searches={})
    queries = cache['searches']
    found_by = defaultdict(list)
    online = hasattr(repo, 'related_de_terms')
    for seed, pieces in requests(profiles):
        if cancelled.is_set():
            break
        key = '|'.join([seed, *pieces])
        if key not in queries:
            if not online:
                continue
            try:
                found, cost = repo.related_de_terms(seed, pieces, cycle)
            except Exception:
                log('西柚关联查询不可用，停止新增查询，继续核验已有原词。')
                online = False
                continue
            queries[key] = found
            store.save_setting(CACHE, json.dumps(cache, ensure_ascii=False))
            log(f'西柚关联查询 {seed}，识别 {len(found)} 条四词以上原词，消耗额度 {cost}。')
        for term in queries[key]:
            found_by[term].append(seed)
    return dict(found_by)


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
        points = set(facts['selling_points']).intersection(attrs)
        covered = {k for q in facts['search_anchors'] for k in q['attrs']}
        score += 1 + len(points) + 3 * len(points - covered)
    return score
