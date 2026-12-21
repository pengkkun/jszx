"""v0.5 single-title contract & token-saving regression tests."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from app.longtitle import merge, validate_long_title, balance_long_title
from app.copywriter import collect_evidence, select_terms, generate_listing
from app.llm import AIConfig
from app.store import Store
from app.keywords import make_keyword
from app.excel_io import export_template

MOBILE='Womens Floral Crew Neck Sweatshirt Raglan Loose Fit Pullover Top Detail'
EXT='Ribbed Cuffs Straight Hem Lightweight Layers and Button Free Front Neat Cut Casual Outfits for Weekend Errands Daily Wear'
TITLE=merge(MOBILE,EXT)
ASSIGN={'copy_mode':'single_long_title_v045',
        'title_longtails':[{'phrase':'Womens Floral Crew Neck Sweatshirt'},
                           {'phrase':'Raglan Loose Fit Pullover Top'}],
        'hero_feature':'Floral',
        'mobile_title':MOBILE,'extension':EXT,
        'extension_groups':[{'attribute1':'Ribbed Cuffs','attribute2':'Straight Hem','keyword':'Lightweight Layers'},
                            {'attribute1':'Button Free Front','attribute2':'Neat Cut','keyword':'Casual Outfits'}]}
PRODUCT={'sku':'P01','parent_sku':'','name':'Old inaccurate ERP title','category':'Sweatshirts',
         'attributes':{'site_locale':'en_GB','pattern':'Floral','cut':'Loose'},'images':[]}

class SingleTitleTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.store=Store(self.root/'db.sqlite')

    def test_single_title_front_75_and_180_195(self):
        self.assertGreaterEqual(len(MOBILE),65);self.assertLessEqual(len(MOBILE),75)
        self.assertTrue(180<=len(TITLE)<=195,(len(TITLE),TITLE))
        self.assertFalse([x for x in validate_long_title(PRODUCT,TITLE,ASSIGN,mobile_part=MOBILE,extension=EXT) if x.startswith('错误：')])
        self.assertIn('Floral',TITLE[:75])
        self.assertEqual(TITLE.count(MOBILE),1)

    def test_reject_outside_range_and_missing_tail(self):
        errs=validate_long_title(PRODUCT,'X'*182,ASSIGN)
        self.assertTrue(any('前 75 字符' in e for e in errs))
        errs=validate_long_title(PRODUCT,TITLE[:175],ASSIGN)
        self.assertTrue(any('180–195' in e for e in errs))

    def test_protect_existing_slots_when_local_balance(self):
        title,ext,changes=balance_long_title(TITLE,PRODUCT,ASSIGN,mobile_part=MOBILE,extension=EXT)
        self.assertEqual(title,TITLE)
        self.assertFalse(changes)

    def test_stage_zero_visual_cached_in_sqlite(self):
        product={**PRODUCT,'images':['https://example.org/main.jpg']}
        visual={'attributes':{'pattern':'Floral'},'name':'Floral Sweatshirt','uncertain':[]}
        arbit={'supported_visual_features':{'pattern':'Floral'},'conflicts':[], 'needs_human_confirmation':[]}
        with patch('app.copywriter.recognize_images',return_value=visual) as vision,\
             patch('app.copywriter._json_call',return_value=arbit) as arb:
            a=collect_evidence(AIConfig(model='mock',base_url='https://example.org'),product,self.store)
            b=collect_evidence(AIConfig(model='mock',base_url='https://example.org'),product,self.store)
            self.assertEqual(a,b)
            self.assertEqual(vision.call_count,1)
            self.assertEqual(arb.call_count,1)
        with patch('app.copywriter.recognize_images',return_value=visual) as vision:
            collect_evidence(AIConfig(model='mock',base_url='https://example.org'),product,self.store)
            vision.assert_not_called()
        self.assertEqual(self.store.clear_ai_cache(),1)

    def test_selection_shortlist_and_cached(self):
        e={'sku':'P01','product_type':'Sweatshirt','locale':'en_GB','visual_uncertainties':[],
           'verified_visual_observations':{'cut':'Loose','pattern':'Floral','type':'Sweatshirt'},
           'documented_attributes':{'type':'Sweatshirt','pattern':'Floral','cut':'Loose'}}
        kw=[make_keyword(f'womens floral sweatshirt loose design {i}', '长尾词') for i in range(130)]
        kw+=[make_keyword('Womens Floral Crew Neck Sweatshirt','长尾词'),
             make_keyword('Raglan Loose Fit Pullover Top','长尾词')]
        choice={'title_longtails':[{'phrase':'Womens Floral Crew Neck Sweatshirt'},
                                   {'phrase':'Raglan Loose Fit Pullover Top'}],
                'hero_feature':'Floral','extension_keywords':[],'extension_attributes':[],'uncertainties':[]}
        captured=[]
        def fake(*a,**kw):
            captured.append(a[2])
            return choice
        with patch('app.copywriter._json_call',side_effect=fake) as call:
            a=select_terms(AIConfig(model='mock'),PRODUCT,kw,e,self.store)
            b=select_terms(AIConfig(model='mock'),PRODUCT,kw,e,self.store)
            self.assertEqual(call.call_count,1)
            self.assertLessEqual(len(captured[0]['longtail_shortlist']),180)  # v0.7.2 widens the old 48-term cap
            self.assertEqual(len(captured[0]['attribute_shortlist']),0)  # this fixture contains longtails only
            self.assertEqual(a['title_longtails'],b['title_longtails'])
        changed=kw+[make_keyword('floral sweatshirt oversize with seam detail','长尾词')]
        with patch('app.copywriter._json_call',return_value=choice) as call:
            select_terms(AIConfig(model='mock'),PRODUCT,changed,e,self.store)
            call.assert_called_once()

    def test_excel_only_g_default_and_opt_in_clear_h(self):
        from openpyxl import Workbook,load_workbook
        wb=Workbook();ws=wb.active;ws.title='Template'
        ws.append(['Readme']);ws.append([]);ws.append([])
        ws.append(['SKU','Parent SKU','Item Name','Item Highlight','Bullet Point'])
        ws.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                   'item_name#1.value','item_highlight#1.value','bullet_point#1.value'])
        ws.append(['DEMO','','example','example H','example AG'])
        ws.append(['P01','','OLD G','OLD H','OLD BULLET'])
        ws.append(['C01','P01','OLD CHILD G','Pink, M','OTHER BULLET'])
        src=self.root/'template.xlsx';dest=self.root/'output.xlsx';wb.save(src)
        from test_v058 import FRONT,GROUPS,SELECTION
        from app.title_cycle import compile_cycle,COPY_MODE
        compiled=compile_cycle(FRONT,GROUPS)
        current_title=compiled['title']
        draft={'sku':'P01','title':current_title,'bullets':[],
               'assigned':{**SELECTION,'copy_mode':COPY_MODE,'extension_groups':compiled['extension_groups'],
                           'mobile_title':compiled['mobile_title'],'extension':compiled['extension']},
               'issues':[],'approved':True}
        # New format is provenance-bound; legacy v0.5.8 titles must not silently
        # be exported as if they had passed v0.5.9 slot evidence review.
        with self.assertRaises(ValueError):
            export_template(src,dest,[draft],copy_mode='long_title',sync_variations=True)

    def test_old_short_title_cannot_export(self):
        from openpyxl import Workbook
        wb=Workbook();ws=wb.active;ws.append(['SKU','Item Name']);ws.append(['P01','Old'])
        src=self.root/'source.xlsx';out=self.root/'out.xlsx';wb.save(src)
        old={'sku':'P01','title':'Womens Cotton Graphic Sweatshirt','bullets':['Old highlight'],
             'assigned':{},'approved':True}
        with self.assertRaisesRegex(ValueError,'未匹配到任何可回填'):
            export_template(src,out,[old],copy_mode='long_title')
        self.assertFalse(out.exists())

    def test_failed_semantic_review_is_blocking_after_retries(self):
        e={'sku':'P01','locale':'en_GB','documented_attributes':{'pattern':'Floral'},
           'verified_visual_observations':{'pattern':'Floral'},'visual_uncertainties':[]}
        chosen={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral'}
        draft={'mobile_title':MOBILE,'extension':EXT,'extension_groups':ASSIGN['extension_groups']}
        with patch('app.copywriter.collect_evidence',return_value=e),\
             patch('app.copywriter.select_terms',return_value=chosen),\
             patch('app.copywriter._prompt_write',return_value=draft),\
             patch('app.copywriter._quality_review',return_value={'pass':False,'problems':['卖点不准确'],'unsupported_claims':[]}):
            title,highlight,assigned,issues=generate_listing(AIConfig(model='mock'),PRODUCT,[],store=self.store)
            self.assertEqual(title,TITLE);self.assertEqual(highlight,'')
            self.assertTrue(any('AI 语义审校未通过' in i for i in issues))
            self.assertEqual(assigned['copy_mode'],'single_long_title_v045')

if __name__=='__main__': unittest.main()
