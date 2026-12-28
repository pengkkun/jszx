"""German exact-query evidence. Never replace missing ABA observations with zero."""
from datetime import date, timedelta
import json
from statistics import median

from .de_suggestions import key


SETTING = 'de_xiyou_aba_weeks_v1'
TOOL = 'get_keyword_aba_trends'


def summarize(response, terms):
    """Accept a complete, aligned DE batch only. Leave the old snapshot on errors."""
    data = response.get('data') or {}
    if response.get('status') != 200 or not data.get('entities'):
        raise ValueError('西柚未返回周指标，已保留上次记录')
    expected = {key(t) for t in terms}
    result = {}
    calendar = None
    for item in data['entities']:
        term = key(item['searchTerm'])
        if item['country'] != 'DE' or term not in expected or term in result:
            raise ValueError('站点或原词不匹配，无法保存德国站指标')
        weeks = []
        for row in item['trends']:
            start = date.fromisoformat(row['reportFromDate'])
            end = date.fromisoformat(row['reportToDate'])
            volume, rank = row['weeklySearchVolume'], row['searchFrequencyRank']
            if (end.weekday() != 5 or (end - start).days != 6 or end >= date.today()
                    or (volume is not None and (type(volume) is not int or volume < 0))
                    or (rank is not None and (type(rank) is not int or rank < 1))):
                raise ValueError('西柚周报时间、搜索量或排名无效')
            weeks.append((end.isoformat(), volume, rank))
        weeks.sort(key=lambda w: w[0])
        dates = [w[0] for w in weeks]
        if (not 1 <= len(dates) <= 52 or (calendar is not None and dates != calendar)
                or any((date.fromisoformat(b) - date.fromisoformat(a)).days != 7
                       for a, b in zip(dates, dates[1:]))):
            raise ValueError('周报缺周或时间段不一致')
        calendar = dates
        volumes = [v for _, v, _ in weeks if v is not None]
        ranks = [r for _, _, r in weeks if r is not None]
        last = next((w for w in reversed(weeks) if w[1] is not None or w[2] is not None), None)
        result[term] = dict(source=TOOL, country='DE', phrase=term,
                            start=(date.fromisoformat(dates[0])-timedelta(days=6)).isoformat(),
                            end=dates[-1], weeks=len(weeks), observed=len(volumes),
                            volume=weeks[-1][1], rank=weeks[-1][2],
                            positive_weeks=sum(v > 0 for v in volumes),
                            median_volume=median(volumes) if volumes else None,
                            median_rank=median(ranks) if ranks else None,
                            last=list(last) if last else None, weekly=weeks)
    if set(result) != expected:
        raise ValueError('西柚未返回全部请求原词，未覆盖上次记录')
    return result


def save(store, result):
    store.save_setting(SETTING, json.dumps(result, ensure_ascii=False))


def load(store):
    values = json.loads(store.setting(SETTING, '{}'))
    for record in values.values():
        record['expired'] = not 0 < (date.today() - date.fromisoformat(record['end'])).days <= 28
    return values


def query(url, terms, *, publication_lag=False):
    from .xiyou_keywords import mcp_call
    if not url:
        raise ValueError('请先在本机或主机配置西柚 MCP 链接')
    if not 1 <= len(terms) <= 100:
        raise ValueError('每批查询 1–100 条已查验原词')
    today = date.today()
    end = today - timedelta(days=today.weekday() + 2) if today.weekday() != 6 else today - timedelta(days=1)
    # Early in the week the immediately preceding report can be unpublished.
    if publication_lag and (today - end).days < 4:
        end -= timedelta(days=7)
    try:
        response = mcp_call(url, TOOL, dict(
            country='DE', keywords=terms, start_week=(end - timedelta(days=363)).isoformat(),
            end_week=end.isoformat(), user_task='刷新德国男鞋长尾的西柚周搜索量和 ABA 排名',
            intent_summary='核实已查验的德国站原词，按近 52 个完整周的需求证据比较双长尾组合'))
        result = summarize(response, terms)
        if any(r['weeks'] != 52 or r['end'] != end.isoformat() for r in result.values()):
            raise ValueError('周报日期或周数不完整')
    except Exception:
        raise ValueError('未取得完整西柚周报，请检查连接、额度和可用日期。上次记录未变。') from None
    return result, response.get('cost_credits')


def refresh(store, url, terms):
    result, cost = query(url, terms)
    save(store, {**load(store), **result})
    return result, cost


def sparse(lead):
    # Only compare complete, fresh series. Missing observations are not zeros.
    row = lead.get('traffic') or {}
    return (not lead.get('aba_board') and row.get('weeks') == 52 and not row.get('expired')
            and row.get('positive_weeks', 0) < 3)


def pair_priority(first, second):
    """Use both tails, without adding overlapping buyers or imputing empty weeks."""
    records = [q['traffic'] for q in (first, second)
               if q and q.get('traffic') and not q['traffic']['expired']]
    recent = [r for r in records if r['volume'] is not None and r['volume'] > 0]
    historical = [r for r in records if r['positive_weeks']]

    def strength(rows, volume, rank):
        # Prefer the weaker member of a pair to have demand too. The search
        # frequency rank is ordinal, lower is better. Missing rank earns no bonus.
        return tuple(sorted((r[volume], 1 / r[rank] if r[rank] else 0) for r in rows))

    return (len(recent), strength(recent, 'volume', 'rank'),
            len(historical), tuple(sorted(r['positive_weeks'] for r in historical)),
            strength(historical, 'median_volume', 'median_rank'))


def describe(row):
    if not row:
        return '未查到本批西柚记录'
    def show(x):
        return f'{x:,}' if x is not None else '未返回'
    prefix = '旧数据，未参与排序 · ' if row['expired'] else ''
    return (f"{prefix}截至 {row['end']} 的一周，搜索量 {show(row['volume'])}，ABA 排名 {show(row['rank'])}"
            f" · {row['weeks']} 周中有 {row['observed']} 周返回搜索量"
            f" · 有值周中位数　搜索量 {show(row['median_volume'])}，ABA 排名 {show(row['median_rank'])}")
