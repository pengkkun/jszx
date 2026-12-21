"""v0.8.8 source-preserving role adapter for a future UK apparel keyword bank.

Receives already parsed rows; it does not silently reinterpret an old Excel
column as another role or create made-up SEO search volume.
"""
from __future__ import annotations
from collections import Counter
from .category_profiles_v088 import ROLE_ALIASES, VALID_ROLES
from .keywords import normalized

REQUIRED_COLUMNS = ('category_id', 'role', 'phrase', 'source_file',
                    'source_sheet', 'source_cell')


class KeywordBankError(ValueError):
    pass


def adapt_keyword_rows(rows, *, category_id: str, strict=True):
    """Return (role-pools, diagnostics). No rows from other categories are used.

    Exact source references are retained. Duplicate phrases are de-duplicated
    only within the same role and retain all original source references.
    """
    if not category_id:
        raise KeywordBankError('没有明确选择类目 ID')
    pools={role:[] for role in VALID_ROLES}
    rejected=[]
    combined={}
    for index,row in enumerate(rows or [],start=2):
        if not isinstance(row,dict):
            rejected.append({'row':index,'reason':'非结构化关键词记录'});continue
        if str(row.get('category_id','')).strip()!=category_id:
            rejected.append({'row':index,'reason':'词条不属于当前类目'});continue
        role=ROLE_ALIASES.get(str(row.get('role','')).strip().lower())
        phrase=' '.join(str(row.get('phrase') or '').split())
        source_file=str(row.get('source_file') or '').strip()
        source_sheet=str(row.get('source_sheet') or '').strip()
        source_cell=str(row.get('source_cell') or '').strip()
        if not role or role not in VALID_ROLES:
            rejected.append({'row':index,'reason':'关键词角色未声明或不合法'});continue
        if not phrase or len(phrase)>100 or not normalized(phrase):
            rejected.append({'row':index,'reason':'词条为空或超过长度限制'});continue
        if not source_file or not source_sheet or not source_cell:
            rejected.append({'row':index,'reason':'缺少词库原始来源位置'});continue
        source=f'{source_file}!{source_sheet}!{source_cell}'
        key=(role,normalized(phrase))
        if key not in combined:
            item={'phrase':phrase,'kind':role,'sources':[source],
                  'category_id':category_id,
                  'search_volume':row.get('search_volume') or None,
                  'source_note':str(row.get('note') or '').strip()}
            combined[key]=item;pools[role].append(item)
        elif source not in combined[key]['sources']:
            combined[key]['sources'].append(source)
    diag={'category_id':category_id,'input_count':len(rows or []),
          'accepted_count':sum(map(len,pools.values())),
          'roles':dict(Counter({k:len(v) for k,v in pools.items()})),
          'rejected_count':len(rejected),'rejected':rejected[:50]}
    if strict and diag['accepted_count']==0:
        raise KeywordBankError('当前类目没有任何角色与来源齐全的可用词条')
    return pools,diag


def readiness_issues(pools):
    """A diagnostic, not a fabricated minimum number of keywords."""
    issues=[]
    for role,label in [('core','核心商品词'),('attribute','属性词'),('longtail','精准长尾')]:
        if not pools.get(role):issues.append('缺少'+label)
    return issues
