"""Fetch UK bottoms once and verify the cache via the desktop composition path."""
import argparse
from datetime import datetime
from getpass import getpass
import os
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit

from .lan.word_repo import ManagedWordRepository
from .shared_bank import supplement
from . import wordbank_path
from .xiyou_catalog import seeds_for
from .xiyou_keywords import env_mcp_url, CreditsExhausted

CATEGORY = 'UK裤子'


def local_url():
    url = env_mcp_url()
    if not url:
        try:
            import keyring
            url = keyring.get_password('JSZXWordBank', 'XIYOU_MCP_URL')
        except Exception:
            pass
    if not url and sys.stdin.isatty():
        url = getpass('请输入西柚 HTTPS MCP 完整链接（隐藏输入，本次使用），回车跳过：').strip()
    if not url:
        raise ValueError('尚未获取词条。请配置西柚 MCP 后重新运行。')
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None:
        raise ValueError('请使用西柚提供的 HTTPS MCP 链接。')
    return url


def sync_uk(path, get_url=local_url):
    repo = ManagedWordRepository(path, '')
    status = repo.status(CATEGORY)
    if status['needs_sync'] or not repo.bank_rows(CATEGORY):
        print(f'UK 裤子暂无有效数据，将查询西柚 {len(seeds_for(CATEGORY))} 页，可能消耗额度。', flush=True)
        status = ManagedWordRepository(path, get_url()).refresh(CATEGORY)
    else:
        print('复用有效的 UK 裤子缓存，本次未联网。')

    # Reopen without a URL, so verifying the batch merge cannot incur another charge.
    rows, key, count, saved = supplement([], ManagedWordRepository(path, ''), 'UK女士保暖裤', 'en_GB')
    expected = sum(saved[k + '_count'] for k in ('keyword', 'longtail', 'attribute'))
    if (key != CATEGORY or count != expected or not rows
            or not any(row['role'] in ('traffic', 'longtail') for row in rows)):
        raise ValueError('回读检查失败，未找到可用于标题或亮点的裤装词。')
    print(f"回读成功。关键词 {saved['keyword_count']} 条，长尾 {saved['longtail_count']} 条，"
          f"属性 {saved['attribute_count']} 条，合并去重后 {len(rows)} 条。")
    print('有效至', datetime.fromisoformat(saved['expires_at']).astimezone().isoformat(timespec='seconds'))
    if 'seeds' in status:
        print('西柚查询页数', status['seeds'])
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='指定独立数据库文件，默认使用 Windows 本机 E 盘')
    args = parser.parse_args(argv)
    try:
        target = args.output
        if target is None:
            target = wordbank_path.e_bank()
            if not target or not os.getenv('LOCALAPPDATA'):
                raise OSError('默认安装需要 Windows 本机 E 盘。')
            legacy = Path(os.environ['LOCALAPPDATA']) / 'AmazonCopyStudio' / 'xiyou.db'
            wordbank_path.prepare_e_bank(target, legacy)
        else:
            if target.name.lower() != 'xiyou.db':
                raise ValueError('请指定名为 xiyou.db 的独立词库文件。')
            target.parent.mkdir(parents=True, exist_ok=True)
        print('西柚数据库', target)
        sync_uk(target)
        return 0
    except (KeyboardInterrupt, EOFError):
        print('操作已取消。')
    except CreditsExhausted as exc:
        print(exc)
    except (OSError, sqlite3.Error):
        print('无法读写数据库。请检查本机 E 盘、目录权限和原数据库，确认已关闭软件。')
    except (RuntimeError, ValueError) as exc:
        print(exc)
    return 1


if __name__ == '__main__':
    sys.exit(main())
