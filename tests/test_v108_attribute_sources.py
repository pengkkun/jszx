"""Verified uploaded-workbook, longtail-fragment and AI-fallback regression."""
import copy
import random
import unittest
from app.attribute_sources_v108 import build_attribute_pool,verify_attribute_row
from app.winter_bottoms_v101 import generate_winter_listing,validate_winter_title
from tests.test_v103_visual_signatures import CHECKED,CLOUD


def facts(**values):
    return {k:{'value':v,'confidence':'high','evidence':'Photo 1 shows '+v}
            for k,v in values.items()}

class AttributeSourcesV108(unittest.TestCase):
    def test_standalone_excel_attributes_are_not_forced_to_include_product_noun(self):
        source=[{'phrase':'High Waisted','role':'attribute','sources':['new.xlsx!E5']},
                {'phrase':'Elastic Waist','role':'attribute','sources':['new.xlsx!E6']},
                {'phrase':'Fluffy','role':'attribute','sources':['new.xlsx!E7']},
                {'phrase':'Fleece Lined','role':'attribute','sources':['new.xlsx!E8']}]
        observations=facts(rise='high waist',waistband='elastic waistband',surface_texture='visible fluffy pile',
                           inner_lining_visible='fluffy lining exposed')
        pool,stats=build_attribute_pool(source,observations)
        self.assertEqual({r['phrase'] for r in pool},{'High Waisted','Elastic Waist','Fluffy','Fleece Lined'})
        self.assertEqual(stats['excel_attribute'],4)
        self.assertTrue(all(verify_attribute_row(r,observations) for r in pool))

    def test_extract_individual_contiguous_fragments_from_longtail_not_unsupported_colour(self):
        original='Black High Waisted Elastic Waist Trousers'
        src=[{'phrase':original,'role':'longtail','sources':['old.xlsx!K15']}]
        observations=facts(rise='high waist',waistband='elastic waist')
        pool,_=build_attribute_pool(src,observations)
        self.assertEqual({r['phrase'] for r in pool},{'High Waisted','Elastic Waist'})
        for item in pool:
            self.assertEqual(item['origin_kind'],'excel_longtail_fragment')
            self.assertEqual(item['derived_from'],original)
            a,b=item['span']
            self.assertEqual(original[a:b],item['phrase'])
            self.assertTrue(verify_attribute_row(item,observations))
        tampered=copy.deepcopy(pool[0]);tampered['span']=[0,5]
        self.assertFalse(verify_attribute_row(tampered,observations))

    def test_multi_source_same_attribute_keeps_both_excel_cells(self):
        bank=[{'phrase':'Elastic Waist','role':'attribute','sources':['11.3.xlsx!E6']},
              {'phrase':'Elastic Waist','role':'attribute','sources':['8.14.xlsx!X9']}]
        context=facts(waistband='elastic waistband')
        rows,_=build_attribute_pool(bank,context)
        self.assertEqual(len(rows),1)
        self.assertEqual(set(rows[0]['sources']),{'11.3.xlsx!E6','8.14.xlsx!X9'})
        self.assertTrue(verify_attribute_row(rows[0],context))
        tampered=copy.deepcopy(rows[0]);tampered['sources'].append('fake.xlsx!A1')
        self.assertFalse(verify_attribute_row(tampered,context))

    def test_thermal_category_is_allowed_but_not_unverified_fibre(self):
        bank=[{'phrase':x,'role':'attribute','sources':[f'x.xlsx!A{i}']}
              for i,x in enumerate(['Warm','Winter','Thermal','Thick','Cotton','Fleece Lined'])]
        rows,_=build_attribute_pool(bank,{},thermal=True)
        self.assertEqual({r['phrase'] for r in rows},{'Warm','Winter','Thermal'})
        self.assertTrue(all(verify_attribute_row(x,{},thermal=True) for x in rows))
        self.assertFalse(any(verify_attribute_row(x,{},thermal=False) for x in rows))

    def test_no_checked_or_animal_pattern_from_fluff_image(self):
        bank=[{'phrase':p,'role':'attribute','sources':['mixed.xlsx!D4']}
              for p in ('Plaid','Checked','Fluffy','Warm')]
        rows,_=build_attribute_pool(bank,facts(pattern='no plaid, check or printed motifs',
                                    surface_texture='plush fluffy cloud-like raised surface'),thermal=True)
        self.assertNotIn('Plaid',{x['phrase'] for x in rows})
        self.assertNotIn('Checked',{x['phrase'] for x in rows})
        self.assertIn('Fluffy',{x['phrase'] for x in rows})

    def test_real_combined_bank_selected_title_uses_excel_and_visual_and_audits(self):
        from tests.test_v101_phase2_winter_integration import Phase2Tests,REAL_VISION
        Phase2Tests.setUpClass()
        cat='UK女士保暖长裤'
        title,assigned,issues=generate_winter_listing(None,Phase2Tests.product,Phase2Tests.bank[cat],cat,
                        vision_facts=REAL_VISION[cat],rng=random.Random(8))
        self.assertFalse(issues,(title,issues))
        self.assertTrue(180<=len(title)<=195)
        selected=assigned['selected_composition']['attributes']
        self.assertTrue(any(x['origin_kind']=='excel_attribute' for x in selected),selected)
        self.assertTrue(any(x['origin_kind']=='excel_longtail_fragment' for x in selected),selected)
        self.assertTrue(any(x['origin_kind']=='ai_visual' for x in selected),selected)
        self.assertTrue(all(x.get('source') for x in selected))
        self.assertEqual(validate_winter_title(title,assigned),[])
        target=next(i for i,x in enumerate(selected) if x['origin_kind']=='excel_attribute')
        bad=copy.deepcopy(assigned)
        bad['selected_composition']['attributes'][target]['source']='fake.xlsx!C1'
        self.assertTrue(any('词表来源' in e for e in validate_winter_title(title,bad)))

    def test_no_attribute_claim_when_only_original_title_says_thermal_material(self):
        b=[{'phrase':'Fleece Lined','role':'attribute','sources':['wordbank.xlsx!E4']}]
        rows,_=build_attribute_pool(b,{},trusted={},thermal=True)
        self.assertFalse(rows)

if __name__=='__main__':unittest.main()
