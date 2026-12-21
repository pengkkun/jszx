"""Regression tests for bilingual keyword grids and Amazon two-header templates."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from openpyxl import Workbook, load_workbook
from app.excel_io import import_products, import_keywords, export_template, inspect_template
from app.layout import recognize_layout


class UniversalTemplateTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_two_level_headers_sample_row_five_bullet_fields(self):
        book=Workbook();sheet=book.active;sheet.title='Template'
        sheet.append(['settings=a','settings=b'])
        sheet.append([])
        sheet.append(['Listing Identity',None,None,None,'Product Details'])
        sheet.append(['SKU','Product Type','Parentage Level','Parent SKU','Item Name','Bullet Point','Bullet Point','Bullet Point','Bullet Point','Bullet Point','Colour Name'])
        sheet.append(['contribution_sku#1.value','product_type#1.value',
                      'parentage_level[marketplace_id=TEST]#1.value',
                      'child_parent_sku_relationship[marketplace_id=TEST]#1.parent_sku',
                      'item_name[marketplace_id=TEST][language_tag=en_GB]#1.value']+
                     [f'bullet_point[marketplace_id=TEST][language_tag=en_GB]#{n}.value' for n in range(1,6)]+['color_name#1.value'])
        sheet.append(['ABC123','SHIRT','Parent','','This is a sheet sample','sample1','sample2','sample3','sample4','sample5','Blue'])
        sheet.append(['P-01','SWEATSHIRT','Parent','','New Hoodie','old1','old2','old3','old4','old5','Blue'])
        sheet.append(['C-01','SWEATSHIRT','Child','P-01','Child Hoodie','c1','c2','c3','c4','c5','Green'])
        sheet['L8']='=1+1'
        filename=self.root/'input.xlsm';out=self.root/'output.xlsm';book.save(filename)
        layouts=inspect_template(filename)
        layout=layouts[0]
        self.assertEqual((layout['header_row'],layout['machine_row'],layout['data_row']),(4,5,7))
        self.assertEqual(layout['bullet_columns'],{1:5,2:6,3:7,4:8,5:9})
        products,_=import_products(filename)
        self.assertEqual([p['sku'] for p in products],['P-01','C-01'])
        self.assertEqual(products[1]['parent_sku'],'P-01')
        self.assertEqual(products[1]['attributes']['原亮点5'],'c5')
        self.assertEqual(products[1]['attributes']['color'],'Green')
        draft={'sku':'C-01','title':'New verified title', 'bullets':['New highlight'], 'approved':True}
        report=export_template(filename,out,[draft]);self.assertEqual(report['rows'],1)
        check=load_workbook(out)
        ws=check.active
        self.assertEqual(ws['E8'].value,'New verified title')
        self.assertEqual(ws['F8'].value,'New highlight')
        self.assertEqual(ws['G8'].value,'c2')  # Do not replace other four bullet points.
        self.assertEqual(ws['E7'].value,'New Hoodie')
        self.assertEqual(ws['L8'].value,'=1+1')
        check.close()

    def test_parent_inheritance_requires_explicit_opt_in(self):
        wb=Workbook();ws=wb.active;ws.title='Template'
        ws.append(['SKU','Parent SKU','Item Name','Bullet Point 1'])
        ws.append(['P-1','','Parent name','Original parent highlight'])
        ws.append(['C-1','P-1','Child name','Original child highlight'])
        src=self.root/'in.xlsx';out=self.root/'out.xlsx';wb.save(src)
        d={'sku':'P-1','title':'Parent updated','bullets':['parent highlight'],'approved':True}
        report=export_template(src,out,[d]);self.assertEqual(report['rows'],1)
        w=load_workbook(out);self.assertEqual(w.active['C3'].value,'Child name');w.close()
        out2=self.root/'out2.xlsx';report=export_template(src,out2,[d],inherit_parent=True)
        self.assertEqual(report['parent_reused_rows'],1)
        w=load_workbook(out2);self.assertEqual(w.active['C3'].value,'Parent updated');w.close()

    def test_multicolumn_bilingual_wordbank_tracks_sources(self):
        wb=Workbook();s=wb.active;s.title='长尾词'
        s.append(['hoodies for women uk','英国女士连帽衫',None,None,'zip up hoodies women','女士拉链连帽衫',None,None,'oversized ladies hoodie','宽松女款连帽衫'])
        s.append(['ladies sweatshirts','女士卫衣',None,None,'lightweight cardigan women','女士轻便开衫'])
        s=wb.create_sheet('词根属性');s.append(['关键词',None,'材质',None,'版型',None,'配饰'])
        s.append(['Hoodie','连帽卫衣','Cotton','棉','Relaxed Fit','宽松版型'])
        s=wb.create_sheet('埋词');s.append(['long string that should never become a keyword because it is a stuffed marketing snippet not a search phrase'])
        src=self.root/'keywords.xlsx';wb.save(src)
        terms=import_keywords(src)
        indexed={x['phrase']:x for x in terms}
        self.assertEqual(len(terms),8)
        self.assertEqual(indexed['zip up hoodies women']['kind'],'longtail')
        self.assertIn('E1',indexed['zip up hoodies women']['sources'][0])
        self.assertEqual(indexed['Cotton']['kind'],'attribute')
        self.assertNotIn('英国女士连帽衫',indexed)

    def test_mapping_json_adds_field_aliases_without_editing_code(self):
        import json
        wb=Workbook();s=wb.active;s.title='New Category';s.append(['我的商品编号','我的标题','卖点1'])
        s.append(['S-900','old','old bullet'])
        path=self.root/'a.xlsx';wb.save(path)
        config=self.root/'aliases.json'
        config.write_text(json.dumps({'字段别名':{'sku':['我的商品编号'],'name':['我的标题']}},ensure_ascii=False),encoding='utf-8')
        layout=inspect_template(path,config)[0]
        self.assertEqual((layout['columns']['sku'],layout['columns']['name']),(0,1))
        result,_=import_products(path,config)
        self.assertEqual(result[0]['sku'],'S-900')


if __name__=='__main__':unittest.main()
