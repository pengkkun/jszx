"""v0.10.23: preserve English terms and original Excel cells from both UK outerwear banks.

A header is evidence of the intended keyword role, NOT evidence that the product
has the described feature. The two original source files stay separate in SQLite.
Chinese translations, ASINs, demand figures and long backend-search strings are
not silently promoted to title terms. Existing product/keyword UI is unchanged.
"""
from __future__ import annotations
import re
import zipfile
from collections import Counter
from pathlib import Path
from .sleepwear_sources_v089 import _strings, _sheet_paths, _rows, _letters
from .keywords import make_keyword
from .catalog import major_for_kind

CATEGORY='UK女士外套'
NAME_TOKENS=('外套词表','马甲羽绒服外套词表','outerwear keywords')
FIXES=((re.compile(r'\bcolor\b',re.I),'Colour'),(re.compile(r'\bcolors\b',re.I),'Colours'),(re.compile(r'\bcausal\b',re.I),'Casual'),
       (re.compile(r'\boutwear\b',re.I),'Outerwear'),
       (re.compile(r'\bcallar\b',re.I),'Collar'),
       (re.compile(r'\bjacke\b',re.I),'Jacket'),
       (re.compile(r'\bgillet\b',re.I),'Gilet'),
       (re.compile(r'\bwomans\b',re.I),'Womens'))
EXCLUDE_TEXT=re.compile(r'(https?://|www\.|\bB0[A-Z0-9]{8}\b|\bASIN\b|\bSKU\b|\bkeyword\b|关键词|[\u3400-\u9fff]|[\[\]{}])',re.I)
ENGLISH=re.compile('[A-Za-z]{3}')
SHAPES=re.compile(r'\b(?:jacket|coat|gilet|waistcoat|bodywarmer|vest|cardigan|knitwear|sweater|jumper|parka|blazer|outerwear|puffer|fleece|trench|bomber|sherpa|teddy)s?\b',re.I)


def is_outerwear_keyword_file(path):
    filename=Path(path).name.lower()
    return Path(path).suffix.lower() in ('.xlsx','.xlsm') and any(x in filename for x in NAME_TOKENS)


def _header_columns(header_row):
    """Resolve multi-region keyword headers instead of assuming fixed Excel letters.

    Both documented UK outerwear layouts place an English column immediately
    before its Chinese translation. One layout has A/C core columns and E/O
    attribute columns; the edited layout has A core and C/M attribute columns.
    Moving or adding a whole English/translation column pair must not turn an
    attribute into a core keyword, or silently discard the other columns.
    """
    sections=[]
    for index,value in sorted((int(k),str(v or '').strip()) for k,v in (header_row or {}).items()):
        if not value:continue
        if value=='长尾词':
            role='longtail'
        elif value=='大词' or '核心词' in value or '关键词' in value:
            role='core'
        elif any(word in value for word in ('属性','版型','形容词','材质','风格','场景','功能','细节','袖型','领口','门襟')):
            role='attribute'
        else:
            continue
        sections.append((index,role))
    resolved={}
    for pos,(first,role) in enumerate(sections):
        stop=sections[pos+1][0] if pos+1<len(sections) else first+2
        # A category can span several English/translation pairs, e.g. A-D.
        for col in range(first,stop,2):resolved[col]=role
    return resolved


def _role(sheet,col,rownum,filename,header_columns=None):
    new='马甲羽绒服' in filename
    if not new:
        if sheet=='核心词属性词':
            # Prefer the actual table headings. Legacy position is only a
            # fallback for files where this header is absent entirely.
            if rownum<=1:return None
            if header_columns:return header_columns.get(col)
            return 'core' if col in (0,2) else ('attribute' if col in (4,6,8,10,12,14) else None)
        if sheet.startswith('长尾词'):return 'longtail' if col%3==0 else None
        if sheet.lower().startswith('top25w'):
            # A re-labelled Top25W long-tail sheet is still source-backed.
            return ('longtail' if '长尾' in sheet else 'hot') if col in (0,4) else None
        if sheet.startswith('卖家精灵'):
            if rownum<=2:return None
            return 'core' if col in (0,6,12,15) else ('traffic' if col in (3,9) else None)
        if sheet.startswith('西柚'):return 'hot' if col==0 and rownum>1 else None
        if sheet=='埋词':
            if rownum<=1:return None
            return 'longtail' if col==0 else ('core' if col==3 else ('traffic' if col in (5,11) else None))
        return None
    if sheet=='热搜词+挖掘关键词':return 'hot' if col in (2,4,7) and rownum>1 else None
    if sheet=='Sheet1':
        return 'core' if col in (1,3) and rownum>=3 else ('attribute' if col in (5,7,9,11) and rownum>=3 else None)
    if sheet=='核心关键词+属性':
        return 'core' if col in (1,3) and rownum>=3 else ('attribute' if col in (5,7,9,11,13,15) and rownum>=3 else None)
    if sheet.startswith('长尾词'):return 'longtail' if rownum>=1 else None
    if sheet=='卖家精灵反查':return 'hot' if col in (4,12) and rownum>=1 else None
    if sheet=='埋词':return 'traffic' if col in (1,3) and rownum>=8 else None
    return None


def _phrases(raw,role,*,index_unknown=False):
    text=' '.join(str(raw or '').split()).strip(' ,;|')
    if not text:return []
    parts=re.split('[,;|]+',text) if role=='traffic' else [text]
    result=[]
    for part in parts:
        term=' '.join(part.strip().split())
        if not 3<=len(term)<=105 or len(term.split())>15 or not ENGLISH.search(term):continue
        if EXCLUDE_TEXT.search(term) or re.fullmatch(r'[\d .%-]+',term):continue
        if re.search(r'[/\\&]',term):continue # Slash-grouped product alternatives are not real phrases
        for pattern,replacement in FIXES:term=pattern.sub(replacement,term)
        if role in ('core','longtail','hot') and not SHAPES.search(term):
            if not index_unknown:continue
            from .keyword_index import analyse
            parsed=analyse(term)
            if not (parsed['heads'] or parsed['candidate']):continue
        result.append(term)
    return result


def read_outerwear_bank(path,*,index_unknown=False):
    """Return row-per-role, preserving a cell reference for each Excel phrase."""
    if not is_outerwear_keyword_file(path):raise ValueError('不是已登记的英国女士外套词表')
    src=Path(path)
    gathered={}; stats=Counter()
    with zipfile.ZipFile(src) as archive:
        strings=_strings(archive)
        for sheet,sheetpath in _sheet_paths(archive):
            resolved_headers={}
            for rownum,row in _rows(archive,sheetpath,strings):
                if sheet=='核心词属性词' and rownum==1:
                    resolved_headers=_header_columns(row)
                for col,raw in row.items():
                    role=_role(sheet,col,rownum,src.name,resolved_headers)
                    if role is None:continue
                    for phrase in _phrases(raw,role,index_unknown=index_unknown):
                        source=f'{src.name}!{sheet}!{_letters(col)}{rownum}'
                        kw=make_keyword(phrase,source,declared=role)
                        kw.update(kind=role,major=major_for_kind(role),product_category=CATEGORY,
                            subcategory={'core':'核心商品词','attribute':'可核实属性','longtail':'精准长尾',
                                         'hot':'热搜参考词','traffic':'流量参考词'}.get(role,'其他参考'),
                            source_role=role,header_explicit_core=(role=='core'))
                        key=(kw['normalized'],role)
                        if key not in gathered:gathered[key]=kw
                        elif source not in gathered[key]['sources']:gathered[key]['sources'].append(source)
                        stats[role]+=1
    out=dict(stats)
    out.update(raw_hits=sum(stats.values()),distinct_by_role=len(gathered),
               source_name=src.name,writing_category=CATEGORY)
    return list(gathered.values()),out


def bank_from_catalogue(rows):
    """Rebuild source-specific word roles from actually selected Excel placements.

    The application's existing library taxonomy maps hot/traffic to the UI's
    ``other`` major. Their real source roles survive in the placement subtype.
    Never quietly discard hot/traffic, nor borrow a source cell from another
    keyword role for a phrase that appears in multiple sheets.
    """
    output={}
    for item in rows or []:
        phrase=' '.join(str(item.get('phrase') or '').split())
        if not phrase:continue
        for placement in item.get('source_file_placements') or []:
            if placement.get('clothing_major')!='外套':continue
            role=placement.get('role')
            if role=='other':
                sub=placement.get('subcategory') or ''
                if '热搜' in sub:role='hot'
                elif '流量' in sub:role='traffic'
                else:continue
            if role not in ('core','attribute','longtail','hot','traffic'):continue
            source=str(placement.get('source') or '')
            if not source:continue
            key=(phrase.casefold(),role)
            if key not in output:
                output[key]={'phrase':phrase,'role':role,'sources':[],
                             'library_ids':[],'source_file_placements':[]}
            row=output[key]
            if source not in row['sources']:row['sources'].append(source)
            if placement.get('library_id') not in row['library_ids']:
                row['library_ids'].append(placement.get('library_id'))
            row['source_file_placements'].append(placement)
    return list(output.values())
