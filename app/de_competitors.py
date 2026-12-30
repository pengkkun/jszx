"""Find German shoe search terms via comparable listings. Never authorize a title here."""
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
import re

from . import de_discovery, de_search, de_suggestions
from .pair_contract import precise_tail

INDEX = 'de_asin_cells_v1_'
CACHE = 'de_competitors_v1'
ASIN = re.compile(r'B0[A-Z0-9]{8}')
EXCLUDE = re.compile(r'damen|women|kinder|mädchen|jungen|stiefel|boots?|orthop|senior|sandale|pantoffel|sicherheitsschuh', re.I)
SHOE = re.compile(r'schuh|sneaker|trainer|shoe', re.I)
SHEETS = {'西柚找词', '卖家精灵', '节点，关键词，五点，埋词'}


def cells(sheets):
    from .excel_io import _excel_col
    found = {}
    for name, rows in sheets:
        columns = set()
        for i, row in enumerate(rows, 1):
            for j, value in enumerate(row):
                text = str(value or '').strip().upper()
                if text in ('ASIN', '竞品ASIN', '竞品 ASIN'):
                    columns.add(j)
                if (name in SHEETS or j in columns) and ASIN.fullmatch(text):
                    found.setdefault(text, dict(cell=f'{name}!{_excel_col(j)}{i}', row=i))
    return found


def selected(store, ids):
    # Prefer the first row of each sheet before deeper rows of any one workbook.
    by_row = []
    for lib in sorted(store.libraries(), key=lambda x: x['id']):
        if lib['id'] in ids and lib['writing_category'] == 'DE男士运动鞋':
            for asin, item in json.loads(store.setting(INDEX + lib['content_sha256'], '{}')).items():
                by_row.append((item['row'], asin, lib['file_name'] + '!' + item['cell']))
    result = {}
    for _, asin, source in sorted(by_row, key=lambda x: x[0]):
        if ASIN.fullmatch(asin):
            result.setdefault(asin, source)
    return result


def fetch(url, mode, key):
    from .xiyou_keywords import mcp_call
    args = dict(country='DE', user_task='用户勾选西柚补词时，核验合格的外部词可以直接用')
    if mode == 'info':
        if not 1 <= len(key) <= 10 or not all(ASIN.fullmatch(a) for a in key):
            raise ValueError('竞品编号不合法')
        tool = 'get_asin_info'
        args.update(asins=key, intent_summary='核实所选词表的德国站 ASIN 是否属于同类男鞋')
    else:
        args.update(rangeFilters=[dict(field='organicTraffic', filter=[1, None])],
                    sort_field='organicTraffic', sort_order='desc', page=1)
        if mode == 'seed' and key in {h + ' herren' for h in de_discovery.HEADS.values()}:
            tool = 'get_keyword_asin_analysis'
            args.update(keyword=key, page_size=10, intent_summary='按缺少的男鞋品类词寻找德国站自然流量竞品')
        elif mode == 'terms' and ASIN.fullmatch(key):
            tool = 'get_asin_keywords'
            args.update(asin=key, filters=[dict(field='searchTerm', type='and', filter=['herren'])],
                        page_size=100, intent_summary='反查德国男鞋竞品的自然流量原词，供下拉与周报核验')
        else:
            raise ValueError('竞品查询参数不合法')
    return mcp_call(url, tool, args)


def parse(mode, response):
    rows = (response.get('data') or {}).get('entities' if mode == 'info' else 'list')
    if response.get('status') != 200 or not isinstance(rows, list):
        raise ValueError('竞品查询未返回列表')
    result = []
    for row in rows:
        if row.get('country') != 'DE':
            continue
        if mode == 'info':
            tree = row.get('internalCategoryTree') or {}
            category = (tree.get('categoryName') or {}).get('original') or ''
            if not re.search(r"\bMen's\b", category) or EXCLUDE.search(category) or not SHOE.search(category):
                continue
            item = row
        else:
            organic = ((row.get('trafficSummary') or {}).get('traffic') or {}).get('organic')
            if type(organic) not in (int, float) or organic <= 0:
                continue
            if mode == 'terms':
                term = de_suggestions.key(row.get('searchTerm') or '')
                if 'herren' in term.split():
                    rank = next((r for r in row.get('ranks') or [] if r.get('position') == 'or'), {})
                    result.append(dict(term=term, organic=organic, rank=rank.get('totalRank'),
                                       rank_time=rank.get('rankTime')))
                continue
            item = row.get('asinInfo') or {}
            if item.get('country') != 'DE' or item.get('asin') != row.get('asin'):
                continue
            if not re.search(r"\b(herren|men|unisex)\b", item.get('title') or '', re.I):
                continue
        title = item.get('title') or ''
        if ASIN.fullmatch(item.get('asin') or '') and SHOE.search(title) and not EXCLUDE.search(title):
            result.append(dict(asin=item['asin'], title=title))
    return result


def find(store, repo, ids, profiles, gaps, cancelled, log):
    if not any(gaps) or not hasattr(repo, 'de_competitors'):
        return {}
    today = date.today()
    cache = json.loads(store.setting(CACHE, '{}'))
    if not 0 <= (today - date.fromisoformat(cache.get('day', '2000-01-01'))).days < 7:
        cache = dict(day=today.isoformat(), pages={})
    pages = cache['pages']
    failed = set()

    def page(mode, key):
        token = mode + ':' + (','.join(sorted(key)) if mode == 'info' else key)
        if cancelled.is_set():
            return []
        if token not in pages and mode not in failed:
            try:
                response = repo.de_competitors(mode, key)
                log(f"西柚竞品查询 {token}，消耗额度 {response.get('cost_credits', '未知')}。")
                data = parse(mode, response)
            except Exception as exc:
                log(f'竞品查询 {mode} 暂停（{type(exc).__name__}），继续使用已有原词。')
                failed.add(mode)
                return []
            pages[token] = data
            cache.setdefault('dates', {})[token] = today.isoformat()
            store.save_setting(CACHE, json.dumps(cache, ensure_ascii=False))
        return pages.get(token, [])

    sources = selected(store, ids)
    # Keep a stable slice for the cache period, then advance only after a
    # successful lookup. A different selection has its own cursor.
    cursor = CACHE + '_slice_' + sha256(','.join(sources).encode()).hexdigest()
    prior = json.loads(store.setting(cursor, '{}'))
    start = prior.get('start' if prior.get('day') == cache['day'] else 'next', 0)
    batch = list(sources)[start:start + 10]
    chosen = {}
    if batch:
        for item in page('info', batch):
            asin = item['asin']
            if asin in batch:
                chosen[asin] = sources[asin]
    if not batch:
        log('所选词表没有已索引的竞品 ASIN，旧词表可重新导入。')
    elif 'info' not in failed and not cancelled.is_set():
        end = start + len(batch)
        store.save_setting(cursor, json.dumps(dict(day=cache['day'], start=start,
                                                  next=end if end < len(sources) else 0)))
        log(f'所选词表含 {len(sources)} 个 ASIN，本批核对第 {start+1} 至 {end} 个，其中同类男鞋 {len(chosen)} 个。')
    # Use missing compound nouns. The generic Schuhe query spans unrelated categories.
    demand = Counter()
    for weights in gaps:
        demand.update({h: w for h, w in weights.items() if h != 'Schuhe'})
    for head, _ in demand.most_common(3):
        seed = de_discovery.HEADS[head] + ' herren'
        details = {s for f, w in zip(profiles, gaps) if head in w for a in f['features']
                   for s in de_discovery.FRAGMENTS.get(a, ())}
        if cancelled.is_set():
            return {}
        candidates = [r for r in page('seed', seed) if r['asin'] not in chosen]
        if 'seed' in failed and not candidates:
            continue

        def overlap(r):
            return sum(s in r['title'].lower() for s in details)

        log(f'竞品查询「{seed}」筛得 {len(candidates)} 个未选过的同类男鞋。')
        for item in sorted(candidates, key=overlap, reverse=True)[:2]:
            chosen[item['asin']] = seed
    origins = defaultdict(list)
    four = set()
    count = 0
    for asin, source in chosen.items():
        if cancelled.is_set():
            break
        items = page('terms', asin)
        observed = cache.get('dates', {}).get('terms:' + asin, cache['day'])
        log(f'竞品 {asin} · {source} · {observed} 查得 {len(items)} 条自然流量词。'
            if 'terms:' + asin in pages else f'竞品 {asin} 暂无查询结果。')
        for item in items:
            count += 1
            term = item['term']
            if precise_tail(term):
                four.add(term)
            if de_search.candidate(term) and de_search.parse_query(term, slots=True):
                origins[term].append(dict(item, asin=asin, source=source, observed=observed))
    log(f'竞品反查获得 {count} 条自然流量记录，去重后四词以上 {len(four)} 条，'
        f'含三词副长尾在内符合德语男鞋词型 {len(origins)} 条。仍须核验下拉、词源和商品。')
    return dict(origins)
