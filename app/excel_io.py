"""Flat-file imports and conservative Amazon template export.

The installed desktop app uses openpyxl to retain worksheet structure as well as possible.
Openpyxl cannot guarantee perfect fidelity for every vendor-specific Excel feature.
"""
import csv
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from .keywords import make_keyword
from .keyword_column_rules_v092 import core_header, core_columns, core_phrases
from .catalog import product_category_from_source, subcategory_from_source
from .layout import recognize_layout, summarize_layout, simplify
from .locales import detect_locale

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None

SKU_ALIASES = ('seller_sku','seller_sku#1','seller_sku_','item_sku','sku','merchant_sku','sku_卖家','卖家sku','商家sku','商品sku','sku编号','产品sku','卖家_sku')
COL = {
    'sku': SKU_ALIASES,
    'parent_sku': ('parent_sku','parentage_parent_sku','parent_sku_','父sku','父体sku','父商品sku'),
    'name': ('item_name','product_name','商品名称','产品名称','商品标题','产品标题','title','名称'),
    'brand': ('brand_name','brand','品牌'),
    'category': ('item_type_keyword','feed_product_type','product_type','category','类目','分类'),
    'description': ('product_description','description','产品描述','商品描述'),
    'source_url': ('product_url','url','link','商品链接','产品链接','链接'),
    'images': ('main_image_url','main_image','image_url','image_link','图片链接','主图','图片'),
}
ATTRS = {
    'color': ('color_name','color','颜色'),
    'size': ('size_name','size','尺码','尺寸'),
    'material': ('material_type','material','材质','面料'),
    'style': ('style_name','style','风格','款式'),
    'pattern': ('pattern_type','pattern','图案'),
    'fit': ('fit_type','fit','版型'),
    'gender': ('target_gender','gender','适用性别'),
    'item_type': ('item_type_name', 'item_type'),
}
TITLE_ALIASES = ('item_name','product_name','商品名称','产品名称','商品标题','title')
BULLET_RE = re.compile(r'^(?:bullet_point|bulletpoint|product_feature|key_product_feature|五点描述|卖点|要点)[_\s\-]*([1-9])$',re.I)
KEY_ALIASES = ('keyword','keywords','keyword_phrase','search_term','search_terms','query','关键词','搜索词','长尾词','下拉词','词组','phrase')
VOLUME_ALIASES = ('search_volume','monthly_search_volume','searches','volume','搜索量','月搜索量')
KIND_ALIASES = ('type','keyword_type','分类','类型','词性')


def clean_header(v):
    s=str(v or '').strip().lower().replace('\n',' ').replace('\r',' ')
    s=re.sub(r'[\s\-]+','_',s)
    s=re.sub(r'\s*\([^)]*\)','',s)
    return s


def string(v):
    if v is None: return ''
    if isinstance(v,float) and v.is_integer(): return str(int(v))
    return str(v).strip()


def read_rows(path):
    p=Path(path)
    if p.suffix.lower() in ('.xlsx','.xlsm','.xls'):
        if load_workbook is None: raise RuntimeError('需要安装 openpyxl')
        if p.suffix.lower()=='.xls':
            # Some ERP downloads (including 标题表1) are OOXML despite the .xls suffix.
            # Genuine BIFF .xls requires xlrd, not openpyxl.
            import zipfile
            if not zipfile.is_zipfile(p):
                try:import xlrd
                except ImportError:raise ValueError('旧式 .xls 文件需要 xlrd；请安装依赖或另存为 .xlsx')
                wb=xlrd.open_workbook(str(p),on_demand=True)
                try:
                    for ws in wb.sheets():yield ws.name,[tuple(ws.row_values(i)) for i in range(ws.nrows)]
                finally:wb.release_resources()
                return
            stream=p.open('rb')
            try:wb=load_workbook(stream,read_only=True,data_only=True,keep_links=False)
            except Exception:stream.close();raise
        else:
            stream=None
            wb=load_workbook(str(p),read_only=True,data_only=True,keep_links=False)
        try:
            for ws in wb.worksheets:
                yield ws.title, list(ws.iter_rows(values_only=True))
        finally:
            wb.close()
            if stream is not None:stream.close()
    elif p.suffix.lower() in ('.csv','.tsv','.txt'):
        payload=p.read_bytes()
        text=None
        for enc in ('utf-8-sig','utf-16','gb18030'):
            try: text=payload.decode(enc);break
            except UnicodeError: pass
        if text is None: raise ValueError('文件编码无法识别')
        if p.suffix.lower()=='.txt':
            rows=[(line,) for line in text.splitlines() if line.strip()]
        else:
            delim='\t' if p.suffix.lower()=='.tsv' else ','
            try:
                delim=csv.Sniffer().sniff(text[:6000],delimiters=',;\t').delimiter
            except csv.Error: pass
            rows=list(csv.reader(io.StringIO(text),delimiter=delim))
        yield p.name, rows
    else:
        raise ValueError('仅支持 xls、xlsx、xlsm、csv、tsv、txt。')


def header_match(rows,aliases, maxrows=30):
    best=(-1,None,{})
    flat_aliases={name:set(v) for name,v in aliases.items()}
    for idx,row in enumerate(rows[:maxrows]):
        hdr=[clean_header(x) for x in row]
        mapping={k:next((i for i,h in enumerate(hdr) if h in vals),None) for k,vals in flat_aliases.items()}
        score=sum(v is not None for v in mapping.values())
        if score>best[0]: best=(score,idx,mapping)
    return best


def _value(row, index):
    return string(row[index]) if index is not None and 0 <= index < len(row) else ''


def _image_columns(head, technical):
    """Find image locators by identifiers; do not assume category-specific letters."""
    # ERP title list: prefer direct S3 URLs, then proxy fallback, ignore thumbnail columns.
    erp=[]
    for i,value in enumerate(head):
        m=re.fullmatch(r'(?i)\s*(S3图片链接|代理链接)\s*(\d+)\s*',str(value or ''))
        if m:erp.append((0 if m[1].lower().startswith('s3') else 1,int(m[2]),i))
    if erp:return [i for _,__,i in sorted(erp)]
    result=[]
    for index,(label,key) in enumerate(zip(head,technical)):
        label=simplify(label);key=simplify(key)
        if (label.endswith('image_url') or 'product_image_locator' in key or
                label in ('main_image','主图url','其他图片链接')) and not ('offer_image' in key):
            result.append(index)
    return result[:12]


def _get_sheet_layout(rows, sheet='', config_path=None):
    head=rows[:min(24,len(rows))]
    return recognize_layout(head,sheet,config_path)


def inspect_template(path, config_path=None):
    """Preview mappings before running an import/export operation."""
    layouts=[]
    for sheet,rows in read_rows(path):
        layout=_get_sheet_layout(rows,sheet,config_path)
        if layout and ('name' in layout['columns'] or layout['bullet_columns']):
            layouts.append(layout)
    if not layouts: raise ValueError('未找到 SKU + 标题或亮点字段，需补充字段别名配置')
    return sorted(layouts,key=lambda x:x['score'],reverse=True)


def import_products(path, config_path=None):
    """Template-aware product import; no fixed sheet name, header row, or letters."""
    result={}; warnings=[]
    for sheet,rows in read_rows(path):
        layout=_get_sheet_layout(rows,sheet,config_path)
        if not layout or ('name' not in layout['columns'] and not layout['bullet_columns']):continue
        mp=layout['columns'];start=layout['data_row']-1
        head=rows[layout['header_row']-1]
        machine=rows[layout['machine_row']-1] if layout['machine_row'] else head
        image_cols=_image_columns(head,machine)
        site_locale=detect_locale(rows[0][:50] if rows else [])
        for row_number,row in enumerate(rows[start:],start+1):
            def get(field): return _value(row,mp.get(field))
            sku=get('sku')
            if not sku or sku.lower() in ('sku','seller-sku','seller_sku','seller sku'):continue
            if sku.startswith(('#','::')) or ('#1.' in sku and 'sku' in sku.casefold()):continue
            props={k:get(k) for k in ('color','size','material','style','pattern','fit','gender',
                                'apparel_fabric_stretch','fabric_stretchability') if get(k)}
            if get('parentage'):props['parentage']=get('parentage')
            props['site_locale']=site_locale
            if get('item_highlight'):props['原标题亮点']=get('item_highlight')
            if get('generic_keywords'):props['原后台埋词']=get('generic_keywords')
            for number,index in sorted(layout['bullet_columns'].items()):
                if _value(row,index):props[f'原亮点{number}']=_value(row,index)
            images=list(dict.fromkeys(x for x in [_value(row,i) for i in image_cols]+[get('images')]
                                     if x and urlparse(x).scheme.lower() in ('http','https')))
            # Preserve original SKU groups; no title-table data may become verified facts automatically.
            if any(re.fullmatch(r'(?i)\s*(?:S3图片链接|代理链接)\s*\d+\s*',str(v or '')) for v in head):
                props['title_sheet_import']='1'
                # Unlabelled German parent-title column immediately after the product name.
                # Keep as a local ranking hint, never a product or vision claim.
                col = mp.get('name')
                if (isinstance(col, int) and col + 1 < len(head) and not head[col + 1]
                        and 'Eltern' in row[:col]):
                    sample = _value(row, col + 1)
                    if re.search(r'(?i)\bherren\b', sample) and 30 <= len(sample) <= 100:
                        props['原德语标题'] = sample
            product={'sku':sku,'parent_sku':get('parent_sku'),'name':get('name'),
                     'original_title':get('name'),'brand':get('brand'),'category':get('category'),
                     'description':get('description'),'source_url':get('source_url'),
                     'attributes':props,'images':images,'source_file':str(path)}
            if sku in result:
                warnings.append(f'重复 SKU {sku}（工作表 {sheet} 第 {row_number} 行），采用后出现的记录')
            result[sku]=product
    if not result:raise ValueError('未找到可导入的商品记录，请检查表头或字段别名配置')
    return list(result.values()),warnings


def _is_english_phrase(value):
    text=string(value)
    if not text or len(text)>170 or len(text)<2:return False
    if not re.search('[a-zA-Z]',text):return False
    if re.search('[\u4e00-\u9fff]',text):return False
    if text.lower().startswith(('http://','https://','www.')):return False
    if re.fullmatch(r'(?i)b0[a-z0-9]{8}',text):return False  # ASIN not a keyword
    if re.fullmatch(r'[-\d\W]+',text):return False
    if re.search(r'(?i)^(?:关键词|keyword|排名|热度|search volume|核心关键词)$',text):return False
    return True


def _excel_col(index):
    s='';index+=1
    while index:index,remainder=divmod(index-1,26);s=chr(65+remainder)+s
    return s


RULE_COLUMNS = {'场景词':'scene','scene':'scene','occasions':'scene',
                '禁用词':'blocked','禁止词':'blocked','blocked_terms':'blocked','blocked_keywords':'blocked'}


def import_keywords(path):
    """Import all core-header columns plus existing legacy longtail/attribute grids.

    Any column headed with 关键词 / 核心词 (or an English keyword equivalent) is
    CORE, regardless of number of words. Comma/semicolon/newline-separated
    phrases are separate keywords; spaces within each phrase are preserved.
    Other column roles and the old keyword page/UI remain unchanged.
    """
    output=[]
    for sheet,rows in read_rows(path):
        if not rows:continue
        label=sheet.casefold()
        if label=='埋词':
            # These are full backend keyword-stuffing blocks, not an atomic
            # keyword list; do not mistake the top label "keywords" for safe
            # product facts. Normal dedicated keyword sheets are processed.
            continue
        source=f'{Path(path).name} / {sheet}'
        sparse=[(i,{j:value for j,value in enumerate(row) if string(value)})
                for i,row in enumerate(rows[:8],1)]
        marked=core_columns(sparse)
        # Simple parallel columns also occur without bilingual pairs.
        roles={col:'core' for col in marked}
        explicit={'大词':'core','属性词':'attribute','属性':'attribute','attribute':'attribute',
                  '场景':'scene',**RULE_COLUMNS,
                  'attributes':'attribute','长尾词':'longtail','longtail':'longtail',
                  'long_tail':'longtail','long_tail_keywords':'longtail'}
        for rownum,values in sparse:
            if rownum!=1 and rownum not in marked.values():continue
            for col,heading in values.items():
                role=explicit.get(clean_header(heading))
                if role and marked.get(col,rownum)==rownum:
                    marked[col]=rownum
                    roles[col]=role
        for col,header_row in marked.items():
            role=roles[col]
            # Column classification has priority, but compatible metadata such
            # as 'search volume' must not be silently discarded.
            headers=[string(v).strip().casefold().replace(' ','_') for v in rows[header_row-1]]
            volume_col=next((idx for idx,t in enumerate(headers)
               if t in VOLUME_ALIASES or t in ('search_volume','monthly_search_volume')),None)
            for rownum,row in enumerate(rows[header_row:],header_row+1):
                raw=_value(row,col)
                for phrase in core_phrases(raw):
                    if not _is_english_phrase(phrase) or core_header(phrase):continue
                    kw=make_keyword(phrase,f'{source}!{_excel_col(col)}{rownum}',
                                    _value(row,volume_col),declared=role)
                    kw['kind']=kw['major']={'scene':'attribute','blocked':'other'}.get(role,role)
                    kw['subcategory']={'core':'核心商品词','attribute':'可核实属性','longtail':'精准长尾',
                                       'scene':'场景词','blocked':'禁用词'}[role]
                    kw['product_category']=product_category_from_source(source)
                    kw['header_explicit_core']=(role=='core')
                    if kw['normalized']:output.append(kw)

        score,header,mp=header_match(rows,{'phrase':KEY_ALIASES,
                                          'volume':VOLUME_ALIASES,'kind':KIND_ALIASES},maxrows=15)
        # A classical flat table has one phrase column and optional metadata.
        # If bilingual groups exist to its right, process those too; the core
        # column is never reprocessed with a guessed longtail/other role.
        has_parallel_pairs=any(
            i>=2 and re.search('[A-Za-z]',string(row[i])) and
            i+1<len(row) and re.search(r'[\u4e00-\u9fff]',string(row[i+1]))
            for row in rows[:min(len(rows),12)] for i in range(2,max(2,len(row)-1))
        )
        if mp.get('phrase') is not None and score and '词根属性' not in label:
            if mp['phrase'] not in marked:
                for rownum,row in enumerate(rows[header+1:],header+2):
                    for phrase in core_phrases(_value(row,mp['phrase'])):
                        if not _is_english_phrase(phrase):continue
                        volume=_value(row,mp.get('volume'))
                        kind=_value(row,mp.get('kind'))
                        kw=make_keyword(phrase,f'{source}!{_excel_col(mp["phrase"])}{rownum}',volume,kind)
                        kw['product_category']=product_category_from_source(source)
                        kw['subcategory']=subcategory_from_source(kw['kind'],source,kind)
                        if kw['normalized']:output.append(kw)
            if not has_parallel_pairs:
                continue
        # Legacy multi-column bilingual grid; process all non-core columns.
        for rownum,row in enumerate(rows,1):
            for col,value in enumerate(row):
                if col in marked and rownum>=marked[col]:continue
                phrase=string(value)
                if not _is_english_phrase(phrase) or core_header(phrase):continue
                next_val=string(row[col+1]) if col+1<len(row) else ''
                if not re.search(r'[\u4e00-\u9fff]',next_val):
                    if col!=0 or '热搜' in label or '词根属性' in label:continue
                    if rownum==1 and phrase.lower() in ('keyword','keywords','search term'):continue
                declared=('attribute' if '词根属性' in label else 'longtail' if '长尾' in label else '')
                kw=make_keyword(phrase,f'{source}!{_excel_col(col)}{rownum}',declared=declared)
                if '词根属性' in label:
                    kw['kind']='core' if col==0 else 'attribute'
                    group_index=col//2
                    known_groups=('关键词','材质','风格','功能','版型','场景','配饰')
                    group=known_groups[group_index] if group_index<len(known_groups) else '其他'
                    if rows:
                        heading=string(rows[0][col]) if col<len(rows[0]) else ''
                        if heading in ('关键词','材质','面料','风格','功能','版型','场景','配饰','颜色','尺码','图案'):
                            group=heading
                    kw['subcategory']='核心商品词' if col==0 else group
                elif '长尾' in label:
                    kw['kind']='longtail';kw['subcategory']='精准长尾'
                elif '热搜' in label:
                    kw['kind']='hot';kw['subcategory']='热搜词'
                elif '流量' in label:
                    kw['kind']='traffic';kw['subcategory']='流量词'
                else:kw['subcategory']=subcategory_from_source(kw['kind'],source)
                kw['product_category']=product_category_from_source(source)
                if kw['normalized']:output.append(kw)
    if not output:raise ValueError('没有识别到关键词；请检查词库排版和语言')
    return output


def associate_images(products, image_paths):
    """Only unambiguous SKU filename matches are auto-associated."""
    mapping={p['sku']:[] for p in products}
    ambiguous=[]
    for f in image_paths:
        name=Path(f).stem.lower()
        matches=[]
        for sku in mapping:
            key=sku.lower()
            if name==key or re.search(r'(?<![a-z0-9])'+re.escape(key)+r'(?![a-z0-9])',name):
                matches.append(sku)
        if len(matches)==1: mapping[matches[0]].append(str(f))
        else: ambiguous.append(str(f))
    return mapping,ambiguous


def export_template(template_path, output_path, drafts, approved_only=True,
                    config_path=None, inherit_parent=False, copy_mode='bullet_points',
                    sync_variations=False, repair_bullets=False, repair_search_terms=False, clear_item_highlight=False):
    """Write generated copy into identified fields, preserving all other cells.

    copy_mode='long_title' updates ONLY item_name (G in sample); H/AG–AL remain unchanged unless independently requested.
    sync_variations=True applies one parent draft to every child SKU.
    """
    from .pair_contract import is_pair, errors as pair_errors
    source=Path(template_path);target=Path(output_path)
    if source.resolve()==target.resolve():
        raise ValueError('导出文件不能覆盖原始模板，请选择不同文件名')
    if source.suffix.lower() not in ('.xlsx','.xlsm'):
        raise ValueError('Excel 回填仅支持 .xlsx/.xlsm 格式')
    if source.suffix.lower()!=target.suffix.lower():
        raise ValueError('导出文件格式必须和原模板一致')
    if load_workbook is None:raise RuntimeError('需要安装 openpyxl')
    book=load_workbook(str(source),keep_vba=source.suffix.lower()=='.xlsm')
    draft_index={string(d.get('sku')):d for d in drafts if (d.get('approved') or not approved_only)}
    found=set();count=0;warnings=[];recognized=[];parent_reused=0; families=set();aux_written=0
    if copy_mode not in ('bullet_points','item_highlight','long_title'):
        raise ValueError('文案映射模式不支持')
    try:
        for ws in book.worksheets:
            head=[list(row) for row in ws.iter_rows(min_row=1,max_row=min(24,ws.max_row),values_only=True)]
            layout=recognize_layout(head,ws.title,config_path)
            if not layout:continue
            cols=layout['columns'];titles=cols.get('name');bullet_cols=layout['bullet_columns']
            highlight_col=cols.get('item_highlight') if copy_mode in ('item_highlight','long_title') else None
            generic_col=cols.get('generic_keywords')
            if titles is None and not (highlight_col is not None if copy_mode=='item_highlight' else (True if copy_mode=='long_title' else bullet_cols)):
                if ws.title.casefold() in ('template','product','products','商品','商品表'):
                    warnings.append(f'{ws.title}: 检测到 SKU，但无标题或亮点字段')
                continue
            if copy_mode=='item_highlight' and (titles is None or highlight_col is None):
                warnings.append(f'{ws.title}: 缺少标题或 Item Highlight 列，整表跳过以免只更新一列')
                continue
            if clear_item_highlight and copy_mode=='long_title' and highlight_col is None:
                warnings.append(f'{ws.title}: 未识别标题亮点列，保留所有原亮点（不按固定列清空）')
            recognized.append(layout)
            for rownum in range(layout['data_row'],ws.max_row+1):
                sku=string(ws.cell(rownum,cols['sku']+1).value)
                if not sku:continue
                parent=(string(ws.cell(rownum,cols['parent_sku']+1).value)
                        if cols.get('parent_sku') is not None else '')
                if sync_variations and parent:
                    draft=draft_index.get(parent) or draft_index.get(sku)
                    if draft and draft.get('sku')==parent:parent_reused+=1
                else:
                    draft=draft_index.get(sku)
                    if not draft and inherit_parent and parent:
                        draft=draft_index.get(parent)
                        if draft:parent_reused+=1
                if not draft:continue
                bullets=draft.get('bullets') or []
                assigned=draft.get('assigned') or {}
                if is_pair(assigned):
                    title = str(draft.get('title') or '').strip()
                    col = cols.get('item_highlight')
                    if titles is None or col is None:
                        warnings.append(f'{sku}: 短标题回填要求同时存在标题与 Item Highlight 列')
                        continue
                    problems = pair_errors(title, bullets, assigned)
                    problems.extend(x for x in draft.get('issues', []) if str(x).startswith('错误：'))
                    if problems:
                        warnings.append(f'{sku}: {problems[0]}')
                        continue
                    write_value(ws.cell(rownum, titles+1), title)
                    write_value(ws.cell(rownum, col+1), bullets[0].strip())
                elif copy_mode=='long_title':
                    title=str(draft.get('title') or '').strip()
                    from .sleepwear_v089 import manual_override_valid, validate_pyjamas_title, LEGACY_VERSIONS as PYJAMAS_VERSIONS
                    manual_approved=manual_override_valid(draft)
                    from .winter_bottoms_v101 import VERSIONS as WINTER_VERSIONS, validate_winter_title
                    is_winter=assigned.get('writer_rule_version') in WINTER_VERSIONS
                    from .outerwear_policy_v123 import VERSION as OUTERWEAR_VERSION
                    from .outerwear_v123 import validate_outerwear_title
                    is_outerwear=assigned.get('writer_rule_version') == OUTERWEAR_VERSION
                    is_pyjamas=assigned.get('writer_rule_version') in PYJAMAS_VERSIONS
                    if not title:
                        warnings.append(f'{sku}: 已存标题为空，拒绝回填')
                        continue
                    from .title_global_v093 import length_issues
                    if length_issues(title):
                        warnings.append(f'{sku}: 标题字符数不在全品类硬性180–195范围，拒绝导出')
                        continue
                    # The universal title contract is a hard export gate and
                    # cannot be bypassed by a manual override or category path.
                    from .universal_title_contract import validate_universal_title
                    universal_errors=validate_universal_title(title,assigned)
                    if universal_errors:
                        warnings.append(f'{sku}: 未通过全品类统一标题合同，拒绝导出：{universal_errors[0]}')
                        continue
                    # The closing core is a structural invariant for winter
                    # titles. Even a manual copy approval does not turn a
                    # trailing attribute into a valid terminal core.
                    if is_winter:
                        selected=assigned.get('selected_composition') or {}
                        cores=selected.get('cores') or []
                        terminal=str(cores[-1].get('phrase') or '').strip() if cores else ''
                        if not terminal or not title.casefold().endswith(terminal.casefold()):
                            warnings.append(f'{sku}: 裤装标题必须以真实核心商品词结尾；请使用v0.10.4重新生成后导出')
                            continue
                    # Images and exact clothing claims are hard facts. A
                    # manual editorial approval cannot validate a cheetah
                    # print if photos only show Christmas plant imagery.
                    # Check the complete v106 evidence/cycle contract before
                    # the historical manual-override/soft-diagnostics route.
                    if is_winter and any(str(x).startswith('错误：') for x in
                                         validate_winter_title(title,assigned)):
                        warnings.append(f'{sku}: 保暖裤标题缺少真实图片证据、核心词循环或结构不合规；拒绝导出')
                        continue
                    # Outerwear visual facts and slot origins are HARD rules;
                    # manual approval cannot bypass the independent audit.
                    if is_outerwear:
                        outerwear_errors=validate_outerwear_title(title,assigned)
                        if outerwear_errors:
                            warnings.append(f'{sku}: 外套标题未通过独立类目/词槽/事实审核，拒绝导出：{outerwear_errors[0]}')
                            continue
                    if manual_approved:
                        # Highest-priority, title-hash-bound human decision. Retain
                        # diagnostics as-is; old auto checks must not veto export.
                        # Template SKU mapping and title existence are still required.
                        pass
                    elif is_outerwear:
                        if any(str(x).startswith('错误：') for x in draft.get('issues',[])):
                            warnings.append(f'{sku}: 外套标题有未解决的生成诊断，拒绝导出')
                            continue
                    elif is_winter:
                        if any(str(x).startswith('错误：') for x in validate_winter_title(title,assigned)):
                            warnings.append(f'{sku}: 裤装标题不符合原词槽/图片证据/180–195字符审核，拒绝回填')
                            continue
                        if any(str(x).startswith('错误：') for x in draft.get('issues',[])):
                            warnings.append(f'{sku}: 裤装标题有未解决自动诊断，请先完成审核')
                            continue
                    elif is_pyjamas:
                        # UK sleepwear uses natural title rules, not the old 180–195
                        # sweatshirt-only rule or old model version whitelist.
                        if any(str(x).startswith('错误：') for x in
                               validate_pyjamas_title(title,assigned)):
                            warnings.append(f'{sku}: 未经人工确认且睡衣标题存在事实或品类冲突，拒绝回填')
                            continue
                        if any(str(x).startswith('错误：') for x in draft.get('issues',[])):
                            warnings.append(f'{sku}: 睡衣生成存在未解决的错误，请人工确认后再回填')
                            continue
                    else:
                        from .longtitle import TITLE_MIN,TITLE_MAX,validate_long_title
                        from .title_v073 import COPY_MODE_V073, VERSION_V087 as CURRENT_VERSION, VERSION_V086 as V086_VERSION, VERSION_V085 as V085_VERSION, VERSION_V084 as V073_VERSION, VERSION_V083 as V083_VERSION, VERSION_V082 as PREVIOUS_VERSION, VERSION_V081 as V081_VERSION
                        if (title!=' '.join(title.split()) or not TITLE_MIN<=len(title)<=TITLE_MAX or
                            assigned.get('copy_mode') != COPY_MODE_V073 or
                            assigned.get('writer_rule_version') not in (CURRENT_VERSION,V086_VERSION,V085_VERSION,V073_VERSION,V083_VERSION,PREVIOUS_VERSION,V081_VERSION,'v080_audience_trim_dynamic_core_brand_safe_completion')):
                            warnings.append(f'{sku}: 非新版 180–195 字符大标题或旧版文案，拒绝回填')
                            continue
                        if (not assigned.get('human_review',{}).get('approved') and
                            (not isinstance(assigned.get('semantic_review'),dict) or
                            assigned['semantic_review'].get('pass') is not True or
                            assigned['semantic_review'].get('problems') or
                            assigned['semantic_review'].get('unsupported_claims'))):
                            warnings.append(f'{sku}: 未通过新版AI英文标题语义审稿，禁止回填')
                            continue
                        if any(str(x).startswith('错误：') for x in draft.get('issues',[])):
                            warnings.append(f'{sku}: 有未解决错误，拒绝回填')
                            continue
                        locale=assigned.get('selected_site_locale','en_GB')
                        check=validate_long_title(
                            {'attributes':{'site_locale':locale},'images':['imported-parent-photo']},
                            title,assigned,
                            mobile_part=assigned.get('mobile_title'),
                            extension=assigned.get('extension'))
                        if any(p.startswith('错误：') for p in check):
                            warnings.append(f'{sku}: 已存标题未通过新版本长度、来源或去重校验，拒绝回填')
                            continue
                    if titles is None:
                        warnings.append(f'{sku}: 未找到标题字段，跳过')
                        continue
                    write_value(ws.cell(rownum,titles+1),title)
                    if clear_item_highlight and highlight_col is not None:
                        write_value(ws.cell(rownum,highlight_col+1),'')
                elif copy_mode=='item_highlight':
                    highlight=(draft.get('highlight') or (bullets[0] if bullets else '')).strip()
                    if not draft.get('title') or not highlight:
                        warnings.append(f'{sku}: 缺标题或标题亮点，跳过以避免半成品回填')
                        continue
                    write_value(ws.cell(rownum,titles+1),draft['title'])
                    write_value(ws.cell(rownum,highlight_col+1),highlight)
                else:
                    if titles is not None and draft.get('title'):
                        write_value(ws.cell(rownum,titles+1),draft['title'])
                    for number,col in sorted(bullet_cols.items()):
                        if len(bullets)>=number and bullets[number-1]:
                            write_value(ws.cell(rownum,col+1),bullets[number-1])
                if repair_bullets or repair_search_terms:
                    aux=(draft.get('assigned') or {}).get('auxiliary') or {}
                    if not aux.get('approved') or any(str(x).startswith('错误：') for x in aux.get('issues',[])):
                        warnings.append(f'{sku}: AG–AL 建议未单独审核通过，原数据保留')
                    else:
                        if repair_bullets:
                            if len(aux.get('bullet_points',[]))==5 and len(bullet_cols)==5:
                                for n,c in sorted(bullet_cols.items()):
                                    write_value(ws.cell(rownum,c+1),aux['bullet_points'][n-1])
                                aux_written+=1
                            else:warnings.append(f'{sku}: 五点字段不足，AG–AK 保留')
                        if repair_search_terms:
                            if generic_col is not None and aux.get('search_terms'):
                                write_value(ws.cell(rownum,generic_col+1),aux['search_terms']);aux_written+=1
                            else:warnings.append(f'{sku}: 未找到后台埋词字段或文案为空，AL 保留')
                found.add(sku);count+=1;families.add(parent or sku)
                if draft.get('sku'):found.add(draft['sku'])
        if not recognized:raise ValueError('未找到含 SKU + 标题列的模板工作表，请查看字段预览')
        missing=sorted(set(draft_index)-found)
        if missing:warnings.append(f'模板中未找到 {len(missing)} 个 SKU：'+', '.join(missing[:15]))
        if not count:raise ValueError('模板中未匹配到任何可回填 SKU；请核对 SKU 与审核状态。'+'；'.join(warnings[:3]))
        target.parent.mkdir(parents=True,exist_ok=True)
        book.save(str(target))
        return {'rows':count,'matched_skus':len(found),'unmatched_skus':missing,
                'parent_reused_rows':parent_reused,'families_written':len(families),'aux_field_writes':aux_written,'copy_mode':copy_mode,'layouts':recognized,
                'warnings':warnings,'path':str(target)}
    finally:book.close()


def write_value(cell,value):
    if cell.__class__.__name__=='MergedCell': return
    text=string(value)
    # Avoid Excel interpreting generated text as a formula, even if model output starts '='.
    if text.startswith(('=','+','-','@')): text="'"+text
    cell.value=text


def clean_amazon_product_title(value):
    """Drop Amazon's document-title site/category suffix, never product details."""
    import html as html_mod
    title=html_mod.unescape(str(value or ''))
    title=' '.join(title.replace('\xa0',' ').split())
    # Only remove a trailing site footer, e.g. ': Amazon.co.uk: Electronics & Photo'.
    return re.sub(r'\s*[:|\-]\s*Amazon\.(?:co\.uk|com|de|fr|it|es|nl|se|pl|co\.jp|com\.au|ca)(?:\s*:\s*[^:|]{1,150})?\s*$',
                  '',title,flags=re.I).strip()


def parse_product_html(body, url):
    """Extract structured product details from HTML, preferring on-page product facts.

    Amazon DOM structures can change. Do not infer a category from a document
    title or invent an image URL using an ASIN when the image is unavailable.
    """
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    soup=BeautifulSoup(body,'html.parser')
    host=(urlparse(url).hostname or '').lower()
    is_amazon=bool(re.search(r'(^|\.)amazon\.(?:co\.uk|com|de|fr|it|es|nl|se|pl|co\.jp|com\.au|ca)$',host))
    product={}
    json_breadcrumbs=[]
    for sc in soup.select('script[type="application/ld+json"]'):
        try: obj=json.loads(sc.string or sc.get_text() or '{}')
        except (ValueError,TypeError):continue
        roots=obj if isinstance(obj,list) else [obj]
        for root in roots:
            if not isinstance(root,dict):continue
            entries=root.get('@graph',[])
            entries=entries if isinstance(entries,list) else [entries]
            for x in [root,*entries]:
                if not isinstance(x,dict):continue
                kind=str(x.get('@type',''))
                if 'Product' in kind and not product: product=x
                if 'BreadcrumbList' in kind and not json_breadcrumbs:
                    crumbs=x.get('itemListElement',[])
                    if isinstance(crumbs,list):
                        crumbs=sorted((c for c in crumbs if isinstance(c,dict)),
                                      key=lambda c:int(c.get('position') or 0))
                        for crumb in crumbs:
                            item=crumb.get('item') or {}
                            name=crumb.get('name') or (item.get('name') if isinstance(item,dict) else '')
                            if name:json_breadcrumbs.append(' '.join(str(name).split()))
    def meta(prop):
        el=soup.find('meta',attrs={'property':prop}) or soup.find('meta',attrs={'name':prop})
        return (el.get('content') or '').strip() if el else ''
    def text_at(selector):
        el=soup.select_one(selector)
        return ' '.join(el.stripped_strings) if el else ''
    page_title=(soup.title.get_text(' ',strip=True) if soup.title else '')
    raw_title=(text_at('#productTitle') or text_at('#titleSection #title') or
               str(product.get('name') or '') or meta('og:title') or page_title)
    title=clean_amazon_product_title(raw_title) if is_amazon else ' '.join(raw_title.split())
    if is_amazon and (re.search(r'captcha|robot check|automated access|sorry, we just need',
                                page_title,flags=re.I) or soup.select_one('form[action*="validateCaptcha"]')):
        raise ValueError('亚马逊返回验证码/机器人验证页，未导入虚假商品；请稍后重试或使用商品表导入')
    # Last breadcrumb is the most specific customer-facing category.
    breadcrumb=[]
    if is_amazon:
        for selector in ('#wayfinding-breadcrumbs_feature_div a',
                         '#wayfinding-breadcrumbs_container a',
                         '#wayfinding-breadcrumbs_feature_div [aria-current="page"]'):
            values=[' '.join(e.stripped_strings) for e in soup.select(selector)]
            values=[v for v in values if v and v not in ('›','>')]
            if values:
                breadcrumb=list(dict.fromkeys(values))
                break
    if not breadcrumb:breadcrumb=json_breadcrumbs
    category=breadcrumb[-1] if breadcrumb else str(product.get('category') or '').strip()
    raw_images=[]
    def add_image(candidate):
        if not isinstance(candidate,str) or not candidate.strip():return
        candidate=urljoin(url,candidate.strip())
        u=urlparse(candidate)
        if u.scheme!='https' or not u.hostname or u.username or u.password:return
        if candidate not in raw_images:raw_images.append(candidate)
    def best_image(node):
        if not node:return ''
        high=node.get('data-old-hires','').strip()
        if high:return high
        dynamic=node.get('data-a-dynamic-image','')
        if dynamic:
            try:
                options=json.loads(dynamic)
                if options:
                    return max(options,key=lambda x: (options[x][0]*options[x][1]
                           if isinstance(options[x],list) and len(options[x])>=2 else 0))
            except (ValueError,TypeError,IndexError):pass
        return node.get('src') or node.get('data-src') or ''
    if is_amazon:
        # Main product image is chosen by page itself. Do not take the first
        # arbitrary img, which could be a review, logo or promoted product.
        main=soup.select_one('#landingImage') or soup.select_one('#imgTagWrapperId img')
        if main:add_image(best_image(main))
        if not raw_images:
            first=soup.select_one('.media-block-image-tag[data-old-hires]')
            add_image(best_image(first))
        # Keep 2-3 detail views for optional multi-image AI analysis.
        for node in soup.select('.media-block-image-tag[data-old-hires], #altImages .imageThumbnail img[data-old-hires]'):
            add_image(best_image(node))
            if len(raw_images)>=4:break
    imgs=product.get('image') or []
    if isinstance(imgs,dict):imgs=imgs.get('url','')
    if isinstance(imgs,str):imgs=[imgs]
    if not isinstance(imgs,list):imgs=[]
    for img in [*imgs,meta('og:image'),meta('twitter:image')]:
        if isinstance(img,dict):img=img.get('url','')
        add_image(img)
        if len(raw_images)>=4:break
    brand=product.get('brand','')
    if isinstance(brand,dict):brand=brand.get('name','')
    if not brand and is_amazon:
        brand=text_at('#bylineInfo')
        brand=re.sub(r'^(?:Visit the|Brand:|by)\s*|\s*(?:Store|on Amazon)$','',brand,flags=re.I).strip()
    sku=str(product.get('sku') or product.get('mpn') or '').strip()
    if is_amazon:
        match=re.search(r'/(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)',url,re.I)
        if match:sku=match.group(1).upper()
    if not sku:sku='URL-'+hashlib.sha1(url.encode()).hexdigest()[:12].upper()
    if not title and not raw_images:raise ValueError('商品页面没有有效标题和图片，可能遇到亚马逊验证码或访问限制；请稍后重试或使用表格导入')
    attrs={}
    if breadcrumb:attrs['amazon_category_path']=' > '.join(breadcrumb)
    return {'sku':sku,'name':title,'original_title':title,'brand':str(brand).strip(),
            'description':str(product.get('description') or meta('og:description') or '').strip(),
            'category':category,'source_url':url,'attributes':attrs,
            'images':raw_images[:4], 'replace_images':True, 'source_file':'亚马逊链接' if is_amazon else '网页元数据（待核验）'}


def link_product(url):
    """Best-effort HTTPS public metadata; Amazon may rate-limit or show CAPTCHA."""
    import ipaddress
    import socket
    import httpx
    parsed=urlparse(url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('请输入公开 HTTPS 商品网址')
    host=parsed.hostname.lower()
    if host=='localhost' or host.endswith(('.local','.internal')):
        raise ValueError('不支持本地/内网地址')
    try:
        for result in socket.getaddrinfo(host,None):
            if not ipaddress.ip_address(result[4][0]).is_global:
                raise ValueError('不支持本地/内网地址')
    except socket.gaierror as exc:
        raise ValueError(f'域名无法解析：{exc}') from exc
    with httpx.Client(timeout=22,follow_redirects=False,headers={
        'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36',
        'Accept-Language':'en-GB,en;q=0.9', 'Accept':'text/html,application/xhtml+xml'
    }) as cli:
        resp=cli.get(url)
        if resp.is_redirect:raise ValueError('网址发生重定向，请粘贴跳转后的商品地址')
        if resp.status_code in (429,503):
            raise ValueError('亚马逊暂时拒绝了网页请求（限流/验证码），请稍后重试或改用上架表导入')
        resp.raise_for_status()
        if 'html' not in resp.headers.get('content-type','text/html').lower():
            raise ValueError('链接未返回商品网页 HTML')
        body=resp.text[:8_000_000]
    return parse_product_html(body,url)


def import_saved_amazon_html(path, source_url=''):
    """Parse a genuine Amazon product HTML page saved by the user's browser.

    A browser may display pages that reject direct HTTP clients. This is an
    offline import of user-saved content, NOT a CAPTCHA bypass or new request.
    No unverified ASIN/product image data is invented.
    """
    from bs4 import BeautifulSoup
    source=Path(path)
    if source.suffix.lower() not in ('.html','.htm'):
        raise ValueError('请选择浏览器保存的 .html 或 .htm 商品网页')
    if not source.is_file() or source.stat().st_size>12_000_000:
        raise ValueError('HTML 文件不存在或超过 12 MB')
    raw=source.read_bytes()
    soup=BeautifulSoup(raw,'html.parser')
    url=str(source_url or '').strip()
    if not url:
        tag=soup.find('link',rel='canonical')
        url=(tag.get('href') or '').strip() if tag else ''
    if not url:
        tag=soup.find('meta',attrs={'property':'og:url'})
        url=(tag.get('content') or '').strip() if tag else ''
    if not url:
        raise ValueError('未找到商品原始网址，请填写浏览器地址栏中的 Amazon 商品链接')
    parsed=urlparse(url)
    if parsed.scheme!='https' or not re.fullmatch(r'(?:www\.)?amazon\.(?:co\.uk|com|de|fr|it|es|nl|se|pl|co\.jp|com\.au|ca)',parsed.hostname or '',re.I):
        raise ValueError('该功能仅接受 HTTPS 亚马逊商品链接对应的本地 HTML')
    result=parse_product_html(raw.decode('utf-8',errors='replace'),url)
    if not result.get('name'):
        raise ValueError('离线页面未包含真实商品标题，请保存完整商品页面后重试')
    result['source_file']=f'浏览器本地网页 / {source.name}'
    return result
