"""Seasonal demand for exact German queries, derived from complete weekly reports."""
from datetime import date, timedelta
import re
from statistics import median


MONTHS = {'spring': (3, 4, 5), 'summer': (6, 7, 8),
          'autumn': (9, 10, 11), 'winter': (12, 1, 2)}
NAMES = {'spring': '春', 'summer': '夏', 'autumn': '秋', 'winter': '冬'}
PERIODS = [(k,) for k in MONTHS] + [('spring', 'summer'), ('spring', 'autumn'), ('autumn', 'winter')]
_PATTERN = re.compile(r'(?:春夏|春秋|秋冬)(?:季|款)?|[春夏秋冬](?:季|款|日|天)')
_NEGATED = re.compile(r'(?:非|不|无|没有|并非|不是|不含|不适合|不适用|不适用于)\s*$')


def evidence(name, absent):
    """Use positive supplier evidence only. No season inferred from the image or date."""
    if re.search('四季|全年|全季', name):
        return {}
    found = {}
    for match in _PATTERN.finditer(name):
        if _NEGATED.search(name[:match.start()]):
            continue
        for k, label in NAMES.items():
            if label in match.group() and k not in absent:
                found[k] = match.group()
    return found if period(found) else {}


def period(named):
    seasons = tuple(k for k in MONTHS if k in named)
    return seasons if seasons in PERIODS else ()


def label(seasons):
    return ''.join(NAMES[k] for k in seasons) + '季' if seasons else '未指定季节'


def summarize(record, seasons):
    """Assign a straddling Sunday–Saturday week to its midpoint (Wednesday)."""
    if not seasons or not record or len(record.get('weekly', [])) != 52:
        return None
    months = {month for k in seasons for month in MONTHS[k]}
    weeks = [(end, volume, rank) for end, volume, rank in record['weekly']
             if (date.fromisoformat(end) - timedelta(days=3)).month in months]
    ranks = [r for _, _, r in weeks if r is not None]
    volumes = [v for _, v, _ in weeks if v is not None]
    return dict(label=label(seasons), months=sorted(months), weeks=len(weeks),
                ranked=len(ranks), observed=len(volumes),
                median_rank=median(ranks) if ranks else None,
                median_volume=median(volumes) if volumes else None,
                expired=record['expired'], end=record['end'])


def strength(summary):
    # A single observation remains visible but cannot outrank steady evidence.
    if not summary or summary['expired'] or summary['ranked'] < 2:
        return ()
    volume = summary['median_volume']
    return (-summary['median_rank'], summary['ranked'], volume if volume is not None else -1)


def priority(first, second):
    # Prefer two independently supported queries. Compare the weaker one first.
    scores = [strength(q.get('season')) for q in (first, second)]
    return tuple(sorted(score for score in scores if score))


def number(value):
    return '未返回' if value is None else f'{value:,}'.removesuffix('.0')


def describe(summary):
    if not summary:
        return '缺少完整的 52 周明细，未参与季节排序'
    note = (' · 周报已过期，不加权' if summary['expired'] else
            ' · 排名不足两周，不加权' if summary['ranked'] < 2 else '')
    return (f"{summary['label']} {summary['weeks']} 周中有 {summary['ranked']} 周上榜，"
            f"ABA 排名中位数 {number(summary['median_rank'])}，"
            f"{summary['observed']} 周有搜索量记录，中位数 {number(summary['median_volume'])}{note}")
