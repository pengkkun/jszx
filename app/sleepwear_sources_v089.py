"""Read listing/keyword evidence directly from OOXML, without changing vendor templates.

Input file records are untrusted; no generated title is considered verified merely
because a seller-supplied listing contains a word. One parent = one subject.
"""
from __future__ import annotations
from collections import Counter
from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as ET
from .keyword_column_rules_v092 import core_columns, core_phrases

MAIN='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG='http://schemas.openxmlformats.org/package/2006/relationships'


def _column(ref):
    letters=re.match(r'[A-Z]+',ref)
    if not letters:return -1
    value=0
    for char in letters.group(): value=value*26+ord(char)-64
    return value-1


def _letters(index):
    output=''
    while index>=0:
        index,rest=divmod(index,26)
        output=chr(65+rest)+output
        index-=1
    return output


def _strings(book):
    if 'xl/sharedStrings.xml' not in book.namelist():return []
    ns='{'+MAIN+'}'
    root=ET.fromstring(book.read('xl/sharedStrings.xml'))
    return [''.join((t.text or '') for t in si.iter(ns+'t'))
            for si in root.findall(ns+'si')]


def _sheet_paths(book):
    wb=ET.fromstring(book.read('xl/workbook.xml'))
    rels=ET.fromstring(book.read('xl/_rels/workbook.xml.rels'))
    targets={r.attrib['Id']:r.attrib.get('Target','') for r in rels.findall('{'+PKG+'}Relationship')}
    for sheet in wb.findall('.//{'+MAIN+'}sheets/{'+MAIN+'}sheet'):
        rid=sheet.get('{'+REL+'}id')
        target=targets.get(rid,'')
        if not target:continue
        target=target.lstrip('/')
        if not target.startswith('xl/'): target='xl/'+target
        if target in book.namelist():yield sheet.get('name',''),target


def _rows(book,path,strings,*,preserve_cell_newlines=False):
    ns='{'+MAIN+'}'
    with book.open(path) as file:
        for _,element in ET.iterparse(file,events=('end',)):
            if element.tag != ns+'row':continue
            row={}
            for cell in element.findall(ns+'c'):
                col=_column(cell.get('r',''))
                if col<0:continue
                v=cell.find(ns+'v')
                if v is not None:
                    raw=v.text or ''
                    if cell.get('t')=='s' and raw.isdigit() and int(raw)<len(strings):raw=strings[int(raw)]
                else:
                    inline=cell.find(ns+'is')
                    if inline is None:continue
                    raw=''.join((t.text or '') for t in inline.iter(ns+'t'))
                if raw:row[col]=(str(raw).strip() if preserve_cell_newlines else ' '.join(str(raw).split()))
            index=int(element.get('r') or 0)
            element.clear()
            if row:yield index,row


def _header_id(row):
    for col,v in row.items():
        if v.casefold() in ('sku','seller sku','seller_sku','商品sku'):
            return col
    return None


def read_pyjama_subjects(filepath, *, include_records=False):
    """Return all grouped products with provenance and the main-photo URL.

    The same parent title is represented only once, despite many child SKUs.
    The first valid child image is representative but never presumed readable.
    """
    with zipfile.ZipFile(filepath) as book:
        strings=_strings(book)
        candidates=[]
        for sheet,path in _sheet_paths(book):
            if sheet.casefold() not in ('template','products','product','商品','商品表'):
                continue
            rows=_rows(book,path,strings)
            header=None
            for rownum,row in rows:
                if header is None:
                    if _header_id(row) is not None and ('Item Name' in row.values() or '商品标题' in row.values()):
                        header={re.sub(r'\s+',' ',value.casefold()).strip():col for col,value in row.items()}
                        start=rownum
                    continue
                def val(*names):
                    for n in names:
                        index=header.get(n.casefold())
                        if index is not None and row.get(index):return row[index]
                    return ''
                sku=val('SKU','Seller SKU')
                if not sku or sku.casefold() in ('abc123','sku'):continue
                kind=val('Parentage Level')
                category=val('Product Type')
                if category and category.upper() not in ('PAJAMAS','PYJAMAS','SLEEPWEAR'):
                    continue
                candidates.append({'sku':sku,'parent_sku':val('Parent SKU'),'parentage':kind,
                    'title':val('Item Name'),'product_type':category,'brand':val('Brand Name'),
                    'main_image':val('Main Image URL'),
                    'materials':val('Fabric Type','Material Composition','Material'),
                    'source_cell':f'{sheet}!{_letters(header.get("item name",6))}{rownum}',
                    'row':rownum})
    parents={}
    for row in candidates:
        parent=row['sku'] if row['parentage'].casefold()=='parent' else (row['parent_sku'] or row['sku'])
        family=parents.setdefault(parent,{'parent_sku':parent,'title':'','first_title':'','main_image':'',
                    'image_urls':[],'skus':[],'material_values':set(),'source_cells':[],
                    'image_sku':'','product_type':'PAJAMAS','brand':row['brand']})
        family['skus'].append(row['sku'])
        if row['materials']:family['material_values'].add(row['materials'])
        if row['title'] and not family['first_title']:family['first_title']=row['title']
        if row['parentage'].casefold()=='parent' and row['title']:family['title']=row['title']
        if row['main_image'] and row['main_image'].startswith(('https://','http://')):
            if row['main_image'] not in family['image_urls']:family['image_urls'].append(row['main_image'])
            if not family['main_image']:
                family['main_image']=row['main_image'];family['image_sku']=row['sku']
        family['source_cells'].append(row['source_cell'])
    output=[]
    counts=Counter(value for fam in parents.values() for value in fam['material_values'])
    for fam in parents.values():
        fam['title']=fam['title'] or fam['first_title']
        fam.pop('first_title',None)
        fam['material_values']=sorted(fam['material_values'])
        fam['n_skus']=len(fam['skus'])
        notes=[]
        raw=fam['title'].casefold()
        if not fam['main_image']:notes.append('主图链接缺失')
        if any(x in raw for x in ('silk','satin','cotton','fleece','polyester')):
            notes.append('标题含材质词：需与可信资料核对，图片不能证明成分')
        if '2 pack' in raw:notes.append('2 Pack可能被误用为两件套，须核对件数')
        if any(x in raw for x in ('plus size','size 18','size 16','elderly')):
            notes.append('尺寸/受众说法须确认覆盖所有变体')
        if any(x in raw for x in ('tracksuit','track suit','nightdress','nightie','robe','lingerie')):
            notes.append('标题可能混入其他商品类目')
        if any(counts[m]>5 for m in fam['material_values']):
            notes.append('面料字段在大量主体重复，先按不可靠模板字段处理')
        fam['audit_notes']=notes
        fam['image_status']='链接已对应SKU；图片视觉内容尚未核验'
        output.append(fam)
    if include_records:return output,candidates
    return output


_CORE={"pyjamas for women","womens pyjamas","ladies pyjamas","women's pyjamas",
       'womens pyjama set',"women's pyjama sets","womens pyjama sets",
       'pyjama sets for women','pjs for women','ladies pjs',
       'women pyjamas','women’s pyjamas','womens pajamas','pajamas for women',
       'nightwear for women','ladies nightwear',"women's nightwear"}
_EXCLUDE=re.compile(r'(?i)\b(?:nightdress(?:es)?|nightgown(?:s)?|nightie(?:s)?|negligees?|lingerie|robe(?:s)?|dressing\s+gown(?:s)?|bra(?:s)?|bodysuits?|bikini|babydoll|maternity|nursing|breastfeeding|hospital|crotchless|bridal|bridesmaid|mens|men\s+pjs|girls\s+pyjamas|boys\s+pyjamas)\b')
_RELATED=re.compile(r'(?i)\b(?:pyjamas?|pajamas?|pijamas?|pjs|nightwear|sleepwear|loungewear|lounge\s+wear|long\s+sleeve|floral|button(?:\s+up|\s+down)?|cotton|satin|silk|fleece|winter|christmas|check(?:ed)?|plaid|pockets?|trousers?|pants?|cosy|cozy|relaxed|soft|loose|two\s+piece|2\s+piece)\b')
_CONDITIONAL=re.compile(r'(?i)\b(?:silk|satin|cotton|fleece|thermal|polyester|wool|pure|100\s*%|plus\s+size|\b[2-9]xl\b|size\s+\d+|maternity|nursing|elderly|family|couples|2\s+pack|3\s+pack|gift|christmas|winter|summer|shorts?|short\s+sleeve|long\s+sleeve|button|pockets?|floral|check(?:ed)?|red|green|blue|pink|black|white)\b')


def build_pyjama_keyword_bank(filepath):
    """Read sleepwear terms with an explicit column-header role override.

    Core columns can contain complete multi-word expressions or multiple
    comma/semicolon/newline-separated phrases. The sleepwear exclusion filter
    still prevents keywords for nightdresses, lingerie etc entering pyjamas.
    """
    result={};omitted=Counter();sheets=Counter();raw_count=0
    known_core={re.sub(r'[^a-z0-9]+',' ',x.lower()).strip() for x in _CORE}
    with zipfile.ZipFile(filepath) as book:
        strings=_strings(book)
        for sheet,path in _sheet_paths(book):
            if sheet in ('埋词','卖家精灵反查'):
                # Keyword-stuffed advertising blocks / reverse ASIN findings are
                # references, not verified atomic product or keyword phrases.
                omitted['参考表不直接作为标题词']+=1
                continue
            items=list(_rows(book,path,strings,preserve_cell_newlines=True))
            marked=core_columns(items,max_header_rows=8)
            for rownum,row in items:
                for ci,value in row.items():
                    is_core_column=ci in marked and rownum>marked[ci]
                    if ci in marked and rownum<=marked[ci]:continue
                    adjacent=row.get(ci+1,'')
                    paired=bool(re.search('[\u4e00-\u9fff]',adjacent))
                    if not paired and ci not in (0,3,6,9,12,15,18,21,24,27,30,33) and not is_core_column:
                        continue
                    fragments=core_phrases(value) if is_core_column else [value]
                    for raw_fragment in fragments:
                        raw=' '.join(str(raw_fragment).split()).strip()
                        if not 3<=len(raw)<=105 or not re.search('[A-Za-z]',raw):continue
                        if re.search('[\u4e00-\u9fff]',raw) or 'http' in raw.lower():continue
                        phrase=re.sub(r'\s+',' ',raw).strip(' ,.;')
                        if not phrase or phrase.casefold() in ('keywords','keyword','pyjama','nightgown','pure cotton'):continue
                        if not _RELATED.search(phrase):
                            omitted['非睡衣相关词']+=1;continue
                        raw_count+=1
                        if _EXCLUDE.search(phrase):
                            omitted['跨品类或敏感目标词']+=1;continue
                        key=re.sub(r'[^a-z0-9]+',' ',phrase.casefold()).strip()
                        if not key:continue
                        role=('core' if is_core_column or key in known_core
                              else 'attribute' if len(phrase.split())<=2 and not re.search(r'(?i)pyjamas?|pajamas?|pjs',phrase)
                              else 'longtail' if '长尾' in sheet or '睡衣' in sheet
                              else 'hot' if '热搜' in sheet or '反查' in sheet else 'longtail')
                        source=f'{Path(filepath).name}!{sheet}!{_letters(ci)}{rownum}'
                        if key not in result:
                            result[key]={'phrase':phrase,'role':role,'sources':[source],
                              'conditional':bool(_CONDITIONAL.search(phrase)),
                              'kind':'reference' if role=='hot' else 'keyword',
                              'header_explicit_core':bool(is_core_column)}
                        else:
                            item=result[key]
                            if source not in item['sources']:item['sources'].append(source)
                            if is_core_column:
                                item['role']='core'
                                item['kind']='keyword'
                                item['header_explicit_core']=True
                        sheets[sheet]+=1
    return sorted(result.values(),key=lambda x:(x['role']!='core',x['conditional'],len(x['phrase']))),{
        'english_candidates':raw_count,'unique_relevant_terms':len(result),
        'by_role':dict(Counter(r['role'] for r in result.values())),
        'explicit_core_count':sum(bool(r.get('header_explicit_core')) for r in result.values()),
        'source_sheets':dict(sheets),'excluded':dict(omitted)}
