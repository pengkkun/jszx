"""v0.3 family logic, two-tail-one-highlight rules, G/H regression tests."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from openpyxl import Workbook,load_workbook
from app.families import family_groups,representative_skus,common_facts
from app.copywriter import validate_listing
from app.excel_io import export_template,import_products,inspect_template
from app.store import Store

class ParentCopyTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.parent={'sku':'P01','parent_sku':'','name':'Old listing not proof','category':'SWEATSHIRT',
                     'description':'Long sleeve crew neck graphic sweatshirt',
                     'attributes':{'gender':'Female','style':'Printed'},'images':['https://example.com/main.jpg']}
        self.child={'sku':'C01','parent_sku':'P01','name':'Same', 'category':'SWEATSHIRT',
                    'description':'Long sleeve crew neck graphic sweatshirt',
                    'attributes':{'gender':'Female','style':'Printed','color':'Pink','size':'M'},
                    'images':['https://example.com/main.jpg']}
        self.child2=dict(self.child,sku='C02',attributes={'gender':'Female','style':'Printed','color':'Blue','size':'L'})

    def test_parent_only_generation_group_and_shared_facts(self):
        products=[self.parent,self.child,self.child2]
        groups=family_groups(products)
        self.assertEqual(len(groups),1)
        self.assertEqual(representative_skus(products,['C02']),['P01'])
        facts=common_facts(groups['P01'],'P01')
        self.assertEqual(facts['member_skus'],['P01','C01','C02'])
        self.assertNotIn('color',facts['attributes'])
        self.assertNotIn('size',facts['attributes'])
        self.assertEqual(facts['attributes']['style'],'Printed')

    def test_h_is_automatic_item_highlight_and_all_variants_overwritten(self):
        b=Workbook();s=b.active;s.title='Template'
        s.append(['Readme'])
        s.append([]);s.append([])
        s.append(['SKU','Parentage Level','Parent SKU','Item Name','Item Highlight','Bullet Point','Colour'])
        s.append(['contribution_sku#1.value','parentage_level#1.value','child_parent_sku_relationship#1.parent_sku',
                  'item_name#1.value','item_highlight#1.value','bullet_point#1.value','color_name#1.value'])
        s.append(['ABC123','Parent','','Sample heading','Sample highlight','sample bullet',''])
        s.append(['P01','Parent','','old parent title','old parent highlight','old bullet 1',''])
        s.append(['C01','Child','P01','old child title','Pink, M','child original bullet','Pink'])
        s.append(['C02','Child','P01','another title','Blue, L','child other bullet','Blue'])
        s['H8']='=2+5';s['I8']='untouched'
        source=self.root/'template.xlsm';dest=self.root/'export.xlsm';b.save(source)
        layouts=inspect_template(source);self.assertEqual(layouts[0]['columns']['item_highlight'],4)
        imported,_=import_products(source)
        self.assertEqual(imported[1]['attributes']['原标题亮点'],'Pink, M')
        doc={'sku':'P01','title':'AI final double-tail title','bullets':['AI high quality one item highlight'],'approved':True}
        report=export_template(source,dest,[doc],copy_mode='item_highlight',sync_variations=True)
        self.assertEqual(report['rows'],3)
        self.assertEqual(report['families_written'],1)
        self.assertEqual(report['parent_reused_rows'],2)
        w=load_workbook(dest);a=w.active
        for i in (7,8,9):
            self.assertEqual(a.cell(i,4).value,doc['title'])
            self.assertEqual(a.cell(i,5).value,doc['bullets'][0])
        self.assertEqual(a['F8'].value,'child original bullet')
        self.assertEqual(a['G9'].value,'Blue')
        self.assertEqual(a['H8'].value,'=2+5')
        self.assertEqual(a['D6'].value,'Sample heading')
        w.close()

    def test_export_does_not_partially_overwrite_when_highlight_missing(self):
        w=Workbook();s=w.active;s.append(['SKU','Item Name','Item Highlight']);s.append(['P01','unchanged title','unchanged highlight'])
        src=self.root/'a.xlsx';dest=self.root/'out.xlsx';w.save(src)
        with self.assertRaisesRegex(ValueError,'未匹配到任何可回填'):
            export_template(src,dest,[{'sku':'P01','title':'New','bullets':[],'approved':True}],copy_mode='item_highlight')
        self.assertFalse(dest.exists())

    def test_title_highlight_structure_catches_missing_longtail_and_root_reuse(self):
        product=self.parent
        terms=[{'phrase':'womens graphic crew sweatshirts'},{'phrase':'ladies novelty printed tops'}]
        assigned={'title_longtails':terms,'highlight_groups':[{'attribute1':'Soft Feel','attribute2':'Straight Hem','keyword':'Casual Shirts'},
                        {'attribute1':'Easy Fit','attribute2':'Relaxed Cut','keyword':'Daywear Tops'}]}
        bad=validate_listing(product,'Womens Graphic Crew Sweatshirts Only','Soft Feel Straight Hem Casual Shirts Easy Fit Relaxed Cut Daywear Tops',assigned)
        self.assertTrue(any('旧版标题/亮点不符合当前单条大标题规则' in x for x in bad))

    def test_child_edits_invalidate_approved_parent(self):
        db=Store(self.root/'local.db')
        db.upsert_products([self.parent,self.child])
        db.save_draft('P01','Title',['Highlight'],{},[],True)
        self.assertTrue(db.draft('P01')['approved'])
        db.upsert_products([dict(self.child,attributes={'color':'Green','size':'M'})])
        self.assertFalse(db.draft('P01')['approved'])

if __name__=='__main__':unittest.main()
