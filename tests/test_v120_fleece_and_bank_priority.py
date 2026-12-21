"""v0.10.20: user's task75 review: no generic opacity; fleece is evidenced second priority."""
import unittest
from app.attribute_priority_v120 import fleece_lining_proof, generic_title_errors
from app.attribute_sources_v108 import build_attribute_pool, verify_attribute_row
from app.universal_title_contract import validate_universal_title_contract
from app.winter_bottoms_v101 import _candidate_claims_valid, _evidence_summary
from app.winter_visual_signature_v103 import signature_covered, observed_signature


def obs(**fields):
    return {k:{'value':v,'evidence':'Photo 2 shows '+v,'confidence':'high'} for k,v in fields.items()}


class Task75FleecePriorityTests(unittest.TestCase):
    def test_global_opaque_banned_even_no_saved_plan(self):
        self.assertTrue(any('Opaque Appearance' in x for x in generic_title_errors('Elastic Waist Opaque Appearance Lounge Trousers')))
        self.assertTrue(any('Opaque Appearance' in x for x in validate_universal_title_contract('Opaque Appearance',{})))
        self.assertFalse(generic_title_errors('Opaque Fabric?'))  # only the banned generic label

    def test_generic_vision_fillers_removed_even_if_model_mentions_them(self):
        f=obs(fabric_surface='smooth exterior',opacity_visible='opaque, non see-through',
              inner_lining_visible='white fluffy pile at turned-up cuffs')
        suggestions,_,_= _evidence_summary(f,{'attributes':{}})
        text={r['phrase'] for r in suggestions}
        self.assertNotIn('Opaque Appearance',text)
        self.assertNotIn('Smooth Fabric Surface',text)
        self.assertNotIn('Smooth Textile Finish',text)
        self.assertIn('Fluffy Inner Lining',text)
        pool,_=build_attribute_pool([],f,thermal=True,visual_attributes=suggestions)
        self.assertNotIn('Opaque Appearance',{x['phrase'] for x in pool})

    def test_exact_fleece_in_actual_cuff_is_allowed_with_excel_source(self):
        f=obs(inner_lining_visible='Fleece lining inside the actual turned-up cuff')
        bank=[{'phrase':'Fleece Lined','role':'attribute','source':'fleece.xlsx!D2'}]
        self.assertIsNotNone(fleece_lining_proof(f,{}))
        pool,stats=build_attribute_pool(bank,f,thermal=True)
        self.assertEqual(len(pool),1)
        self.assertEqual(pool[0]['phrase'],'Fleece Lined')
        self.assertEqual(pool[0]['origin_kind'],'excel_attribute')
        self.assertTrue(pool[0]['thermal_second_priority'])
        self.assertTrue(verify_attribute_row(pool[0],f,thermal=True))
        self.assertTrue(_candidate_claims_valid('Fleece Lined Trousers','UK女士保暖长裤',[],{'lining'}, {},f))
        self.assertTrue(signature_covered('Fleece Lined',{'signature_key':'lining_fluffy'}))

    def test_verified_supplier_fleece_can_be_used_without_photo_proof(self):
        trusted={'verified_lining_material':'100% fleece-lined inner lining'}
        self.assertIsNotNone(fleece_lining_proof({},trusted))
        rows,_=build_attribute_pool([{'phrase':'Fleece Lined','role':'attribute','source':'a.xlsx!C4'}],{},trusted=trusted,thermal=True)
        self.assertEqual(len(rows),1)
        self.assertTrue(verify_attribute_row(rows[0],{},trusted=trusted,thermal=True))

    def test_fleece_from_high_confidence_photo_if_bank_has_no_exact_word(self):
        f=obs(inner_lining_visible='fleece lining sewn into the turned-out actual garment cuff')
        suggestions,_,_=_evidence_summary(f,{'attributes':{}})
        rows,_=build_attribute_pool([],f,visual_attributes=suggestions,thermal=True)
        fleece=next(x for x in rows if x['phrase']=='Fleece Lined')
        self.assertEqual(fleece['origin_kind'],'ai_visual')
        self.assertTrue(fleece['thermal_second_priority'])

    def test_fluffy_inner_lining_qualifies_for_commercial_fleece_lined(self):
        f=obs(inner_lining_visible='Yes, white fluffy pile visible at the turned-out cuffs')
        self.assertIsNotNone(fleece_lining_proof(f,{}))
        rows,_=build_attribute_pool([{'phrase':'Fleece Lined','role':'attribute','source':'a.xlsx!E3'}],f,thermal=True)
        self.assertIn('Fleece Lined',{x['phrase'] for x in rows})
        self.assertTrue(_candidate_claims_valid('Fleece Lined Trousers','UK女士保暖长裤',[],{'lining'}, {},f))
        self.assertIsNone(fleece_lining_proof({},{}))  # thermal category cannot fabricate fleece

    def test_fleece_like_or_graphic_not_accepted(self):
        f=obs(inner_lining_visible='fleece-like lining inside cuff, material not confirmed as fleece')
        self.assertIsNone(fleece_lining_proof(f,{}))
        graphic=obs(inner_lining_visible='fleece lining only in separate illustrated swatch, not on real garment')
        self.assertIsNone(fleece_lining_proof(graphic,{}))

    def test_excel_attribute_first_then_source_fragment_then_visual(self):
        f=obs(waistband='elastic waistband and drawstring tied to front',rise='high rise',leg_length='full length')
        bank=[{'phrase':'Elastic Waist','role':'attribute','source':'a.xlsx!A1'},
              {'phrase':'Full Length Trousers','role':'longtail','source':'a.xlsx!B7'}]
        visual=[{'phrase':'High Waist Design','feature':'rise','source':'AI主图:rise'}]
        rows,_=build_attribute_pool(bank,f,visual_attributes=visual,thermal=True)
        source={x['phrase']:x['origin_kind'] for x in rows}
        self.assertEqual(source['Elastic Waist'],'excel_attribute')
        self.assertEqual(source['Full Length'],'excel_longtail_fragment')
        self.assertEqual(source['High Waist Design'],'ai_visual')

    def test_workout_not_generically_banned(self):
        self.assertEqual(generic_title_errors('Workout Pants Relaxed Fit Elastic Waistband'),[])
        self.assertTrue(any('相邻重复' in x for x in generic_title_errors('Workout Workout Pants')))

if __name__=='__main__': unittest.main()
