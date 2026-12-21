import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from openpyxl import Workbook,load_workbook
from app.locales import roots,detect_locale,writing_profile
from app.families import common_facts
from app.balance import balance
from app.copywriter import collect_evidence,validate_listing
from app.llm import AIConfig
from app.store import Store
from app.excel_io import import_products,export_template,inspect_template

class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_erp_meta_site_and_german_roots(self):
        self.assertEqual(detect_locale(['settings:contentLanguageTag=de_DE&foo']), 'de_DE')
        self.assertEqual(detect_locale(['language_tag=en_US']), 'en_US')
        self.assertTrue({'winter','leggings'}<=roots('Winterleggings','de_DE'))
        self.assertTrue({'rollkragen','pullover'}<=roots('Rollkragenpullover','de_DE'))
        self.assertEqual(writing_profile('de_DE')['min_title'],70)

    def test_do_not_mix_variant_color_photos(self):
        parent={'sku':'P','attributes':{'site_locale':'de_DE'},'images':[]}
        pink={'sku':'C1','parent_sku':'P','images':['pink-main','pink-cuff','pink-neck'],
              'attributes':{'site_locale':'de_DE','color':'pink'}}
        blue={'sku':'C2','parent_sku':'P','images':['blue-main','blue-cuff','blue-neck'],
              'attributes':{'site_locale':'de_DE','color':'blue'}}
        record=common_facts([parent,pink,blue],'P')
        self.assertEqual(record['images'],pink['images'][:1])
        self.assertEqual(record['attributes']['site_locale'],'de_DE')
        self.assertNotIn('color',record['attributes'])

    def test_stage_zero_conflicting_claim_blocks_output(self):
        product={'sku':'P','attributes':{'style':'fake layered','material':'cotton','site_locale':'en_GB'},
                 'images':['https://public.example/test.jpg'],'name':'Fake layered hoodie'}
        vision={'name':'single-piece sweatshirt','attributes':{'shape':'loose single-layer'},
                'detail_evidence':[{'image_index':1,'feature':'one layer','confidence':'high'}],
                'uncertain':[]}
        arbitration={'supported_visual_features':{'shape':'single layer'},
                     'conflicts':[{'field':'style','claimed':'fake layered','observed':'single-layer'}],
                     'needs_human_confirmation':[]}
        with patch('app.copywriter.recognize_images',return_value=vision),\
             patch('app.copywriter._json_call',return_value=arbitration):
            evidence=collect_evidence(AIConfig(),product)
        self.assertNotIn('style',evidence['documented_attributes'])
        self.assertEqual(evidence['documented_attributes']['material'],'cotton')
        self.assertTrue(evidence['requires_visual_conflict_review'])
        self.assertEqual(evidence['visual_details'][0]['image_index'],1)
        assignment={'evidence':evidence,'title_longtails':[], 'highlight_groups':[]}
        errors=validate_listing(product,'x','x',assignment)
        self.assertTrue(any('旧版标题/亮点不符合当前单条大标题规则' in x for x in errors))

    def test_example_library_persists_and_filters_site(self):
        db=Store(self.root/'test.db')
        db.add_example('P','sweatshirt','en_GB','Distinct title','Natural highlight','Why correct')
        db.add_example('P2','pullover','de_DE','German title','German highlight','Different site')
        self.assertEqual(len(db.examples('sweatshirt','en_GB')),1)
        self.assertEqual(len(db.examples('sweatshirt','de_DE')),0)
        self.assertEqual(db.examples('sweatshirt','en_GB')[0]['rationale'],'Why correct')
        del db
        db2=Store(self.root/'test.db')
        self.assertEqual(len(db2.examples('sweatshirt','en_GB')),1)

    def test_character_balance_only_if_validator_accepts(self):
        p={'sku':'S','attributes':{'site_locale':'en_GB'}}
        t='A'*63+' - '+'B'*10  # 76 characters; 2 separator chars removable
        assert len(t)==76
        def validation(p,title,highlight,a):
            errs=[]
            if len(title)>75:errs.append('错误：标题字符超限')
            if a.get('required') not in title:errs.append('错误：固定词丢失')
            return errs
        title,h,adjustments=balance(t,'H'*121,p,{'required':'B'*10,'title_longtails':[]},validation)
        self.assertTrue(adjustments)
        self.assertEqual(len(title),74)
        self.assertEqual(h,'H'*121)
        # Do not change immutable longtail or force an impossible adjustment
        longer,_,edits=balance(t,'H'*121,p,{'title_longtails':[{'phrase':t}]},validation)
        self.assertEqual(longer,t)
        self.assertFalse(edits)

    def test_optional_ag_al_overwrite_is_approval_gated(self):
        workbook=Workbook();sheet=workbook.active;sheet.title='Template'
        sheet.append(['settings=contentLanguageTag=en_GB'])
        for _ in range(2):sheet.append([])
        sheet.append(['SKU','Parent SKU','Item Name','Item Highlight',*(['Bullet Point']*5),'Generic Keywords'])
        sheet.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                      'item_name#1.value','title_differentiation#1.value',
                      *[f'bullet_point#%d.value'%i for i in range(1,6)],'generic_keyword#1.value'])
        sheet.append(['ABC123','','example title','example highlight',*(['example']*5),'example search'])
        sheet.append(['P','','Old title','Old highlight','Old1','Old2','Old3','Old4','Old5','Old keywords'])
        sheet.append(['C','P','Old child','Old child highlight','C1','C2','C3','C4','C5','C keywords'])
        src=self.root/'original.xlsm';out=self.root/'patched.xlsm';workbook.save(src)
        mapping=inspect_template(src)[0]
        self.assertEqual(mapping['columns']['generic_keywords'],9)
        items,_=import_products(src)
        self.assertEqual(items[0]['attributes']['site_locale'],'en_GB')
        self.assertEqual(items[0]['attributes']['原后台埋词'],'Old keywords')
        draft={'sku':'P','title':'New title','bullets':['New highlight'],'approved':True,
               'assigned':{'auxiliary':{'bullet_points':['A','B','C','D','E'],
                                         'search_terms':'new terms','approved':False}}}
        export_template(src,out,[draft],copy_mode='item_highlight',sync_variations=True,
                        repair_bullets=True,repair_search_terms=True)
        wb=load_workbook(out);ws=wb.active
        self.assertEqual(ws['C8'].value,'New title');self.assertEqual(ws['D8'].value,'New highlight')
        self.assertEqual(ws['E8'].value,'C1');self.assertEqual(ws['J8'].value,'C keywords')
        wb.close()
        draft['assigned']['auxiliary']['approved']=True
        export_template(src,out,[draft],copy_mode='item_highlight',sync_variations=True,
                        repair_bullets=True,repair_search_terms=True)
        wb=load_workbook(out);ws=wb.active
        self.assertEqual([ws.cell(8,j).value for j in range(5,10)],['A','B','C','D','E'])
        self.assertEqual(ws['J8'].value,'new terms')
        self.assertEqual(ws['C6'].value,'example title')
        wb.close()

if __name__=='__main__':unittest.main()

class ExtraChecks(unittest.TestCase):
    def test_visual_request_uses_low_main_and_high_detail_views(self):
        from app.llm import recognize_images
        product={'sku':'P','images':['https://example.com/'+str(i)+'.jpg' for i in range(5)]}
        def fake_chat(cfg,messages,model=None,max_tokens=0,json_mode=False):
            bits=messages[0]['content']
            self.assertEqual(len(bits),2)  # text + ONE main image
            self.assertEqual([x['image_url']['detail'] for x in bits[1:]],['low'])
            return '{"name":"Garment","attributes":{},"uncertain":[]}'
        with patch('app.llm.chat',side_effect=fake_chat):
            result=recognize_images(AIConfig(),product)
        self.assertEqual(result['name'],'Garment')

    def test_german_compound_keyword_relevance(self):
        from app.keywords import rank_keywords,make_keyword
        product={'sku':'P','name':'','description':'','attributes':{'site_locale':'de_DE','pattern':'Winterleggings'}}
        keywords=[make_keyword('Winter Leggings Damen','longtail')]
        ranked=rank_keywords(product,keywords)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]['phrase'],'Winter Leggings Damen')

    def test_changed_product_revokes_auxiliary_approval(self):
        with TemporaryDirectory() as root:
            db=Store(Path(root)/'db.sqlite')
            product={'sku':'P','name':'Garment','attributes':{'material':'Cotton'},'images':[]}
            db.upsert_products([product])
            db.save_draft('P','good',['good'],{'auxiliary':{'approved':True,'bullet_points':['a']*5}},[],True)
            db.upsert_products([dict(product,attributes={'material':'Polyester'})])
            draft=db.draft('P')
            self.assertFalse(draft['approved'])
            self.assertFalse(draft['assigned']['auxiliary']['approved'])

    def test_example_prompt_injection_not_generic_unrelated(self):
        from app.copywriter import _prompt_write
        evidence={'locale':'de_DE'}
        examples=[{'title':'A','highlight':'B','rationale':'Distinct pattern'}]
        def fake(cfg,role,payload,max_tokens=0,**kwargs):
            self.assertEqual(payload['golden_style_examples_not_facts'],[])  # Old 75-char examples must not pollute 195-char format
            self.assertEqual(payload['length']['mobile_title'],[70,75])
            return {'title':'ok'}
        with patch('app.copywriter._json_call',side_effect=fake):
            self.assertEqual(_prompt_write(AIConfig(),evidence,{},[],None,[],examples),{'title':'ok'})
