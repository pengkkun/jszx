"""Read user-supplied UK winter-bottoms spreadsheets without rewriting the vendor XLSM.

Phase-1 research/audit only. Original titles, translations and hot-search terms
are keyword hints rather than product observations. This module does NOT activate
the category in the production writer.
"""
from __future__ import annotations
from collections import Counter,OrderedDict
from pathlib import Path
import csv
import json
import re
import zipfile
from .sleepwear_sources_v089 import _strings,_sheet_paths,_rows,_letters

WHITELIST = {
    'new': {
        '核心词属性词': ('core_attr', None),
        '长尾词': ('longtail', None),
        '卖家精灵11.3': ('market', {0:'core',2:'traffic',5:'core',8:'traffic',12:'core',15:'core',18:'core',20:'traffic'}),
        '西柚词': ('market', {0:'core',2:'traffic'}),
        'legging热搜词': ('hot', None),
    },
    'old': {
        '长尾词': ('longtail', None),
        '长尾2': ('longtail', {0:'longtail'}),
        '西柚 卖家精灵': ('hot', {0:'hot'}),
    },
}

def winter_source_role(ref):
    """Recover original source role for the two supported historical layouts."""
    m=re.fullmatch(r'(new|old):[^!]+!([^!]+)!([A-Z]+)([0-9]+)',str(ref or ''))
    if not m:return None
    period,sheet,letters,row=m.groups()
    if sheet not in WHITELIST[period]:return None
    col=0
    for ch in letters:col=col*26+ord(ch)-64
    col-=1
    mode,mapped=WHITELIST[period][sheet]
    if mapped is not None and col not in mapped:return None
    if mode=='core_attr':
        if int(row)==1:return None
        return 'core' if col==0 else 'attribute' if col in (4,6,8,10,12) else None
    if mode=='market':return mapped.get(col) if mapped else None
    return mode if mode in ('longtail','hot') else None

CATEGORY_MARKERS = {
    'tights': re.compile(r'\b(?:tights?|pantyhose|hosiery|stockings?)\b', re.I),
    'leggings': re.compile(r'\b(?:leggings?|jeggings?)\b', re.I),
    'trousers': re.compile(r'\b(?:trousers?|pants?|joggers?|sweatpants?)\b', re.I),
    'ski': re.compile(r'\b(?:ski(?:ing)?[ -]?(?:pants?|trousers?)|snow[ -]?(?:pants?|trousers?)|overtrousers?)\b', re.I),
    'jumpsuit': re.compile(r'\b(?:jumpsuits?|dungarees?|overalls?)\b', re.I),
    'sleepwear': re.compile(r'\b(?:pjs?|pyjamas?|pajamas?|nightwear)\b', re.I),
    'denim': re.compile(r'\bjeans?\b', re.I),
}
RISK_MARKERS = {
    'colour': r'\b(?:black|white|grey|gray|red|blue|green|pink|brown|beige|cream|navy|purple)\b',
    'size': r'\b(?:plus[ -]?size|petite|size\s*\d+|tall|[2-9]xl|xs|xxl)\b',
    'pack': r'\b(?:[2-9][ -]?(?:pack|pairs?)|multipack)\b',
    'material': r'\b(?:cotton|polyester|wool|silk|satin|corduroy|denim)\b',
    'functional': r'\b(?:waterproof|windproof|insulated|tummy[ -]?control|compression)\b',
    'theme': r'\b(?:christmas|xmas|halloween|valentine|england|football|world cup)\b',
}

def _looks_like_phrase(text, *, core_cell=False):
    txt=' '.join(str(text or '').split()).strip()
    if not 3<=len(txt)<=100 or len(txt.split())>15:return False
    if re.search(r'[\u3400-\u9fff]|https?://|www\.|\b(?:asin|amzn1|\$|https)\b',txt,re.I):return False
    if not re.search('[A-Za-z]{3}',txt):return False
    if txt.casefold() in {'keywords','keyword','core','hot words','traffic'}:return False
    if txt.casefold()=='leggings' and not core_cell:return False
    return True

def _normalize(txt):return re.sub(r'[^a-z0-9]+',' ',txt.casefold()).strip()

def read_keyword_references(path, *, period):
    """Return candidate phrases and source-cell trace from first/older UK books.

    Contains no evidence-based approval. Explicit bilingual field mappings avoid
    wrongly importing the Chinese translation underneath a `关键词` header.
    """
    selected=WHITELIST[period]; rows=[]; raw=0; counts=Counter()
    with zipfile.ZipFile(path) as z:
        strings=_strings(z)
        for sheet,sheetpath in _sheet_paths(z):
            if sheet not in selected:continue
            mode,mapped=selected[sheet]
            headers={}
            for rownum,row in _rows(z,sheetpath,strings):
                if mode=='core_attr' and rownum==1:
                    headers={col:{'大词':'core','核心词':'core','关键词':'core','长尾词':'longtail','属性词':'attribute'}.get(str(v).strip())
                             for col,v in row.items()}
                for col,value in row.items():
                    if mapped is not None and col not in mapped:continue
                    if mode=='core_attr':
                        if rownum==1:continue
                        if headers.get(col):role=headers[col]
                        elif col==0:role='core'
                        elif col in (4,6,8,10,12):role='attribute'
                        else:continue
                    elif mode=='longtail':role='longtail'
                    elif mode=='market':
                        if rownum==1 and col in (2,8,12,15,18,20):continue
                        role=mapped.get(col) if mapped else 'longtail'
                    elif mode=='hot':role='hot'
                    else:continue
                    if not _looks_like_phrase(value,core_cell=(mode=='core_attr' and role=='core')):continue
                    phrase=' '.join(str(value).split()).strip(' ,;|')
                    raw+=1;counts[role]+=1
                    tags=[t for t,r in CATEGORY_MARKERS.items() if r.search(phrase)]
                    risk=[t for t,p in RISK_MARKERS.items() if re.search(p,phrase,re.I)]
                    rows.append({'phrase':phrase,'role':role,'source':f'{period}:{Path(path).name}!{sheet}!{_letters(col)}{rownum}',
                                 'tags':tags,'conditional_risks':risk,'verified':False})
    return rows,{'raw_reference_rows':raw,'roles':dict(counts)}

def combine_references(new,old):
    merged=OrderedDict();counts=Counter()
    for row in new+old:
        key=_normalize(row['phrase'])
        if not key:continue
        if key in merged:
            old_row=merged[key]
            if row['source'] not in old_row['sources']:old_row['sources'].append(row['source'])
            if {'core':0,'attribute':1,'longtail':2,'hot':3,'traffic':4}[row['role']] < {'core':0,'attribute':1,'longtail':2,'hot':3,'traffic':4}[old_row['role']]:old_row['role']=row['role']
            old_row['tags']=sorted(set(old_row['tags']+row['tags']))
            old_row['conditional_risks']=sorted(set(old_row['conditional_risks']+row['conditional_risks']))
        else:merged[key]={'phrase':row['phrase'],'role':row['role'],'sources':[row['source']],
                       'tags':row['tags'],'conditional_risks':row['conditional_risks'],
                       'verified':False,'status':'reference_only_until_product_match'}
        counts[row['role']]+=1
    return list(merged.values()),{'distinct_candidates':len(merged),
            'distinct_roles':dict(Counter(x['role'] for x in merged.values())),
            'category_tags':dict(Counter(t for x in merged.values() for t in x['tags'])),
            'conditional_risks':dict(Counter(t for x in merged.values() for t in x['conditional_risks']))}

def read_parent_listing(path):
    """Return original-title/image-link pairs for every real Amazon PANTS parent.

    No network image fetching; images remain unverified links. Child source links
    are mapped to the parent, not confused with the template's demo row.
    """
    groups=OrderedDict()
    with zipfile.ZipFile(path) as z:
        strings=_strings(z)
        target=next((sp for name,sp in _sheet_paths(z) if name=='Template'),None)
        if not target:raise ValueError('没有找到商品Template工作表')
        rows=_rows(z,target,strings)
        header=None
        for rn,row in rows:
            if rn==4:
                header={str(v).casefold():col for col,v in row.items()}
                continue
            if rn<=6 or not header:continue
            def cell(name):return str(row.get(header.get(name.casefold(),-1),'')).strip()
            sku=cell('SKU');product_type=cell('Product Type')
            if not sku or sku=='ABC123' or product_type!='PANTS':continue
            parent=cell('Parent SKU') or sku
            if cell('Parentage Level').casefold()=='parent':parent=sku
            fam=groups.setdefault(parent,{'parent_sku':parent,'skus':[], 'original_titles':[],
                     'image_urls':[], 'source_cells':[], 'product_type':'PANTS',
                     'visual_status':'仅保留图片链接，未读取实际像素'})
            fam['skus'].append(sku)
            title=cell('Item Name')
            if title and title not in fam['original_titles']:fam['original_titles'].append(title)
            url=cell('Main Image URL')
            if url.startswith(('https://','http://')) and url not in fam['image_urls']:fam['image_urls'].append(url)
            fam['source_cells'].append(f'Template!G{rn}')
    result=[]
    for fam in groups.values():
        raw=fam['original_titles'][0] if fam['original_titles'] else ''
        tags=[t for t,rx in CATEGORY_MARKERS.items() if rx.search(raw)]
        risks=[t for t,rx in RISK_MARKERS.items() if re.search(rx,raw,re.I)]
        fam.update({'title':raw,'n_skus':len(fam['skus']),'n_image_urls':len(fam['image_urls']),
            'first_image_url':fam['image_urls'][0] if fam['image_urls'] else '',
            'title_category_hints':tags,'title_conditional_claims':risks,
            'needs_product_visual_review':True})
        result.append(fam)
    return result

def export_audit_csv(parents,target):
    cols=['parent_sku','n_skus','product_type','title','first_image_url','n_image_urls',
         'title_category_hints','title_conditional_claims','visual_status']
    with open(target,'w',encoding='utf-8-sig',newline='') as file:
        w=csv.writer(file);w.writerow(cols)
        for p in parents:w.writerow([(' | '.join(p[k]) if isinstance(p[k],list) else p[k]) for k in cols])
    return target
