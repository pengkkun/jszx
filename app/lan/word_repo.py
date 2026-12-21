"""Word-bank repository seam for local and future LAN-HTTP access.

The rest of the application currently uses :mod:`app.xiyou_system` directly on
the host SQLite database. These classes give the LAN server and future remote
clients one stable read contract:

    categories() -> list[dict]
    status(category) -> dict
    words(category, word_type) -> list[str]
    bank_rows(category) -> list[dict]   # v150-compatible rows

Only the host process should write (Xiyou refresh / TTL). LAN clients are
read-only until the authenticated refresh job is implemented in the final
phase.
"""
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


class HttpWordRepository(WordRepository):
    """LAN client. Mirrors :class:`LocalWordRepository` over the JSON API.

    Write/refresh is intentionally not callable yet; it is reserved for the
    final authenticated job phase.
    """

    def __init__(self, base_url: str, token: str = '', timeout: float = 10.0):
        self.base_url = str(base_url).rstrip('/')
        self.token = token or ''
        self.timeout = timeout

    def _get(self, path: str, params: dict | None = None):
        query = urllib.parse.urlencode({k: v for k, v in (params or {}).items()
                                        if v is not None and v != ''})
        url = self.base_url + path + (('?' + query) if query else '')
        headers = {'Accept': 'application/json'}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        req = urllib.request.Request(url, headers=headers, method='GET')
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise PermissionError('局域网词库访问令牌无效或缺失 (401)') from e
            raise RuntimeError(f'词库服务返回 HTTP {e.code}') from e
        except urllib.error.URLError as e:
            raise ConnectionError(f'无法连接词库服务 {self.base_url}: {e.reason}') from e
        if not payload.get('ok'):
            raise RuntimeError(payload.get('error') or '词库服务返回失败')
        return payload.get('data')

    def categories(self) -> list[dict]:
        return self._get('/api/v1/categories') or []

    def status(self, category: str) -> dict:
        return self._get('/api/v1/status', {'category': category}) or {}

    def words(self, category: str, word_type: str = 'keyword') -> list[str]:
        data = self._get('/api/v1/words',
                         {'category': category, 'type': word_type}) or {}
        return data.get('words') or []

    def bank_rows(self, category: str) -> list[dict]:
        data = self._get('/api/v1/bank', {'category': category}) or {}
        return data.get('rows') or []

    def refresh(self, category: str):
        """Reserved: trigger a host-side Xiyou refresh. Final phase only."""
        raise NotImplementedError(
            '局域网在线刷新尚未开放；当前请在主机软件内点“立即找词”。')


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
