"""v0.10.3 regression: source workbooks + evidence-bound visual hero features.

Mocked high-confidence observations based on the two user screenshots; this
suite does NOT assert the remote images have been read by a visual model.
"""
import random
import unittest
from pathlib import Path
from app.winter_bottoms_v101 import (
    VERSION, _verified, _evidence_summary, _candidate_claims_valid,
    _conflicts_with_verified_construction, generate_winter_listing,
    validate_winter_title)
from app.winter_visual_signature_v103 import observed_signature,visual_claim_errors
from app.keyword_phrase_derivation_v100 import derive_keyword_phrase

CAT='UK女士保暖长裤'

def v(txt,confidence='high'):
    return {'value':txt,'confidence':confidence,'evidence':'Photo shows '+txt}

CHECKED = {
    'pattern':v('distinct black and white plaid checked squares'),
    'leg_shape':v('wide leg'), 'leg_length':v('full length'),
    'rise':v('high waist'), 'waistband':v('elastic waistband'),
    'leg_cuffs':v('uncuffed straight open hems'),
    'pockets':v('side pockets'), 'fit':v('relaxed fit'),
    'closure':v('front zip fastening'), 'opacity_visible':v('opaque'),
}
CLOUD = {
    'pattern':v('plain fabric with no checked or plaid pattern'),
    'surface_texture':v('plush fluffy pillowy cloud-like raised pile appearance'),
    'leg_shape':v('wide leg'), 'leg_length':v('full length'),
    'rise':v('high waist'), 'waistband':v('elastic waistband'),
    'leg_cuffs':v('uncuffed straight open hems'),
    'fit':v('relaxed fit'), 'opacity_visible':v('opaque'),
}

BASIC_BANK = [
    {'phrase':x,'role':'longtail','sources':[f'UK保暖裤.xlsx!C{i}']}
    for i,x in enumerate([
        'Womens Wide Leg Trousers','Womens Lounge Pants',
        'Plaid Check Pattern Trousers for Women','Womens Plaid Checked Trousers',
        'Womens Winter Trousers','Womens Elastic Waist Trousers',
        'Womens High Waist Bottoms','Loose Fit Wide Leg Trousers',
        'Womens Fluffy Plush Trousers','Womens Cloud Like Loungewear Pants',
        'Fluffy Lounge Pants for Women','Womens Straight Leg Pants',
        'Womens Soft Casual Trousers','Womens Trousers with Pockets',
        'Womens Full Length Pants','Women Casual Lounge Pants',
        'Womens Elasticated Waist Trousers','Womens Loose Leg Bottoms',
    ],1)
]+[{'phrase':'Womens Trousers','role':'core','sources':['UK保暖裤.xlsx!D3']}]

class VisualSignatureTests(unittest.TestCase):
    def test_plaid_is_a_primary_feature(self):
        hits=observed_signature(_verified(CHECKED))
        self.assertEqual(hits[0]['signature_key'],'pattern_checked')
        self.assertIn('Plaid',hits[0]['phrase'])

    def test_cloud_look_is_appearance_not_unverified_material(self):
        hits=observed_signature(_verified(CLOUD))
        self.assertEqual([x['signature_key'] for x in hits],['texture_plush'])
        self.assertIn('Cloud-Like',hits[0]['phrase'])
        self.assertFalse(any('Fleece Lining' in x['phrase'] for x in hits))

    def test_negative_checked_does_not_become_positive_checked(self):
        facts=_verified(CLOUD)
        suggestions,features,_=_evidence_summary(facts,{})
        self.assertFalse(any('Checked' in x['phrase'] or 'Plaid' in x['phrase'] for x in suggestions))
        self.assertNotIn('pattern_checked',features)
        self.assertTrue(visual_claim_errors('Womens Checked Pattern Detail Trousers',facts))

    def test_unverified_plush_claim_rejected(self):
        facts=_verified(CHECKED)
        suggestions,features,trusted=_evidence_summary(facts,{})
        self.assertFalse(_candidate_claims_valid('Womens Cloud Like Fluffy Trousers',CAT,suggestions,features,trusted))

    def test_unverified_checked_word_rejected_even_if_other_pattern_exists(self):
        facts=_verified({'pattern':v('floral flower print')})
        suggestions,features,trusted=_evidence_summary(facts,{})
        self.assertFalse(_candidate_claims_valid('Checked Women Trousers',CAT,suggestions,features,trusted))

    def test_walking_scenario_requires_image_evidence(self):
        suggestions,features,trusted=_evidence_summary(_verified(CLOUD),{})
        self.assertFalse(_candidate_claims_valid('Ladies Walking Trousers',CAT,suggestions,features,trusted))

    def test_unverified_count_and_odd_keyword_stack_rejected(self):
        facts=_verified(CHECKED)
        suggestions,features,trusted=_evidence_summary(facts,{})
        self.assertFalse(_candidate_claims_valid('Straight Leg Pants for Women 3x Pockets',CAT,suggestions,features,trusted))
        self.assertFalse(_candidate_claims_valid('Pants Wide Leg Trousers for Women',CAT,suggestions,features,trusted))
        self.assertFalse(_candidate_claims_valid('Joggers for Women UK',CAT,suggestions,features,trusted))

    def test_yellow_variant_word_safely_removed(self):
        r=derive_keyword_phrase('Fluffy Yellow Joggers',source_ref='sheet!A5',
             target_kind='thermal_trousers',verified_features=('fluffy',),variant_shared=True)
        self.assertTrue(r['usable'])
        self.assertEqual(r['derived'],'Fluffy Joggers')
        self.assertEqual(r['deleted'][0]['feature'],'yellow')

    def test_derived_plaid_can_be_retained_or_removed_by_facts(self):
        text='Black Plaid Trousers for Women'
        yes=derive_keyword_phrase(text,source_ref='source.xlsx!C5',target_kind='thermal_trousers',
                                  verified_features=('checked','plaid'),variant_shared=True)
        no=derive_keyword_phrase(text,source_ref='source.xlsx!C5',target_kind='thermal_trousers',
                                  verified_features=(),variant_shared=True)
        self.assertTrue(yes['usable'] and no['usable'])
        self.assertIn('Plaid',yes['derived'])
        self.assertNotIn('Plaid',no['derived'])
        self.assertEqual(yes['deleted'][0]['dimension'],'colour')
        self.assertTrue(no['audit_sha256'])

    def test_cuffed_tapered_vs_open_hem_wide_leg_blocked(self):
        self.assertTrue(_conflicts_with_verified_construction('Cuffed Jogging Bottoms Tapered Leg',_verified(CLOUD)))

    def test_no_sport_context_no_hiking_keywords(self):
        suggestions,features,trusted=_evidence_summary(_verified(CLOUD),{})
        self.assertFalse(_candidate_claims_valid('Womens Hiking Trousers',CAT,suggestions,features,trusted))

    def test_checked_full_title_hero_visible_and_auditable(self):
        title,assigned,issues=generate_winter_listing(None,
            {'images':['https://example.org/test.jpg'],'attributes':{}},
            BASIC_BANK,CAT,vision_facts=CHECKED,rng=random.Random(7))
        self.assertEqual(issues,[])
        self.assertTrue(180<=len(title)<=195)
        self.assertRegex(title,r'(?i)plaid|check')
        self.assertLess(min(i for i in [title.lower().find('plaid'),title.lower().find('check')] if i>=0),115)
        self.assertEqual(assigned['writer_rule_version'],VERSION)
        self.assertEqual(len(assigned['selected_composition']['tails']),2)
        self.assertTrue(all('audit_sha256' in x['derivation'] for x in assigned['selected_composition']['tails']))
        self.assertEqual(validate_winter_title(title,assigned),[])
        tampered=title.replace('Plaid','Striped',1)
        self.assertTrue(validate_winter_title(tampered,assigned))

    def test_cloud_full_title_hero_and_never_invent_checked(self):
        title,assigned,issues=generate_winter_listing(None,
            {'images':['https://example.org/test.jpg'],'attributes':{}},
            BASIC_BANK,CAT,vision_facts=CLOUD,rng=random.Random(7))
        self.assertEqual(issues,[])
        self.assertTrue(180<=len(title)<=195)
        self.assertRegex(title,r'(?i)fluffy|plush')
        self.assertRegex(title,r'(?i)cloud')
        self.assertNotRegex(title,r'(?i)checked|plaid|hiking|cuffed')
        self.assertEqual(validate_winter_title(title,assigned),[])

    def test_edit_out_distinctive_feature_still_blocks_review(self):
        title,assigned,issues=generate_winter_listing(None,
            {'images':['https://example.org/test.jpg'],'attributes':{}},
            BASIC_BANK,CAT,vision_facts=CHECKED,rng=random.Random(7))
        self.assertFalse(issues)
        altered=title.replace('Plaid Check Pattern','Patterned Detail').replace('Checked','Patterned')
        self.assertTrue(any('遗漏主图重点' in x for x in validate_winter_title(altered,assigned)))

if __name__=='__main__':unittest.main()
