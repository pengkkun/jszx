"""v0.8.2: strict, offline tests for automatic evidence-attribute refill."""
import unittest
from unittest.mock import patch
from app.attribute_refill_v082 import refill_short_plan
from app.title_v070 import title_case_en
from app.title_v073 import _render_parts, VERSION_V082, validate_v073_title
from app.ai_title_v073 import _plan_all_pairs, generate_listing_v073
from app.llm import AIConfig
from tests.test_v081 import (P, E, MATCH, BANK_ATTRIBUTES, BANK_CORE,
                             TAILS, kw)


FRONT = [kw('womens zip neck top'), kw('long sleeve casual wear')]
BASE_ATTRS = [kw('Large Front Pouch', 'attribute'), kw('Ribbed Wrist Cuffs', 'attribute')]
EXTRA_ATTRS = [
    kw('Plain Minimalist Style','attribute'), kw('Relaxed Everyday Fit','attribute'),
    kw('Carefully Finished Seams','attribute'), kw('Wide Waistband','attribute'),
    kw('Classic Autumn Styling','attribute'), kw('Dropped Shoulder Shape','attribute'),
    kw('Designed For Layering','attribute'), kw('Lightweight Everyday Top','attribute'),
]
ENDING = kw('Sweatshirt', 'core')


def plan_short():
    parts=([{'type':'primary_longtail','phrase':x['phrase'],'connector_before':''} for x in FRONT]
        + [{'type':'attribute','phrase':x['phrase'],'connector_before':''} for x in BASE_ATTRS]
        + [{'type':'ending_core','phrase':ENDING['phrase'],'connector_before':'',
            'reuse_exception':False,'repeat_kind':''}])
    title=_render_parts(parts)
    front=title_case_en(' '.join(x['phrase'] for x in FRONT))
    chosen=[{'type':'attribute','phrase':x['phrase'],'connector_before':'','priority':3}
            for x in BASE_ATTRS]
    return (title,front,chosen,parts,'',{'candidate_terms':9,'best_length':len(title),
                                        'core_after_opening':1,'excluded_by_opening_count':0,
                                        'excluded_by_opening':[],'blocked_roots':[]})


class LocalRefillTests(unittest.TestCase):
    def test_missing_characters_are_filled_using_only_existing_verified_attributes(self):
        original=plan_short()
        out=refill_short_plan(original,BASE_ATTRS+EXTRA_ATTRS,{},max_additions=6)
        self.assertTrue(180<=len(out[0])<=195,(len(out[0]),out[0],out[5]))
        self.assertEqual(out[1],original[1])
        self.assertEqual(out[3][:len(original[3])-1],original[3][:-1])
        self.assertEqual(out[3][-1],original[3][-1])
        self.assertEqual(out[0],_render_parts(out[3]))
        self.assertTrue(out[0].endswith('Sweatshirt'))
        self.assertEqual(out[5]['attribute_refill']['result_characters'],len(out[0]))
        original_roots={x['phrase'] for x in BASE_ATTRS+EXTRA_ATTRS}
        self.assertTrue(all(x in original_roots for x in out[5]['attribute_refill']['added']))

    def test_repeated_phrases_and_conflicting_features_are_not_added(self):
        base=plan_short()
        rows=[kw('Ribbed Wrist Cuffs','attribute'),kw('Crew Neck','attribute'),
              kw('Extra Large Front Pouch','attribute'),kw('Classic Autumn Styling','attribute')]
        evidence={'verified_visual_observations':{'neck':'Half zip stand collar'}}
        result=refill_short_plan(base,rows,evidence,max_additions=3)
        self.assertEqual(result[0],base[0])
        self.assertNotIn('Crew Neck',str(result[5]))
        self.assertNotIn('Extra Large Front Pouch',str(result[5]['attribute_refill']['added']))

    def test_no_valid_attributes_does_not_forge_filler_or_loop(self):
        original=plan_short()
        out=refill_short_plan(original,[],{},max_expansions=20)
        self.assertEqual(out[0],original[0])
        self.assertEqual(out[5]['attribute_refill']['expansions'],0)
        self.assertFalse(out[5]['attribute_refill']['added'])

    def test_budget_is_respected(self):
        original=plan_short()
        out=refill_short_plan(original,EXTRA_ATTRS,{},max_additions=6,
                              beam_width=4,max_expansions=12)
        self.assertLessEqual(out[5]['attribute_refill']['expansions'],12)


class ProductionRoutingTests(unittest.TestCase):
    def test_planner_refills_before_ai_completion(self):
        primary=FRONT
        attrs=BASE_ATTRS+EXTRA_ATTRS
        evidence={'locale':'en_GB','verified_visual_observations':{'details':'stand collar and pouch pocket'},
                  'product_type':'UK女卫衣'}
        match={'primary_longtails':[x['phrase'] for x in primary],
               'alternate_primary_pairs':[],'supporting_longtails':[]}
        def selected(*args,**kwargs):
            return primary,attrs,[ENDING],[] ,''
        with patch('app.ai_title_v073._validate_match',side_effect=selected),\
             patch('app.compose_v076.plan_single_pair',return_value=plan_short()):
            result, chosen, a, cores, supports, hero, count=_plan_all_pairs(
                match,evidence,attrs,[ENDING],primary,
                {'sku':'P','category':'UK女卫衣'},
                v081=True,v082=True)
        self.assertTrue(180<=len(result[0])<=195,(len(result[0]),result[0]))
        self.assertTrue(result[5]['attribute_refill']['added'])
        self.assertEqual(chosen,primary)
        self.assertEqual(cores[0]['phrase'],'Sweatshirt')

    def test_v082_full_generation_without_ai_rewrite_still_audits_source(self):
        with patch('app.ai_title_v073._catalog_match',return_value=(MATCH,E,BANK_ATTRIBUTES,BANK_CORE,TAILS)),\
             patch('app.ai_title_v073._quality_review_v073',return_value={
                 'pass':True,'problems':[],'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v073(
                AIConfig(model='mock'),P,BANK_ATTRIBUTES+BANK_CORE+TAILS,v082=True)
        self.assertEqual(assigned['writer_rule_version'],VERSION_V082)
        self.assertTrue(180<=len(title)<=195)
        self.assertEqual(validate_v073_title(title,assigned)[0],[])
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)


if __name__=='__main__':unittest.main()

class ActualUploadedKeywordFixtureTests(unittest.TestCase):
    """Offline fixed-source fixture from the supplied 10-Nov-2026 keyword workbook.

    The attribute evidence is a MANUALLY STRUCTURED visual test fixture, not an
    assertion that a live DeepSeek call interpreted the picture correctly.
    """
    def test_actual_excel_longtails_and_main_photo_attributes_refill_then_audit(self):
        from app.policy_v081 import approve_visual_terms
        from app.title_v073 import COPY_MODE_V073,validate_source_provenance
        from app.longtitle import validate_long_title
        product=dict(P,variant_count=1)
        primary=[
            {'phrase':'womens quarter zip top',
             'source':'UK女卫衣词表.xlsx/卖家精灵流量词!A79'},
            {'phrase':'mock neck sweatshirt',
             'source':'UK女卫衣词表.xlsx/卖家精灵流量词!E140'}]
        # Two precise phrase locations and Jumper A17 were checked against the
        # user's real workbook, not generated by the model.
        core={'phrase':'Jumper','source':'UK女卫衣词表.xlsx/词根属性!A17'}
        photo_attributes=['With A Front Kangaroo Pocket','Long Sleeves',
             'Ribbed Cuffs And Hem','Loose Fit','In Solid Colour',
             'For Casual Everyday Wear','As An Autumn Winter']
        evidence={'locale':'en_GB','product_type':'UK女卫衣',
            'verified_visual_observations':{
                str(i):value for i,value in enumerate(photo_attributes+['Pullover'])},
            'documented_attributes':{}}
        approved=approve_visual_terms([{'phrase':x,'evidence_quote':x}
                       for x in photo_attributes],evidence,product,'attribute')
        core_visual=approve_visual_terms([{'phrase':'Pullover',
                        'evidence_quote':'Pullover'}],evidence,product,'core')
        self.assertEqual(len(approved),7)
        self.assertEqual(len(core_visual),1)
        base_parts=([{'type':'primary_longtail','phrase':x['phrase'],
                     'connector_before':''} for x in primary]
                  +[{'type':'attribute','phrase':x,'connector_before':''}
                     for x in photo_attributes[:4]]
                  +[{'type':'core','phrase':'Pullover','connector_before':''}]
                  +[{'type':'ending_core','phrase':'Jumper','connector_before':'',
                      'reuse_exception':True,'repeat_kind':'front_category'}])
        short=_render_parts(base_parts)
        result=(short,_render_parts(base_parts[:2]),
                [{'type':'attribute','phrase':x,'connector_before':'','priority':2}
                    for x in photo_attributes[:4]]+
                [{'type':'core','phrase':'Pullover','connector_before':'','priority':2}],
                base_parts,'',{'candidate_terms':7})
        self.assertLess(len(short),180)
        filled=refill_short_plan(result,approved,evidence)
        title,front,chosen,parts,hero,info=filled
        self.assertTrue(180<=len(title)<=195,(len(title),title,info))
        self.assertEqual(front,title_case_en(' '.join(x['phrase'] for x in primary)))
        self.assertEqual(parts[-1]['phrase'],'Jumper')
        self.assertEqual(len(info['attribute_refill']['added']),3)
        self.assertEqual(title,_render_parts(parts))
        selected_attr=[x['phrase'] for x in chosen if x['type']=='attribute']
        selected_core=[x['phrase'] for x in chosen if x['type']=='core']
        assigned={'copy_mode':COPY_MODE_V073,'writer_rule_version':VERSION_V082,
          'title_longtails':primary,'mobile_title':front,'extension':title[len(front):].strip(),
          'used_bank_attributes':selected_attr,'used_core_terms':selected_core,
          'ending_core':'Jumper','hero_feature':'','used_supporting_longtails':[],
          'composition_parts':parts,'core_reuse_exception':True,
          'core_reuse_kind':'front_category','bank_attribute_terms':approved,
          'bank_core_terms':[core]+core_visual,'bank_longtail_terms':primary,
          'original_longtail_terms':primary,
          'custom_attributes':[x for x in approved if x['phrase'] in selected_attr],
          'custom_keywords':core_visual,'variant_count':1,'evidence':evidence,
          'attribute_refill':info['attribute_refill'],
          'no_custom_attributes_or_keywords':False,
          'semantic_review':{'pass':True,'problems':[],'unsupported_claims':[]}}
        self.assertEqual(validate_source_provenance(assigned),[])
        self.assertEqual(validate_v073_title(title,assigned)[0],[])
        problems=validate_long_title(product,title,assigned,[],front,assigned['extension'])
        self.assertFalse([x for x in problems if x.startswith('错误：')],problems)

    def test_tampered_refill_provenance_is_rejected(self):
        from app.title_v073 import VERSION_V082
        data={'writer_rule_version':VERSION_V082,'attribute_refill':{'added':['Imaginary Attribute']},
              'title_longtails':[],'composition_parts':[{'type':'attribute','phrase':'Solid'},
                {'type':'ending_core','phrase':'Top'}], 'used_bank_attributes':['Solid']}
        errors,_=validate_v073_title('Solid Top',data)
        self.assertTrue(any('智能补足' in x for x in errors),errors)
