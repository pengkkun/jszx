"""Parent-only catalog presentation and hierarchical keyword taxonomy.

These are view helpers: child SKUs stay persisted for variation export.
"""
from pathlib import Path
import re

MAJOR_LABELS = {'longtail':'长尾词', 'core':'核心词', 'attribute':'属性词', 'other':'其他'}
MAJORS = ('longtail','core','attribute','other')
LEGACY_MAJOR = {
    'longtail':'longtail','long_tail':'longtail',
    'core':'core','keyword':'core',
    'attribute':'attribute','attr':'attribute',
    'hot':'other','traffic':'other','amazon_suggest':'other','other':'other'
}


def major_for_kind(kind):
    return LEGACY_MAJOR.get(str(kind or '').strip().lower(),'other')


def product_category_from_source(source):
    """Infer a *candidate* category from an explicit category-named keyword workbook.

    Generic exports do not magically imply a product class.
    """
    file_name = str(source or '').split(' / ')[0].split('!')[0]
    stem = Path(file_name).stem
    stem = re.sub(r'\s*\(\d+\)\s*$', '', stem)
    suffix = re.sub(r'(词表|关键词库|词库|长尾词表)$','',stem).strip(' _-')
    if suffix and suffix != stem and len(suffix)<=45:
        return suffix
    return '未分类'


def subcategory_from_source(kind, source, declared=''):
    source = str(source or '')
    declared = str(declared or '').strip()
    if major_for_kind(kind) == 'longtail': return '精准长尾'
    if major_for_kind(kind) == 'core': return '核心商品词'
    if major_for_kind(kind) == 'attribute':
        if '词根属性' in source:
            found=re.search(r'!([A-Z]+)\d+',source,re.I)
            if found:
                num=0
                for ch in found.group(1).upper():num=num*26+ord(ch)-64
                family=('核心商品词','材质','风格','功能','版型','场景','配饰')
                index=(num-1)//2
                if 0<=index<len(family):return family[index]
        groups=('材质','面料','风格','功能','版型','场景','配饰','颜色','尺码','图案','领型','袖型')
        return next((g for g in groups if g in declared), '通用属性')
    if '热搜' in source or kind=='hot': return '热搜词'
    if '下拉' in source or kind=='amazon_suggest': return '亚马逊下拉词'
    if '流量' in source or kind=='traffic': return '流量词'
    return declared or '未细分'


def parent_catalog(products, search=''):
    """One row per explicit family; do not discard or rewrite any child record."""
    from .families import family_groups, common_facts
    result=[]
    q=str(search or '').casefold().strip()
    for key,members in sorted(family_groups(products).items()):
        if q and not any(q in str(p.get(field,'')).casefold()
                         for p in members for field in ('sku','name','category','brand','original_title')):
            continue
        parent=next((p for p in members if p['sku']==key), None)
        facts=common_facts(members,key)
        anchor=parent or next((p for p in members if p.get('images')), members[0])
        category=(parent or {}).get('category') or next((p.get('category','') for p in members if p.get('category')), '')
        sources=list(dict.fromkeys(Path(p.get('source_file') or '').name for p in members if p.get('source_file')))
        result.append({
            'sku':key,
            'parent_exists':parent is not None,
            'sku_members':[p['sku'] for p in members],
            'original_title': (parent or {}).get('original_title') or (parent or {}).get('name') or anchor.get('original_title') or anchor.get('name',''),
            'category':category,
            'images':facts.get('images',[]) or anchor.get('images',[]),
            'image_candidates':facts.get('image_candidates',[]) or anchor.get('images',[]),
            'source':'；'.join(sources) if sources else ('网页链接' if any(p.get('source_url') for p in members) else '手动录入'),
            'variant_count':len(members)-int(parent is not None),
        })
    return result

# Conservative cross-language category terms used only when an Amazon machine
# product type such as SWEATSHIRT must be mapped to a named keyword bank.
PRODUCT_FAMILIES={
    '卫衣': ('sweatshirt','hoodie','hooded sweatshirt'),
    '毛衣': ('sweater','knitwear','pullover','strickpullover'),
    '睡衣': ('sleepwear','pyjama','pajama','nightwear'),
    '连衣裙': ('dress','dresses','kleid'),
    '打底裤': ('leggings','legging'),
    '衬衫': ('shirt','blouse','bluse'),
    '外套': ('jacket','coat','jacke'),
    '短裤': ('shorts','short'),
    '长裤': ('trousers','pants','jeans','hose'),
}


# Chinese name -> bank-name fragments, used only when the explicit ERP category
# field is empty. A unique match wins; ambiguous matches fall back to all banks.
_NAME_BANK_TERMS=[
    (('打底裤','保暖裤','瑜伽裤','紧身裤','睡裤','长裤','牛仔裤','休闲裤','裤'),
     ('裤',)),
    (('外套','夹克','大衣','风衣','棉服','棉袄','羽绒服','马甲','背心'),
     ('外套','马甲','夹克','大衣','风衣','羽绒')),
    (('睡衣','家居服','睡裙','睡袍'), ('睡衣','家居服')),
    (('卫衣','帽衫'), ('卫衣','帽衫')),
    (('毛衣','针织衫','开衫'), ('毛衣','针织','开衫')),
]


def _categories_by_name(text, available):
    text=str(text or '')
    matches=[]
    for keys,bank_keys in _NAME_BANK_TERMS:
        if any(k in text for k in keys):
            matches.extend(c for c in available if any(bk in c for bk in bank_keys))
    uniq=sorted(set(matches))
    return uniq if len(uniq)==1 else []


def keyword_categories_for_product(product, available_categories):
    """Prefer specific product bank only when its category can be resolved safely.

    Ambiguity (e.g. men's and women's category banks, no gender evidence)
    deliberately falls back to all banks for factual keyword-level screening.
    """
    available=[x for x in set(available_categories) if x and x!='未分类']
    if not available:return []
    raw_category=str(product.get('category') or '').strip().casefold()
    name_text=' '.join(str(product.get(k) or '') for k in ('name','original_title'))
    if not raw_category:
        return _categories_by_name(name_text, available)
    direct=[c for c in available if c.casefold()==raw_category]
    if direct:return direct
    locale=str((product.get('attributes') or {}).get('site_locale','')).lower()
    region={'en_gb':'uk','de_de':'de','en_us':'us'}.get(locale,'')
    type_matches=[]
    for candidate in available:
        lowered=candidate.casefold()
        if region and lowered.startswith(('uk','de','us')) and not lowered.startswith(region):
            continue
        for native,english in PRODUCT_FAMILIES.items():
            if native in candidate and any(x in raw_category for x in english):
                type_matches.append(candidate)
                break
    return sorted(set(type_matches)) if len(set(type_matches))==1 else []
