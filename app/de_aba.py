"""Weekly German men's shoe boards in the shared Xiyou database."""
from datetime import date
import json

from .de_suggestions import key

CATEGORY = 'DE男士运动鞋'
SEEDS = ('sneaker herren', 'schuhe herren', 'slip on sneaker herren',
         'outdoor schuhe herren', 'trekking schuhe herren')
PAGE_SIZE = 100
MAX_PAGES = 10


def snapshot(packs):
    """Only publish complete, same-week pages. Preserve all seed memberships."""
    if set(packs) != set(SEEDS):
        raise ValueError('缺少大词榜单')
    rows = {}
    period = None
    for seed, response in packs.items():
        data = response['data']
        dates = data['dateRange']
        start, end = map(date.fromisoformat, (dates['fromDate'], dates['toDate']))
        if (response['status'] != 200 or (period and period != dates)
                or (end - start).days != 6 or end.weekday() != 5 or end >= date.today()
                or data['total'] != len(data['list'])):
            raise ValueError('德国站 ABA 榜单缺页或周报日期不一致')
        period = dates
        for item in data['list']:
            term = key(item['searchTerm'])
            report = item['searchTermInfo']['abaReport']
            rank, volume = report['searchFrequencyRank'], report['weeklySearchVolume']
            if (item['country'] != 'DE' or not set(seed.split()) <= set(term.split())
                    or report['reportFromDate'] != dates['fromDate']
                    or report['reportToDate'] != dates['toDate']
                    or type(rank) is not int or rank < 1
                    or (volume is not None and (type(volume) is not int or volume < 0))):
                raise ValueError('德国站 ABA 词条与查询范围不一致')
            row = rows.setdefault(term, dict(phrase=term, seeds=[], rank=rank, volume=volume,
                                             end=dates['toDate']))
            if seed in row['seeds'] or (row['rank'], row['volume']) != (rank, volume):
                raise ValueError('ABA 翻页重复或同一原词指标不一致')
            row['seeds'].append(seed)
    if not rows:
        raise ValueError('西柚没有返回有效 ABA 词条')
    return dict(category=CATEGORY, source='find_related_keywords', start=period['fromDate'],
                end=period['toDate'], rows=sorted(rows.values(), key=lambda r: r['rank']))


def active(board):
    if not board or board.get('category') != CATEGORY or board.get('source') != 'find_related_keywords':
        return {}
    if not 0 < (date.today() - date.fromisoformat(board['end'])).days <= 14:
        return {}
    return {r['phrase']: r for r in board['rows'] if r['end'] == board['end']}


def save(store, packs):
    board = snapshot(packs)
    if not active(board):
        raise ValueError('西柚返回的周榜已经过期')
    with store.conn() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS xiyou_aba_boards (
                     category TEXT PRIMARY KEY, week_end TEXT NOT NULL, payload TEXT NOT NULL)''')
        written = c.execute('''INSERT INTO xiyou_aba_boards VALUES(?,?,?)
            ON CONFLICT(category) DO UPDATE SET week_end=excluded.week_end, payload=excluded.payload
            WHERE excluded.week_end >= xiyou_aba_boards.week_end''',
            (CATEGORY, board['end'], json.dumps(board, ensure_ascii=False)))
        if not written.rowcount:
            raise ValueError('已有更新的榜单')
        c.commit()
    return board


def load(store, category):
    if category != CATEGORY:
        return {}
    with store.conn() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='xiyou_aba_boards'").fetchone():
            return {}
        record = c.execute('SELECT payload FROM xiyou_aba_boards WHERE category=?', (category,)).fetchone()
    return json.loads(record[0]) if record else {}


def refresh(store, url):
    from .xiyou_keywords import mcp_call
    if not url:
        raise ValueError('请先在本机或主机配置西柚 MCP 链接')
    packs = {}
    cost = 0
    try:
        for seed in SEEDS:
            for page in range(1, MAX_PAGES + 1):
                response = mcp_call(url, 'find_related_keywords', dict(
                    country='DE', keyword=seed, page=page, pageSize=PAGE_SIZE,
                    filters=[dict(field='searchTerm', filter=seed.split(), type='and')],
                    rangeFilters=[dict(field='searchFrequencyRank', filter=[1, None])],
                    orders=[dict(field='searchFrequencyRank', direction='asc')],
                    user_task='更新德国男鞋大词的西柚 ABA 周榜，优先采用榜单原词',
                    intent_summary=f'获取德国站 {seed} 第 {page} 页搜索频率排名及周搜索量'))
                if response.get('status') != 200:
                    raise ValueError()
                cost += response.get('cost_credits') or 0
                data = response['data']
                if page == 1:
                    packs[seed] = response
                    if data['total'] > PAGE_SIZE * MAX_PAGES:
                        raise ValueError()
                else:
                    first = packs[seed]['data']
                    if first['total'] != data['total'] or first['dateRange'] != data['dateRange']:
                        raise ValueError()
                    first['list'].extend(data['list'])
                if len(packs[seed]['data']['list']) >= data['total']:
                    break
                if not data['list']:
                    raise ValueError()
        board = save(store, packs)
    except Exception:
        raise ValueError('未取得完整同周榜单，请检查西柚连接、额度和分页。上次榜单未变。') from None
    return board, cost


def priority(first, second):
    # Rank eligible pairs only. Compare the weaker rank first, then the stronger.
    ranks = [q['aba_board']['rank'] for q in (first, second) if q and q.get('aba_board')]
    # If both orders are valid, a ranked opening attested by this SKU's own
    # reference takes precedence over the generic noun-first preference.
    reference = bool(first.get('aba_board') and first.get('reference'))
    return len(ranks), tuple(sorted(-r for r in ranks)), int(reference)


def describe(row):
    if not row:
        return '未命中有效大词周榜'
    volume = f"{row['volume']:,}" if row['volume'] is not None else '未返回'
    return (f"德国站 ABA 第 {row['rank']:,} 名 · 周搜索量 {volume} · 截至 {row['end']}"
            f" · 来源大词 {' / '.join(row['seeds'])}")
