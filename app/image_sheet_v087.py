"""SKU-to-main-image batch updates; spreadsheet parsing without external packages.

Never creates products.  A failed image mapping does not update other SKUs.
Images are stored as references and never downloaded when importing the sheet.
"""
from __future__ import annotations
import csv
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

_NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def _read_xlsx(path):
    with zipfile.ZipFile(path) as archive:
        strings=[]
        if 'xl/sharedStrings.xml' in archive.namelist():
            root=ET.fromstring(archive.read('xl/sharedStrings.xml'))
            for item in root.findall(_NS+'si'):
                strings.append(''.join(x.text or '' for x in item.iter(_NS+'t')))
        book=ET.fromstring(archive.read('xl/workbook.xml'))
        # Only the first data sheet is imported; the packaged example has a
        # second, non-data instruction sheet.
        worksheets=sorted((x for x in archive.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',x)),
                          key=lambda x:int(re.search(r'sheet(\d+)',x).group(1)))
        if not worksheets:raise ValueError('Excel 文件没有可读取的工作表')
        sheet=ET.fromstring(archive.read(worksheets[0]))
        out=[]
        for row in sheet.iter(_NS+'row'):
            values={}
            for item in row.findall(_NS+'c'):
                address=item.get('r','')
                col=re.match(r'[A-Z]+',address)
                if not col or col.group(0) not in ('A','B'):continue
                kind=item.get('t','')
                if kind=='inlineStr':
                    text=''.join(x.text or '' for x in item.iter(_NS+'t'))
                else:
                    node=item.find(_NS+'v')
                    text=node.text if node is not None and node.text else ''
                    if kind=='s' and text.isdigit():
                        index=int(text)
                        text=strings[index] if index<len(strings) else ''
                values[col.group(0)]=text.strip()
            if values:out.append([values.get('A',''),values.get('B','')])
        return out


def image_rows(path):
    path=Path(path)
    if path.suffix.casefold()=='.xlsx':
        rows=_read_xlsx(path)
    elif path.suffix.casefold() in ('.csv','.tsv'):
        with path.open(encoding='utf-8-sig',newline='') as f:
            rows=list(csv.reader(f,delimiter='\t' if path.suffix.lower()=='.tsv' else ','))
    else:raise ValueError('请选择 .xlsx、.csv 或 .tsv 图片关联表格')
    if not rows:raise ValueError('图片表格为空')
    header=[str(x).strip().lower().replace(' ','') for x in rows[0][:2]]
    if not (header[0] in ('sku','商品sku','商品编码') and len(header)>1 and
            header[1] in ('图片链接','主图链接','imageurl','image_url','图片url')):
        raise ValueError('表头必须为 A列 SKU、B列 图片链接；请下载内置表格模板填写')
    updates={};errors=[]
    for n,row in enumerate(rows[1:],2):
        if not row or not any(str(x).strip() for x in row):continue
        sku=str(row[0] if len(row)>0 else '').strip()
        image=str(row[1] if len(row)>1 else '').strip()
        if not sku or not image:
            errors.append(f'第 {n} 行：SKU 和图片链接必须同时填写');continue
        parsed=urlparse(image)
        if parsed.scheme.lower()!='https' or not parsed.netloc or parsed.username or parsed.password or any(c.isspace() for c in image):
            errors.append(f'第 {n} 行：图片链接必须是有效的 HTTPS 地址');continue
        if sku in updates:
            errors.append(f'第 {n} 行：SKU {sku} 在表格中重复');continue
        updates[sku]=image
    return updates,errors


def validate_image_updates(store,path):
    updates,errors=image_rows(path)
    missing=[sku for sku in updates if not store.product(sku)]
    if missing:
        errors.extend('SKU 尚未导入商品管理：'+sku for sku in missing[:50])
    if not updates:errors.append('没有可导入的图片映射')
    return updates,errors


def import_image_updates(store,path):
    updates,errors=validate_image_updates(store,path)
    if errors:raise ValueError('图片表格未导入，未修改任何 SKU：\n'+'\n'.join(errors[:25]))
    # All target SKUs existed at validation. Each update only replaces the
    # specified SKU's main image, leaving all unrelated product fields intact.
    return store.replace_images_existing(updates)
