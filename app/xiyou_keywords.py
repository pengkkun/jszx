"""Xiyou Insight (西柚洞察) MCP keyword source for the UK thermal-bottoms bank.

Design:
* Raw market observations (ABA rank / volume / conversion / CPC ...) are kept in
  a dedicated ``xiyou_keyword_snapshots`` table so the curated keyword tables are
  never overwritten and the source can be audited or removed.
* Accepted terms are additionally upserted into the normal ``keywords`` +
  ``keyword_placements`` flow with ``sources=['xiyou']`` under the selected
  writing category, so the existing v150 slot bank can rank them unchanged.
* The v150 worker explicitly merges xiyou rows even when a specific imported
  keyword library is selected (``keywords_from_libraries`` would otherwise hide
  them). Final material/fit/pattern/category gates still live in short_pair_v150;
  the filters here are only source-level hygiene (brands, other genders/kids,
  opposing garment classes, non-English fragments, bare sizes).

The MCP endpoint URL (which carries an access token) is supplied at runtime via
the ``XIYOU_MCP_URL`` environment variable or ``store.settings['xiyou_mcp_url']``;
it is intentionally never hard-coded into the repository.
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlencode
from datetime import datetime

from .keywords import normalized

DEFAULT_CATEGORY = 'UK女士保暖裤'
COUNTRY = 'UK'

# Seed matrix covers the dominant facts/motifs in the 1304 thermal-bottom products.
DEFAULT_SEEDS = (
    'leggings for women uk',
    'fleece lined leggings women',
    'thermal leggings women',
    'high waisted leggings women',
    'winter warm leggings women',
    'plus size leggings women',
    'tummy control leggings women',
    'leggings with pockets women',
    'flared leggings women',
    'yoga leggings women',
    'cotton leggings women',
    'halloween leggings women',
    'christmas leggings women',
    'patterned leggings women',
)

# Well-known activewear brands: unlicensed brand terms are a trademark risk and
# never describe this unbranded catalogue. Phrase (multi-word) match.
BRAND_PHRASES = (
    'baleaf', 'gymshark', 'lululemon', 'crz yoga', 'crz-yoga', 'seasum', 'halara',
    'colorfulkoala', 'syrinx', 'fittoo', 'romwe', 'shein', 'nike', 'adidas',
    'puma', 'reebok', 'under armour', 'champion', 'columbia', 'north face',
    'skechers', 'decathlon', 'queenieke', 'dragon fit', 'fengbay', 'heathyoga',
    'sinophant',
)

BOTTOM_TOKENS = {
    'legging', 'leggings', 'tight', 'tights', 'jogger', 'joggers', 'trouser',
    'trousers', 'pant', 'pants', 'jegging', 'jeggings', 'bottom', 'bottoms',
    'capris', 'capri',
}
# Opposing garment classes / audiences. Token-exact so "bootcut" is not hit by
# "boot" and "women" is not hit by the substring "men".
EXCLUDE_TOKENS = {
    'coat', 'jacket', 'gilet', 'parka', 'puffer', 'hoodie', 'sweatshirt',
    'sweater', 'jumper', 'dress', 'shirt', 'blouse', 'skirt', 'shoe', 'shoes',
    'sandal', 'boot', 'sock', 'socks', 'hat', 'bag', 'glove', 'gloves', 'scarf',
    'bra', 'bikini', 'swimsuit', 'maternity',
    'men', 'mens', 'man', 'boys', 'boy', 'girls', 'girl', 'kids', 'kid',
    'toddler', 'baby', 'teens',
}
ATTRIBUTE_HINTS = {
    'fleece', 'thermal', 'warm', 'lined', 'thick', 'cosy', 'cozy', 'sherpa',
    'fluffy', 'plush', 'cotton', 'knitted', 'ribbed', 'denim',
    'high', 'waisted', 'waist', 'slim', 'skinny', 'straight', 'wide', 'leg',
    'flare', 'flared', 'bootcut', 'loose', 'stretchy', 'elastic', 'tummy',
    'control', 'pocket', 'pockets', 'scrunched', 'lift', 'butt',
    'plus', 'petite', 'tall', 'long', 'cropped', 'ankle', 'stirrup',
    'black', 'grey', 'navy', 'blue',
}
_BARE_SIZE_RE = re.compile(r'^(?:x{0,2}[slm]|[2-9]?x?l|size\s*[sml]|\d{2,3})$', re.I)
_CJK_RE = re.compile(r'[\u4e00-\u9fff]')
_NON_WORD_RE = re.compile(r'[?!@#$%^*_=+<>{}|\\/~`]')


def _tokens(phrase: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(phrase or '').lower()))


def source_filter(phrase: str) -> tuple[bool, str]:
    """Return (accepted, reason). Coarse hygiene only; composition gates run later."""
    p = ' '.join(str(phrase or '').split()).strip().lower()
    if not p or len(p) < 8 or len(p) > 80:
        return False, 'length'
    if _CJK_RE.search(p) or _NON_WORD_RE.search(p):
        return False, 'non_english_or_symbol'
    toks = _tokens(p)
    if len(toks) < 2 or len(toks) > 14:
        return False, 'word_count'
    if any(b in p for b in BRAND_PHRASES):
        return False, 'brand'
    bad = toks & EXCLUDE_TOKENS
    if bad:
        return False, 'opposing_class_or_audience:' + ','.join(sorted(bad))
    if all(_BARE_SIZE_RE.match(t) for t in toks if t not in {'women', 'woman', 'uk'}):
        return False, 'bare_size'
    has_bottom = bool(toks & BOTTOM_TOKENS)
    attr_like = len(toks) <= 6 and bool(toks & ATTRIBUTE_HINTS)
    if not (has_bottom or attr_like):
        return False, 'not_bottoms_or_attribute'
    return True, 'bottom' if has_bottom else 'attribute_phrase'


def map_role(phrase: str) -> tuple[str, str]:
    """Return (kind, subcategory) for the curated placement."""
    toks = _tokens(phrase)
    if not (toks & BOTTOM_TOKENS) and len(toks) <= 6 and (toks & ATTRIBUTE_HINTS):
        return 'attribute', '西柚属性'
    return 'longtail', '西柚长尾'


def priority_from_rank(rank) -> float:
    """ABA rank -> bounded priority. Missing rank gets a neutral-low value."""
    try:
        r = float(rank)
    except (TypeError, ValueError):
        return 0.3
    if r <= 0:
        return 0.3
    # ABA ranks for this category roughly span 1e3 (head) to 1e6 (long tail).
    # Map that log range onto ~1.15 -> ~0.25, clamped; max-merge with curated
    # priorities means this never overrides an explicitly ranked core word.
    score = 1.15 - (math.log10(r) - 3.0) * 0.30
    return round(max(0.15, min(1.2, score)), 3)


def ensure_schema(conn) -> None:
    conn.execute('''
        CREATE TABLE IF NOT EXISTS xiyou_keyword_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            normalized TEXT NOT NULL,
            phrase TEXT NOT NULL,
            seed TEXT NOT NULL,
            country TEXT NOT NULL DEFAULT 'UK',
            match_type TEXT NOT NULL DEFAULT '',
            aba_rank INTEGER,
            weekly_volume INTEGER,
            conversion REAL,
            cpc REAL,
            difficulty TEXT NOT NULL DEFAULT '',
            zh TEXT NOT NULL DEFAULT '',
            cycle_from TEXT NOT NULL DEFAULT '',
            cycle_to TEXT NOT NULL DEFAULT '',
            cost_credits REAL NOT NULL DEFAULT 0,
            fetched_at TEXT NOT NULL,
            UNIQUE(normalized, seed, cycle_from, match_type)
        )
    ''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_xiyou_norm ON xiyou_keyword_snapshots(normalized)')
    conn.commit()


def _parse_sse_or_json(raw: bytes, ctype: str):
    txt = raw.decode('utf-8', 'replace')
    if 'text/event-stream' in (ctype or '') or '\ndata:' in txt or txt.lstrip().startswith('data:'):
        msgs = []
        for block in txt.replace('\r\n', '\n').split('\n\n'):
            data = [ln[5:].strip() for ln in block.splitlines() if ln.startswith('data:')]
            if data:
                try:
                    msgs.append(json.loads('\n'.join(data)))
                except json.JSONDecodeError:
                    pass
        return msgs
    txt = txt.strip()
    return [json.loads(txt)] if txt else []


class CreditsExhausted(RuntimeError):
    def __init__(self):
        super().__init__('西柚洞察额度不足，请在主机账号充值或等待额度恢复后重试。')


def check_credits(message):
    # Never forward raw provider error bodies or a URL containing credentials.
    if isinstance(message, dict) and str(message.get('code', '')) == '402':
        raise CreditsExhausted()
    if re.search(r'(?:额度|余额|积分|点数|次数|配额|点券|查询量).{0,12}(?:不足|耗尽|用尽|用完|为零|已满|上限|超限|不够|已用光|已达限额|为\s*0|耗光)|'
                 r'(?:insufficient|out of|no|exceeded|not enough|exhausted)[ _-]*(?:credits?|balance|quota)|'
                 r'(?:credit[s]?|balance|quota).{0,20}(?:insufficient|exceeded|exhausted|depleted|empty|not enough|not sufficient)',
                 str(message), re.I):
        raise CreditsExhausted()


def env_mcp_url():
    """Allow the cloud proxy to supply only the token for the official host."""
    token = os.getenv('XIYOU_MCP_TOKEN')
    if token:
        return 'https://mcp.xydc.com/mcp?' + urlencode({'mcp_token': token})
    return os.getenv('XIYOU_MCP_URL') or os.getenv('XY_MCP_URL', '')


def mcp_call(url: str, tool: str, arguments: dict, timeout: int = 120) -> dict:
    """Stateless streamable-HTTP JSON-RPC call; returns the parsed tool payload."""
    session = {'id': None}

    def post(payload):
        headers = {'Content-Type': 'application/json',
                   'Accept': 'application/json, text/event-stream'}
        if session['id']:
            headers['Mcp-Session-Id'] = session['id']
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                sid = resp.headers.get('mcp-session-id')
                if sid:
                    session['id'] = sid
                return resp.status, dict(resp.headers), _parse_sse_or_json(resp.read(),
                                                                            resp.headers.get('Content-Type'))
        except urllib.error.HTTPError as e:
            if e.code == 402:
                raise CreditsExhausted() from None
            check_credits(e.read().decode('utf-8', 'replace'))
            raise RuntimeError(f'西柚连接失败 (HTTP {e.code})') from None

    post({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
        'protocolVersion': '2025-03-26', 'capabilities': {},
        'clientInfo': {'name': 'jszx-xiyou-sync', 'version': '1.0'}}})
    post({'jsonrpc': '2.0', 'method': 'notifications/initialized', 'params': {}})
    _, _, msgs = post({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                       'params': {'name': tool, 'arguments': arguments}})
    for m in msgs:
        res = m.get('result') or {}
        if 'error' in m or res.get('isError'):
            check_credits(m)
            raise RuntimeError('西柚 MCP 工具调用失败')
        if isinstance(res.get('structuredContent'), dict):
            return res['structuredContent']
        for c in res.get('content', []):
            if c.get('type') == 'text':
                try:
                    return json.loads(c['text'])
                except json.JSONDecodeError:
                    check_credits(c['text'])
    raise RuntimeError('西柚 MCP 未返回词表')


def fetch_related(url: str, seed: str, *, country: str = COUNTRY,
                  page_size: int = 50, page: int = 1,
                  intent_summary: str | None = None,
                  user_task: str | None = None) -> dict:
    return mcp_call(url, 'find_related_keywords', {
        'keyword': seed, 'country': country, 'page': page, 'pageSize': page_size,
        'intent_summary': intent_summary or '拉取英国站保暖裤相关长尾，补充本地组装词槽',
        'user_task': user_task or '接入西柚洞察MCP找词补词，降低标题亮点品类词重复并扩充差异化修饰',
    })


def sync_seeds(store, seeds=DEFAULT_SEEDS, *, category: str = DEFAULT_CATEGORY,
               url: str | None = None, page_size: int = 50, sleep_s: float = 0.4,
               verbose: bool = True, country: str = COUNTRY,
               filter_fn=None, role_fn=None,
               intent_summary: str | None = None,
               user_task: str | None = None) -> dict:
    """Fetch -> snapshot -> hygiene filter -> upsert curated keywords.

    Returns aggregate counters. Network/cost is one MCP call per seed page.
    """
    import time
    url = url or env_mcp_url()
    if not url:
        try:
            url = store.get_setting('xiyou_mcp_url', '') if hasattr(store, 'get_setting') else ''
        except Exception:
            url = ''
    if not url:
        raise ValueError('缺少西柚 MCP URL：设置环境变量 XIYOU_MCP_URL 或 store.settings[xiyou_mcp_url]')

    stats = {'seeds': 0, 'observations': 0, 'accepted': 0, 'upserted': 0,
             'cost_credits': 0.0, 'filtered': {}, 'by_seed': {}}
    accepted_terms: dict[str, dict] = {}

    with store.conn() as conn:
        ensure_schema(conn)
        for seed in seeds:
            seed = seed.strip()
            if not seed:
                continue
            stats['seeds'] += 1
            try:
                payload = fetch_related(url, seed, country=country,
                                         page_size=page_size,
                                         intent_summary=intent_summary,
                                         user_task=user_task)
            except Exception as exc:  # keep prior seeds, report failure
                stats['by_seed'][seed] = {'error': str(exc)[:200]}
                if verbose:
                    print(f'[xiyou] {seed}: ERROR {exc}')
                continue
            stats['cost_credits'] += float(payload.get('cost_credits') or 0)
            data = payload.get('data') or {}
            dr = data.get('dateRange') or {}
            items = data.get('list') or []
            kept = 0
            for it in items:
                phrase = str(it.get('searchTerm') or '').strip()
                if not phrase:
                    continue
                info = it.get('searchTermInfo') or {}
                aba = info.get('abaReport') or {}
                rank = aba.get('searchFrequencyRank')
                vol = info.get('weeklySearchVolume')
                conv = info.get('adjustedClickConversionRate')
                cpc = ((info.get('cpc') or {}).get('value'))
                diff = (info.get('competitiveDifficulty') or {}).get('tier', '')
                norm = normalized(phrase)
                stats['observations'] += 1
                conn.execute('''INSERT OR IGNORE INTO xiyou_keyword_snapshots
                    (normalized,phrase,seed,country,match_type,aba_rank,weekly_volume,
                     conversion,cpc,difficulty,zh,cycle_from,cycle_to,cost_credits,fetched_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (norm, phrase, seed, it.get('country') or country,
                     it.get('matchType', ''), rank, vol, conv, cpc, diff,
                     it.get('searchTermZh', ''), dr.get('fromDate', ''),
                     dr.get('toDate', ''), float(payload.get('cost_credits') or 0),
                     datetime.now().isoformat(timespec='seconds')))
                ok, why = (filter_fn or source_filter)(phrase)
                if not ok:
                    key = why.split(':', 1)[0]
                    stats['filtered'][key] = stats['filtered'].get(key, 0) + 1
                    continue
                kind, sub = (role_fn or map_role)(phrase)
                kept += 1
                # Keep the strongest market signal when a term repeats across seeds.
                prev = accepted_terms.get(norm)
                rank_i = int(rank) if isinstance(rank, (int, float)) else 10 ** 9
                if prev is None or rank_i < prev['_rank']:
                    accepted_terms[norm] = {
                        'phrase': phrase, 'normalized': norm, 'kind': kind,
                        'sources': ['xiyou'], 'volume': int(vol) if isinstance(vol, (int, float)) else 0,
                        'priority': priority_from_rank(rank),
                        'product_category': category, 'major': 'attribute' if kind == 'attribute' else 'longtail',
                        'subcategory': sub, '_rank': rank_i,
                    }
            conn.commit()
            stats['by_seed'][seed] = {'returned': len(items), 'accepted': kept}
            if verbose:
                print(f'[xiyou] {seed}: {len(items)} returned, {kept} accepted')
            time.sleep(sleep_s)

    terms = [{k: v for k, v in t.items() if not k.startswith('_')}
             for t in accepted_terms.values()]
    stats['accepted'] = len(terms)
    if terms:
        stats['upserted'] = store.upsert_keywords(terms)
    return stats


def xiyou_bank_rows(store, category: str = DEFAULT_CATEGORY) -> list[dict]:
    """Full keyword-row dicts sourced from xiyou in one writing category."""
    rows = store.keywords(category=category)
    return [r for r in rows if 'xiyou' in (r.get('sources') or [])]


def merge_bank(base_rows: list[dict], xiyou_rows: list[dict]) -> list[dict]:
    """Append xiyou rows whose normalized phrase is absent from the scoped bank."""
    seen = {normalized(str(r.get('phrase') or '')) for r in base_rows if r.get('phrase')}
    extra = []
    for r in xiyou_rows:
        norm = normalized(str(r.get('phrase') or ''))
        if not norm or norm in seen:
            continue
        seen.add(norm)
        extra.append(r)
    return list(base_rows) + extra
