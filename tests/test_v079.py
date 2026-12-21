"""v0.7.9 regression: source-aware core substitution, flexible audience, warmth."""
import unittest
from unittest.mock import patch
from app.longtail_selection import longtail_pair_errors
from app.policy_v079 import (category_replacements,audit_replaced_tail,
                              warmth_allowed)
from app.policy_v077 import is_material_forbidden,variant_safe_tail_bank
from app.ai_title_v073 import _validate_match,_plan_all_pairs,_verify_v073_bank_choice
from app.title_v073 import validate_source_provenance,VERSION_V079,VERSION_V080
from app.keywords import make_keyword
from app.llm import AIError


def bank(value,kind='longtail',source='UK女卫衣词表.xlsx / 卖家精灵流量词!A63'):
    item=make_keyword(value,source);item['kind']=kind
    return item

FIRST='Oversized Sweatshirt for Women'
SECOND='Loose Long Sleeve Crew Neck Casual Sweatshirt'
PRODUCT={'sku':'STYLE','category':'UK女卫衣','selected_keyword_category':'UK女卫衣',
         'variant_count':4, 'attributes':{'site_locale':'en_GB'}}
EVIDENCE={'sku':'STYLE','product_type':'UK女卫衣','locale':'en_GB',
          'verified_visual_observations':{'fit':'Oversized Loose silhouette',
              'neck':'Crew Neck','sleeve':'Long Sleeve','style':'Casual design'},
          'documented_attributes':{}}

class AudienceRepeatTests(unittest.TestCase):
    def test_women_womens_singular_and_plural_allowed_in_two_real_tails(self):
        first='Womens Loose Fit Sweatshirt'
        second='Women Crew Neck Casual Top'
        self.assertEqual(longtail_pair_errors(first,second,strict=True,
                                              allow_audience_repeat=True),[])
        self.assertTrue(longtail_pair_errors(first,second,strict=True))
        self.assertTrue(longtail_pair_errors('Women', 'Womens Loose Top',strict=True,
                                              allow_audience_repeat=True))

    def test_sweatshirt_duplicate_requires_bank_replacement(self):
        self.assertTrue(longtail_pair_errors('Oversized Sweatshirt for Women',
                         'Loose Long Sleeve Crew Neck Casual Sweatshirt',strict=True,
                         allow_audience_repeat=True))
        self.assertEqual(longtail_pair_errors(FIRST,
                  'Loose Long Sleeve Crew Neck Casual Top',strict=True,
                  allow_audience_repeat=True),[])

class SourceTrackedCoreSwapTests(unittest.TestCase):
    def test_core_replacement_from_bank_preserves_origin(self):
        original=bank(SECOND,source='UK女卫衣词表.xlsx / 长尾词!A61')
        core=[bank('Top','core','UK女卫衣词表.xlsx / 词根属性!A2'),
              bank('Raincoat','core','UK女卫衣词表.xlsx / 词根属性!A8')]
        replacements=category_replacements(original,core,'UK女卫衣')
        self.assertEqual([x['phrase'] for x in replacements],
                         ['Loose Long Sleeve Crew Neck Casual Top'])
        self.assertEqual(replacements[0]['sources'],original['sources'])
        self.assertEqual(replacements[0]['derived_from'],original['phrase'])
        self.assertTrue(audit_replaced_tail(replacements[0],[original],core,'UK女卫衣'))
        forged=dict(replacements[0],phrase='Loose Long Sleeve Waterproof Top')
        self.assertFalse(audit_replaced_tail(forged,[original],core,'UK女卫衣'))
        forged=dict(replacements[0],category_replacement={'from':'Sweatshirt','to':'Raincoat'},
                    phrase=original['phrase'].replace('Sweatshirt','Raincoat'))
        self.assertFalse(audit_replaced_tail(forged,[original],core,'UK女卫衣'))

    def test_trimmed_colour_and_size_then_swap_preserves_original_trace(self):
        original=bank('pink Loose Long Sleeve Sweatshirt size 12',source='XLSX!A31')
        trimmed=variant_safe_tail_bank([original],variant_count=4)[0]
        result=category_replacements(trimmed,[bank('Top','core')],'UK女卫衣')[0]
        self.assertEqual(result['phrase'],'Loose Long Sleeve Top')
        self.assertTrue(audit_replaced_tail(result,[original],[bank('Top','core')],'UK女卫衣'))
        self.assertFalse(audit_replaced_tail(result,[],[bank('Top','core')],'UK女卫衣'))

    def test_provenance_validator_accepts_derived_and_rejects_forged(self):
        original=bank(SECOND)
        core=bank('Top','core')
        derived=category_replacements(original,[core],'UK女卫衣')[0]
        assigned={'writer_rule_version':VERSION_V079,
                  'bank_longtail_terms':[derived],
                  'original_longtail_terms':[original],
                  'bank_core_terms':[core], 'bank_attribute_terms':[],
                  'title_longtails':[derived], 'used_bank_attributes':[],
                  'used_core_terms':[], 'used_supporting_longtails':[],
                  'composition_parts':[], 'no_custom_attributes_or_keywords':True,
                  'evidence':EVIDENCE}
        self.assertEqual(validate_source_provenance(assigned),[])
        assigned['bank_longtail_terms']=[dict(derived,phrase='Unsupported Cotton Style')]
        assigned['title_longtails']=assigned['bank_longtail_terms']
        self.assertTrue(validate_source_provenance(assigned))

    def test_match_and_pair_planner_generates_derived_pair_locally(self):
        original=[bank(FIRST),bank(SECOND),bank('Womens Relaxed Fit Top')]
        core=[bank('Top','core'),bank('Sweatshirt','core')]
        attrs=[bank('Ribbed','attribute')]
        response={'primary_longtails':[FIRST,SECOND],
                  'matched_attributes':[], 'matched_core_terms':['Top'],
                  'supporting_longtails':[], 'alternate_primary_pairs':[]}
        # Validate a direct category-swapped source pair; model never wrote it.
        derived=category_replacements(original[1],core,'UK女卫衣')[0]
        candidate=dict(response,primary_longtails=[FIRST,derived])
        primary,*_= _validate_match(candidate,attrs,core,original,EVIDENCE,PRODUCT,v079=True)
        self.assertEqual(primary[1]['phrase'],derived['phrase'])
        self.assertEqual(primary[1]['category_replacement']['to'],'Top')
        # Mock only the beam search: this tests the actual auto-pair entrance.
        seen=[]
        def fake_compose(chosen,*args,**kwargs):
            seen.append([x['phrase'] for x in chosen]); title=' '.join(x['phrase'] for x in chosen)
            return (title,title,[],[], '',{'candidate_terms':0,'core_after_opening':0,
                         'excluded_by_opening_count':0,'excluded_by_opening':[],'blocked_roots':[]})
        with patch('app.compose_v076.plan_single_pair',side_effect=fake_compose):
            _plan_all_pairs(response,EVIDENCE,attrs,core,original,PRODUCT,v079=True)
        self.assertTrue(any(x[1]==derived['phrase'] for x in seen),seen)

class WarmthBankTests(unittest.TestCase):
    def test_warm_thermal_winter_in_sweatshirt_bank(self):
        for word in ('Warm','Cosy','Winter','Thermal','Cold Weather'):
            self.assertTrue(warmth_allowed(word,'UK女卫衣',{}),word)
        self.assertFalse(is_material_forbidden('Thermal',{},'UK女卫衣'))
        self.assertTrue(is_material_forbidden('Thermal',{},'UK外套'))
        self.assertFalse(warmth_allowed('Warm','UK雨衣',{}))
        self.assertFalse(warmth_allowed('Cotton Warm','UK女卫衣',{}))
        self.assertFalse(warmth_allowed('Heated','UK女卫衣',{}))
        self.assertTrue(warmth_allowed('Fleece Lined','UK女卫衣',
                          {'inside':'Fleece lining visible inside collar'}))
        self.assertFalse(warmth_allowed('Fleece Lined','UK女卫衣',
                          {'outside':'Fleece texture visible on outer surface'}))

    def test_unmatched_bank_warmth_is_added_as_category_appropriate(self):
        core=[bank('Top','core')]
        attrs=[bank('Warm','attribute'),bank('Thermal','attribute'),
               bank('Cotton','attribute'),bank('Fleece Lined','attribute')]
        longtails=[bank('Womens Loose Sweatshirt'),bank('Long Sleeve Relaxed Top')]
        response={'primary_longtails':[longtails[0]['phrase'],longtails[1]['phrase']],
                  'matched_attributes':[], 'matched_core_terms':['Top'],
                  'supporting_longtails':[], 'alternate_primary_pairs':[]}
        _,selected,*_= _validate_match(response,attrs,core,longtails,EVIDENCE,PRODUCT,v079=True)
        terms=[x['phrase'] for x in selected]
        self.assertIn('Warm',terms)
        self.assertIn('Thermal',terms)
        self.assertNotIn('Cotton',terms)
        self.assertNotIn('Fleece Lined',terms)

if __name__=='__main__': unittest.main()

class V079RealComposerIntegration(unittest.TestCase):
    """Do not mock the planner or provenance validator in this integration."""
    def test_actual_187_title_with_category_swap_audits_all_source(self):
        from app.ai_title_v073 import _make_assigned
        from app.title_v073 import validate_v073_title
        from app.longtitle import validate_long_title
        features=['Ribbed','Collar','Casual','Loose','Solid','Button','Pockets',
                  'Comfortable','Soft','Oversized','Streetwear','Trendy','Cute',
                  'High Neck','Contrast Piping','Embroidered Detail','Thumbhole Cuffs',
                  'Drop Shoulder','Metal Pull Tab','Drawstring','Ruched Hem',
                  'Slouchy Fit','Warm','Winter','Thermal']
        attrs=[bank(x,'attribute',f'UK女卫衣词表.xlsx / 词根属性!C{i+2}')
               for i,x in enumerate(features)]
        tails=[bank(FIRST),bank(SECOND)]
        cores=[bank(x,'core','UK女卫衣词表.xlsx / 词根属性!A2')
               for x in ['Top','Sweatshirt','Jumper','Sweaters']]
        e={**EVIDENCE,'verified_visual_observations':
           {str(i):x for i,x in enumerate(features)}}
        p={**PRODUCT,'member_skus':['STYLE','CHILD'],'images':['main.png']}
        response={'primary_longtails':[FIRST,SECOND],
                  'matched_attributes':[{'phrase':x,'evidence_quote':x,
                                         'priority':i%5+1} for i,x in enumerate(features)],
                  'matched_core_terms':['Top','Sweatshirt'],
                  'alternate_primary_pairs':[],'supporting_longtails':[]}
        result,chosen,matched,matched_core,support,hero,pairs=_plan_all_pairs(
            response,e,attrs,cores,tails,p,v079=True)
        title,front,selected,parts,hero_used,stats=result
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertIn('Casual Top',front)
        self.assertEqual(chosen[1]['category_replacement']['to'],'Top')
        assigned=_make_assigned(p,e,{'attribute':attrs,'core':cores,
             'longtails':tails,'original_longtail_terms':tails},chosen,matched,
             matched_core,support,hero,title,front,selected,parts,hero_used,'',[],[])
        self.assertEqual(assigned['writer_rule_version'],VERSION_V080)
        errors,warnings=validate_v073_title(title,assigned,'en_GB',[])
        self.assertEqual(errors,[],errors)
        self.assertFalse([x for x in validate_long_title(p,title,assigned,
             mobile_part=front,extension=assigned['extension']) if x.startswith('错误：')])
        self.assertIn('Warm',[x['phrase'] for x in matched])
        self.assertTrue(any(x.get('category_replacement') for x in
                            assigned['bank_longtail_terms']))

    def test_real_planner_repeated_audience_can_enter_final_title(self):
        from app.compose_v076 import plan_single_pair
        a=bank('Womens Oversized Sweatshirt')
        b=bank('Women Loose Long Sleeve Crew Neck Casual Top')
        attrs=[bank(x,'attribute') for x in ['Pockets','Warm','Ribbed',
                         'Trendy','Cute','Contrast Piping','Metal Pull Tab',
                         'Thumbhole Cuffs','Embroidered Detail','Drop Shoulder',
                         'Ruched Hem','Slouchy Fit','Streetwear']]
        core=[bank('Jumper','core')]
        result=plan_single_pair([a,b],attrs,core,[],allow_audience_repeat=True,
            allow_category_ending_repeat=True,enforce_natural_runs=True)
        title=result[0]
        self.assertTrue(title.startswith('Womens Oversized Sweatshirt Women Loose'),title)
        self.assertEqual(title.casefold().count('women'),2)
        self.assertGreaterEqual(len(title),160)
