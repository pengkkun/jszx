"""Explicit keyword bank and listing-language scope for each batch item."""
from .catalog import keyword_categories_for_product
from .title_cycle import category_locale,category_rows
from .category_engine_v091 import PYJAMAS_CATEGORY


def pick_category(product, categories):
    categories=list(dict.fromkeys(categories or []))
    if not categories:raise ValueError('未选择词库商品品类')
    if len(categories)==1:return categories[0]
    choices=keyword_categories_for_product(product,categories)
    if len(choices)==1:return choices[0]
    raise ValueError('商品 '+str(product.get('sku',''))+' 与所选多个品类无法唯一对应，请单选品类或分批生成')


def scope_product(product, keyword_rows, categories, fallback='en_GB', *, require_pair=True):
    category=pick_category(product,categories)
    if category=='UK女士牛仔裤':
        raise ValueError('牛仔裤目前只支持树形词库归档，尚未建立牛仔裤专属识图与标题策略；请勿用旧通用规则冒充已支持。')
    rows=category_rows(keyword_rows,category)
    # The explicitly selected writing category is the user's classification
    # decision. Marketplace Product Type / legacy ERP category is only a hint;
    # photo contradictions are handled by the category-specific review gate.
    if not rows:raise ValueError('品类“'+category+'”没有关键词数据，请先导入或分配词库')
    longtails=[x for x in rows if any(p.get('category')==category and p.get('major')=='longtail'
                 for p in x.get('placements',[])) or x.get('kind')=='longtail']
    if require_pair and category!=PYJAMAS_CATEGORY and len(longtails)<2:
        raise ValueError('品类“'+category+'”的可选长尾少于 2 条，不能强行混用其他品类词库')
    item=dict(product)
    item['attributes']=dict(product.get('attributes') or {})
    item['attributes']['site_locale']=category_locale(category,fallback)
    item['selected_keyword_category']=category
    item['category_selection_source']='user_selected_keyword_category'
    return item,rows
