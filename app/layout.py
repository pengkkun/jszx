"""Reusable Amazon listing-layout recognition.

Never bind to a particular category's column letters. Detect readable captions and
Amazon's stable machine identifiers separately, and skip technical/sample rows.
"""
from __future__ import annotations
import json
import re
import unicodedata
from pathlib import Path

DEFAULT_ALIASES = {
    'sku':['sku','seller_sku','seller-sku','item_sku','merchant_sku','contribution_sku','卖家sku','商品sku','商家sku','主sku','主体sku','主商品sku','seller sku','sku du vendeur','sku del vendedor','sku del venditore','händler-sku','verkäufer-sku','artikelnummer'],
    'parent_sku':['parent sku','parent_sku','parent-sku','child_parent_sku_relationship','父sku','父体sku','父商品sku','übergeordnete sku','parent-sku','sku parent','sku padre'],
    'parentage':['parentage level','parentage_level','parentage','父子关系','父子商品'],
    'generic_keywords':['generic keywords','generic_keyword','generic_keywords','search terms','search_terms','后台搜索词','后台埋词'],
    'item_highlight':['item highlight','item_highlight','商品亮点','标题亮点','产品亮点','商品标题亮点','产品标题亮点','listing highlight','product highlight','article highlight','item highlights','artikelhighlight','artikel-highlight','artikel-highlights','produkt-highlight','produkthighlight','points forts de l’article','point fort de l’article','point fort du produit','points forts du produit','aspectos destacados del producto','aspecto destacado del artículo','caratteristica principale del prodotto','caratteristiche principali del prodotto','商品ハイライト','商品亮點'],
    'name':['item name','item_name','product name','product_name','product title','title','商品名称','产品名称','商品标题','产品标题','标题','artikelname','produktname','produkttitel','artikeltitel','nom de l’article','nom du produit','titre du produit','nombre del producto','nombre del artículo','título del producto','nome del prodotto','nome articolo','商品名'],
    'brand':['brand name','brand_name','brand','品牌'],
    'category':['product type','product_type','item type name','item_type_name','feed product type','类目','分类'],
    'description':['product description','product_description','description','商品描述','产品描述'],
    'source_url':['product url','product_url','商品链接','产品链接','商品网址','产品网址','商品url','product link','url'],
    'images':['main image url','main_product_image_locator','main_image_url','图片链接','主图'],
    'color':['colour name','color name','color_name','colour_name','colour','color','颜色'],
    'size':['size name','size_name','size','尺码','尺寸','欧码','产品尺寸cm'],
    'material':['material type','material_type','material','面料','材质'],
    'pattern':['pattern type','pattern_type','pattern','图案'],
    'fit':['fit type','fit_type','fit','版型'],
    'style':['style','style name','style_name','风格'],
    'apparel_fabric_stretch':['apparel fabric stretch','apparel_fabric_stretch','面料弹力级别'],
    'fabric_stretchability':['fabric stretchability','fabric_stretchability','面料是否有弹力'],
    'gender':['target gender','target_gender','gender','性别'],
}
# Some exports use descriptions rather than the bullet_point identifiers.
BULLET_PREFIXES = ('bullet_point','bulletpoint','product_feature','key_product_feature','五点描述','卖点','要点')


def simplify(value):
    text=unicodedata.normalize('NFKD',str(value or '').strip().casefold())
    text=''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'[^\w]+','_',text,flags=re.UNICODE).strip('_')


def load_aliases(config_path=None):
    aliases={k:list(v) for k,v in DEFAULT_ALIASES.items()}
    if config_path:
        payload=json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
        if not isinstance(payload,dict): raise ValueError('映射配置应为 JSON 对象')
        custom=payload.get('字段别名',payload.get('aliases',{}))
        if not isinstance(custom,dict):raise ValueError('字段别名必须是对象')
        for field,extra in custom.items():
            if field not in aliases:continue
            if not isinstance(extra,list) or not all(isinstance(x,str) for x in extra):
                raise ValueError(f'字段 {field} 的别名必须是字符串数组')
            aliases[field]+=extra
    return aliases


def field_hit(label,aliases):
    s=simplify(label)
    if not s:return False
    for candidate in aliases:
        a=simplify(candidate)
        if s==a:return True
        # Amazon machine key, e.g. item_name[marketplace_id=...]#1.value
        if (s.startswith(a+'_marketplace_id_') or s.startswith(a+'_1_value') or
                s.startswith(a+'_language_tag_') or s.startswith(a+'_value')):
            return True
    return False


def is_machine(value):
    value=str(value or '').strip().casefold()
    return bool(('marketplace_id=' in value or 'language_tag=' in value or
                 re.search(r'#\d+\.(?:value|media_location)$',value) or value=='::record_action'))


def bullet_index(display, technical, fallback):
    display=simplify(display)
    technical=str(technical or '').strip().casefold()
    # Technical fields disambiguate five identically labeled "Bullet Point" columns.
    for v in (technical,display):
        if any(simplify(v).startswith(prefix) for prefix in BULLET_PREFIXES):
            m=re.search(r'#([1-9])\.',v) or re.search(r'(?:_|point)([1-9])$',simplify(v))
            if m:return int(m.group(1))
            return fallback
    return None


def recognize_layout(rows, sheet_name='', config_path=None, max_header_rows=20):
    """Take a list of rows and return field column indices (0-based). None if no SKU.

    Supports old one-row flat files and new two-row Amazon templates, including a
    sample-data row after the technical field row. Other sheets are not modified.
    """
    aliases=load_aliases(config_path)
    if not rows:return None
    best=None
    for header in range(min(max_header_rows,len(rows))):
        row=rows[header]
        # The technical row frequently follows a display row; the candidates
        # are scored independently to prefer the human readable row.
        technical=rows[header+1] if header+1<len(rows) else []
        tech_row=(header+1 if sum(is_machine(v) for v in technical)>=max(3,min(10,len(row)//7)) else None)
        cols={}
        for field,choices in aliases.items():
            matched=[idx for idx,v in enumerate(row) if field_hit(v,choices)]
            if not matched and field!='sku' and tech_row is not None:
                matched=[idx for idx,v in enumerate(technical) if field_hit(v,choices)]
            if field=='item_highlight' and len(matched)>1:
                exact=[i for i in matched if tech_row is not None and i<len(technical) and field_hit(technical[i],['item_highlight'])]
                matched=exact if len(exact)==1 else []
            if matched:cols[field]=matched[0]
        if 'sku' not in cols:continue
        tech_row=(header+1 if sum(is_machine(v) for v in technical)>=max(3,min(10,len(row)//7)) else None)
        bullet_cols={};seq=1
        for idx in range(max(len(row),len(technical) if tech_row is not None else 0)):
            label=row[idx] if idx<len(row) else ''
            machine=technical[idx] if tech_row is not None and idx<len(technical) else ''
            n=bullet_index(label,machine,seq)
            if n and n not in bullet_cols:
                bullet_cols[n]=idx;seq=max(seq,n+1)
        score=10+len(cols)*2+len(bullet_cols)*2+(5 if tech_row is not None else 0)
        # Prevent accidental recognition of instruction/definition sheets.
        score+=5 if str(sheet_name).casefold() in ('template','product','products','商品','商品表') else 0
        if best is None or score>best['score']:
            data=tech_row+1 if tech_row is not None else header+1
            example=[]
            # Published Amazon flat-file examples have a sample row with SKU ABC123.
            # Do not indiscriminately discard the first real SKU in other templates.
            if data<len(rows):
                sku=str(rows[data][cols['sku']] or '').strip() if cols['sku']<len(rows[data]) else ''
                if tech_row is not None and sku.upper() in ('ABC123','EXAMPLE-SKU','EXAMPLE_SKU','SAMPLE123'):
                    example.append(data+1);data+=1
            best={'sheet':sheet_name,'score':score,'header_row':header+1,
                  'machine_row':tech_row+1 if tech_row is not None else None,
                  'data_row':data+1,'example_rows':example,'columns':cols,
                  'bullet_columns':bullet_cols}
    return best


def summarize_layout(result):
    if not result:return '未识别到 SKU 数据表'
    def letter(col):
        s='';col+=1
        while col:col,r=divmod(col-1,26);s=chr(65+r)+s
        return s
    labels='、'.join(f'{key}={letter(col)}' for key,col in result['columns'].items())
    bullets='、'.join(f'{n}={letter(col)}' for n,col in sorted(result['bullet_columns'].items()))
    return (f"工作表: {result['sheet']}\n显示表头: 第 {result['header_row']} 行\n"
            f"内部表头: {result['machine_row'] or '无'}\n真实数据起始: 第 {result['data_row']} 行\n"
            f"示例行: {result['example_rows']}\n识别字段: {labels}\n亮点列: {bullets or '未识别'}")
