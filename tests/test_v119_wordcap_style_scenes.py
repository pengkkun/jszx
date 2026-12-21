"""v119: user acceptance tests for universal repetition + subtype source/scene rules."""
import json
import random
import unittest
from pathlib import Path

from app.title_word_cap import word_counts, word_cap_issues
from app.two_stage_format_v117 import audit, reconstruct
from app.universal_title_contract import validate_universal_title_contract
from app.winter_bottoms_semantics_v119 import appearance_flags, scene_allowed, garment_alias_allowed
from app.winter_bottoms_v101 import (
    _candidate_claims_valid, _core_semantic_family, _primary_verified_product,
    _focal_phrase_matches, _rank_core_paths, generate_winter_listing,
    validate_winter_title,
)
from app.keyword_library_v102 import winter_workbook_rows, WINTER_CATEGORY

ROOT = Path(__file__).resolve().parents[1]


def fact(**fields):
    return {k: {'value': value, 'confidence': 'high', 'evidence': 'Test fixture '+value}
            for k,value in fields.items()}


class V119SmallUnitTests(unittest.TestCase):
    def test_exact_word_cap_casefold_and_punctuation(self):
        self.assertEqual(word_counts('Pants pants PANTS'), {'pants': 3})
        self.assertFalse(word_cap_issues('Pants pants PANTS'))
        self.assertIn('4 次', word_cap_issues('Pants pants PANTS pants')[0])
        self.assertIn('4 次', word_cap_issues('Pants-pants, pants PANTS')[0])
        self.assertFalse(word_cap_issues('Pants Pants Pants Trousers Trousers Trousers'))

    def test_universal_and_independent_audit_both_reject_fourth_repeat(self):
        bad = 'Pants Pants Pants Pants'
        self.assertTrue(any('最多 3 次' in x for x in validate_universal_title_contract(bad, {})))
        tails=['Pants for Women','Pants for Ladies']
        groups=[{'attributes':['Elastic Waist Pants','Side Pockets'],'core':'Loose Pants'}]
        result=audit(reconstruct(tails,groups),tails,groups)
        self.assertTrue(any('最多 3 次' in x for x in result.errors),result.errors)

    def test_tight_legging_shape_permits_yoga_style_but_not_functional_claim(self):
        fitted=fact(garment_type='Leggings', leg_shape='Skinny/fitted',leg_fit='Skinny')
        self.assertTrue(appearance_flags(fitted)['leggings'])
        self.assertTrue(scene_allowed('Yoga Pants',fitted))
        self.assertTrue(scene_allowed('Gym Leggings',fitted))
        self.assertTrue(_candidate_claims_valid('Yoga Pants','UK女士紧身裤',[],set(),{},fitted))
        self.assertFalse(_candidate_claims_valid('Compression Yoga Pants','UK女士紧身裤',[],set(),{},fitted))
        self.assertFalse(scene_allowed('Cycling Leggings',fitted))
        self.assertFalse(scene_allowed('Running Leggings',fitted))

    def test_sport_style_requires_athletic_body_not_any_elastic_waist(self):
        jogger=fact(garment_type='Joggers',waistband='Elastic Drawstring Waist',leg_cuffs='Ribbed cuffs')
        lounge=fact(garment_type='Pajama lounge trousers',waistband='Elastic Drawstring Waist',leg_cuffs='Plain hems')
        denim=fact(garment_type='Denim trousers',leg_shape='Flaring below knee',waistband='Front button')
        self.assertTrue(scene_allowed('Sports Joggers',jogger))
        self.assertFalse(scene_allowed('Sports Trousers',lounge))
        self.assertFalse(scene_allowed('Sports Pants',denim))
        self.assertFalse(scene_allowed('Work Trousers',denim))
        self.assertFalse(scene_allowed('Cycle Pants',denim))
        self.assertFalse(garment_alias_allowed('Sweatpants',lounge))

    def test_subtypes_and_role_names_not_false_garment(self):
        fitted=fact(garment_type='Leggings',leg_shape='Skinny')
        self.assertFalse(garment_alias_allowed('Tights for Women',fitted))
        self.assertTrue(garment_alias_allowed('Underlayer Leggings',fitted))
        self.assertFalse(_candidate_claims_valid('Underlayer','UK女士紧身裤',[],set(),{},fitted))
        self.assertTrue(_candidate_claims_valid('Underlayer Leggings','UK女士紧身裤',[],set(),{},fitted))
        self.assertFalse(_candidate_claims_valid('Softshell Pants','UK女士紧身裤',[],set(),{},fitted))

    def test_true_aliases_collapse_and_distinct_queries_survive(self):
        self.assertEqual(_core_semantic_family('Yoga Pants'),_core_semantic_family('Yoga Leggings'))
        self.assertNotEqual(_core_semantic_family('Yoga Pants'),_core_semantic_family('Full Length Leggings'))
        self.assertNotEqual(_core_semantic_family('Casual Trousers'),_core_semantic_family('Thermal Trousers'))

    def test_flaring_vision_recognised_as_primary_style(self):
        visual=fact(garment_type='Flared jeans / trousers',leg_shape='fitted through thigh, flaring below knee')
        self.assertEqual(_primary_verified_product(visual),'flared')
        self.assertTrue(_focal_phrase_matches('Flared Pants for Women','flared'))

    def test_source_fragment_from_non_core_row_keeps_excel_ref(self):
        visual=fact(garment_type='Flared trousers',leg_shape='flared from knee')
        rows=[{'phrase':'Casual Pants for Women','role':'hot','source':'trusted.xlsx!B12'}]
        result,_=_rank_core_paths(rows,'UK女士保暖长裤',visual,'Womens Trousers',[],set(),{})
        derived=[x for x in result if x['phrase']=='Casual Pants']
        self.assertTrue(derived,result)
        self.assertEqual(derived[0]['source'],'trusted.xlsx!B12')
        self.assertEqual(derived[0]['core_derivation']['matched_subspan'],'Casual Pants')


class V119Task73Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store={}
        for name in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            rows,_=winter_workbook_rows(ROOT/'data/uk_winter_bottoms/sources'/name)
            for r in rows:
                store.setdefault(r['normalized'], {'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']})
        cls.bank=list(store.values())
        cls.cases=json.loads((ROOT/'tests/fixtures/task73_logged_ai_observations.json').read_text())

    def test_task73_all_three_standard_titles_use_three_core_words_when_feasible(self):
        for case in self.cases:
            with self.subTest(sku=case['sku']):
                visual=fact(**case['confirmed_visual_fields'])
                title,assigned,issues=generate_winter_listing(None,{'images':[],'attributes':{}},self.bank,
                    WINTER_CATEGORY,vision_facts=visual,rng=random.Random(73))
                self.assertFalse(issues, (case['sku'],issues))
                self.assertTrue(180<=len(title)<=195)
                self.assertFalse(word_cap_issues(title))
                self.assertFalse(validate_winter_title(title,assigned))
                self.assertGreaterEqual(len(assigned['selected_composition']['cores']),3)
                self.assertEqual(assigned['selected_composition']['search_phase'],'standard')
                self.assertTrue(all(len(g['attributes'])==2 for g in
                         assigned['selected_composition']['cycle_groups']))
                self.assertFalse('Cycle Pants' in title)
                self.assertFalse('Work Trousers' in title)


if __name__=='__main__':
    unittest.main()
