"""Task 51 regressions: semantic spam, photo classification, dual priority."""
import json
import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from app.sleepwear_v089 import (_phrase_suitable, _classify_sleepwear_photo,
    rank_sleepwear_tail_pairs, validate_pyjamas_title, generate_pyjamas_listing)
from app.sleepwear_semantics_v096 import (title_repetition_issues,
    two_piece_verified, sourced_aliases, audience_reduced, category_family)
from app.title_rules_v095 import compose, search_pairs

BAD_TITLE=('womens christmas pyjama sets long sleeve womens pyjamas bottoms cuffed '
    'Loungewear Tops womens loungewear comfortable loungewear women '
    'button front v neck ladies lounge wear sets uk')

PAIRS=[
 'Christmas Pjs For Women With A Matching Santa Print',
 'Two Piece Pyjamas With Button Fastening At The Front',
]
GROUPS=[
 {'attributes':['Full Length Trousers','V Neck'],'keyword':'Sleepwear'},
 {'attributes':['Side Pockets','Relaxed Fit'],'keyword':'Casual Loungewear'}
]
BANK=([{'role':'longtail','phrase':x,'sources':['TestSheet!A1']} for x in PAIRS]+
      [{'role':'attribute','phrase':x,'sources':['TestSheet!B1']}
        for g in GROUPS for x in g['attributes']]+
      [{'role':'core','phrase':g['keyword'],'sources':['TestSheet!C1']}
        for g in GROUPS])
FACTS={'verified_visual_observations':{
 'is_sleepwear':'yes','is_pyjamas_set':'yes','visible_garments':'top and trousers',
 'theme':'Christmas Santa print','pattern':'Christmas Santa print',
 'piece_count':'two pieces: top and trousers','sleeves':'long sleeves',
 'closure':'button front','bottoms':'full length trousers','neckline':'v neck',
 'pockets':'side pockets','fit':'relaxed fit'},'documented_attributes':{}}


def vv(**items):
    return {k:{'value':v,'source':'visible garment'} for k,v in items.items()}


class Task51V096(unittest.TestCase):
    def test_actual_task51_bad_title_is_not_error_zero(self):
        self.assertEqual(len(BAD_TITLE),180)
        messages=title_repetition_issues(BAD_TITLE)
        self.assertGreaterEqual(len(messages),2)
        self.assertTrue(any('5' in m for m in messages))
        issues=validate_pyjamas_title(BAD_TITLE,{'vision_facts':{}})
        self.assertTrue(any('同义重复' in m for m in issues))

    def test_same_core_product_intent_not_reused(self):
        self.assertEqual(category_family('Womens Pyjama Set'),category_family('Ladies Pjs'))
        self.assertNotEqual(category_family('Pjs'),category_family('Loungewear'))
        self.assertEqual(title_repetition_issues('Womens Pjs Pyjamas ladies Pjs')[0].split(' ')[0],'受众词')

    def test_good_185_char_two_piece_christmas_title(self):
        title,errors=compose(PAIRS,GROUPS,BANK,FACTS)
        self.assertEqual(len(title),185)
        self.assertEqual(errors,[],errors)
        self.assertEqual(title_repetition_issues(title),[])

    def test_two_piece_cannot_be_inferred_from_seller_title(self):
        visual=vv(is_sleepwear='yes',piece_count='unclear',pattern='Christmas Santa print',theme='Christmas Santa')
        self.assertFalse(two_piece_verified(visual))
        self.assertFalse(_phrase_suitable('Two Piece Pyjama Set',visual,{}))
        self.assertTrue(_phrase_suitable('Christmas Pyjamas',visual,{}))

    def test_two_piece_is_verified_by_positive_visible_pair(self):
        visual=vv(piece_count='two pieces: top and trousers',visible_garments='top and trousers')
        self.assertTrue(two_piece_verified(visual))
        self.assertTrue(_phrase_suitable('Two Piece Pjs Women',visual,{}))

    def test_holiday_and_two_piece_first_when_both_verified(self):
        visual=vv(pattern='Christmas Santa print',theme='Christmas Santa motif',
                  piece_count='two pieces: top and trousers',visible_garments='top and trousers',
                  sleeves='long sleeves',bottoms='full length trousers',closure='button front')
        b=[{'role':'longtail','phrase':x,'sources':['TestSheet!X1']} for x in [
          'Everyday Casual Pyjamas','Women Long Sleeve Pjs','Womens Christmas Pyjamas',
          'Two Piece Pyjamas For Women','Christmas Pjs Women Two Piece',
          'Button Front Pyjamas','Lounge Set Two Piece Pants']]
        pairs, audit=rank_sleepwear_tail_pairs(visual,b,original_titles=['Christmas Pyjamas Set'],
                                               limit=30,rng=random.Random(11))
        self.assertTrue(pairs)
        self.assertEqual(pairs[0]['priority_tier'],2,pairs[:2])
        self.assertGreater(audit['eligible_both_pairs'],0)
        self.assertTrue(audit['two_piece_verified'])

    def test_unknown_piece_count_does_not_get_two_piece_priority(self):
        visual=vv(pattern='Christmas Santa print',theme='Christmas Santa motif',
                  piece_count='unclear',sleeves='long sleeves')
        b=[{'role':'longtail','phrase':x,'sources':['A']} for x in [
           'Christmas Pjs Women','Two Piece Pyjamas For Women','Long Sleeve Pyjamas']]
        result,audit=rank_sleepwear_tail_pairs(visual,b,original_titles=['Christmas Pjs 2 Piece'])
        self.assertFalse(audit['two_piece_verified'])
        self.assertEqual(audit['eligible_two_piece_pairs'],0)
        self.assertTrue(all('Two Piece' not in ' '.join(p['phrases']) for p in result))

    def test_confirmed_sleepwear_without_2_piece_is_still_sleepwear(self):
        self.assertTrue(_classify_sleepwear_photo(vv(is_sleepwear='yes',is_pyjamas_set='uncertain')))
        self.assertFalse(_classify_sleepwear_photo(vv(is_sleepwear='no',is_pyjamas_set='no')))
        self.assertFalse(_classify_sleepwear_photo(vv(is_pyjamas_set='uncertain',piece_count='two pieces: top and trousers')))

    def test_alias_is_a_deletion_not_a_new_word(self):
        rows=sourced_aliases([{'role':'longtail','phrase':'Womens Cuffed Pyjamas Bottoms','sources':['Sheet!A9']}])
        a=[r for r in rows if r.get('phrase')=='Cuffed Bottoms']
        self.assertTrue(a,a)
        self.assertEqual(a[0]['derived_from'],'Womens Cuffed Pyjamas Bottoms')
        self.assertEqual(a[0]['sources'],['Sheet!A9'])

    def test_search_reaches_all_pairs_no_early_success(self):
        entries=[{'phrases':PAIRS,'score':100,'priority_tier':2},
                 {'phrases':['Christmas Pjs For Women With A Matching Santa Print',
                             'Two Piece Pjs With Button Front'],'priority_tier':2,'score':50}]
        bank=BANK+[{'role':'longtail','phrase':'Two Piece Pjs With Button Front','sources':['A']}]
        result=search_pairs(entries,bank,FACTS,max_pairs=10,beam=60,rng=random.Random(3))
        self.assertIsNotNone(result['candidate'],result['diagnostics'])
        self.assertTrue(180<=len(result['candidate']['title'])<=195)
        self.assertGreaterEqual(result['diagnostics']['pairs_tested'],2)
        self.assertEqual(title_repetition_issues(result['candidate']['title']),[])

    def test_actual_image_json_mock_end_to_end(self):
        raw={k:{'value':v,'confidence':'high','evidence':'visible pixels'}
             for k,v in FACTS['verified_visual_observations'].items()}
        # The photos are mocked; this validates local processing only.
        product={'category':'PAJAMAS','images':['https://example.invalid/image.jpg'],
                 'attributes':{},'source_title_hints':['Christmas Pjs Two Piece']}
        with patch('app.sleepwear_v089.chat',return_value=json.dumps(raw)):
            title,assigned,issues=generate_pyjamas_listing(SimpleNamespace(vision_model='vision',model='writer'),product,BANK)
        self.assertEqual(issues,[],issues)
        self.assertTrue(180<=len(title)<=195)
        self.assertEqual(title_repetition_issues(title),[])
        self.assertTrue(assigned['v095_pair_pool_audit']['two_piece_verified'])

if __name__=='__main__':unittest.main()
