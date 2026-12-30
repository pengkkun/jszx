"""SQLite and LAN clients for the Xiyou word bank."""
from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager

from .. import xiyou_system as xs


class WordRepository:
    """Stable interface implemented by local SQLite and HTTP clients."""

    def aba_board(self, category: str) -> dict:
        return {}

    def categories(self) -> list[dict]:
        raise NotImplementedError

    def status(self, category: str) -> dict:
        raise NotImplementedError

    def words(self, category: str, word_type: str = 'keyword') -> list[str]:
        raise NotImplementedError

    def bank_rows(self, category: str) -> list[dict]:
        raise NotImplementedError


class _ConnectionStore:
    """Minimal store adapter: xiyou_system read helpers only need ``conn()``."""

    def __init__(self, db_path: str):
        self.path = str(db_path)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=20)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA busy_timeout=20000')
        try:
            yield c
        finally:
            c.close()


class LocalWordRepository(WordRepository):
    """Read the authoritative Xiyou KV tables from a SQLite database file.

    ``db_path`` defaults to the active studio DB. It may later point at a
    dedicated shared ``wordbank.db`` without changing callers.
    """

    def __init__(self, db_path: str):
        self.db_path = str(db_path)
        self._store = _ConnectionStore(self.db_path)

    def categories(self) -> list[dict]:
        try:
            with self._store.conn() as c:
                xs.purge_expired(c)
                rows = c.execute('''
                    SELECT category, country, base_category,
                           SUM(count) AS total,
                           MAX(updated_at) AS updated_at,
                           MIN(expires_at) AS expires_at
                    FROM xiyou_word_kv
                    GROUP BY category, country, base_category
                    ORDER BY category
                ''').fetchall()
        except sqlite3.OperationalError:
            return []
        return [dict(r) for r in rows]

    def status(self, category: str) -> dict:
        return xs.kv_status(self._store, category)

    def words(self, category: str, word_type: str = 'keyword') -> list[str]:
        return xs.get_words(self._store, category, word_type)

    def bank_rows(self, category: str) -> list[dict]:
        return xs.kv_bank_rows(self._store, category)

    def aba_board(self, category):
        from .. import de_aba, de_expansion
        board = de_aba.load(self._store, category)
        if category == de_aba.CATEGORY:
            history = de_expansion.history(self._store)
            if history:
                board['history'] = history
        return board


class ManagedWordRepository(LocalWordRepository):
    """Only the host owns MCP access. A client can request a missing predefined package."""
    def import_de_history(self, response):
        from ..de_expansion import import_history
        return import_history(self._store, response)

    def de_competitors(self, mode, key):
        from ..de_competitors import fetch
        return fetch(self._mcp_url, mode, key)

    def related_de_terms(self, seed, fragments, cycle):
        from ..de_discovery import fetch
        return fetch(self._mcp_url, seed, fragments, cycle)

    def lookup_de_terms(self, terms):
        from ..de_traffic import query
        return query(self._mcp_url, terms, publication_lag=True)

    def refresh_aba(self):
        from ..de_aba import refresh
        return refresh(self._store, self._mcp_url)

    def __init__(self, db_path, mcp_url):
        from threading import Lock
        super().__init__(db_path)
        self._mcp_url = mcp_url
        self._lock = Lock()
        self._pending = {}
        with self._store.conn() as c:
            xs.ensure_kv_table(c)
            xs.purge_expired(c)

    def status(self, category):
        from ..xiyou_catalog import seeds_for
        seeds_for(category)
        with self._store.conn() as c:
            xs.purge_expired(c)
        return xs.kv_summary(self._store, category) or {'status': 'never_synced', 'needs_sync': True}

    def refresh(self, category):
        from concurrent.futures import Future
        from ..xiyou_catalog import seeds_for
        seeds = seeds_for(category)
        task = Future()
        with self._lock:
            pending = self._pending.setdefault(category, task)
        if pending is not task:
            return pending.result()
        try:
            status = self.status(category)
            if status['needs_sync'] or not self.bank_rows(category):
                if not self._mcp_url:
                    raise ValueError('主机尚未配置西柚 MCP 链接')
                status = xs.fetch_category_kv(self._store, category, url=self._mcp_url,
                                              seeds=seeds, verbose=False)
            task.set_result(status)
            return status
        except Exception as exc:
            task.set_exception(exc)
            raise
        finally:
            with self._lock:
                self._pending.pop(category, None)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A LAN secret is valid only on the host the operator selected.
        return None


class HttpWordRepository(WordRepository):
    """Use the configured host for reads and authenticated cache misses."""

    def __init__(self, base_url: str, token: str = '', timeout: float = 10.0):
        self.base_url = str(base_url).rstrip('/')
        self.token = token or ''
        self.timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect())

    def _request(self, path: str, params: dict | None = None, *, method='GET'):
        query = urllib.parse.urlencode({k: v for k, v in (params or {}).items()
                                        if v is not None and v != ''})
        url = self.base_url + path + (('?' + query) if query else '')
        headers = {'Accept': 'application/json'}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=self.timeout if method == 'GET' else 600) as resp:
                payload = json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 402:
                from ..xiyou_keywords import CreditsExhausted
                raise CreditsExhausted() from None
            if e.code == 401:
                raise PermissionError('局域网词库访问令牌无效或缺失 (401)') from e
            if e.code == 503:
                raise RuntimeError('主机未配置西柚 MCP 或找词失败，请检查主机配置与网络') from None
            raise RuntimeError(f'词库服务返回 HTTP {e.code}') from e
        except urllib.error.URLError as e:
            raise ConnectionError(f'无法连接词库服务 {self.base_url}: {e.reason}') from e
        if not payload.get('ok'):
            raise RuntimeError(payload.get('error') or '词库服务返回失败')
        return payload.get('data')

    def categories(self) -> list[dict]:
        return self._request('/api/v1/categories') or []

    def aba_board(self, category):
        return self._request('/api/v1/aba', {'category': category}) or {}

    def status(self, category: str) -> dict:
        return self._request('/api/v1/status', {'category': category}) or {}

    def words(self, category: str, word_type: str = 'keyword') -> list[str]:
        data = self._request('/api/v1/words',
                         {'category': category, 'type': word_type}) or {}
        return data.get('words') or []

    def bank_rows(self, category: str) -> list[dict]:
        data = self._request('/api/v1/bank', {'category': category}) or {}
        return data.get('rows') or []

    def refresh(self, category: str):
        status = self.status(category)
        if status.get('status') == 'active' and any(status.get(t + '_count') for t in xs.WORD_TYPES):
            return status
        return self._request('/api/v1/wordbank/refresh', {'category': category}, method='POST')


def default_db_path() -> str:
    """Resolve the host DB path without constructing the full Store schema."""
    import os
    from pathlib import Path
    base = os.getenv('LOCALAPPDATA') or str(Path.home() / '.local' / 'share')
    return os.getenv('JSZX_STUDIO_DB') or str(Path(base) / 'AmazonCopyStudio' / 'studio.db')


def build_standalone_wordbank(dest_path: str, src_path: str | None = None) -> dict:
    """Create a KV-only ``wordbank.db`` from the host studio DB.

    This is an *initialization/export* helper for deployments that want the LAN
    service to read a dedicated shared database instead of the full business
    DB. It copies only ``xiyou_word_kv`` (no products/settings). Until the
    final sync job exists, the default deployment should keep reading the
    live studio DB so refreshes are immediately visible; re-run this export
    only when deliberately switching to the standalone file.
    """
    import os
    src_path = src_path or default_db_path()
    dest_path = str(dest_path)
    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)

    src = _ConnectionStore(src_path)
    copied = 0
    dest = sqlite3.connect(dest_path)
    try:
        xs.ensure_kv_table(dest)
        try:
            with src.conn() as sc:
                cols = [r[1] for r in sc.execute(
                    'PRAGMA table_info(xiyou_word_kv)').fetchall()]
                if cols:
                    collist = ', '.join(cols)
                    rows = sc.execute(
                        f'SELECT {collist} FROM xiyou_word_kv').fetchall()
                    placeholders = ', '.join('?' for _ in cols)
                    dest.executemany(
                        f'INSERT OR REPLACE INTO xiyou_word_kv({collist}) '
                        f'VALUES ({placeholders})',
                        [tuple(r) for r in rows])
                    dest.commit()
                    copied = len(rows)
        except sqlite3.OperationalError:
            copied = 0
    finally:
        dest.close()
    return {'dest': dest_path, 'source': src_path, 'kv_rows': copied}
