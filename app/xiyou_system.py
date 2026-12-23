"""Xiyou system keyword library (来源：西柚洞察).

Additive layer on top of :mod:`app.xiyou_keywords`:

* Per-country/category sync batches with a 30-day freshness window. The TTL is
  recorded in ``xiyou_sync_batches``; raw observations stay in
  ``xiyou_keyword_snapshots`` and curated terms in keywords/placements.
* An opt-in "system library" switch per writing category (default ON, matching
  the previous unconditional worker merge).
* A bounded priority boost. The boost is intentionally applied only *after*
  tag/fact relevance in the v150 rankers, so an irrelevant xiyou term can never
  outrank a product-backed local term.
* Local-language seed/filter/role tables for UK/DE/FR/IT. FR/IT composition
  still needs full locale dictionaries in short_pair_v150; this module only
  guarantees the words can be fetched, classified and stored.
* E: drive workbook export mirroring the four-country deliverable.
"""
from __future__ import annotations

import json
import os
import re
import zlib
from datetime import datetime, timedelta, timezone

from .keywords import normalized
from . import xiyou_keywords as xk

TTL_DAYS = 30
SYSTEM_SOURCE = 'xiyou_system'
# Above priority_from_rank()'s 1.2 ceiling; merge de-dup keeps the max.
SYSTEM_PRIORITY = 1.3
DRIVE_ROOT = r'E:\西柚系统词库'

COUNTRIES: dict[str, dict] = {
    'UK': {
        'locale': 'en_GB', 'zh': '英国',
        'seeds': xk.DEFAULT_SEEDS,
    },
    'DE': {
        'locale': 'de_DE', 'zh': '德国',
        'seeds': (
            'thermo leggings damen',
            'gefütterte leggings damen winter',
            'high waist thermo leggings damen',
            'leggings damen große größen',
            'bauchweg thermo leggings mit taschen',
            'fleece gefütterte leggings damen',
        ),
    },
    'FR': {
        'locale': 'fr_FR', 'zh': '法国',
        'seeds': (
            'legging thermique femme',
            'legging polaire femme hiver',
            'legging taille haute femme',
            'legging grande taille femme',
            'legging avec poches femme',
            'collant thermique femme',
        ),
    },
    'IT': {
        'locale': 'it_IT', 'zh': '意大利',
        'seeds': (
            'leggings termici donna',
            'leggings felpati donna inverno',
            'leggings vita alta donna',
            'leggings taglie forti donna',
            'leggings con tasche donna',
            'collant termici donna',
        ),
    },
}
DEFAULT_COUNTRY = 'UK'
_COUNTRY_PREFIX_RE = re.compile(r'^\s*(UK|DE|FR|IT)\s*[·\-_ ]?\s*', re.I)

# Local-language garment nouns / audience exclusions / attribute hints.
# English sets are reused as a base because several terms are shared.
_LOCAL_BOTTOM = {
    'DE': {'hose', 'hosen', 'strumpfhose', 'jogginghose', 'sporthose',
           'thermoleggings', 'leggings', 'tights', 'jeggings', 'capri'},
    'FR': {'collant', 'pantalon', 'pantalons', 'jogging', 'fuseau',
           'leggings', 'legging', 'tight', 'tights', 'jegging'},
    'IT': {'collant', 'pantaloni', 'fuseau', 'joggers', 'leggings',
           'legging', 'tights', 'jeggings'},
}
_LOCAL_EXCLUDE = {
    'DE': {'herren', 'männer', 'jungen', 'mädchen', 'kinder', 'baby', 'junge'},
    'FR': {'homme', 'hommes', 'garçon', 'garcons', 'fille', 'filles',
           'enfant', 'enfants', 'bébé', 'bebe'},
    'IT': {'uomo', 'uomini', 'ragazzo', 'ragazzi', 'bambino', 'bambini'},
}
_LOCAL_ATTR_HINTS = {
    'DE': ('gefüttert', 'gefuettert', 'thermo', 'warm', 'fleece', 'high waist',
           'hohe taille', 'bauchweg', 'tasche', 'taschen', 'große größen',
           'grossen grössen', 'grosse grössen', 'slim', 'skinny', 'stretch',
           'baumwolle', 'verdickt', 'plüsch'),
    'FR': ('polaire', 'thermique', 'chaud', 'fourré', 'fourre', 'taille haute',
           'grande taille', 'poche', 'poches', 'ventre plat', 'coton',
           'extensible', 'gainant', 'doublé'),
    'IT': ('felpati', 'felpata', 'pile', 'termici', 'termica', 'caldo',
           'vita alta', 'taglie forti', 'tasca', 'tasche', 'cotone',
           'elasticizzato', 'contenitivo', 'foderato'),
}


def parse_category(category: str) -> tuple[str, str]:
    """'DE女士保暖裤' -> ('DE','女士保暖裤'); unprefixed -> ('UK', category)."""
    text = str(category or '').strip()
    m = _COUNTRY_PREFIX_RE.match(text)
    if m:
        cc = m.group(1).upper()
        base = text[m.end():].strip() or text
        return cc, base
    return DEFAULT_COUNTRY, text


def locale_for(category: str) -> str:
    return COUNTRIES[parse_category(category)[0]]['locale']


def drive_dir(category: str, root: str = DRIVE_ROOT) -> str:
    cc, _ = parse_category(category)
    return os.path.join(root, cc)


def drive_workbook_path(category: str, root: str = DRIVE_ROOT) -> str:
    cc, base = parse_category(category)
    return os.path.join(drive_dir(category, root), f'{cc}{base}_西柚词表.xlsx')


def ensure_batch_table(conn) -> None:
    conn.execute('''
        CREATE TABLE IF NOT EXISTS xiyou_sync_batches (
            category TEXT PRIMARY KEY,
            country TEXT NOT NULL DEFAULT 'UK',
            base_category TEXT NOT NULL DEFAULT '',
            last_sync TEXT,
            expires_at TEXT,
            status TEXT NOT NULL DEFAULT 'never_synced',
            longtail_count INTEGER NOT NULL DEFAULT 0,
            attribute_count INTEGER NOT NULL DEFAULT 0,
            credits REAL NOT NULL DEFAULT 0,
            message TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
    ''')
    conn.commit()


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        return None


def _count_category_terms(conn, category: str) -> tuple[int, int]:
    try:
        lt = conn.execute('''
            SELECT COUNT(DISTINCT k.id) FROM keywords k
            JOIN keyword_placements p ON p.keyword_id=k.id
            WHERE p.category=? AND k.sources LIKE '%xiyou%'
              AND p.major='longtail' ''', (category,)).fetchone()[0]
        at = conn.execute('''
            SELECT COUNT(DISTINCT k.id) FROM keywords k
            JOIN keyword_placements p ON p.keyword_id=k.id
            WHERE p.category=? AND k.sources LIKE '%xiyou%'
              AND p.major='attribute' ''', (category,)).fetchone()[0]
        return int(lt or 0), int(at or 0)
    except Exception:
        return 0, 0


def batch_status(store, category: str, *, today=None) -> dict:
    """Freshness for one country+category package.

    Falls back to the latest raw snapshot country fetch when no batch row
    exists (legacy UK syncs written before this table).
    """
    cc, base = parse_category(category)
    today = today or datetime.now().date()
    row = None
    fallback_lt = fallback_at = 0
    try:
        with store.conn() as conn:
            ensure_batch_table(conn)
            row = conn.execute(
                'SELECT * FROM xiyou_sync_batches WHERE category=?',
                (category,)).fetchone()
            if row is None:
                fetched = conn.execute(
                    'SELECT MAX(fetched_at) FROM xiyou_keyword_snapshots WHERE country=?',
                    (cc,)).fetchone()[0]
                fallback_lt, fallback_at = _count_category_terms(conn, category)
            else:
                fetched = row['last_sync']
    except Exception:
        fetched = None

    last_d = _parse_date(fetched)
    if row is not None:
        expires_d = _parse_date(row['expires_at'])
        lt = row['longtail_count']; at = row['attribute_count']
        message = row['message'] or ''
        credits = row['credits'] or 0.0
    else:
        expires_d = (last_d + timedelta(days=TTL_DAYS)) if last_d else None
        lt, at = fallback_lt, fallback_at
        message = ''; credits = 0.0

    if last_d is None:
        status = 'never_synced'
        days_left = None
    else:
        expires_d = expires_d or (last_d + timedelta(days=TTL_DAYS))
        days_left = (expires_d - today).days
        status = 'active' if days_left >= 0 else 'expired'
    return {
        'category': category, 'country': cc, 'base_category': base,
        'status': status, 'last_sync': last_d.isoformat() if last_d else None,
        'expires_at': expires_d.isoformat() if expires_d else None,
        'days_left': days_left, 'ttl_days': TTL_DAYS,
        'longtail_count': lt, 'attribute_count': at,
        'credits': credits, 'message': message,
        'needs_sync': status != 'active',
    }


def mark_synced(store, category: str, *, longtail_count: int = 0,
                attribute_count: int = 0, credits: float = 0.0,
                message: str = '') -> dict:
    cc, base = parse_category(category)
    now = datetime.now()
    last = now.date()
    expires = last + timedelta(days=TTL_DAYS)
    status = 'active'
    with store.conn() as conn:
        ensure_batch_table(conn)
        conn.execute('''
            INSERT INTO xiyou_sync_batches
              (category,country,base_category,last_sync,expires_at,status,
               longtail_count,attribute_count,credits,message,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(category) DO UPDATE SET
              country=excluded.country, base_category=excluded.base_category,
              last_sync=excluded.last_sync, expires_at=excluded.expires_at,
              status=excluded.status, longtail_count=excluded.longtail_count,
              attribute_count=excluded.attribute_count, credits=excluded.credits,
              message=excluded.message, updated_at=excluded.updated_at
        ''', (category, cc, base, last.isoformat(), expires.isoformat(), status,
              int(longtail_count), int(attribute_count), float(credits),
              message[:500], now.isoformat(timespec='seconds')))
        conn.commit()
    return batch_status(store, category)


_ENABLED_KEY = 'xiyou_system_enabled_json'


def system_enabled(store, category: str) -> bool:
    """Per-category switch; default ON. Stored as JSON {category: bool}."""
    try:
        raw = store.setting(_ENABLED_KEY, '') or ''
        mapping = json.loads(raw) if raw else {}
        if isinstance(mapping, dict) and category in mapping:
            return bool(mapping[category])
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return True


def set_system_enabled(store, category: str, enabled: bool) -> None:
    try:
        raw = store.setting(_ENABLED_KEY, '') or ''
        mapping = json.loads(raw) if raw else {}
        if not isinstance(mapping, dict):
            mapping = {}
    except (json.JSONDecodeError, TypeError, ValueError):
        mapping = {}
    mapping[category] = bool(enabled)
    store.save_setting(_ENABLED_KEY, json.dumps(mapping, ensure_ascii=False))


def is_xiyou_row(row: dict) -> bool:
    if row.get('xiyou_system') or row.get('system_source') == SYSTEM_SOURCE:
        return True
    srcs = row.get('sources') or []
    return any('xiyou' in str(s) for s in srcs)


def boost_rows(rows: list[dict]) -> list[dict]:
    """Tag xiyou rows and lift their stored priority (v150 relevance tie-break
    reads the explicit flag; priority also feeds legacy store ordering)."""
    out = []
    for r in rows:
        if is_xiyou_row(r):
            r = dict(r)
            r['xiyou_system'] = True
            try:
                p = float(r.get('priority') or 0)
            except (TypeError, ValueError):
                p = 0.0
            r['priority'] = max(p, SYSTEM_PRIORITY)
        out.append(r)
    return out


def merge_system_bank(base_rows: list[dict], system_rows: list[dict]) -> list[dict]:
    """Merge supplemental xiyou rows.

    Unlike append-only merge, a repeated normalized term folds the xiyou source
    into the existing row and keeps the stronger priority/volume, so selecting
    a specific imported library never hides the system source marker.
    """
    # Uploaded libraries deliberately allow one phrase in different roles.
    # Keep those roles separate and carry the system provenance into snapshot().
    out = []
    matches = {}
    for row in base_rows:
        key = normalized(row.get('phrase', ''))
        if not key:
            continue
        copy = dict(row, sources=list(row.get('sources') or []))
        out.append(copy)
        matches.setdefault(key, []).append(copy)
    for row in boost_rows(system_rows):
        key = normalized(row.get('phrase', ''))
        if not key:
            continue
        if key not in matches:
            copy = dict(row, sources=list(row.get('sources') or [SYSTEM_SOURCE]))
            out.append(copy)
            matches[key] = [copy]
            continue
        for old in matches[key]:
            old['sources'] = list(dict.fromkeys(old['sources'] + (row.get('sources') or [SYSTEM_SOURCE])))
            old['xiyou_system'] = True
            for field in ('xiyou_subcategory', 'xiyou_position'):
                if field in row:
                    old[field] = row[field]
            if old.get('source_file_placements'):
                old['source_file_placements'] = [*old['source_file_placements'],
                    {'source': SYSTEM_SOURCE, 'role': old.get('kind') or old.get('role')}]
            for field in ('priority', 'volume'):
                if float(row.get(field) or 0) > float(old.get(field) or 0):
                    old[field] = row[field]
    return out


# ---------------------------------------------------------------------------
# Lightweight key-value word store (software-facing, no market metrics).
#
# Key format:  xiyou:<CC>:<base_category>:<word_type>
#   word_type ∈ {keyword, longtail, attribute}
# Value is an ordered JSON array of phrase strings. The v150 composer reads
# rows through kv_bank_rows(); keyword entries are exposed as role='traffic'
# so they enter the highlight keyword pool and rank via _kw_tier.
# ---------------------------------------------------------------------------

WORD_TYPES = ('keyword', 'longtail', 'attribute')
# Highlight keyword window mirrors short_pair_v150 KW_MIN/MAX_LEN.
KW_MIN_LEN = 5
KW_MAX_LEN = 34
# A "keyword" is a short core/traffic phrase (2-4 tokens); 5-6 token search
# sentences are stored as longtails even when they fit the char window.
KW_KEYWORD_MAX_TOKENS = 4
_KV_KEY_PREFIX = 'xiyou'

# Off-category / accessory / wrong-audience stems. Matching is plural-aware so
# "boots"/"jeans"/"warmers" are not missed by exact-token filters.
KV_BLOCK_STEMS = {
    'coat', 'jacket', 'gilet', 'parka', 'puffer', 'hoodie', 'sweatshirt',
    'sweater', 'jumper', 'dress', 'shirt', 'blouse', 'skirt', 'shoe', 'sandal',
    'boot', 'sock', 'hat', 'bag', 'glove', 'scarf', 'bra', 'bikini',
    'swimsuit', 'maternity', 'men', 'man', 'boy', 'girl', 'kid', 'toddler',
    'baby', 'jean', 'warmer', 'slipper', 'mitten', 'earmuff',
}
# Brands observed leaking through the generic English brand list.
KV_BLOCK_BRANDS = {'fabletics', 'jumppmile'}


def kv_key(category: str, word_type: str) -> str:
    cc, base = parse_category(category)
    return f'{_KV_KEY_PREFIX}:{cc}:{base}:{word_type}'


def kv_accepted(phrase: str, country: str = DEFAULT_COUNTRY) -> tuple[bool, str]:
    """Source hygiene plus plural-aware off-category blocking for the KV store."""
    if country == DEFAULT_COUNTRY:
        ok, why = xk.source_filter(phrase)
    else:
        ok, why = _local_filter(country, phrase)
    if not ok:
        return False, why
    p = str(phrase or '').lower()
    if any(b in p for b in KV_BLOCK_BRANDS):
        return False, 'brand'
    toks = xk._tokens(phrase)
    forms = set(toks)
    for t in toks:
        if len(t) > 3 and t.endswith('s'):
            forms.add(t[:-1])  # boots->boot, jeans->jean, warmers->warmer
    bad = forms & KV_BLOCK_STEMS
    if bad:
        return False, 'off_category:' + ','.join(sorted(bad))
    return True, 'ok'


def ensure_kv_table(conn) -> None:
    conn.execute('''
        CREATE TABLE IF NOT EXISTS xiyou_word_kv (
            key TEXT PRIMARY KEY,
            country TEXT NOT NULL DEFAULT 'UK',
            base_category TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            word_type TEXT NOT NULL,
            words_json TEXT NOT NULL DEFAULT '[]',
            count INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            UNIQUE(country, base_category, word_type)
        )
    ''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_xiyou_kv_cat ON xiyou_word_kv(country, category)')
    conn.commit()


def classify_word(phrase: str, country: str = DEFAULT_COUNTRY) -> str:
    """Bucket an accepted phrase into attribute / keyword / longtail.

    ``keyword`` is the short highlight-keyword slot (not a long stuffed tail);
    pure modifier phrases without a garment noun are ``attribute``.
    """
    p = str(phrase or '').strip()
    if country == DEFAULT_COUNTRY:
        kind, _ = xk.map_role(p)
    else:
        kind, _ = _local_role(country, p)
    if kind == 'attribute':
        return 'attribute'
    toks = re.findall(r"[a-z0-9]+", p.lower())
    if KW_MIN_LEN <= len(p) <= KW_MAX_LEN and len(toks) <= KW_KEYWORD_MAX_TOKENS:
        return 'keyword'
    return 'longtail'


def _dedupe_keep_order(words) -> list[str]:
    seen = set()
    out = []
    for w in words:
        w = ' '.join(str(w or '').split()).strip()
        if not w:
            continue
        n = normalized(w)
        if not n or n in seen:
            continue
        seen.add(n)
        out.append(w)
    return out


def set_words(store, category: str, word_type: str, words, *,
              ttl_days: int = TTL_DAYS) -> dict:
    if word_type not in WORD_TYPES:
        raise ValueError(f'unknown word_type {word_type}; expected {WORD_TYPES}')
    return save_buckets(store, category, {word_type: words}, ttl_days)[word_type]


def save_buckets(store, category, buckets, ttl_days=TTL_DAYS):
    """Publish all buckets in one transaction. Keep the last good package on error."""
    cc, base = parse_category(category)
    full_cat = cc + base
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(days=ttl_days)).isoformat()
    saved = {}
    with store.conn() as conn:
        ensure_kv_table(conn)
        with conn:
            for word_type, words in buckets.items():
                if word_type not in WORD_TYPES:
                    raise ValueError('无效词类')
                uniq = _dedupe_keep_order(words)
                key = kv_key(full_cat, word_type)
                conn.execute('''
                    INSERT INTO xiyou_word_kv
                      (key,country,base_category,category,word_type,words_json,count,
                       updated_at,expires_at)
                    VALUES (?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(key) DO UPDATE SET
                      words_json=excluded.words_json, count=excluded.count,
                      updated_at=excluded.updated_at, expires_at=excluded.expires_at,
                      category=excluded.category
                ''', (key, cc, base, full_cat, word_type,
                      json.dumps(uniq, ensure_ascii=False), len(uniq),
                      now.isoformat(), expires))
                saved[word_type] = {'key': key, 'count': len(uniq), 'expires_at': expires}
    return saved


def expiry_time(value):
    """Older databases used a local calendar date. New packages use an exact UTC instant."""
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except (ValueError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)


def purge_expired(conn, now=None):
    """Expire all three lists together, never deleting a concurrent fresh replacement."""
    now = now or datetime.now(timezone.utc)
    with conn:
        for row in conn.execute('SELECT DISTINCT category,expires_at FROM xiyou_word_kv').fetchall():
            if expiry_time(row[1]) <= now:
                conn.execute("""DELETE FROM xiyou_word_kv WHERE category=? AND EXISTS
                    (SELECT 1 FROM xiyou_word_kv WHERE category=? AND expires_at=?)""",
                    (row[0], row[0], row[1]))


def get_words(store, category: str, word_type: str, *,
              fresh_only: bool = False) -> list[str]:
    key = kv_key(category, word_type)
    try:
        with store.conn() as conn:
            ensure_kv_table(conn)
            purge_expired(conn)
            row = conn.execute(
                'SELECT words_json,expires_at FROM xiyou_word_kv WHERE key=?',
                (key,)).fetchone()
    except Exception:
        return []
    if row is None:
        return []
    # fresh_only remains accepted for compatibility; stale words are never served.
    if expiry_time(row['expires_at']) <= datetime.now(timezone.utc):
        return []
    try:
        data = json.loads(row['words_json'] or '[]')
        return [str(x) for x in data]
    except (json.JSONDecodeError, TypeError):
        return []


def kv_summary(store, category: str) -> dict | None:
    cc, base = parse_category(category)
    # A locked/unreadable DB must not be mistaken for a billable cache miss.
    with store.conn() as conn:
        ensure_kv_table(conn)
        rows = conn.execute('''
            SELECT word_type,count,updated_at,expires_at
            FROM xiyou_word_kv WHERE country=? AND base_category=?
        ''', (cc, base)).fetchall()
    if not rows:
        return None
    counts = {t: 0 for t in WORD_TYPES}
    updated, expires = [], []
    for r in rows:
        counts[r['word_type']] = r['count']
        if r['updated_at']:
            updated.append(r['updated_at'])
        if r['expires_at']:
            expires.append(r['expires_at'])
    from math import ceil
    last_d = max(updated, default=None)
    exp_d = min(map(expiry_time, expires), default=None)
    seconds = (exp_d - datetime.now(timezone.utc)).total_seconds() if exp_d else 0
    days_left = ceil(seconds / 86400)
    status = 'active' if seconds > 0 else 'expired'
    return {
        'exists': True,
        'keyword_count': counts['keyword'],
        'longtail_count': counts['longtail'],
        'attribute_count': counts['attribute'],
        'last_sync': last_d,
        'expires_at': exp_d.isoformat() if exp_d else None,
        'days_left': days_left,
        'status': status,
        'needs_sync': status != 'active',
    }


def _stable_id(norm: str) -> int:
    # Negative deterministic id so KV rows never collide with real keyword ids.
    return -(zlib.crc32(norm.encode('utf-8')) % 2_000_000_000) - 1


def kv_bank_rows(store, category: str) -> list[dict]:
    """KV words as v150-compatible bank rows.

    keyword -> role 'traffic' (highlight keyword pool, preferred tier);
    longtail -> 'longtail'; attribute -> 'attribute'.
    """
    role_map = {
        'keyword': ('traffic', '西柚关键词'),
        'longtail': ('longtail', '西柚长尾'),
        'attribute': ('attribute', '西柚属性'),
    }
    rows: list[dict] = []
    cc, base = parse_category(category)
    with store.conn() as conn:
        ensure_kv_table(conn)
        purge_expired(conn)
        package = dict(conn.execute(
            'SELECT word_type,words_json FROM xiyou_word_kv WHERE country=? AND base_category=?',
            (cc, base)).fetchall())
    for wtype, (role, sub) in role_map.items():
        for position, phrase in enumerate(json.loads(package.get(wtype, '[]')), 1):
            norm = normalized(phrase)
            # Derive tags on read, including for unexpired KV packages from older hosts.
            tags = {}
            if (cc, base) == ('DE', '男士运动鞋'):
                # Filter older packages as well. Never import a brand fragment.
                from .de_search import parse_query
                if not parse_query(phrase):
                    continue
                tags['xiyou_position'] = position
            if (cc, base) == ('UK', '裤子'):
                heads = set(norm.split()) & {'leggings', 'trousers', 'tights', 'joggers'}
                tags['xiyou_subcategory'] = next(iter(heads)) if len(heads) == 1 else 'general'
                tags['xiyou_position'] = position
            rows.append({
                **tags,
                'id': _stable_id(norm or phrase),
                'phrase': phrase,
                'norm': norm,
                'kind': role,
                'role': role,
                'major': 'attribute' if wtype == 'attribute' else role,
                'subcategory': sub,
                'sources': [SYSTEM_SOURCE],
                'xiyou_system': True,
                'priority': SYSTEM_PRIORITY,
                'volume': 0,
            })
    return rows


def fetch_category_kv(store, category: str, *, url: str | None = None,
                      seeds=None, page_size: int = 50, sleep_s: float = 0.3,
                      verbose: bool = True) -> dict:
    """Live-fetch one country+category package and store ONLY the lightweight
    KV word lists (keyword/longtail/attribute) with a 30-day TTL.

    No snapshot/keyword-metric tables are written. One MCP call per seed page.
    """
    import time
    cc, base = parse_category(category)
    if cc not in COUNTRIES:
        raise ValueError(f'暂不支持的西柚站点：{cc}')
    url = url or xk.env_mcp_url()
    if not url:
        try:
            url = store.setting('xiyou_mcp_url', '') if hasattr(store, 'setting') else ''
        except Exception:
            url = ''
    if not url:
        raise ValueError('缺少西柚 MCP URL：请在选词界面粘贴链接或设置 xiyou_mcp_url')

    from .xiyou_catalog import SEEDS, bucket
    major_seeds = SEEDS[cc].get(base)
    seeds = list(seeds or major_seeds or COUNTRIES[cc]['seeds'])
    best: dict[str, dict] = {}
    cost = 0.0
    filtered: dict[str, int] = {}
    for seed in seeds:
        seed = str(seed).strip()
        if not seed:
            continue
        try:
            payload = xk.fetch_related(
                url, seed, country=cc, page_size=page_size,
                intent_summary=f'实时获取{COUNTRIES[cc]["zh"]}{base}关键词/长尾/属性',
                user_task='建立软件可按键调用的轻量西柚系统词库KV')
            if isinstance(payload, dict):
                xk.check_credits({k: v for k, v in payload.items() if k != 'data'})
            if not isinstance(payload, dict) or payload.get('success') is False or payload.get('error') or not (
                    isinstance(payload.get('data'), dict) and isinstance(payload['data'].get('list'), list)):
                xk.check_credits(payload)
                raise ValueError('invalid response')
        except xk.CreditsExhausted:
            raise
        except Exception as exc:
            xk.check_credits(exc)
            raise RuntimeError('西柚找词失败，请检查主机 MCP 链接与网络') from None
        cost += float(payload.get('cost_credits') or 0)
        for it in ((payload.get('data') or {}).get('list') or []):
            phrase = str(it.get('searchTerm') or '').strip()
            if not phrase:
                continue
            if major_seeds:
                kind = bucket(phrase, cc, base)
                ok, why = bool(kind), 'category'
            else:
                ok, why = kv_accepted(phrase, cc)
                kind = classify_word(phrase, cc)
            if not ok:
                k = why.split(':', 1)[0]
                filtered[k] = filtered.get(k, 0) + 1
                continue
            info = it.get('searchTermInfo') or {}
            rank = (info.get('abaReport') or {}).get('searchFrequencyRank')
            rank_i = int(rank) if isinstance(rank, (int, float)) else 10 ** 9
            norm = normalized(phrase)
            prev = best.get(norm)
            if prev is None or rank_i < prev['rank']:
                best[norm] = {'phrase': phrase, 'rank': rank_i, 'kind': kind}
        if seed != seeds[-1]:
            time.sleep(sleep_s)

    buckets = {t: [] for t in WORD_TYPES}
    for item in sorted(best.values(), key=lambda x: x['rank']):
        buckets[item['kind']].append(item['phrase'])

    if not best:
        raise ValueError('西柚未返回可用词，请检查类目和站点')
    if base == '裤子' and not (buckets['keyword'] or buckets['longtail']):
        raise ValueError('西柚仅返回了属性，没有可用的裤装关键词或长尾，未写入缓存。')
    saved = save_buckets(store, category, buckets)

    summary = kv_status(store, category)
    summary.update({'cost_credits': round(cost, 2), 'filtered': filtered,
                    'seeds': len(seeds), 'unique_accepted': len(best),
                    'keys': {t: saved[t]['key'] for t in WORD_TYPES}})
    return summary


def reclean_category_kv(store, category: str) -> dict:
    """Re-apply current hygiene/classification to stored KV words without any
    network cost (rules tightened after a fetch). Preserves TTL by refreshing
    the same 30-day window from today."""
    cc, _ = parse_category(category)
    pool: list[str] = []
    for wtype in WORD_TYPES:
        pool.extend(get_words(store, category, wtype))
    buckets = {t: [] for t in WORD_TYPES}
    seen = set()
    dropped = 0
    for phrase in _dedupe_keep_order(pool):
        norm = normalized(phrase)
        if norm in seen:
            continue
        seen.add(norm)
        ok, _ = kv_accepted(phrase, cc)
        if not ok:
            dropped += 1
            continue
        buckets[classify_word(phrase, cc)].append(phrase)
    for wtype, words in buckets.items():
        set_words(store, category, wtype, words)
    st = kv_status(store, category)
    st['dropped'] = dropped
    return st


def kv_status(store, category: str) -> dict:
    summary = kv_summary(store, category)
    if summary is not None:
        return summary
    # Fall back to the legacy batch/snapshot status.
    legacy = batch_status(store, category)
    legacy.setdefault('keyword_count', 0)
    return legacy


def system_bank_rows(store, category: str) -> list[dict]:
    """Preferred software-facing source: lightweight KV. Falls back to the
    legacy curated placements when a category has no KV package yet."""
    kv = kv_bank_rows(store, category)
    if kv:
        return kv
    rows = xk.xiyou_bank_rows(store, category)
    return boost_rows(rows)


def _local_filter(country: str, phrase: str) -> tuple[bool, str]:
    """Coarse local-language hygiene. Mirrors xiyou_keywords.source_filter but
    recognises DE/FR/IT garment nouns, audiences and attribute phrases."""
    p = ' '.join(str(phrase or '').split()).strip().lower()
    if not p or len(p) < 8 or len(p) > 80:
        return False, 'length'
    if xk._CJK_RE.search(p) or xk._NON_WORD_RE.search(p):
        return False, 'symbol'
    toks = xk._tokens(p)
    if len(toks) < 2 or len(toks) > 14:
        return False, 'word_count'
    if any(b in p for b in xk.BRAND_PHRASES):
        return False, 'brand'
    bad = (toks & xk.EXCLUDE_TOKENS) | (toks & _LOCAL_EXCLUDE.get(country, set()))
    if bad:
        return False, 'opposing_or_audience:' + ','.join(sorted(bad))
    if all(xk._BARE_SIZE_RE.match(t) for t in toks
           if t not in {'women', 'woman', 'damen', 'femme', 'donna'}):
        return False, 'bare_size'

    bottoms = xk.BOTTOM_TOKENS | _LOCAL_BOTTOM.get(country, set())
    has_bottom = bool(toks & bottoms)
    hints = _LOCAL_ATTR_HINTS.get(country, ())
    attr_hit = any(h in p for h in hints) or bool(toks & xk.ATTRIBUTE_HINTS)
    attr_like = len(toks) <= 6 and attr_hit
    if not (has_bottom or attr_like):
        return False, 'not_bottoms_or_attribute'
    return True, 'bottom' if has_bottom else 'attribute_phrase'


def _local_role(country: str, phrase: str) -> tuple[str, str]:
    p = str(phrase or '').lower()
    toks = xk._tokens(p)
    bottoms = xk.BOTTOM_TOKENS | _LOCAL_BOTTOM.get(country, set())
    hints = _LOCAL_ATTR_HINTS.get(country, ())
    attr_hit = any(h in p for h in hints) or bool(toks & xk.ATTRIBUTE_HINTS)
    if not (toks & bottoms) and len(toks) <= 6 and attr_hit:
        return 'attribute', '西柚属性'
    return 'longtail', '西柚长尾'


def sync_category(store, category: str, *, url: str | None = None,
                  page_size: int = 50, sleep_s: float = 0.4,
                  verbose: bool = True) -> dict:
    """Fetch one country+category seed package, curate, record TTL and export.

    Network cost is one MCP call per seed. Raises if no MCP URL is configured.
    """
    cc, base = parse_category(category)
    if cc not in COUNTRIES:
        raise ValueError(f'暂不支持的西柚站点：{cc}')
    seeds = COUNTRIES[cc]['seeds']

    def filter_fn(phrase):
        if cc == DEFAULT_COUNTRY:
            return xk.source_filter(phrase)
        return _local_filter(cc, phrase)

    def role_fn(phrase):
        if cc == DEFAULT_COUNTRY:
            return xk.map_role(phrase)
        return _local_role(cc, phrase)

    stats = xk.sync_seeds(
        store, seeds=seeds, category=category, url=url,
        page_size=page_size, sleep_s=sleep_s, verbose=verbose,
        country=cc, filter_fn=filter_fn, role_fn=role_fn,
        intent_summary=f'拉取{COUNTRIES[cc]["zh"]}{base}西柚长尾/属性系统词库',
        user_task='按国家+类目同步西柚系统词库并刷新30天有效期')

    # Count curated rows actually present for this category.
    lt = at = 0
    try:
        with store.conn() as conn:
            ensure_batch_table(conn)
            lt = conn.execute('''
                SELECT COUNT(DISTINCT k.id) FROM keywords k
                JOIN keyword_placements p ON p.keyword_id=k.id
                WHERE p.category=? AND k.sources LIKE '%xiyou%'
                  AND p.major='longtail' ''', (category,)).fetchone()[0]
            at = conn.execute('''
                SELECT COUNT(DISTINCT k.id) FROM keywords k
                JOIN keyword_placements p ON p.keyword_id=k.id
                WHERE p.category=? AND k.sources LIKE '%xiyou%'
                  AND p.major='attribute' ''', (category,)).fetchone()[0]
    except Exception:
        pass

    status = mark_synced(
        store, category, longtail_count=lt, attribute_count=at,
        credits=float(stats.get('cost_credits') or 0),
        message=f"accepted={stats.get('accepted', 0)} filtered={json.dumps(stats.get('filtered', {}), ensure_ascii=False)}")
    status['sync_stats'] = stats
    try:
        path = export_drive_workbook(store, category)
        status['workbook'] = path
    except Exception as exc:  # drive export must not fail the DB sync
        status['workbook_error'] = str(exc)[:200]
    return status


def export_drive_workbook(store, category: str, root: str = DRIVE_ROOT) -> str:
    """Write <root>/<CC>/<CC><base>_西柚词表.xlsx with 长尾词/属性词 sheets."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    cc, base = parse_category(category)
    rows = system_bank_rows(store, category)
    snap: dict[str, dict] = {}
    try:
        with store.conn() as conn:
            for r in conn.execute('''SELECT normalized, zh, match_type, aba_rank,
                       weekly_volume, conversion, cpc, difficulty, MAX(fetched_at) fetched
                       FROM xiyou_keyword_snapshots WHERE country=?
                       GROUP BY normalized''', (cc,)):
                snap[r['normalized']] = dict(r)
    except Exception:
        pass

    headers = ['关键词', '中文译文', '国家', '类目', '词类', '匹配类型',
               '周搜索量', 'ABA排名', 'CPC', '转化率', '竞争度',
               '抓取日期', '到期日期', '来源']
    lt_rows, at_rows = [], []
    for r in rows:
        phrase = r.get('phrase', '')
        norm = r.get('norm') or normalized(phrase)
        s = snap.get(norm, {})
        fetched = str(s.get('fetched') or '')[:10]
        expires = ''
        fd = _parse_date(fetched)
        if fd:
            expires = (fd + timedelta(days=TTL_DAYS)).isoformat()
        is_attr = (r.get('kind') == 'attribute'
                   or '属性' in str(r.get('subcategory') or '')
                   or (cc != DEFAULT_COUNTRY and _local_role(cc, phrase)[0] == 'attribute'))
        item = [phrase, s.get('zh', ''), cc, category,
                '属性词' if is_attr else '长尾词', s.get('match_type', ''),
                s.get('weekly_volume'), s.get('aba_rank'), s.get('cpc'),
                s.get('conversion'), s.get('difficulty'), fetched, expires,
                '西柚洞察']
        (at_rows if is_attr else lt_rows).append(item)

    d = os.path.join(root, cc)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f'{cc}{base}_西柚词表.xlsx')
    wb = Workbook()
    ws1 = wb.active; ws1.title = '长尾词'
    ws2 = wb.create_sheet('属性词')
    fill = PatternFill('solid', fgColor='FFE9F1FB')
    for ws, data in ((ws1, lt_rows), (ws2, at_rows)):
        ws.append(headers)
        for c in ws[1]:
            c.font = Font(bold=True, name='微软雅黑', size=10); c.fill = fill
            c.alignment = Alignment(vertical='center')
        for item in data:
            ws.append(item)
        ws.freeze_panes = 'A2'
        for i, w in enumerate([46, 20, 7, 18, 9, 11, 10, 9, 7, 8, 9, 12, 12, 12], 1):
            ws.column_dimensions[chr(64 + i)].width = w
    wb.save(path)

    st = batch_status(store, category)
    with open(os.path.join(d, '_同步状态.json'), 'w', encoding='utf-8') as f:
        json.dump({**{k: st[k] for k in
                      ('country', 'base_category', 'category', 'status',
                       'last_sync', 'expires_at', 'days_left', 'ttl_days',
                       'longtail_count', 'attribute_count', 'needs_sync')},
                   'source': SYSTEM_SOURCE, 'workbook': path},
                  f, ensure_ascii=False, indent=2)
    return path
