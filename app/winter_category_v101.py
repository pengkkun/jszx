"""UK winter bottoms: one catalogue, three explicitly selected product policies.

Import labels are maintained in the existing keyword library, not a new UI tab.
Legacy title strings/market trends are retrieval hints, not product facts.
"""
from __future__ import annotations
from pathlib import Path
import re
from .winter_bottoms_sources_v100 import read_keyword_references, CATEGORY_MARKERS
from .keywords import make_keyword
from .catalog import major_for_kind
from .category_profiles_v088 import load_profile

CATEGORIES = {
    'UK女士保暖长裤': 'uk_womens_thermal_trousers',
    'UK女士紧身裤': 'uk_womens_leggings',
    'UK女士连裤袜': 'uk_womens_tights',
}
TARGET_KINDS = {'uk_womens_thermal_trousers': 'thermal_trousers',
                'uk_womens_leggings': 'leggings', 'uk_womens_tights': 'tights'}


def profile_for_category(category, *, ready=True):
    profile_id=CATEGORIES.get(category)
    if not profile_id:
        raise ValueError('未知英国女士裤装词库品类：'+str(category))
    return load_profile(profile_id, require_ready=ready)


def is_winter_keyword_file(filepath):
    name=Path(filepath).name.casefold()
    return (('保暖裤' in name or 'thermal leggings' in name or 'winter bottoms' in name)
            and any(x in name for x in ('词表','词库','keyword','keywords')))


def _placements_for_phrase(item):
    tags=set(item.get('tags') or [])
    if 'jumpsuit' in tags or 'ski' in tags or 'denim' in tags or 'sleepwear' in tags:
        return []  # wrong garment identity; don't remove it to force a match
    if 'tights' in tags:
        if 'leggings' in tags or 'trousers' in tags:return []
        if re.search(r'(?i)\b(?:stockings?|socks?)\b',item['phrase']) and not re.search(r'(?i)\b(?:tights?|pantyhose)\b',item['phrase']):return []
        return ['UK女士连裤袜']
    if 'leggings' in tags:
        if 'trousers' in tags and re.search(r'(?i)\b(?:joggers?|loose|wide[ -]?leg)\b',item['phrase']):return []
        return ['UK女士紧身裤']
    if 'trousers' in tags:return ['UK女士保暖长裤']
    # Standalone attribute or theme words have no asserted garment noun.
    # Their suitability remains gated by photo evidence at title time.
    if item.get('role') in ('attribute','hot','traffic'):
        return list(CATEGORIES)
    return []


def import_winter_keywords(filepath):
    if not is_winter_keyword_file(filepath):return None,None
    period='old' if '旧' in Path(filepath).name or '8.14' in Path(filepath).name else 'new'
    source_rows,stats=read_keyword_references(filepath,period=period)
    collected=[];categories={k:0 for k in CATEGORIES}
    for item in source_rows:
        for category in _placements_for_phrase(item):
            role=item['role'];source=item['source']
            kw=make_keyword(item['phrase'],source,declared=role)
            kw['kind']=role
            kw['major']=major_for_kind(role)
            kw['product_category']=category
            kw['subcategory']={'core':'核心商品词','attribute':'可核实属性',
                'longtail':'精准长尾','hot':'热搜参考词',
                'traffic':'流量参考词'}.get(role,'其他')
            kw['source_role']=role
            kw['conditional_risks']=item.get('conditional_risks',[])
            collected.append(kw);categories[category]+=1
    stats.update(category_placements=categories,import_records=len(collected),
                 notice='词库只是候选；原词表的标题/热度不构成图片证据')
    if not collected:raise ValueError('裤装词表中未发现可归属到新类目的英文词条')
    return collected,stats


def bank_from_catalogue(rows,category):
    """Preserve each uploaded workbook's role subset through merged selection.

    Identical phrases may appear once as a core and once as a longtail when
    selected source files classify them differently. Keep both role rows;
    final title de-duplication prevents the same phrase being used twice.
    """
    from .winter_bottoms_sources_v100 import winter_source_role
    result={}
    allowed={'core','attribute','longtail','hot','traffic','other'}
    def role_of(p,field):
        return ('hot' if '热搜' in str(p.get('subcategory')) else 'traffic' if '流量' in str(p.get('subcategory')) else p.get(field))
    for entry in rows:
        matches=[p for p in entry.get('placements',[]) if p.get('category')==category]
        if not matches:continue
        phrase=' '.join(str(entry.get('phrase') or '').split())
        if not phrase:continue
        sources_by_role={}
        placements=entry.get('source_file_placements') or []
        if placements:
            for p in placements:
                src=p.get('source')
                # Historical source layout wins over old phrase-level role promotion.
                role=winter_source_role(src) or role_of(p,'role')
                if role in allowed and src:sources_by_role.setdefault(role,[]).append(src)
        else:
            roles={role_of(p,'major') for p in matches}
            for src in entry.get('sources') or []:
                actual=winter_source_role(src)
                for role in ([actual] if actual else roles):
                    if role in allowed:sources_by_role.setdefault(role,[]).append(src)
        for role,sources in sources_by_role.items():
            identity=(phrase.casefold(),role)
            rec=result.setdefault(identity,{'phrase':phrase,'role':role,'sources':[],
                'origin_kind':entry.get('kind',''),'library_ids':[],'library_names':[],
                'source_file_placements':[], 'subcategory':next((p.get('subcategory') for p in matches if p.get('major')==role),'')})
            for key,values in [('sources',sources),('library_ids',entry.get('library_ids') or []),('library_names',entry.get('library_names') or []),('source_file_placements',[p for p in placements if p.get('source') in sources])]:
                for value in values:
                    if value not in rec[key]:rec[key].append(value)
    return list(result.values())
