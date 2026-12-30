"""Locally recorded Amazon.de search-box observations. Never infer traffic from rank."""
import json
from datetime import date

from .de_search import short_tail

SETTING = 'de_search_box_observations'


def key(text):
    # Keep hyphens, umlauts and ß intact. Only case and whitespace are display choices.
    return ' '.join(text.lower().split())


def checked(record):
    if not isinstance(record, dict) or record.get('site') != 'Amazon.de':
        raise ValueError('需要 Amazon.de 下拉记录')
    fields = ('phrase', 'prefix', 'observed', 'delivery')
    if any(not isinstance(record.get(k), str) or not record[k].strip() for k in fields):
        raise ValueError('下拉记录须有原词、输入前缀、查验日期和配送地区')
    phrase, prefix = key(record['phrase']), key(record['prefix'])
    if not phrase.startswith(prefix) or prefix == phrase or (len(phrase.split()) < 4 and not short_tail(phrase)):
        raise ValueError('请记录输入完整长尾之前出现的四词以上原词或合格的三词副长尾')
    if type(record.get('rank')) is not int or record['rank'] < 1:
        raise ValueError('请填写实际下拉位置')
    day = date.fromisoformat(record['observed'])
    if day > date.today():
        raise ValueError('查验日期不能晚于今天')
    return dict(site='Amazon.de', phrase=phrase, prefix=prefix, rank=record['rank'],
                observed=day.isoformat(), delivery=record['delivery'].strip())


def load(store):
    return {r['phrase']: r for r in map(checked, json.loads(store.setting(SETTING, '[]')))}


def import_records(store, records):
    if not isinstance(records, list) or not records:
        raise ValueError('请导入非空的德国站下拉记录 JSON 数组')
    merged = load(store)
    for record in records:
        item = checked(record)
        term = item['phrase']
        if term not in merged or item['observed'] >= merged[term]['observed']:
            merged[term] = item
    store.save_setting(SETTING, json.dumps(list(merged.values()), ensure_ascii=False))
    return len(merged)


def uploaded(rows):
    """Only workbook placements count, even when the system bank has the same word."""
    sources = {}
    for row in rows:
        if row.get('matched_alias') or row.get('kind') == 'attribute':
            continue
        for placement in row.get('source_file_placements', ()):
            if (placement.get('role') == 'attribute' or not placement.get('source')
                    or placement['source'] == 'xiyou_system'):
                continue
            term = key(row['phrase'])
            if len(term.split()) >= 4 or short_tail(term):
                sources.setdefault(term, set()).add(placement['source'])
    return {term: sorted(places) for term, places in sources.items()}


def verified(hit):
    if not isinstance(hit, dict) or not all(isinstance(hit.get(k), str) for k in ('phrase', 'original')):
        return False
    try:
        record = checked(hit.get('suggestion'))
    except ValueError:
        return False
    if not key(hit['phrase']) == key(hit['original']) == record['phrase']:
        return False
    if 'external' not in hit:
        return bool(hit.get('uploaded_sources')) and hit['uploaded_sources'] == hit.get('sources')
    proof = hit['external']
    if not isinstance(proof, dict) or hit.get('uploaded_sources'):
        return False
    try:
        day = date.fromisoformat(proof['end'])
    except (KeyError, TypeError, ValueError):
        return False
    return (proof.get('source') in ('西柚德国周报', '西柚德国历史榜', '西柚德国 ABA 周榜')
            and proof.get('country') == 'DE' and proof.get('phrase') == record['phrase']
            and hit.get('sources') == [proof['source']] and day < date.today()
            and any(type(proof.get(k)) is int and proof[k] > 0 for k in ('rank', 'volume')))
