"""v0.10.2: real uploaded-workbook libraries, separate from product subtype hints.

The source workbook is the unit of ownership. A term may belong to many
uploaded libraries, but the file is NEVER expanded into virtual libraries.
Product categories select a writing policy, not an import-time word split.
"""
from __future__ import annotations
from collections import OrderedDict
from pathlib import Path
import hashlib
import re
from .keywords import make_keyword
from .winter_bottoms_sources_v100 import read_keyword_references
from .catalog import major_for_kind, subcategory_from_source

WINTER_CATEGORY='UK女士保暖裤'


def classify_library(name, *, major=None, minor=None):
    """Return (clothing major, subordinate catalogue group, writing category)."""
    n=Path(str(name)).name.casefold()
    if major is not None and minor is not None:
        big=str(major).strip() or '未分类'
        child=str(minor).strip() or '未细分'
    elif any(x in n for x in ('保暖裤','thermal leggings','winter bottoms')):
        big,child='裤子','保暖裤'
    elif '牛仔裤' in n or 'jeans' in n:
        big,child='裤子','牛仔裤'
    elif any(x in n for x in ('紧身裤','leggings','legging','连裤袜','tights')):
        big,child='裤子','保暖裤'
    elif any(x in n for x in ('睡衣','pyjama','pajama')):
        big,child='家居服','睡衣'
    elif any(x in n for x in ('卫衣','sweatshirt','hoodie')):
        big,child='卫衣','卫衣'
    elif any(x in n for x in ('外套','jacket','coat','马甲','gilet','blazer')):
        big,child='外套','外套'
    elif any(x in n for x in ('鞋','靴','shoes','boots','trainers','sneakers')):
        big,child='鞋子','鞋子'
    elif any(x in n for x in ('衬衫','shirt','tops','上衣','毛衣','针织衫','jumper','sweater','blouse')):
        big,child='上衣','上衣'
    else:
        big,child='未分类','待整理'
    if big=='鞋子' and child=='德国男士运动鞋':
        from .de_shoes import CATEGORY
        return big, child, CATEGORY
    if big=='裤子' and child=='保暖裤':target=WINTER_CATEGORY
    elif big=='家居服' and child=='睡衣':
        from .category_engine_v091 import PYJAMAS_CATEGORY
        target=PYJAMAS_CATEGORY
    elif big=='裤子' and child=='牛仔裤':target='UK女士牛仔裤'
    elif big=='卫衣':target='UK女士卫衣'
    elif big=='上衣':target='UK女士上衣'
    elif big=='外套':target='UK女士外套'
    else:target=f'{big}·{child}'
    # Do not route an explicitly labelled non-UK workbook to the UK cache.
    market = re.match(r'^(de|fr|it|us|德国|法国|意大利|美国)(?![a-z])', n)
    if market:
        code = {'德国':'DE','法国':'FR','意大利':'IT','美国':'US'}.get(market[1], market[1].upper())
        target = code + target.removeprefix('UK')
    return big,child,target


def workbook_key(path):
    p=Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def winter_workbook_rows(path):
    """Import ONE bank from ONE workbook; preserve all eligible keywords.

    Lexical tags are retained as reference metadata. Garment compatibility is
    assessed after the product photo is inspected, never by splitting a source
    workbook into leggings/tights/trousers at import time.
    """
    name=Path(path).name
    period='old' if '旧' in name or '8.14' in name else 'new'
    raw, stats=read_keyword_references(path,period=period)
    merged=OrderedDict()
    for item in raw:
        kw=make_keyword(item['phrase'],item['source'],declared=item['role'])
        role=item['role']
        if not kw['normalized']:continue
        key=(kw['normalized'],role)
        if key not in merged:
            kw.update(kind=role,major=major_for_kind(role),product_category=WINTER_CATEGORY,
                      subcategory={'core':'核心商品词','attribute':'属性词','longtail':'长尾词',
                                   'hot':'热搜词','traffic':'流量词'}.get(role,'其他'),
                      tags=item.get('tags') or [],conditional_risks=item.get('conditional_risks') or [])
            merged[key]=kw
        else:
            old=merged[key]
            if item['source'] not in old['sources']:old['sources'].append(item['source'])
            old['tags']=sorted(set(old.get('tags',[]))|set(item.get('tags',[])))
            old['conditional_risks']=sorted(set(old.get('conditional_risks',[]))|set(item.get('conditional_risks',[])))
    stats.update(imported_distinct_terms=len({k[0] for k in merged}),role_records=len(merged),virtual_category_splits=0,
                 bank_name=name,clothing_major='裤子',clothing_minor='保暖裤')
    return list(merged.values()),stats


def source_workbook(source):
    """Extract a saved workbook basename from historical provenance."""
    s=str(source or '')
    match=re.search(r'([^/\\!:]+?\.(?:xlsx|xlsm|csv|tsv|txt))(?=[! /\\:]|$)',s,re.I)
    return Path(match.group(1)).name.strip() if match else ''



def _rule_sheets(path):
    """A recognised filename can also belong to a new flat workbook."""
    from zipfile import ZipFile
    from .excel_io import RULE_COLUMNS, clean_header
    from .sleepwear_sources_v089 import _strings, _sheet_paths, _rows

    with ZipFile(path) as archive:
        sheets = list(_sheet_paths(archive))
        strings = _strings(archive)
        for _, sheet in sheets:
            _, first = next(_rows(archive, sheet, strings), (0, {}))
            if any(clean_header(v) in RULE_COLUMNS for v in first.values()):
                return len(sheets)
    return 0


def read_upload(path):
    """Keep specialised layouts, with a generic fallback for ordinary flat files."""
    from .excel_io import import_keywords
    from .category_engine_v091 import import_category_keywords, sleepwear_keyword_file
    from .outerwear_sources_v123 import is_outerwear_keyword_file, read_outerwear_bank
    from .winter_category_v101 import is_winter_keyword_file
    excel=Path(path).suffix.lower() in ('.xlsx','.xlsm')
    if (excel or Path(path).suffix.lower()=='.xls') and '男士运动鞋' in Path(path).name:
        from .de_shoe_bank import read_book
        shoes=read_book(path)
        if shoes:
            return shoes,False
    rows=None
    rules = 0
    if excel and (is_winter_keyword_file(path) or is_outerwear_keyword_file(path) or sleepwear_keyword_file(path)):
        rules = _rule_sheets(path)
        if rules == 1:
            return import_keywords(path), True
    if excel and is_winter_keyword_file(path):
        rows,_=winter_workbook_rows(path)
    elif is_outerwear_keyword_file(path):
        rows,_=read_outerwear_bank(path,index_unknown=True)
    elif excel:
        rows,_=import_category_keywords(path)
    if rows:
        if rules:
            # Keep specialist metadata in multi-sheet workbooks and also
            # honour dedicated user rule columns on any of their sheets.
            rows.extend(r for r in import_keywords(path) if r.get('subcategory') in ('禁用词','场景词'))
        return rows,False
    return import_keywords(path),excel
