"""Windows host storage for the dedicated Xiyou cache."""
import os
from pathlib import Path
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory

from .xiyou_system import DRIVE_ROOT


def e_bank():
    if os.name != 'nt':
        return None
    return Path(DRIVE_ROOT) / 'xiyou.db'


def fixed_disk(path):
    if os.name != 'nt':
        return False
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 3  # DRIVE_FIXED


def desktop_path(store):
    legacy = Path(store.path).with_name('xiyou.db')
    target = e_bank()
    if target is None or not os.getenv('LOCALAPPDATA'):
        return legacy
    if legacy.parent != Path(os.environ['LOCALAPPDATA']) / 'AmazonCopyStudio':
        return legacy  # Keep portable/test stores isolated.
    if store.setting('wordbank_drive') == 'E' or fixed_disk(target):
        return target
    return legacy


def prepare_e_bank(target, legacy):
    """Keep the original file. Publish a consistent SQLite snapshot only once."""
    if not fixed_disk(target):
        raise OSError('本机 E 盘不可用，请检查磁盘后重试。未切换到其他词库。')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return
    if any(Path(str(target) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
        raise OSError('E 盘有残留的西柚数据库日志，请先检查并恢复原库。')
    if not legacy.is_file() or legacy == target:
        return
    with TemporaryDirectory(dir=target.parent) as tmp:
        snapshot = Path(tmp) / 'xiyou.db'
        with closing(sqlite3.connect(legacy.as_uri() + '?mode=ro', uri=True)) as src:
            tables = {name for name, in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not tables:
                return
            if tables != {'xiyou_word_kv'}:
                raise ValueError('旧西柚库含有其他数据表，已停止自动迁移。')
            with closing(sqlite3.connect(snapshot)) as dst:
                src.backup(dst)
                if dst.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                    raise ValueError('旧西柚库完整性检查失败。')
        # Windows rename fails if another host has already created the file.
        try:
            snapshot.rename(target)
        except FileExistsError:
            pass
