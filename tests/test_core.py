import csv
from copy import copy
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook,load_workbook
from app.store import Store
from app.excel_io import import_products,import_keywords,export_template,associate_images
from app.keywords import make_keyword,rank_keywords,assign_keywords
from app.validation import validate,blocking
from app.llm import AIConfig,generate,extract_json,endpoint

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.store=Store(self.folder/'studio.sqlite')
        self.product={'sku':'SKU-101','parent_sku':'PARENT-1','name':'Women Cotton Summer Dress Short Sleeve Blue',
                      'brand':'DemoBrand','category':'Dresses','description':'Soft blue cotton dress for casual summer wear',
                      'attributes':{'material':'Cotton','color':'Blue','style':'Casual','size':'M'},
                      'images':[]}
        self.store.upsert_products([self.product])

    def test_store_product_fields(self):
        p=self.store.product('SKU-101')
        self.assertEqual(p['parent_sku'],'PARENT-1')
        self.assertEqual(p['attributes']['color'],'Blue')
        self.store.upsert_products([{'sku':'SKU-101','images':['image1.png']}])
        self.assertIn('image1.png',self.store.product('SKU-101')['images'])

    def test_keywords_match_and_dedupe_sources(self):
        phrases=[
            'women cotton summer dress','blue summer cotton dress','casual cotton midi dress',
            'short sleeve women dress','women casual blue dress','summer dress for women',
            'cotton blue dress women','stainless kitchen faucet']
        for name in phrases:self.store.upsert_keywords([make_keyword(name,'Longtail_List.csv')])
        self.store.upsert_keywords([make_keyword('WOMEN COTTON SUMMER DRESS','AmazonSuggest.csv')])
        self.assertEqual(len(self.store.keywords()),8)
        self.assertEqual(len(self.store.keywords('women cotton summer dress')[0]['sources']),2)
        matches=rank_keywords(self.store.product('SKU-101'),self.store.keywords())
        self.assertNotIn('stainless kitchen faucet',[x['phrase'] for x in matches])
        assign=assign_keywords(self.store.product('SKU-101'),self.store.keywords())
        self.assertEqual(assign['missing'],0)
        self.assertEqual(len(set([assign['title']['normalized']]+[x['normalized'] for x in assign['bullets']])),6)

    def test_validate_hard_limits(self):
        p=self.store.product('SKU-101')
        kws=[make_keyword(x,'list') for x in ('women cotton summer dress','blue summer cotton dress',
           'casual cotton midi dress','short sleeve women dress','women casual blue dress','summer dress for women')]
        self.store.upsert_keywords(kws)
        assign=assign_keywords(p,self.store.keywords())
        title=assign['title']['phrase']+' '+('x'*80)
        bullets=[k['phrase'] for k in assign['bullets']]
        issues=validate(p,title,bullets,assign)
        self.assertTrue(blocking(issues))
        self.assertTrue(any('超过 75' in x for x in issues))

    def test_excel_import_export_preserves_unrelated_cell_and_layout(self):
        wb=Workbook();ws=wb.active;ws.title='Template'
        ws['A1']='Instructions';ws['A2']='Not for upload'
        ws['A4']='seller-sku';ws['B4']='item_name';ws['C4']='bullet_point1';ws['D4']='bullet_point2'
        ws['E4']='brand_name';ws['F4']='color_name';ws['G4']='parent-sku'
        ws['A5']='SKU-101';ws['B5']='Original name';ws['C5']='old bullet 1'
        ws['D5']='old bullet 2';ws['E5']='DemoBrand';ws['F5']='Blue';ws['G5']='PARENT-1'
        ws['H5']='=4+4';ws['H6']='do not touch'
        ws['A6']='SKU-999';ws['B6']='Unrelated name'
        hdrfont=copy(ws['A4'].font);hdrfont.bold=True;ws['A4'].font=hdrfont
        source=self.folder/'amazon_template.xlsx';out=self.folder/'result.xlsx';wb.save(source)
        items,_=import_products(source)
        self.assertEqual(len(items),2)
        self.assertEqual(items[0]['parent_sku'],'PARENT-1')
        self.assertEqual(items[0]['attributes']['原亮点1'],'old bullet 1')
        draft={'sku':'SKU-101','title':'Women Cotton Summer Dress','bullets':['Bullet one','Bullet two','three','four','five'],'approved':True}
        report=export_template(source,out,[draft])
        self.assertEqual(report['matched_skus'],1)
        check=load_workbook(out)
        self.assertEqual(check.active['B5'].value,'Women Cotton Summer Dress')
        self.assertEqual(check.active['C5'].value,'Bullet one')
        self.assertEqual(check.active['B6'].value,'Unrelated name')
        self.assertEqual(check.active['H5'].value,'=4+4')
        self.assertTrue(check.active['A4'].font.bold)
        check.close()

    def test_keyword_file_csv(self):
        path=self.folder/'Amazon_Suggest_keywords.csv'
        path.write_text('keyword,search volume\nblue summer dress,1450\ncotton women dress,100\n',encoding='utf-8-sig')
        keywords=import_keywords(path)
        self.assertEqual(len(keywords),2)
        self.assertEqual(keywords[0]['kind'],'core')  # v0.9.2: all keyword/核心词 headers are core
        self.assertEqual(keywords[0]['volume'],1450)

    def test_demo_not_ai_and_draft_persistence(self):
        p=self.store.product('SKU-101')
        phrases=['women cotton summer dress','blue summer cotton dress','casual cotton midi dress',
                 'short sleeve women dress','women casual blue dress','summer dress for women']
        self.store.upsert_keywords([make_keyword(x,'Longtail.csv') for x in phrases])
        assign=assign_keywords(p,self.store.keywords())
        title,bullets=generate(AIConfig(demo=True),p,assign)
        self.assertLessEqual(len(title),75)
        self.assertEqual(len(bullets),5)
        issues=validate(p,title,bullets,assign)
        self.store.save_draft('SKU-101',title,bullets,assign,issues)
        self.assertEqual(self.store.draft('SKU-101')['title'],title)
        self.assertFalse(blocking(issues))

    def test_approval_invalidation_after_attribute_change(self):
        self.store.save_draft('SKU-101','Test', ['Test']*5,{}, [], approved=True)
        self.assertTrue(self.store.draft('SKU-101')['approved'])
        self.store.upsert_products([{'sku':'SKU-101','attributes':{'color':'Green'}}])
        self.assertFalse(self.store.draft('SKU-101')['approved'])
        self.assertEqual(self.store.product('SKU-101')['attributes']['color'],'Green')

    def test_historical_tasks_marked_interrupted_on_restart(self):
        task_id=self.store.create_task(['SKU-101'],'demo task')
        restarted=Store(self.folder/'studio.sqlite')
        self.assertEqual(restarted.tasks()[0]['status'],'中断')
        self.assertEqual(restarted.unfinished_skus(task_id),['SKU-101'])

    def test_manual_details_edit_notifies_approval(self):
        self.store.save_draft('SKU-101','Old',[],{},[],approved=True)
        p=self.store.product('SKU-101')
        p['name']='Edited name'
        p['attributes']={'color':'Green'}
        self.store.update_product_details('SKU-101',p)
        self.assertEqual(self.store.product('SKU-101')['name'],'Edited name')
        self.assertFalse(self.store.draft('SKU-101')['approved'])

    def test_image_name_association(self):
        m,missing=associate_images([self.product],['C:/temp/SKU-101_2.png','C:/temp/unknown.png'])
        self.assertEqual(len(m['SKU-101']),1)
        self.assertEqual(len(missing),1)

    def test_parse_json(self):
        self.assertEqual(extract_json('```json\n{"title": 1}\n```')['title'],1)
        with self.assertRaises(Exception):endpoint('http://outside.example.com/v1')

if __name__=='__main__':unittest.main()
