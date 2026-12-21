"""Single global title character policy for every category.

The software's seller-defined standard, not a statement of live marketplace rules.
Generated title hard checks use this module; manual reviews retain their own
explicit override and unchanged original diagnostics.
"""
from functools import lru_cache
from pathlib import Path
import json

@lru_cache(maxsize=1)
def global_title_spec():
    path=Path(__file__).resolve().parent.parent/'config'/'rules'/'title_global.json'
    rule=json.loads(path.read_text(encoding='utf-8'))
    minimum=int(rule['title_min_chars']);maximum=int(rule['title_max_chars'])
    if not 1 <= minimum <= maximum <= 1000:
        raise ValueError('全品类标题字符范围配置无效')
    return rule

TITLE_MIN=int(global_title_spec()['title_min_chars'])
TITLE_MAX=int(global_title_spec()['title_max_chars'])
MOBILE_WINDOW=int(global_title_spec()['mobile_first_chars'])

def length_issues(title):
    n=len(str(title or ''))
    return ([f'错误：标题 {n} 字符，统一要求 {TITLE_MIN}–{TITLE_MAX}（含空格与标点）']
            if not TITLE_MIN<=n<=TITLE_MAX else [])
