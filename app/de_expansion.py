"""Read-only comparison view. Batch permissions are enforced separately in de_sources."""
from datetime import date
import json
import re

from . import de_aba, de_search, de_slots, de_suggestions, de_traffic, slot_writer
from .pair_contract import precise_tail

SAMPLES = 'de_expansion_api_observations_v1'
REVIEW = 'de_expansion_batch_review_v1'


def import_history(store, response):
    """Keep the latest ranked week for each DE query, outside the current board."""
    entities = response['data']['entities']
    if not 1 <= len(entities) <= 100:
        raise ValueError('请导入 1–100 条西柚德国站原词周报')
    de_traffic.summarize(response, [e['searchTerm'] for e in entities])
    rows = []
    for item in entities:
        term = de_suggestions.key(item['searchTerm'])
        weeks = [w for w in item['trends'] if w['searchFrequencyRank'] is not None]
        if de_search.candidate(term) and weeks:
            week = max(weeks, key=lambda w: w['reportToDate'])
            rows.append((term, week['reportToDate'], week['searchFrequencyRank'], week['weeklySearchVolume']))
    if not rows:
        raise ValueError('没有合格主副长尾且有 ABA 排名的德国站周报')
    with store.conn() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS xiyou_de_shoe_history (
            phrase TEXT PRIMARY KEY, week_end TEXT NOT NULL, rank INTEGER NOT NULL, volume INTEGER)''')
        changes = c.executemany('''INSERT INTO xiyou_de_shoe_history VALUES (?,?,?,?)
            ON CONFLICT(phrase) DO UPDATE SET week_end=excluded.week_end, rank=excluded.rank,
            volume=excluded.volume WHERE excluded.week_end >= xiyou_de_shoe_history.week_end''', rows)
        c.commit()
        return changes.rowcount


def history(store):
    with store.conn() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='xiyou_de_shoe_history'").fetchone():
            return []
        return [dict(phrase=w, end=end, rank=rank, volume=v) for w, end, rank, v in
                c.execute('SELECT phrase, week_end, rank, volume FROM xiyou_de_shoe_history ORDER BY rank')]


def import_samples(store, samples):
    """Completion service responses must never be saved as web dropdown checks."""
    saved = json.loads(store.setting(SAMPLES, '{}'))
    if not isinstance(samples, list) or not samples:
        raise ValueError('请导入德国站搜索建议接口记录')
    for sample in samples:
        term, prefix = (de_suggestions.key(sample[k]) for k in ('phrase', 'prefix'))
        if (sample['site'] != 'completion.amazon.de' or not de_search.candidate(term)
                or not prefix or prefix == term or not term.startswith(prefix)
                or not isinstance(sample['values'], list)
                or date.fromisoformat(sample['observed']) > date.today()):
            raise ValueError('接口记录的站点、日期、原词或输入前缀有误')
        rank = next((i for i, v in enumerate(sample['values'], 1) if de_suggestions.key(v) == term), None)
        previous = saved.get(term, {})
        if (sample['observed'], bool(rank)) >= (previous.get('observed', ''), bool(previous.get('rank'))):
            saved[term] = dict(observed=sample['observed'], prefix=prefix, rank=rank)
    store.save_setting(SAMPLES, json.dumps(saved, ensure_ascii=False))
    return len(saved)


def check_prefix(term, prefix):
    """Read the public German search-suggestion feed without account cookies."""
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen
    term, prefix = map(de_suggestions.key, (term, prefix))
    if not prefix or prefix == term or not term.startswith(prefix) or not de_search.candidate(term):
        raise ValueError('请输入短于原词的开头部分，保留原词序')
    params = urlencode({'mid': 'A1PA6795UKMFR9', 'alias': 'aps', 'prefix': prefix, 'limit': 10,
                        'suggestion-type': 'KEYWORD', 'lop': 'de_DE', 'site-variant': 'desktop',
                        'client-info': 'amazon-search-ui'})
    request = Request('https://completion.amazon.de/api/2017/suggestions?' + params,
                      headers={'Accept': 'application/json', 'Accept-Language': 'de-DE'})
    try:
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
        if result['prefix'] != prefix or not isinstance(result['suggestions'], list):
            raise ValueError()
        values = [item['value'] for item in result['suggestions']]
        rank = next((i for i, value in enumerate(values, 1) if de_suggestions.key(value) == term), None)
    except Exception:
        raise ValueError('德国站搜索建议接口未返回可核对的数据，已保留上次记录') from None
    return dict(site='completion.amazon.de', observed=date.today().isoformat(),
                phrase=term, prefix=prefix, rank=rank, values=values)


def classify(term):
    # Decode only for comparing product evidence. Preserve the exact original
    # phrase for keyword membership, suggestion checks and the review table.
    text = re.sub(r'\bzum reinschlüpfen\b', 'slip on', term)
    text = re.sub(r'\batmungsaktive\b', 'atmungsaktiv', text)
    text = re.sub(r'\bsommerschuhe\b', 'sommer schuhe', text)
    parsed = de_search.parse_query(text, slots=True)
    if not parsed or not parsed[1] or not set(parsed[1]) <= de_slots.NEEDS.keys():
        return None
    return dict(phrase=term, head=parsed[0], attrs=parsed[1])


def candidates(board, uploaded):
    rows = {r['phrase']: dict(r, current=False) for r in board.get('history', [])}
    rows.update({w: dict(r, current=True) for w, r in de_aba.active(board).items()})
    result = []
    for term, row in rows.items():
        if term not in uploaded and de_search.candidate(term):
            result.append(dict(row, query=classify(term)))
    return sorted(result, key=lambda r: (not r['current'], r['rank'], r['phrase']))


def matches(facts, rows):
    """Report structural compatibility only. No candidate is inserted into slots."""
    spec = facts['slots']
    if spec.get('type_conflict'):
        return []
    features = facts['features']
    hits = []
    for row in rows:
        q = row['query']
        if not q or not set(q['attrs']) <= features.keys():
            continue
        if q['head'] == 'Schuhe':
            if 'Schuhe' not in facts['head_grades']:
                continue
            if set(q['attrs']) not in ({'mesh'}, {'canvas'}, {'slip'}, {'summer', 'light'}, {'summer', 'slip'},
                                        {'summer', 'breathable'}, {'light', 'breathable'}):
                continue
            if 'breathable' in q['attrs'] and 'mesh' not in features:
                continue
        elif q['head'] not in spec['nouns']:
            continue
        if 'slip' in q['attrs'] and {'laces', 'elastic_laces', 'zip'} & features.keys():
            continue
        if facts['category'] == 'outdoor' and q['head'] not in ('Schuhe', 'Wanderschuhe', 'Trekkingschuhe', 'Outdoorschuhe'):
            continue
        keys = slot_writer.claims(spec, q['attrs'], q['head'])
        if not keys:
            continue
        partners = []
        for lead in spec['queries']:
            if lead.get('external') or not (precise_tail(q['phrase']) or precise_tail(lead['phrase'])):
                continue
            if (lead['head'] == q['head'] or de_slots.repeated_terms(q, lead)
                    or len(lead['phrase']) + 1 + len(q['phrase']) > 75):
                continue
            other = slot_writer.claims(spec, lead['attrs'], lead['head'])
            if (other and keys.isdisjoint(other) and not de_slots.precision_issue(spec, q)
                    and not de_slots.precision_issue(spec, lead) and de_slots.distinct_points(spec, q, lead)):
                partners.append(lead['phrase'])
        hits.append(dict(phrase=q['phrase'], end=row['end'], partners=partners))
    return hits
