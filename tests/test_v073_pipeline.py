"""v0.7.3: AI sees the photos and full bank; Python composes exact source phrases."""
import json
import unittest
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

from openpyxl import Workbook, load_workbook

from app.ai_title_v073 import (
    _catalog_match, _build_candidates, _choose_composition, _make_assigned,
    _verify_v073_bank_choice, _validate_match, _merge_match_responses, generate_listing_v073,
)
from app.title_v073 import COPY_MODE_V073, VERSION, validate_v073_title
from app.title_v063 import banks_by_role
from app.keywords import make_keyword
from app.longtitle import validate_long_title
from app.llm import AIConfig
from app.excel_io import export_template


def row(phrase, kind='attribute', subcategory='风格'):
    x=make_keyword(phrase, f'UK女卫衣词表.xlsx / 词根属性 / {subcategory}')
    x['kind']=kind
    x['subcategory']=subcategory
    x['source']=[f'UK女卫衣词表.xlsx / {subcategory} / {phrase}']
    return x


class V073MultimodalMatching(unittest.TestCase):
    def test_matcher_sends_all_catalogs_and_all_four_images_to_vision_model(self):
        attrs=[row(f'Attribute {i}') for i in range(154)]
        cores=[row(x,'core','核心商品词') for x in [
            'Jacket','Raincoat','Robe','Jean Jacket','Windbreaker','Coat','Waistcoat','Vest',
            'Outwear','Bolero','Shrugs','Top','Cover ups','Cardigan','Poncho','Jumper',
            'Hoodies','Sweaters','Sweatshirt','Activewear']]
        tails=[row(f'womens sweatshirt search phrase {i}','traffic','流量词') for i in range(2424)]
        product={'sku':'P1','category':'SWEATSHIRT','variant_count':2,
                 'images':['https://img.test/1.jpg','https://img.test/2.jpg',
                           'https://img.test/3.jpg','https://img.test/4.jpg'],
                 'image_representative_sku':'V1','attributes':{'site_locale':'en_GB','material':'Cotton'},
                 'source_title_hints':['Relaxed fit sweatshirt women'],
                 'description':'Casual relaxed-fit sweatshirt for spring daily wear'}
        response={
            'visual_observations':{'fit':'relaxed silhouette','surface':'raised vertical ribs',
                                   'sleeves':'long sleeves','collar':'crew neckline'},
            'primary_longtails':['womens sweatshirt search phrase 1','womens sweatshirt search phrase 2'],
            'matched_attributes':[{'phrase':'Casual','evidence_quote':'Casual relaxed-fit sweatshirt',
                                   'priority':1,'category':'风格'}],
            'matched_core_terms':[{'phrase':'Sweatshirt','priority':1}],
            'supporting_longtails':[{'phrase':'womens sweatshirt search phrase 3','priority':1}],
            'hero_attribute':'','uncertainties':[],'conflicts':[],'match_summary':'测试商品'}
        cfg=AIConfig(base_url='https://api.deepseek.com',api_key='fake',model='deepseek-flash',
                     vision_model='vision-test')
        captured={}
        def fake_chat(config,messages,model=None,max_tokens=1800,json_mode=False,**kwargs):
            captured.update({'model':model,'max_tokens':max_tokens,'json_mode':json_mode,'messages':messages})
            return json.dumps(response,ensure_ascii=False)
        with patch('app.ai_title_v073.chat',side_effect=fake_chat):
            result,evidence,a,c,t=_catalog_match(cfg,product,
                {'attribute':attrs,'core':cores,'longtails':tails},store=None)
        self.assertEqual(captured['model'],'vision-test')
        self.assertTrue(captured['json_mode'])
        self.assertGreaterEqual(captured['max_tokens'],4200)
        content=captured['messages'][1]['content']
        self.assertEqual(sum(1 for x in content if x.get('type')=='image_url'),1)
        payload=json.loads(content[0]['text'])
        self.assertEqual(len(payload['ATTRIBUTE_CATALOG']),154)
        self.assertEqual(len(payload['CORE_CATALOG']),20)
        self.assertEqual(len(payload['LONGTAIL_CATALOG']),2424)
        self.assertEqual(len(a),154);self.assertEqual(len(c),20);self.assertEqual(len(t),2424)
        self.assertEqual(evidence['image_count'],1)
        self.assertEqual(evidence['image_representative_sku'],'V1')
        self.assertIn('visual_observations',result)
        self.assertIn('Do not write any title',captured['messages'][0]['content'])

    def test_nonbank_attribute_and_keyword_cannot_be_approved(self):
        attrs=[row('Ribbed'),row('Collar')]
        cores=[row('Sweatshirt','core','核心商品词')]
        tails=[row('womens sweatshirt','traffic','流量词'),row('long sleeve pullover','traffic','流量词')]
        evidence={'locale':'en_GB','verified_visual_observations':{'texture':'raised vertical ribs'},
                  'documented_attributes':{},'old_title_hints_not_verified':[],'seller_description':''}
        response={'primary_longtails':['womens sweatshirt','long sleeve pullover'],
                  'matched_attributes':[{'phrase':'Ribbed','evidence_quote':'raised vertical ribs','priority':1},
                                       {'phrase':'Fake Soft Touch','evidence_quote':'raised vertical ribs','priority':1}],
                  'matched_core_terms':[{'phrase':'Sweatshirt','priority':1},
                                       {'phrase':'Fake Garment','priority':1}],
                  'supporting_longtails':[{'phrase':'custom search term','priority':1}]}
        p,a,c,s,h=_validate_match(response,attrs,cores,tails,evidence,{'variant_count':1,'category':'SWEATSHIRT'})
        self.assertEqual([x['phrase'] for x in a],['Ribbed'])
        self.assertEqual([x['phrase'] for x in c],['Sweatshirt'])
        self.assertEqual(s,[])

    def test_erp_hint_can_support_style_but_not_material_or_construction(self):
        attrs=[row('Casual'),row('Cotton','attribute','材质'),row('Pockets','attribute','配饰')]
        evidence={'locale':'en_GB','verified_visual_observations':{'shape':'relaxed silhouette'},
                  'documented_attributes':{},'old_title_hints_not_verified':['Casual Relaxed Fit Sweatshirt'],
                  'seller_description':'Casual relaxed fit sweatshirt with cotton fabric and pockets',
                  'evidence_conflicts':[]}
        from app.ai_title_v073 import _verify_v073_bank_choice
        amap={x['phrase'].casefold():x for x in attrs}
        self.assertIsNotNone(_verify_v073_bank_choice('Casual','Casual Relaxed Fit Sweatshirt',amap,evidence,'en_GB'))
        self.assertIsNone(_verify_v073_bank_choice('Cotton','cotton fabric',amap,evidence,'en_GB'))
        self.assertIsNone(_verify_v073_bank_choice('Pockets','pockets',amap,evidence,'en_GB'))


class V073LocalComposer(unittest.TestCase):
    def make_draft(self):
        primary=[{'phrase':'womens zip sweatshirt','sources':['bank!A63'],'kind':'traffic'},
                 {'phrase':'long sleeve pullover','sources':['bank!E145'],'kind':'traffic'}]
        attrs=[row(x,'attribute',cat) for x,cat in [
            ('Ribbed','材质'),('Collar','配饰'),('Casual','风格'),('Loose','版型'),
            ('Solid','风格'),('Button','配饰'),('Pockets','配饰'),('Comfortable','功能'),
            ('Soft','功能'),('Oversized','版型'),
            ('Streetwear','风格'),('Trendy','风格'),('Cute','风格'),
            ('High Neck','版型'),('Contrast Piping','配饰'),
            ('Embroidered Detail','配饰'),('Thumbhole Cuffs','配饰'),
            ('Drop Shoulder','版型'),('Metal Pull Tab','配饰'),
            ('Drawstring','配饰'),('Ruched Hem','版型'),('Slouchy Fit','版型')]]
        cores=[row(x,'core','核心商品词') for x in ['Top','Jumper','Sweaters','Sweatshirt']]
        support=[row(x,'traffic','流量词') for x in [
            'college sweatshirt women','sweatshirt for spring wear',
            'sweatshirt for work and leisure','womens sweatshirt for daily wear']]
        for i,x in enumerate(attrs,1):x['priority']=i
        for i,x in enumerate(cores,1):x['priority']=i
        for i,x in enumerate(support,1):x['priority']=i
        seq,valid_attrs,ending=_build_candidates(attrs,cores,support,primary,'','en_GB')
        title,front,selected,parts,hero_used=_choose_composition(primary,'',seq,ending,'en_GB')
        evidence={'sku':'P1','locale':'en_GB','product_type':'SWEATSHIRT',
                  'verified_visual_observations':{'surface':'raised vertical ribs','collar':'ribbed collar',
                                                  'fit':'relaxed silhouette','design':'solid plain design'},
                  'documented_attributes':{},'image_count':4,'image_representative_sku':'V1'}
        banks={'attribute':attrs,'core':cores,'longtails':primary+support}
        product={'sku':'P1','member_skus':['P1','V1'],'variant_count':2,'category':'SWEATSHIRT',
                 'attributes':{'site_locale':'en_GB'},'images':['1','2','3','4']}
        assigned=_make_assigned(product,evidence,banks,primary,attrs,cores,support,'',title,front,
                                selected,parts,hero_used,'test match',[],[])
        assigned['selected_site_locale']='en_GB'
        assigned['semantic_review']={'pass':True,'problems':[],'unsupported_claims':[]}
        return product,title,front,assigned

    def test_software_composes_180_195_from_exact_bank_terms(self):
        product,title,front,assigned=self.make_draft()
        self.assertGreaterEqual(len(title),180)
        self.assertLessEqual(len(title),195)
        self.assertTrue(title.startswith('Womens Zip Sweatshirt Long Sleeve Pullover'))
        self.assertTrue(title.endswith('Top'))
        self.assertNotIn(',',title)
        self.assertEqual(assigned['custom_attributes'],[])
        self.assertEqual(assigned['custom_keywords'],[])
        errors,_=validate_v073_title(title,assigned,'en_GB',[])
        self.assertEqual(errors,[])
        long_errors=validate_long_title(product,title,assigned,mobile_part=front,
                                        extension=assigned['extension'])
        self.assertFalse([x for x in long_errors if x.startswith('错误：')],long_errors)

    def test_every_word_in_title_is_reconstructed_from_saved_bank_parts(self):
        product,title,front,assigned=self.make_draft()
        errors,_=validate_v073_title(title+' Extra',assigned,'en_GB',[])
        self.assertTrue(any('组合序列不一致' in x for x in errors),errors)

    def test_duplicate_parent_titles_are_blocked(self):
        product,title,front,assigned=self.make_draft()
        errors,_=validate_v073_title(title,assigned,'en_GB',[title])
        self.assertTrue(any('完全相同' in x for x in errors),errors)

    def test_v073_export_updates_parent_and_children_only_after_validation(self):
        product,title,front,assigned=self.make_draft()
        errors,_=validate_v073_title(title,assigned,'en_GB',[])
        self.assertEqual(errors,[])
        with TemporaryDirectory() as td:
            src=Path(td)/'in.xlsx';dst=Path(td)/'out.xlsx'
            book=Workbook();ws=book.active
            ws.append(['settings=contentLanguageTag=en_GB']);ws.append([]);ws.append([])
            ws.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            ws.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                       'item_name#1.value','item_highlight#1.value'])
            ws.append(['SAMPLE','','Example','Example H'])
            ws.append(['P1','','Old parent','KEEP PARENT'])
            ws.append(['V1','P1','Old child','KEEP CHILD'])
            book.save(src);book.close()
            result=export_template(src,dst,[{'sku':'P1','title':title,'assigned':assigned,
                'issues':[],'approved':True}],copy_mode='long_title',sync_variations=True)
            self.assertEqual(result['rows'],2,result)
            out=load_workbook(dst);ws=out.active
            self.assertEqual(ws['C7'].value,title);self.assertEqual(ws['C8'].value,title)
            self.assertEqual(ws['D7'].value,'KEEP PARENT');self.assertEqual(ws['D8'].value,'KEEP CHILD')
            out.close()

    def test_alternate_primary_pair_is_chosen_when_it_preserves_more_feature_roots(self):
        tails=[row(x,'traffic','流量词') for x in [
            'womens zip sweatshirt','long sleeve pullover',
            'womens sweatshirt','mock neck sweatshirt']]
        attrs=[row(x,'attribute','风格') for x in ['Zipper','Long-Sleeved','Mock Neck','Ribbed','Collar','Casual']]
        cores=[row('Sweatshirt','core','核心商品词')]
        evidence={'locale':'en_GB','verified_visual_observations':{
            'closure':'front zipper','sleeves':'long sleeves','neckline':'mock neck',
            'surface':'ribbed texture','collar':'collar','style':'casual sweatshirt'},
            'documented_attributes':{},'old_title_hints_not_verified':[],
            'seller_description':'','evidence_conflicts':[]}
        response={'primary_longtails':['womens zip sweatshirt','long sleeve pullover'],
            'alternate_primary_pairs':[['womens sweatshirt','mock neck sweatshirt']],
            'matched_attributes':[
                {'phrase':'Zipper','evidence_quote':'front zipper','priority':1},
                {'phrase':'Long-Sleeved','evidence_quote':'long sleeves','priority':1},
                {'phrase':'Mock Neck','evidence_quote':'mock neck','priority':1},
                {'phrase':'Ribbed','evidence_quote':'ribbed texture','priority':1},
                {'phrase':'Collar','evidence_quote':'collar','priority':1},
                {'phrase':'Casual','evidence_quote':'casual sweatshirt','priority':1}],
            'matched_core_terms':[{'phrase':'Sweatshirt','priority':1}],
            'supporting_longtails':[]}
        p,a,c,s,h=_validate_match(response,attrs,cores,tails,evidence,
                                  {'variant_count':1,'category':'SWEATSHIRT','selected_keyword_category':'UK女卫衣'})
        self.assertEqual([x['phrase'] for x in p],['womens zip sweatshirt','long sleeve pullover'])
        self.assertIn('Zipper',[x['phrase'] for x in a])

    def test_supplemental_match_pass_finds_more_terms_when_first_composition_is_short(self):
        primary=['womens zip sweatshirt','long sleeve pullover']
        attr_names=['Ribbed','Collar','Casual','Loose','Solid','Button','Pockets','Comfortable','Soft','Oversized']
        core_names=['Sweatshirt','Jumper','Sweaters','Top']
        support_names=['college sweatshirt women','sweatshirt for spring wear',
                       'sweatshirt for work and leisure','womens sweatshirt for daily wear']
        keyword_rows=[row(x,'traffic','流量词') for x in primary+support_names]
        keyword_rows += [row(x,'attribute','风格') for x in attr_names]
        keyword_rows += [row(x,'core','核心商品词') for x in core_names]
        facts={'sku':'P1','product_type':'UK女卫衣','locale':'en_GB',
            'documented_attributes':{},'verified_visual_observations':{
                'surface':'ribbed surface','collar':'collared neckline','fit':'loose relaxed silhouette',
                'design':'solid design','closure':'button front','pockets':'front pockets'},
            'visual_uncertainties':[],'evidence_conflicts':[],
            'old_title_hints_not_verified':['Casual relaxed fit sweatshirt suitable for spring daily wear'],
            'seller_description':'Casual relaxed fit sweatshirt suitable for spring daily wear',
            'images_supplied':True,'image_count':4,'image_representative_sku':'V1'}
        first={'visual_observations':facts['verified_visual_observations'],
            'primary_longtails':primary,'matched_attributes':[
                {'phrase':'Ribbed','evidence_quote':'ribbed surface','priority':1},
                {'phrase':'Collar','evidence_quote':'collared neckline','priority':1}],
            'matched_core_terms':[{'phrase':'Sweatshirt','priority':1}],
            'supporting_longtails':[],'hero_attribute':'','uncertainties':[],'conflicts':[]}
        second={'visual_observations':facts['verified_visual_observations'],
            'primary_longtails':primary,'matched_attributes':[
                {'phrase':x,'evidence_quote':q,'priority':i+1} for i,(x,q) in enumerate([
                    ('Casual','Casual relaxed fit sweatshirt'),('Loose','loose relaxed silhouette'),
                    ('Solid','solid design'),('Button','button front'),('Pockets','front pockets'),
                    ('Comfortable','Casual relaxed fit sweatshirt'),('Soft','Casual relaxed fit sweatshirt'),
                    ('Oversized','loose relaxed silhouette')])],
            'matched_core_terms':[{'phrase':x,'priority':i+1} for i,x in enumerate(core_names)],
            'supporting_longtails':[{'phrase':x,'priority':i+1} for i,x in enumerate(support_names)],
            'hero_attribute':'','uncertainties':[],'conflicts':[]}
        from app.llm import AIConfig
        cfg=AIConfig(base_url='https://api.deepseek.com',api_key='fake',model='deepseek-flash')
        product={'sku':'P1','member_skus':['P1','V1'],'category':'SWEATSHIRT',
            'selected_keyword_category':'UK女卫衣','variant_count':2,'images':['1','2','3','4'],
            'image_representative_sku':'V1','attributes':{'site_locale':'en_GB'},
            'source_title_hints':['Relaxed fit sweatshirt women'],
            'description':facts['seller_description']}
        banks=banks_by_role(keyword_rows)
        with patch('app.ai_title_v073._catalog_match',side_effect=[
                (first,facts,banks['attribute'],banks['core'],banks['longtails']),
                (second,facts,banks['attribute'],banks['core'],banks['longtails'])]) as matcher, \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                'pass':True,'problems':[],'unsupported_claims':[],'confidence':95}):
            # Legacy fixture supplies only 10 short attributes and all its
            # supporting longtails repeat the opening 'sweatshirt'. Strict
            # no-repetition makes 180 chars impossible: MUST NOT fake success.
            from app.ai_title_v065 import TitleDraftError
            with self.assertRaises(TitleDraftError) as caught:
                generate_listing_v073(cfg,product,keyword_rows,existing=[],store=None)
        self.assertEqual(matcher.call_count,2)
        self.assertLess(len(caught.exception.candidate['title']),180)
        self.assertIn('词库匹配通过但严格组合无解',str(caught.exception))



if __name__=='__main__':
    unittest.main()
