"""Task65 regression from the user's image-fact log and the two real Excel banks.

Offline only: no live image URLs or API usage. Check both claims and reachability.
"""
import json
import random
import unittest
from pathlib import Path
from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
from app.winter_bottoms_v101 import (
    _candidate_claims_valid,_conflicts_with_verified_construction,_merge_second_look,
    generate_winter_listing,validate_winter_title)

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data'/'uk_winter_bottoms'/'sources'

def high(value):return {'value':value,'confidence':'high','evidence':'Photo 1: '+value}

SNOW={
  'garment_type':high('trousers/snow pants'),
  'visual_type':high('trousers'),
  'leg_shape':high('straight, slightly relaxed legs'),
  'leg_fit':high('straight and slightly loose'),
  'leg_length':high('full length to ankle'),
  'leg_cuffs':high('plain hem openings, no elastic cuff visible'),
  'waistband':high('black waistband with two buttons and attached black straps'),
  'closures':high('front button and drawstring/elastic waist detail'),
  'fabric_surface':high('smooth, slightly shiny woven-looking surface'),
  'surface_texture':high('flat smooth with slight sheen'),
  'surface_appearance':high('smooth matte-to-satin black textile'),
  'pattern':high('solid/no print'),
  'opacity_visible':high('opaque'),
}

class Task65FilterAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        words={}
        for f in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            rows,_=winter_workbook_rows(SOURCE/f)
            for row in rows:
                key=row['normalized']
                if key not in words:
                    words[key]={'phrase':row['phrase'],'role':row['kind'],'sources':list(row['sources'])}
                else:
                    words[key]['sources'].extend(row['sources'])
        cls.bank=list(words.values())

    def test_snow_only_when_recognised_not_ski_performance(self):
        detected={'snow_trousers_visual','thermal'}
        self.assertTrue(_candidate_claims_valid('Snow Trousers', 'UK女士保暖长裤',[],detected,{}))
        self.assertFalse(_candidate_claims_valid('Snow Trousers', 'UK女士保暖长裤',[],{'thermal'},{}))
        self.assertFalse(_candidate_claims_valid('Waterproof Ski Pants', 'UK女士保暖长裤',[],detected,{}))
        self.assertFalse(_candidate_claims_valid('Snowproof Trousers', 'UK女士保暖长裤',[],detected,{}))
        self.assertTrue(_conflicts_with_verified_construction('Lounge Trousers',SNOW))
        self.assertTrue(_conflicts_with_verified_construction('Womens Joggers',SNOW))

    def test_search_term_fragments_are_not_valid_tail_copy(self):
        feature={'thermal','leg_shape','snow_trousers_visual'}
        for phrase in ('Womens Pants and Similar with Straight Leg',
                       'Warm Easy to Wear Trousers for Women',
                       'Winter Straight Leg Pant'):
            self.assertFalse(_candidate_claims_valid(phrase,'UK女士保暖长裤',[],feature,{}),phrase)

    def test_task65_reaches_180_to_195_with_real_merged_excel(self):
        product={'source_title_hints':["Women's Waterproof Ski Pants Thermal Snow Trousers"],
                 'attributes':{}}
        title,assigned,issues=generate_winter_listing(None,product,self.bank,WINTER_CATEGORY,
                                      vision_facts=SNOW,rng=random.Random(77))
        self.assertFalse(issues,(title,issues))
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertTrue(title.endswith('Snow Trousers'),title)
        self.assertNotIn('Waterproof',title)
        self.assertNotIn('Snowproof',title)
        self.assertNotIn('Lounge',title)
        self.assertNotIn('Joggers',title)
        self.assertNotIn('Similar',title)
        self.assertNotIn(',',title)
        self.assertEqual(validate_winter_title(title,assigned),[])
        diag=assigned['composition_diagnostics']
        self.assertEqual(diag['attribute_sources']['source_terms_scanned'],len(self.bank))
        self.assertEqual(diag['screening_stats']['scanned_roles'],len(self.bank))
        self.assertGreater(diag['screening_stats']['claim_rejected'],0)
        self.assertGreater(diag['source_longtails_examined'],40)
        self.assertTrue(diag['lexicon_full_scan'])
        self.assertLess(diag['evaluated_compositions'],9501)

    def test_second_look_only_accepts_photo_supported_new_fields(self):
        base={'pattern':high('solid/no print')}
        data={'front_buttons':{'value':'two visible front buttons','confidence':'high',
                'evidence':'Photo 2 shows two fasteners at the front waistband'},
              'fabric_sheen':{'value':'possibly shiny','confidence':'uncertain',
                'evidence':'Photo 3 may show a sheen'},
              'fabric_composition':{'value':'pure wool','confidence':'high',
                'evidence':'Photo 1 seems like wool'},
              'pattern':{'value':'plaid','confidence':'high',
                'evidence':'Photo 2 has checked pattern'}}
        merged,fields=_merge_second_look(base,data)
        self.assertEqual(fields,['front_buttons'])
        self.assertEqual(merged['pattern'],base['pattern'])
        self.assertNotIn('fabric_composition',merged)

    def test_live_failure_calls_one_evidence_only_second_look(self):
        from unittest.mock import patch
        first={'garment_type':high('trousers'), 'leg_shape':high('straight'),
               'leg_length':high('full length')}
        second={'extra_fields':{'front_buttons':{'value':'two front buttons',
            'confidence':'high','evidence':'Photo 2 shows two front buttons clearly'}}}
        calls=[]
        def mocked(config,messages,**kwargs):
            calls.append(messages)
            return json.dumps(first if len(calls)==1 else second)
        tiny=[{'phrase':'Winter Trousers for Women','role':'longtail','sources':['x.xlsx!A1']},
              {'phrase':'Warm Trousers','role':'longtail','sources':['y.xlsx!A2']},
              {'phrase':'Womens Trousers','role':'core','sources':['x.xlsx!B1']}]
        product={'images':[f'https://example.org/{i}.jpg' for i in range(3)],'attributes':{}}
        config=type('C',(),{'vision_model':'vision','model':'model'})()
        with patch('app.winter_bottoms_v101.chat',side_effect=mocked):
            _,assigned,issues=generate_winter_listing(config,product,tiny,WINTER_CATEGORY,
                                                rng=random.Random(5))
        self.assertEqual(len(calls),2)
        self.assertTrue(assigned['ai_attribute_retry']['attempted'])
        self.assertIn('front_buttons',assigned['ai_attribute_retry']['accepted_fields'])
        self.assertTrue(issues,'If source keywords are insufficient, do not invent a compliant title')

    def test_final_review_independently_blocks_false_snow_claim(self):
        title,assigned,issues=generate_winter_listing(None,{'attributes':{}},self.bank,
                                      WINTER_CATEGORY,vision_facts=SNOW,rng=random.Random(77))
        self.assertFalse(issues)
        import copy
        changed=copy.deepcopy(assigned)
        changed['vision_facts']['garment_type']=high('ordinary trousers, not snow pants')
        # Inconsistent photo claim cannot be waved through on the saved result.
        self.assertTrue(any('图片证据' in x for x in validate_winter_title(title,changed)))

if __name__=='__main__':unittest.main()
