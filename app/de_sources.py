"""Construct the German search vocabulary anew for each batch."""
from datetime import date
import json

from . import de_aba, de_discovery, de_dropdown, de_search, de_suggestions, de_traffic
from .keywords import make_keyword

# Extra web probes for known structural features. No SKU, supplier text
# or unverified model output is ever used as a search-box prefix.
PREFIXES = {
    'lift': ('mit erh', 'die größ'),
    'chunky': ('mit hoher s', 'mit d', 'hohe so'),
    'flat': ('flache s',), 'laces': ('mit schn', 'zum schn'),
    'slip': ('ohne schn', 'slip o'), 'zip': ('mit reiß',),
    'high': ('hoher s',), 'mesh': ('mesh',), 'summer': ('sommer',),
    'winter': ('winter',), 'hiking': ('zum w',), 'running': ('zum l',),
    'breathable': ('atmungsaktiv',), 'lined': ('gefüttert',),
}


def probes(profiles, gaps, seen):
    from collections import Counter
    prefixes = Counter()
    for f, weights in zip(profiles, gaps):
        if 'Schuhe' in weights:
            # The buyer can put the attribute before the audience. Use only
            # visible full suggestions and subject them to the same report gate.
            for key, prefix in (('chunky', 'schuhe mit dick'), ('laces', 'schuhe mit schnür'),
                                ('tread', 'schuhe mit profil'), ('zip', 'schuhe mit reißverschluss h'),
                                ('warm', 'winter schuhe herren w')):
                if key in f['features']:
                    prefixes[prefix] += weights['Schuhe']
        for h, weight in weights.items():
            for key in f['selling_points']:
                for fragment in PREFIXES.get(key, ()):
                    prefixes[de_discovery.HEADS[h] + ' herren ' + fragment] += weight
    today = date.today().isoformat()
    return [p for p, _ in prefixes.most_common() if seen.get(p) != today][:18]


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


def append_external(rows, permitted, discovered=None):
    merged = list(rows)
    for term, proof in permitted.items():
        if discovered and term in discovered:
            proof['related_seeds'] = discovered[term]
        row = make_keyword(term, proof['source'], declared='longtail')
        row.update(kind='longtail', xiyou_system=True, product_category=de_aba.CATEGORY,
                   placements=[dict(category=de_aba.CATEGORY, major='longtail', subcategory='西柚补词')])
        merged.append(row)
    return merged


def known(rows, store, board):
    """Only for estimating remaining demand before the first paid lookup."""
    checks = de_suggestions.load(store)
    external = ranked(board, de_traffic.load(store))
    available = (checks.keys() & external.keys()) - de_suggestions.uploaded(rows).keys()
    permitted = {term: external[term] for term in sorted(available)}
    return append_external(rows, permitted), permitted


def build(rows, store, board, repo, enabled, cancelled, log, profiles=(), library_ids=(), origins=None):
    uploaded = de_suggestions.uploaded(rows)
    checks = de_suggestions.load(store)
    traffic = de_traffic.load(store)
    external = ranked(board, traffic) if enabled else {}
    terms = set(external)
    gaps = [de_discovery.priorities(f) for f in profiles] if enabled else []
    if gaps:
        log(f'按现有下拉和词源核对 {len(gaps)} 款，{sum(map(bool, gaps))} 款优先查其他鞋类词。')
    discovered = de_discovery.find(store, repo, profiles, gaps, cancelled, log) if enabled else {}
    terms.update(discovered)
    if enabled and origins is not None and not cancelled.is_set():
        from . import de_competitors
        origins.update(de_competitors.find(store, repo, library_ids, profiles, gaps, cancelled, log))
        terms.update(origins)
    if enabled and repo:
        try:
            terms.update(de_suggestions.key(r['phrase']) for r in repo.bank_rows(de_aba.CATEGORY))
        except Exception:
            log('西柚系统库不可用，继续核对已有周报。')
    compatible = {t for t in terms if de_discovery.fit(t, profiles)}
    pending = de_dropdown.pending(uploaded.keys() | compatible, checks)
    seen = json.loads(store.setting('de_discovery_prefix_dates', '{}'))
    prefixes = probes(profiles, gaps, seen) if enabled else []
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
    log(f'本批上传主副长尾候选 {len(uploaded)} 条，已有网页下拉记录 {len(checks.keys() & uploaded.keys())} 条。')
    if not enabled or cancelled.is_set():
        return rows, {}

    scores = {t: de_discovery.fit(t, profiles) for t in checks.keys() - uploaded.keys()}
    other = sorted((t for t in scores if scores[t]), key=lambda t: (-scores[t], t))
    missing = [t for t in other if t not in external and traffic.get(t, {}).get('expired', True)]
    # Use the remaining weekly lookup budget to compare verified workbook
    # terms, without treating missing volume as a rejection of an upload.
    local = sorted(t for t in checks.keys() & uploaded.keys()
                   if t not in external and traffic.get(t, {}).get('expired', True)
                   and de_discovery.fit(t, profiles))
    missing.extend(local)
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
    if origins:
        log(f'竞品原词中，所选词表已收录 {len(origins.keys() & uploaded.keys())} 条，'
            f'表外通过下拉与周报 {len(origins.keys() & permitted.keys())} 条。')
    merged = append_external(rows, permitted, discovered)
    log(f'西柚表外词 {len(permitted)} 条通过原词和下拉核验，逐款再查商品证据。')
    return merged, permitted


def review_gaps(store, assigned):
    """Read-only examples from current evidence. Never add these to draft sources."""
    if not assigned.get('allow_xiyou') or assigned.get('composition_tier') != 'sample':
        return []
    facts = assigned.get('fact_evidence') or {}
    spec = facts.get('slots') or {}
    if not facts.get('pair_diagnosis') or spec.get('type_conflict', True):
        return []
    from . import de_slots
    known_terms = {de_suggestions.key(q['phrase']) for q in facts['search_anchors']}
    checks, traffic = de_suggestions.load(store), de_traffic.load(store)
    examples = []
    for term in (checks.keys() & traffic.keys()) - known_terms:
        row = traffic[term]
        if (row['expired'] or row['weeks'] != 52 or row['last'] is not None
                or row['country'] != 'DE' or row['source'] != de_traffic.TOOL or row['phrase'] != term):
            continue
        if not de_discovery.fit(term, [facts]):
            continue
        head, attrs = de_search.parse_query(term, slots=True)
        if 'slip' in attrs and (assigned.get('bands_review') or facts.get('closure_warning')):
            continue
        q = dict(phrase=term, head=head, attrs=attrs)
        if head == 'Schuhe' and not set(attrs).intersection(
                {'slip', 'laces', 'zip', 'mesh', 'flat', 'tread', 'chunky', 'elastic_laces', 'lift'}):
            continue
        if not de_discovery.complements(facts, q):
            continue
        hit = checks[term]
        line = (f"「{term}」　{hit['observed']} {hit['delivery']} 输入「{hit['prefix']}」"
                f"第 {hit['rank']} 条，周报截至 {row['end']}。")
        examples.append((not bool(de_slots.tail_points(spec, q)), hit['rank'], line))
    if not examples:
        return []
    return ['当前补词核对 · 未入稿。以下词在 Amazon.de 下拉出现过，西柚近 52 周未返回排名或搜索量，'
            '不能据此判断流量为零。仅展示词形匹配，不计入双长尾。',
            *(line for _, _, line in sorted(examples)[:3])]
