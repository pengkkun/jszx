"""Desktop settings and lifecycle of a single shared, KV-only word bank."""
import os
import sqlite3
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from .lan.server import create_server
from .lan.word_repo import HttpWordRepository, ManagedWordRepository
from .xiyou_system import merge_system_bank
from .xiyou_catalog import bank_category
from .xiyou_keywords import env_mcp_url
from . import wordbank_path


class BankSettings:
    def __init__(self, store):
        self.store = store
        self.path = wordbank_path.desktop_path(store)
        self.mode = store.setting('wordbank_mode', 'local')
        self.address = store.setting('wordbank_address', '')
        self.port = int(store.setting('wordbank_port', '8765'))
        self.server = self.thread = self.repo = None
        self.session = {}

    def secret(self, name):
        if name in self.session:
            return self.session[name]
        env = env_mcp_url() if name == 'XIYOU_MCP_URL' else os.getenv(name)
        if env:
            return env
        try:
            import keyring
            value = keyring.get_password('JSZXWordBank', name)
            if value:
                return value
        except Exception:
            pass
        if name == 'XIYOU_MCP_URL':
            return self.store.setting('xiyou_mcp_url', '')
        return ''

    def apply(self, mode, address, port, token='', url=''):
        if mode == 'client':
            target = urlsplit(address)
            if (target.scheme not in ('http', 'https') or not target.hostname or target.username is not None
                    or target.query or target.fragment or target.path.strip('/') or any(c.isspace() for c in address)):
                raise ValueError('请填写主机地址和端口，例如 http://192.168.1.10:8765')
        if mode != 'client' and url and (not url.startswith('https://') or not urlsplit(url).hostname):
            raise ValueError('请填写西柚提供的 HTTPS MCP 链接')
        if mode != 'local':
            key = token or self.secret('JSZX_LAN_TOKEN')
            if not key.isascii() or not key.isprintable() or len(key) < 16 or ' ' in key:
                raise ValueError('共享密钥至少 16 位，请使用无空格的英文、数字或符号')
        old = self.mode, self.address, self.port, self.session.copy()
        self.stop()
        self.mode, self.address, self.port = mode, address if mode == 'client' else self.address, port
        credentials = [('XIYOU_MCP_URL', url), ('JSZX_LAN_TOKEN', token)]
        self.session.update({k:v for k, v in credentials if v})
        try:
            self.start()
        except Exception:
            self.mode, self.address, self.port, self.session = old
            if self.mode == 'host':
                self.start()
            raise
        persistent = True
        for name, value in credentials:
            if not value:
                continue
            try:
                import keyring
                keyring.set_password('JSZXWordBank', name, value)
                if name == 'XIYOU_MCP_URL':
                    self.store.save_setting('xiyou_mcp_url', '')
            except Exception:
                persistent = False
        for key in ('mode', 'address', 'port'):
            self.store.save_setting('wordbank_' + key, getattr(self, key))
        return persistent

    def start(self):
        if self.repo is not None:
            return self.repo
        if self.mode == 'client':
            token = self.secret('JSZX_LAN_TOKEN')
            if not token:
                raise ValueError('请配置局域网共享密钥')
            self.repo = HttpWordRepository(self.address, token)
        else:
            try:
                if self.path == wordbank_path.e_bank():
                    wordbank_path.prepare_e_bank(self.path, Path(self.store.path).with_name('xiyou.db'))
                local = ManagedWordRepository(self.path, self.secret('XIYOU_MCP_URL'))
                if self.path == wordbank_path.e_bank() and self.store.setting('wordbank_drive') != 'E':
                    self.store.save_setting('wordbank_drive', 'E')
            except sqlite3.Error as exc:
                raise OSError(f'西柚数据库无法打开，请检查文件和写入权限。{self.path}') from exc
            if self.mode == 'host':
                token = self.secret('JSZX_LAN_TOKEN')
                if not token:
                    raise ValueError('需要重新配置共享密钥')
                self.server = create_server(local, '0.0.0.0', self.port, token)
                self.thread = Thread(target=self.server.serve_forever, daemon=True)
                self.thread.start()
            self.repo = local
        return self.repo

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
        self.server = self.thread = self.repo = None


def supplement(rows, repo, category, fallback):
    """One conditional fetch per batch, preserving the selected writing policy."""
    key = bank_category(category, fallback)
    status = repo.refresh(key)
    system = repo.bank_rows(key)
    if not system:
        raise ValueError('主机没有可用的西柚词条')
    for row in system:
        row['product_category'] = category
        row['normalized'] = row['norm']
        row['placements'] = [dict(category=category, major=row['role'],
                                  subcategory=row['subcategory'])]
    return merge_system_bank(rows, system), key, len(system), status
