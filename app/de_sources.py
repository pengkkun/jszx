"""Construct the German search vocabulary anew for each batch."""
from datetime import date
import json

from . import de_aba, de_dropdown, de_search, de_shoes, de_suggestions, de_traffic
from .keywords import make_keyword

# Only public category prefixes go to discovery. They are never title candidates.
PREFIXES = {
    'Sneaker': ('sneaker herren mit d', 'sneaker herren mesh', 'sneaker herren low',
                'sneaker herren sommer', 'winter sneaker herren g', 'leichte sommer sneaker h'),
    'Schuhe': ('schuhe herren mit schn', 'schuhe herren zum schn', 'schuhe herren ohne',
               'schuhe zum reinschlüpfen h', 'leichte sommer schuhe h', 'schuhe herren flache'),
    'Wanderschuhe': ('wanderschuhe herren mit', 'wanderschuhe herren ohne'),
    'Turnschuhe': ('turnschuhe herren ohne', 'turnschuhe herren mit d'),
    'Sportschuhe': ('sportschuhe herren mit d',),
    'Freizeitschuhe': ('freizeitschuhe herren ohne',),
    'Outdoorschuhe': ('outdoor schuhe herren ohne',),
}


def evidence(term, row, source):
    return dict(source=source, country='DE', phrase=term, end=row['end'],
                rank=row.get('rank'), volume=row.get('volume'))


def ranked(board, traffic):
    external = {}
    for term, row in traffic.items():
        if (row['expired'] or row['country'] != 'DE' or row['phrase'] != term
                or row['source'] != de_traffic.TOOL):
            continue
        for end, volume, rank in reversed(row['weekly']):
            if rank or volume:
                external[term] = evidence(term, dict(end=end, volume=volume, rank=rank), '西柚德国周报')
                break
    for row in board.get('history', ()):
        age = (date.today() - date.fromisoformat(row['end'])).days
        if 0 < age <= 364 and row.get('rank'):
            external.setdefault(row['phrase'], evidence(row['phrase'], row, '西柚德国历史榜'))
    for term, row in de_aba.active(board).items():
        external[term] = evidence(term, row, '西柚德国 ABA 周榜')
    return external


def build(rows, store, board, repo, enabled, cancelled, log):
    uploaded = de_suggestions.uploaded(rows)
    checks = de_suggestions.load(store)
    heads = de_shoes.source_heads(rows)
    traffic = de_traffic.load(store)
    external = ranked(board, traffic) if enabled else {}
    terms = set(uploaded) | external.keys()
    if enabled and repo:
        try:
            terms.update(de_suggestions.key(r['phrase']) for r in repo.bank_rows(de_aba.CATEGORY))
        except Exception:
            log('西柚系统库不可用，继续核对已有周报。')
    pending = de_dropdown.pending(terms, checks)
    seen = json.loads(store.setting('de_discovery_prefix_dates', '{}'))
    prefixes = [p for head in heads for p in PREFIXES.get(head, ())
                if seen.get(p) != date.today().isoformat()] if enabled else []
    try:
        if pending:
            log(f'正在查验 {len(pending)} 条原词的德国站网页下拉。')
            found = de_dropdown.inspect(pending, cancelled)
            if found:
                de_suggestions.import_records(store, found)
        if prefixes and not cancelled.is_set():
            log(f'西柚补词已开启，按所选词表的鞋类词查验 {len(prefixes)} 个德国站搜索前缀。')
            found = [r for r in de_dropdown.search(dict.fromkeys(prefixes), cancelled)
                     if de_search.parse_query(r['phrase'], slots=True)]
            if found:
                de_suggestions.import_records(store, found)
            if not cancelled.is_set():
                seen.update(dict.fromkeys(prefixes, date.today().isoformat()))
                store.save_setting('de_discovery_prefix_dates', json.dumps(seen))
    except ValueError as exc:
        log(f'{exc} 仅使用已有网页查验记录。')
    checks = de_suggestions.load(store)
    log(f'本批上传四词以上原词 {len(uploaded)} 条，已有网页下拉记录 {len(checks.keys() & uploaded.keys())} 条。')
    if not enabled or cancelled.is_set():
        return rows, {}

    def usable(term):
        parsed = de_search.parse_query(term, slots=True)
        return parsed and parsed[0] in heads and parsed[1]

    other = sorted(t for t in checks.keys() - uploaded.keys() if usable(t))
    missing = [t for t in other if t not in external and traffic.get(t, {}).get('expired', True)]
    if len(missing) > 50:
        log(f'本批最多查 50 条，另有 {len(missing)-50} 条待核对西柚周报。')
    if missing and hasattr(repo, 'lookup_de_terms'):
        try:
            result, cost = repo.lookup_de_terms(missing[:50])
            de_traffic.save(store, {**traffic, **result})
            external = ranked(board, de_traffic.load(store))
            log(f'西柚返回 {len(result)} 条原词的周报，消耗额度 {cost}。')
        except ValueError:
            log('西柚在线原词核验未完成，沿用已有证据。')
    elif missing:
        log('当前连接不支持在线原词查询，补词只使用已有西柚排名或搜索量记录。')
    permitted = {t: external[t] for t in other if t in external}
    merged = list(rows)
    for term, proof in permitted.items():
        row = make_keyword(term, proof['source'], declared='longtail')
        row.update(kind='longtail', xiyou_system=True, product_category=de_aba.CATEGORY,
                   placements=[dict(category=de_aba.CATEGORY, major='longtail', subcategory='西柚补词')])
        merged.append(row)
    log(f'西柚表外词 {len(permitted)} 条通过原词和下拉核验，逐款再查商品证据。')
    return merged, permitted
