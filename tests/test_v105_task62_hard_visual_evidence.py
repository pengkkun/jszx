"""v0.10.5: task62 regression from actual uploaded diagnostic TEXT, no image API.

The log stated No plaid/check/gingham, and explicitly identified flared
trousers.  The old writer accepted a checked-pattern straight-leg leggings
listing at 190 characters.  This suite prevents those false-positive routes.
"""
import random
import re
import unittest
from pathlib import Path

from app.winter_bottoms_v101 import (
    VERSION, _verified, _evidence_summary, _resolve_winter_umbrella_category,
    _conflicts_with_verified_construction, _candidate_claims_valid,
    generate_winter_listing, validate_winter_title,
)
from app.winter_visual_signature_v103 import (
    observed_signature, title_claims, visual_claim_errors,
)
from app.keyword_library_v102 import WINTER_CATEGORY, winter_workbook_rows

SOURCE=Path(__file__).resolve().parents[1]/'data'/'uk_winter_bottoms'/'sources'


def fact(value):
    return {'value':value,'confidence':'high','evidence':'AI saw: '+value}


TASK62={
    'pattern': fact('Solid/no print; no plaid, check, gingham, tartan, stripes, or floral pattern'),
    'print': fact('No printed plaid, check, floral, or other print; solid dark fabric'),
    'visual_signature':fact('High-waisted black flared trousers/jeans with plain hem and no print'),
    'garment_type':fact('Flared jeans/trousers'),
    'visual_type':fact('Flared trousers/jeans'),
    'leg_shape':fact('Flared/bootcut-style leg that widens toward the bottom'),
    'leg_fit':fact('Fitted through upper leg, flared below knee'),
    'leg_length':fact('Full-length, ending near ankle/foot top'),
    'leg_cuffs':fact('No distinct cuff band; plain flared hem'),
    'rise':fact('High-rise'),
    'waistband':fact('High-rise waistband with belt loops; front button closure visible'),
    'closures':fact('Front button and fly closure'),
    'fit':fact('High-waisted, fitted through hip and thigh with flared lower legs'),
    'opacity_visible':fact('Opaque'),
    'surface_appearance':fact('Smooth dark denim/trouser surface with horizontal fading/whiskering and visible seams'),
    'is_footed':fact('no'),
    'is_footless':fact('yes'),
}


class Task62VisualEvidence(unittest.TestCase):
    def test_negated_comma_enumeration_does_not_authorise_plaid(self):
        verified=_verified(TASK62)
        signatures=observed_signature(verified)
        self.assertNotIn('pattern_checked',{x['signature_key'] for x in signatures})
        self.assertIn('shape_flared',{x['signature_key'] for x in signatures})
        suggestions,features,_=_evidence_summary(verified,{})
        self.assertNotIn('checked',features)
        self.assertNotIn('pattern_checked',features)
        self.assertFalse(any('Plaid' in x['phrase'] for x in suggestions))

    def test_positive_check_still_allowed_and_a_true_contrast_clause(self):
        verified=_verified({'pattern':fact('Distinct black-white checked squares')})
        self.assertIn('pattern_checked',{x['signature_key'] for x in observed_signature(verified)})
        other=_verified({'pattern':fact('No plaid but prominent floral print')})
        self.assertEqual({x['signature_key'] for x in observed_signature(other)}, {'pattern_floral'})

    def test_task62_wrong_plaid_claim_is_hard_error(self):
        actual=_verified(TASK62)
        self.assertTrue(any('checked' in x for x in visual_claim_errors('Plaid Check Pattern Trousers',actual)))
        self.assertTrue(_conflicts_with_verified_construction('Straight Leg Leggings',actual))
        self.assertTrue(_conflicts_with_verified_construction('Womens Tracksuit Bottoms',actual))
        self.assertFalse(_conflicts_with_verified_construction('Womens Bootcut Trousers',actual))

    def test_category_is_trousers_not_leggings_from_fitted_thigh(self):
        self.assertEqual(_resolve_winter_umbrella_category(_verified(TASK62)),'UK女士保暖长裤')
        self.assertFalse(_candidate_claims_valid('Straight Leg Leggings','UK女士保暖长裤',[],set(),{}))

    def test_old_190_character_draft_flags_errors_even_when_approved(self):
        old=('Straight Leg Leggings, Leggings High Waist, Plaid Check Pattern, '
             'Straight Open Hems, Opaque Appearance, Warm Winter Style, Full '
             'Length Legs, Button Fastening, High Waisted Leggings for Women')
        assigned={'writer_rule_version':'v104_uk_winter_bottoms_three_image_core_end_thermal',
                  'vision_facts':TASK62,'selected_composition':{'tails':[{'phrase':'Straight Leg Leggings','source':'old'},
                                {'phrase':'Leggings High Waist','source':'old'}],
                                 'attributes':[],'cores':[{'phrase':'High Waisted Leggings for Women'}]}}
        issues=validate_winter_title(old,assigned)
        self.assertTrue(any('checked' in e for e in issues),issues)
        self.assertTrue(any('裤型' in e or 'Leggings' in e for e in issues),issues)

    def test_two_real_source_workbooks_generate_no_plaid_and_correct_bootcut(self):
        all_entries=[]
        for name in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            entries,_=winter_workbook_rows(SOURCE/name)
            all_entries.extend(entries)
        dedup={}
        for x in all_entries:
            if x['normalized'] not in dedup:
                dedup[x['normalized']]={'phrase':x['phrase'],'role':x['kind'],'sources':x['sources']}
        title,assigned,issues=generate_winter_listing(None,{
            'images':[],'source_title_hints':['Black Bell Bottom Jeans For Women Flared High Waisted Trousers'],
            'attributes':{}},list(dedup.values()),WINTER_CATEGORY,vision_facts=TASK62,rng=random.Random(62))
        self.assertFalse(issues,(title,issues))
        self.assertTrue(180<=len(title)<=195,len(title))
        self.assertNotRegex(title,r'(?i)plaid|checked|tartan|gingham|leggings|tracksuit|straight[ -]?leg')
        self.assertRegex(title,r'(?i)flared?|boot[ -]?cut|bell[ -]?bottom')
        self.assertTrue(title.casefold().endswith(assigned['selected_composition']['cores'][-1]['phrase'].casefold()))
        self.assertEqual(validate_winter_title(title,assigned),[])
        self.assertEqual(assigned['visual_subtype_used'],'UK女士保暖长裤')
        self.assertTrue(all('source' in x and 'derivation' in x for x in assigned['selected_composition']['tails']))


if __name__=='__main__':
    unittest.main()
