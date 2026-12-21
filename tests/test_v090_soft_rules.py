import unittest
from types import SimpleNamespace
from unittest.mock import patch
import json
from app.sleepwear_v089 import _phrase_suitable,validate_pyjamas_title,generate_pyjamas_listing,VERSION


def photo_facts():
    return {key:{"value":value,"confidence":"high","evidence":"visible photo"} for key,value in {
        "is_pyjamas_set":"yes", "sleeves":"long sleeves", "piece_count":"2 pieces", "pattern":"plain", "colour":"blue",
        "fit":"relaxed fit", "neckline":"round neck"}.items()}

class SleepwearV090Tests(unittest.TestCase):
    def test_keyword_bank_is_soft_but_claims_still_need_evidence(self):
        facts={k:{"value":v["value"],"source":"visible"} for k,v in photo_facts().items()}
        self.assertTrue(_phrase_suitable('Womens Pyjamas',facts,{}))
        for phrase in ('Leopard Print Pyjamas','Striped Pyjamas','Polka Dot Pyjamas','V-Neck Pyjamas',
                       'Thermal Winter Pyjamas','Cotton Pyjamas','Organic Pyjamas','Plus Size Pyjamas'):
            self.assertFalse(_phrase_suitable(phrase,facts,{}),phrase)
        self.assertFalse(_phrase_suitable('Plus Size Pyjamas',facts,{'size_range_verified':'false'}))
    def test_no_unsupported_visual_attributes_or_season(self):
        assigned={'vision_facts':photo_facts()}
        for title in ('Striped Pyjamas for Women','Womens V Neck Pyjamas','Warm Winter Pyjamas',
                      'Luxury Silky Pyjamas'):
            self.assertTrue(any(x.startswith('错误：') for x in validate_pyjamas_title(title,assigned)),title)
    def test_multicolour_family_blocks_parent_colour_claim(self):
        # Source-backed title checks run even when the title is already drafted;
        # we do not need a fictitious generic pair to test colour scope.
        assigned={'vision_facts':photo_facts(), 'variant_colour_scope':'unverified'}
        issues=validate_pyjamas_title('Blue Womens Long Sleeve Pyjamas Set',assigned)
        self.assertTrue(any('颜色变体' in x for x in issues))

if __name__=='__main__':unittest.main()
