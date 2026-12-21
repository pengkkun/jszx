"""v0.8.0 regressions inspired by real task #34 (164/100 chars)."""
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from app.keywords import make_keyword
from app.ai_title_v073 import (_validate_match,_plan_all_pairs,_ai_complete_with_bank,
                                 _compatible_cores)
from app.policy_v080 import (normalize_audience,derived_tail,audit_derived_tail,
                             expand_source_pairs,compatible_core_bank,violating_brands,
                             _noun_conflict)
from app.title_v073 import validate_source_provenance, validate_v073_title, VERSION_V080
from app.llm import AIConfig


def row(p,kind='longtail',source='UK女卫衣词表.xlsx / 卖家精灵流量词!A63'):
    x=make_keyword(p,source);x['kind']=kind
    return x

CORE=[row(p,'core','UK女卫衣词表.xlsx/词根属性!A2') for p in
      ('Sweatshirt','Top','Jumper','Hoodies','Raincoat','Fashionwear','Clothing','Outdoorwear')]
SOURCES=[row('Oversized Sweatshirt for Women'),
         row('Loose Long Sleeve Crew Neck Casual Sweatshirt Women'),
         row('Ribbed Cuffs Casual Jumper'),row('Front Zip Pullover Style')]
PRODUCT={'sku':'SKU','category':'UK女卫衣','selected_keyword_category':'UK女卫衣',
         'variant_count':4,'attributes':{'site_locale':'en_GB'}}
EVIDENCE={'sku':'SKU','product_type':'UK女卫衣','locale':'en_GB',
          'verified_visual_observations':{'neck':'crew neck','fit':'oversized loose fit',
             'sleeves':'long sleeves','surface':'ribbed cuffs','construction':'No hood visible'},
          'documented_attributes':{}}

class TestV080BankDerivation(unittest.TestCase):
    def test_gender_forms_are_deleted_instead_of_repeating(self):
        cleaned, removed=normalize_audience('Loose Long Sleeve for Women')
        self.assertEqual(cleaned,'Loose Long Sleeve')
        self.assertEqual(removed,['Women'])
        cleaned, removed=normalize_audience('Womens Ribbed Sweatshirt')
        self.assertEqual(cleaned,'Ribbed Sweatshirt')

    def test_dynamic_core_swap_and_gender_edit_preserve_exact_source(self):
        proposed=derived_tail(SOURCES[1],SOURCES,CORE,'UK女卫衣',
                              remove_gender=True,replace_with='Fashionwear')
        self.assertIsNotNone(proposed)
        self.assertIn('Fashionwear',proposed['phrase'])
        self.assertNotIn('Women',proposed['phrase'])
        self.assertTrue(audit_derived_tail(proposed,SOURCES,CORE,'UK女卫衣'))
        fake=dict(proposed,phrase='Invented Branded Fashionwear')
        self.assertFalse(audit_derived_tail(fake,SOURCES,CORE,'UK女卫衣'))
        fake=dict(proposed,v080_operations=dict(proposed['v080_operations'],gender_removed=['FAKE']))
        self.assertFalse(audit_derived_tail(fake,SOURCES,CORE,'UK女卫衣'))

    def test_pair_planning_one_gender_and_replacement_from_real_core_pool(self):
        pair,stat=expand_source_pairs([SOURCES[:2]],{'supporting_longtails':[]},
                                      SOURCES,SOURCES,CORE,PRODUCT,EVIDENCE)
        self.assertGreater(len(pair),0)
        self.assertTrue(any('Top' in ' '.join(x['phrase'] for x in p) for p in pair))
        short=[row('Womens Sweatshirt'),row('Loose Casual Sweatshirt Women')]
        alternatives,_=expand_source_pairs([short],{'supporting_longtails':[]},short,short,CORE,PRODUCT,EVIDENCE)
        self.assertTrue(any('Fashionwear' in ' '.join(x['phrase'] for x in p) for p in alternatives))
        from app.policy_v080 import AUDIENCE
        self.assertTrue(all(len(AUDIENCE.findall(' '.join(x['phrase'] for x in p)))<=1
                            for p in pair))
        self.assertTrue(all(len(' '.join(x['phrase'] for x in p))<=75 for p in pair))
        self.assertFalse(stat['has_extra_ai_request'])

    def test_no_hood_is_not_a_hoodie_even_when_text_mentions_hood(self):
        selected=compatible_core_bank(CORE,PRODUCT,EVIDENCE)
        names=[x['phrase'] for x in selected]
        self.assertNotIn('Hoodies',names)
        self.assertNotIn('Raincoat',names)
        self.assertIn('Fashionwear',names)
        self.assertIn('Clothing',names)
        self.assertTrue(_noun_conflict('Womens Hoodies With No Hood','UK女卫衣'))
        self.assertIsNone(derived_tail(SOURCES[0],SOURCES,CORE,'UK女卫衣',
                                       replace_with='Hoodies',facts='No hood visible'))

    def test_brand_default_and_user_extended_lists(self):
        self.assertIn('nike',violating_brands('NIKE Ribbed Hooded Sweatshirt'))
        self.assertIn('the north face',violating_brands('The-North-Face style'))
        self.assertNotIn('nike',violating_brands('Pikenikefree Cotton'))
        with TemporaryDirectory() as d:
            p=Path(d)/'banned.txt';p.write_text('MyBrandX\n#comment\n',encoding='utf-8')
            self.assertIn('mybrandx',violating_brands('MyBrandX Shirt',p))
        self.assertIsNone(derived_tail(row('Nike Sweatshirt Women'),
                                       [row('Nike Sweatshirt Women')],CORE,'UK女卫衣',remove_gender=True))

    def test_attributes_are_real_bank_after_ai_completion(self):
        attributes=[row('Ribbed','attribute'),row('Casual','attribute')]
        tails=SOURCES
        banks={'attribute':attributes,'core':CORE,'longtails':tails}
        request={'matched_attributes':[{'phrase':'Ribbed','evidence_quote':'ribbed cuffs'},
                 {'phrase':'Cotton 100 percent','evidence_quote':'ribbed cuffs'}],
                 'matched_core_terms':['Fashionwear','Raincoat'],
                 'supporting_longtails':['Ribbed Cuffs Casual Jumper', 'Invented Trendy'],
                 'proposed_full_title':'Nike Invented Fashionwear',
                 'alternate_primary_pairs':[[SOURCES[0]['phrase'],SOURCES[1]['phrase']]]}
        with patch('app.ai_title_v073._json_call',return_value=request) as model:
            merged=_ai_complete_with_bank(AIConfig(model='mock'),
               {'primary_longtails':[SOURCES[0]['phrase'],SOURCES[1]['phrase']],
                'matched_attributes':[],'matched_core_terms':[],'supporting_longtails':[]},
                EVIDENCE,banks,PRODUCT,'Womens Sweatshirt')
        self.assertEqual([x['phrase'] for x in merged['matched_attributes']],['Ribbed'])
        self.assertEqual(merged['supporting_longtails'][0],'Ribbed Cuffs Casual Jumper')
        self.assertNotIn('Invented Trendy',merged['supporting_longtails'])
        self.assertTrue(all('image' not in str(x).lower() for x in model.call_args.args[2].keys()))

    def test_model_matched_derived_pair_survives_source_validation(self):
        compatible=compatible_core_bank(CORE,PRODUCT,EVIDENCE)
        edited=derived_tail(SOURCES[1],SOURCES,compatible,'UK女卫衣',remove_gender=True,
                           replace_with='Top',facts='No hood visible')
        matched={'primary_longtails':[SOURCES[0],edited],
                 'matched_attributes':[{'phrase':'Ribbed','evidence_quote':'ribbed cuffs'}],
                 'matched_core_terms':['Top'], 'supporting_longtails':[]}
        attrs=[row('Ribbed','attribute','UK女卫衣词表.xlsx/词根属性!C2')]
        p,a,c,s,hero=_validate_match(matched,attrs,CORE,SOURCES,EVIDENCE,PRODUCT,
                                     v080=True,original_tails=SOURCES)
        self.assertEqual(len(p),2)
        self.assertTrue(p[1]['v080_operations']['remove_gender'])
        self.assertEqual(p[1]['replacement_bank_core'],'Top')

    def test_new_title_audit_rejects_multiple_gender_and_banned_brands(self):
        # This is an independent hard gate, even if the title is long enough.
        assigned={'writer_rule_version':VERSION_V080,'evidence':EVIDENCE,
                  'title_longtails':[],'bank_core_terms':CORE,'composition_parts':[]}
        errs,_=validate_v073_title('Nike Womens Sweatshirt for Women',assigned)
        self.assertTrue(any('品牌' in e for e in errs))
        self.assertTrue(any('性别' in e for e in errs))

    def test_no_fabric_or_unverified_brand_slips_into_completion_pool(self):
        # The final compiler does not accept a model's text as source data.
        attrs=[row('Ribbed','attribute')]
        unsafe=derived_tail(row('Adidas Sweatshirt Women'),
                             [row('Adidas Sweatshirt Women')],CORE,'UK女卫衣',
                             remove_gender=True)
        self.assertIsNone(unsafe)

if __name__=='__main__':unittest.main()

class TestV080FullPipeline(unittest.TestCase):
    def setUp(self):
        self.features=['Ribbed','Collar','Casual','Loose','Solid','Button','Pockets',
                 'Comfortable','Soft','Oversized','Streetwear','Trendy','Cute',
                 'High Neck','Contrast Piping','Embroidered Detail','Thumbhole Cuffs',
                 'Drop Shoulder','Metal Pull Tab','Drawstring','Ruched Hem',
                 'Slouchy Fit','Warm','Winter','Thermal']
        self.attrs=[row(x,'attribute',f'UK女卫衣词表.xlsx/词根属性!C{i+2}')
                    for i,x in enumerate(self.features)]
        self.core=[row(x,'core',f'UK女卫衣词表.xlsx/词根属性!A{i+2}')
                   for i,x in enumerate(['Top','Sweatshirt','Jumper','Sweaters',
                                         'Fashionwear','Clothing'])]
        self.sources=SOURCES[:2]
        self.evidence={**EVIDENCE,'verified_visual_observations':{
                         str(i):x for i,x in enumerate(self.features)}}
        self.product={**PRODUCT,'member_skus':['SKU','CHILD'],'images':['photo.png'],
                      'image_representative_sku':'SKU'}
        self.match={'primary_longtails':[x['phrase'] for x in self.sources],
                    'matched_attributes':[{'phrase':x,'evidence_quote':x,
                                           'priority':i%5+1}
                                          for i,x in enumerate(self.features)],
                    'matched_core_terms':['Top','Sweatshirt'],
                    'alternate_primary_pairs':[],'supporting_longtails':[]}

    def test_full_generation_and_structural_audit(self):
        from app.ai_title_v073 import generate_listing_v073
        from app.title_v073 import validate_v073_title
        from app.llm import AIConfig
        with patch('app.ai_title_v073._catalog_match',return_value=(
             self.match,self.evidence,self.attrs,self.core,self.sources)) as vision, \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}) as review:
            title,_,assigned,issues=generate_listing_v073(
                AIConfig(model='mock'),self.product,self.attrs+self.core+self.sources)
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        from app.policy_v080 import AUDIENCE
        self.assertEqual(len(AUDIENCE.findall(title)),1,title)
        self.assertNotIn('Hoodies',title)
        self.assertEqual(assigned['writer_rule_version'],VERSION_V080)
        self.assertFalse([i for i in issues if i.startswith('错误：')],issues)
        errors,_=validate_v073_title(title,assigned,'en_GB')
        self.assertEqual(errors,[])
        self.assertEqual(vision.call_count,1)
        self.assertEqual(review.call_count,1)
        self.assertTrue(any(x.get('v080_operations') for x in assigned['title_longtails']))

    def test_export_parent_child_title_without_overwriting_highlights(self):
        from app.ai_title_v073 import generate_listing_v073
        from app.excel_io import export_template
        from app.llm import AIConfig
        from openpyxl import Workbook,load_workbook
        with patch('app.ai_title_v073._catalog_match',return_value=(
             self.match,self.evidence,self.attrs,self.core,self.sources)), \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(
                AIConfig(model='mock'),self.product,self.attrs+self.core+self.sources)
        assigned['selected_site_locale']='en_GB'
        with TemporaryDirectory() as td:
            src=Path(td)/'source.xlsx';out=Path(td)/'done.xlsx'
            w=Workbook();ws=w.active
            ws.append(['settings=contentLanguageTag=en_GB']);ws.append([]);ws.append([])
            ws.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            ws.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                'item_name#1.value','item_highlight#1.value'])
            ws.append(['SAMPLE','','Example','Example H'])
            ws.append(['SKU','','Old parent','Keep parent H'])
            ws.append(['CHILD','SKU','Old child','Keep child H'])
            w.save(src);w.close()
            result=export_template(src,out,[{'sku':'SKU','title':title,'assigned':assigned,
                        'issues':issues,'approved':True}],copy_mode='long_title',sync_variations=True)
            self.assertEqual(result['rows'],2,result)
            o=load_workbook(out)
            self.assertEqual(o.active['C7'].value,title)
            self.assertEqual(o.active['C8'].value,title)
            self.assertEqual(o.active['D7'].value,'Keep parent H')
            self.assertEqual(o.active['D8'].value,'Keep child H')
            o.close()

class TestV080CompletionRecovery(TestV080FullPipeline):
    def test_short_twice_then_ai_selects_new_bank_attrs_and_reaches_length(self):
        from app.ai_title_v073 import generate_listing_v073
        from app.llm import AIConfig
        first=dict(self.match,matched_attributes=[{'phrase':'Ribbed','evidence_quote':'Ribbed'},
                                                   {'phrase':'Collar','evidence_quote':'Collar'}])
        # One model call after short local compositions. AI is never allowed to
        # add the fabricated non-bank `Magic Fabric` attribute.
        supplements={'matched_attributes':[
            {'phrase':x,'evidence_quote':x,'priority':2}
            for x in self.features if x not in ('Ribbed','Collar')]+[
            {'phrase':'Magic Fabric','evidence_quote':'Magic Fabric'}],
            'supporting_longtails':[],'matched_core_terms':['Top'],
            'alternate_primary_pairs':[], 'proposed_full_title':'Only a reference'}
        from app import ai_title_v073 as pipeline
        original_validate=pipeline._validate_match
        completed=[False]
        def budgeted_validate(*args,**kwargs):
            primary,attrs,cores,support,hero=original_validate(*args,**kwargs)
            return (primary,attrs if completed[0] else attrs[:2],cores,support,hero)
        def model_completion(*args,**kwargs):
            completed[0]=True
            return supplements
        with patch('app.ai_title_v073._catalog_match',return_value=(
                  first,self.evidence,self.attrs,self.core,self.sources)) as photo, \
             patch('app.ai_title_v073._validate_match',side_effect=budgeted_validate), \
             patch('app.ai_title_v073._json_call',side_effect=model_completion) as rescue, \
             patch('app.ai_title_v073._quality_review_v073',return_value={
                  'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(AIConfig(model='mock'),
                                     self.product,self.attrs+self.core+self.sources)
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertNotIn('Magic Fabric',title)
        self.assertEqual(photo.call_count,2)
        self.assertEqual(rescue.call_count,1)
        self.assertIn('v0.8.0',rescue.call_args.kwargs.get('stage',''))
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
