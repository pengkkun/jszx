"""v0.7.7 user-feedback regressions: single image, colour trims, fleece, roots.

The synthetic data asserts deterministic source/character rules; no test
claims to be a live DeepSeek evaluation of the user's three private SKUs.
"""
import unittest
from unittest.mock import patch
from app.policy_v077 import (strip_variant_markers,variant_safe_tail_bank,
    approve_custom_longtails,is_material_forbidden)
from app.ai_title_v073 import (_validate_match,_catalog_match,
    _verify_v073_bank_choice,_make_assigned)
from app.title_v073 import (VERSION,_canonical_roots,validate_v073_title,
    validate_source_provenance)
from app.longtail_selection import longtail_pair_errors
from app.compose_v076 import plan_single_pair
from app.families import common_facts
from app.keywords import make_keyword,normalized
from app.llm import AIConfig
from app.title_v063 import banks_by_role
import json


def row(phrase,kind='attribute',source='UK女卫衣词表.xlsx!A2'):
    value=make_keyword(phrase,source)
    value['kind']=kind
    return value


def evidence(**visual):
    return {'sku':'TEST','locale':'en_GB','product_type':'UK女卫衣',
            'verified_visual_observations':visual,'documented_attributes':{}}


class V077PhotoAndVariantTests(unittest.TestCase):
    def test_one_representative_main_photo_only(self):
        p={'sku':'P','images':[],'attributes':{'site_locale':'en_GB'}}
        a={'sku':'A','parent_sku':'P','images':['main-a','detail-a1','detail-a2'],
           'attributes':{'site_locale':'en_GB','colour':'Pink'}}
        b={'sku':'B','parent_sku':'P','images':['main-b','detail-b1'],
           'attributes':{'site_locale':'en_GB','colour':'Black'}}
        shared=common_facts([p,a,b],'P')
        self.assertEqual(shared['images'],['main-a'])
        self.assertEqual(shared['variant_count'],3)

    def test_one_image_actually_sent_to_visual_api(self):
        bank={'attribute':[row('Ribbed','attribute')],
              'core':[row('Sweatshirt','core')],
              'longtails':[row('womens zip sweatshirt','longtail'),row('long sleeve pullover','traffic')]}
        seen={}
        def call(config,messages,**kwargs):
            bits=messages[1]['content']
            seen['images']=[x for x in bits if x.get('type')=='image_url']
            seen['system']=messages[0]['content']
            return json.dumps({'visual_observations':{'cuffs':'Ribbed cuffs'},
                'primary_longtails':['womens zip sweatshirt','long sleeve pullover'],
                'matched_attributes':[],'matched_core_terms':['Sweatshirt'],
                'supporting_longtails':[],'alternate_primary_pairs':[]})
        product={'sku':'TEST','category':'UK女卫衣',
            'attributes':{'site_locale':'en_GB'},
            'images':['https://example.test/main.jpg','https://example.test/detail1.jpg']}
        with patch('app.ai_title_v073.chat',side_effect=call):
            _,ev,_,_,_=_catalog_match(AIConfig(model='vision_mock'),product,bank)
        self.assertEqual(len(seen['images']),1)
        self.assertEqual(seen['images'][0]['image_url']['detail'],'high')
        self.assertEqual(ev['image_count'],1)
        self.assertIn('ONE representative product MAIN photo',seen['system'])

    def test_colour_size_removal_only_with_original_source(self):
        samples=[row('womens pink half zip sweatshirt size 12','longtail','UK!A63'),
                 row('black womens jumper UK 14','hot','UK!A64')]
        cleaned=variant_safe_tail_bank(samples,variant_count=4)
        self.assertEqual([x['phrase'] for x in cleaned],
            ['womens half zip sweatshirt','womens jumper'])
        self.assertEqual(cleaned[0]['derived_from'],samples[0]['phrase'])
        self.assertEqual(cleaned[0]['sources'],samples[0]['sources'])
        self.assertEqual(strip_variant_markers('Womens green hoodie XL')[0],'Womens hoodie')
        self.assertEqual(strip_variant_markers('Lightweight Ribbed Hem')[0], 'Lightweight Ribbed Hem')

    def test_variant_trim_provenance_cannot_forge_other_words(self):
        original=row('womens pink half zip sweatshirt size 12','longtail','Bank!A4')
        derived=variant_safe_tail_bank([original],4)[0]
        template={'bank_attribute_terms':[],'bank_core_terms':[],
            'bank_longtail_terms':[derived], 'original_longtail_terms':[original],
            'title_longtails':[derived], 'composition_parts':[],
            'no_custom_attributes_or_keywords':True}
        self.assertEqual(validate_source_provenance(template),[])
        forged=dict(derived,phrase='womens long sleeve fleece sweatshirt')
        template['bank_longtail_terms']=[forged]
        template['title_longtails']=[forged]
        self.assertTrue(any('变体删词来源' in x for x in validate_source_provenance(template)))


class V077TruthAndLongtailTests(unittest.TestCase):
    def test_no_materials_even_when_seller_documents_them(self):
        for x in ('Cotton','Polyester','Wool','Linen','Denim','Faux Leather'):
            self.assertTrue(is_material_forbidden(x,{'fabric':f'{x} composition on label'}))
        self.assertFalse(is_material_forbidden('Ribbed Cuffs',{'cuffs':'Ribbed cuffs'}))

    def test_fleece_visible_yes_inner_lined_only_if_visible(self):
        self.assertTrue(is_material_forbidden('Fleece',{'surface':'smooth knit surface'}))
        self.assertFalse(is_material_forbidden('Fleece',{'surface':'Fleece pile visible on outer face'}))
        self.assertTrue(is_material_forbidden('Fleece Lined',{'surface':'fleece surface visible on the exterior'}))
        self.assertFalse(is_material_forbidden('Fleece Lined',{'inner':'Fleece lining visible inside turned collar'}))
        self.assertIsNone(_verify_v073_bank_choice('Cotton','Cotton 100%',
                {'cotton':row('Cotton')},evidence(fabric='Cotton 100%'), 'en_GB'))
        observed=evidence(inner='Fleece lining visible inside turned collar')
        self.assertIsNotNone(_verify_v073_bank_choice('Fleece Lined',
                'Fleece lining visible inside turned collar',
                {'fleece lined':row('Fleece Lined')},observed,'en_GB'))

    def test_custom_longtail_requires_positive_visible_quote(self):
        ev=evidence(neck='Stand collar with short front zip and metal pull')
        good={'phrase':'womens stand collar zip sweatshirt',
              'evidence_quote':'Stand collar with short front zip and metal pull'}
        accepted=approve_custom_longtails([good],ev,'UK女卫衣',variants=4)
        self.assertEqual([x['phrase'] for x in accepted],[good['phrase']])
        self.assertTrue(accepted[0]['custom'])
        bad=[{'phrase':'womens waterproof cotton sweatshirt',
              'evidence_quote':good['evidence_quote']},
             {'phrase':'womens fleece lined sweatshirt',
              'evidence_quote':good['evidence_quote']},
             {'phrase':'womens v neck pullover',
              'evidence_quote':good['evidence_quote']},
             {'phrase':'womens pink stand collar sweatshirt',
              'evidence_quote':good['evidence_quote']}]
        self.assertFalse(approve_custom_longtails(bad,ev,'UK女卫衣',variants=4))

    def test_custom_longtail_resolves_when_bank_pair_is_invalid(self):
        ev=evidence(neck='Stand collar with short front zip and metal pull',
                    pocket='Ribbed cuffs and pocket shape visible')
        first='womens stand collar zip sweatshirt'
        second='long sleeve pullover pockets'
        # Second tail additionally needs grounded long sleeve: add it explicitly.
        ev['verified_visual_observations']['sleeves']='Long sleeve pullover pockets shown'
        res={'primary_longtails':[first,second],
             'custom_primary_longtails':[
                 {'phrase':first,'evidence_quote':ev['verified_visual_observations']['neck']},
                 {'phrase':second,'evidence_quote':ev['verified_visual_observations']['sleeves']}],
             'matched_attributes':[{'phrase':'Ribbed','evidence_quote':'Ribbed cuffs and pocket shape visible'}],
             'matched_core_terms':['Top'], 'supporting_longtails':[],
             'alternate_primary_pairs':[]}
        attrs=[row('Ribbed')]; cores=[row('Top','core')]
        p={'sku':'TEST','category':'UK女卫衣','selected_keyword_category':'UK女卫衣','variant_count':4}
        bank=[]
        primary,*_= _validate_match(res,attrs,cores,bank,ev,p,allow_custom=True)
        self.assertEqual([x['phrase'] for x in primary],[first,second])
        self.assertTrue(all(x['custom'] for x in primary))
        with self.assertRaises(Exception):
            _validate_match(res,attrs,cores,bank,ev,p,allow_custom=False)

    def test_repeated_audience_and_semantic_sweater_roots_rejected(self):
        self.assertTrue(longtail_pair_errors('womens sweatshirt zip',
            'womens mock neck sweatshirt',strict=True))
        self.assertTrue(longtail_pair_errors('womens ribbed sweatshirt',
            'long sleeve sweaters',strict=True))
        self.assertEqual(_canonical_roots('Sweatshirt'),_canonical_roots('Jumper'))
        self.assertEqual(_canonical_roots('Sweatshirt'),_canonical_roots('Sweaters'))


class V077LengthAndRepeatTests(unittest.TestCase):
    ATTRS=['Ribbed Cuffs','Curved Hem','Side Pockets','Flat Shoulder Seam',
           'Textured Front Panel','Contrast Decorative Stitching',
           'Smooth Back Finish','Raised Fabric Pattern',
           'Relaxed Silhouette','Wide Waistband','Dropped Shoulders',
           'Decorative Side Seams','Short Front Closure','High Stand Collar']

    def test_single_core_front_repeat_only_as_last_resort(self):
        attrs=[dict(row(x),priority=1) for x in self.ATTRS]
        cores=[dict(row('Sweatshirt','core'),priority=1)]
        tails=[{'phrase':'womens quarter zip sweatshirt','sources':['TAIL!A2']},
               {'phrase':'long sleeve pullover','sources':['TAIL!A3']}]
        strict=plan_single_pair(tails,attrs,cores,[],locale='en_GB')
        self.assertFalse(180<=len(strict[0])<=195)
        relaxed=plan_single_pair(tails,attrs,cores,[],locale='en_GB',
              allow_category_ending_repeat=True,max_steps=19,max_states=600)
        self.assertTrue(180<=len(relaxed[0])<=195)
        self.assertEqual(relaxed[-1]['core_repeat_kind'],'front_category')
        self.assertEqual(relaxed[3][-1]['phrase'],'Sweatshirt')
        e=evidence(details=' '.join(self.ATTRS))
        product={'sku':'P','category':'UK女卫衣','images':['main'],'variant_count':2}
        banks={'attribute':attrs,'core':cores,'longtails':tails,'original_longtail_terms':tails}
        assigned=_make_assigned(product,e,banks,tails,attrs,cores,[],'',
            relaxed[0],relaxed[1],relaxed[2],relaxed[3],relaxed[4],'',[],[])
        errors,warnings=validate_v073_title(relaxed[0],assigned,'en_GB')
        self.assertFalse(errors,errors)
        self.assertTrue(warnings)
        self.assertTrue(assigned['core_reuse_exception'])

    def test_original_user_bad_title_fails_length_and_root_ledger(self):
        bad=('Women\'s Sweatshirt Without Hood Womens Mock Neck Sweatshirt '
             'Long-Sleeved Comfortable Fashion Jumper Collar Pockets Ribbed '
             'Sweaters Short Casual Trendy Regular Fit Loose Solid Lined Top')
        roots=_canonical_roots(bad)
        self.assertIn('sweatshirt',roots)
        self.assertEqual(bad.count(' Sweatshirt'),2)
        self.assertIn('Womens',bad)
        self.assertTrue(is_material_forbidden('Lined',{'photo':'smooth knit surface'}))

if __name__=='__main__':unittest.main()

class V077PipelineIntegrationTests(unittest.TestCase):
    def test_mocked_multistage_pipeline_writes_187_from_colour_trim_and_one_core(self):
        from app.ai_title_v073 import generate_listing_v073
        from app.title_v063 import banks_by_role
        from app.llm import AIConfig
        attrs=V077LengthAndRepeatTests.ATTRS
        inventory=[row(x,'attribute','UK.xlsx!C2') for x in attrs]
        bank=inventory+[row('Sweatshirt','core','UK.xlsx!A2'),
                        row('womens pink quarter zip sweatshirt size 12','traffic','UK.xlsx!A63'),
                        row('long sleeve pullover','longtail','UK.xlsx!A64')]
        p={'sku':'P','category':'UK女卫衣','variant_count':4,'images':['photo'],
           'member_skus':['P','C1','C2','C3'],'attributes':{'site_locale':'en_GB'}}
        match={'primary_longtails':['womens quarter zip sweatshirt','long sleeve pullover'],
               'alternate_primary_pairs':[], 'matched_core_terms':['Sweatshirt'],
               'matched_attributes':[{'phrase':x,'evidence_quote':' '.join(attrs),'priority':1}
                                     for x in attrs], 'supporting_longtails':[],
               'uncertainties':[]}
        ev=evidence(details=' '.join(attrs))
        def fake_catalog(_cfg,_p,banks,_store=None,feedback=''):
            return match,ev,banks['attribute'],banks['core'],banks['longtails']
        with patch('app.ai_title_v073._catalog_match',side_effect=fake_catalog),\
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            result,_,a,issues=generate_listing_v073(AIConfig(model='mock'),p,bank)
        self.assertEqual(len(result),187)
        self.assertTrue(result.endswith(' Sweatshirt'))
        self.assertEqual(a['title_longtails'][0]['phrase'],'womens quarter zip sweatshirt')
        self.assertEqual(a['title_longtails'][0]['derived_from'],
                         'womens pink quarter zip sweatshirt size 12')
        self.assertTrue(a['core_reuse_exception'])
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
        self.assertTrue(any('复用' in x for x in issues))
        self.assertFalse(any(x in result.casefold() for x in ('pink','cotton','polyester')))

    def test_two_well_separated_bank_core_uses_are_emergency_only(self):
        a=['Ribbed Cuffs','Curved Hem','Side Pockets','Flat Shoulder Seam',
           'Textured Panel','Contrast Stitching','Smooth Finish','Relaxed Design Fit']
        attrs=[dict(row(x),priority=1) for x in a]
        cores=[dict(row('Top','core'),priority=1)]
        tails=[{'phrase':'womens quarter zip sweatshirt','sources':['BANK!A1']},
               {'phrase':'long sleeve pullover','sources':['BANK!A2']}]
        strict=plan_single_pair(tails,attrs,cores,[],max_states=600,max_steps=19)
        self.assertEqual(len(strict[0]),177)
        rescued=plan_single_pair(tails,attrs,cores,[],max_states=600,max_steps=19,
                                 allow_category_ending_repeat=True,allow_core_repeat=True)
        self.assertEqual(len(rescued[0]),181)
        self.assertEqual(rescued[0].split().count('Top'),2)
        self.assertEqual(rescued[-1]['core_repeat_kind'],'separated_core')
        ev=evidence(details=' '.join(a))
        p={'sku':'P','images':['photo'],'category':'UK女卫衣'}
        assigned=_make_assigned(p,ev,{'attribute':attrs,'core':cores,'longtails':tails},
                    tails,attrs,cores,[],'',rescued[0],rescued[1],rescued[2],
                    rescued[3],rescued[4],'',[],[])
        errors,warnings=validate_v073_title(rescued[0],assigned,'en_GB')
        self.assertEqual(errors,[],errors)
        self.assertTrue(any('复用' in x for x in warnings))
