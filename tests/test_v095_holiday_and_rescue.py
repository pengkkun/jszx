"""v0.9.5 regression: title hints AND independently verified image themes."""
import json
import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.holiday_theme_v095 import holiday_signal
from app.sleepwear_v089 import (_phrase_suitable,rank_sleepwear_tail_pairs,
                                  generate_pyjamas_listing,load_bank)
from app.title_rules_v095 import fragment_collision,compose,search_pairs
from tests.test_v094_hard_rules import BANK as TEST_BANK


def vision(**values):
    return {key:{'value':value,'source':'pictured'} for key,value in values.items()}


class HolidayAndRescueTests(unittest.TestCase):
    def test_title_alone_is_not_holiday_evidence(self):
        v=vision(pattern='plain striped pattern')
        x=holiday_signal(v,['Christmas Pjs Women'])
        self.assertEqual(x['verified'],[])
        self.assertIn('christmas',x['seller_hints'])
        self.assertFalse(_phrase_suitable('Christmas Pyjamas Women',v,{}))

    def test_ai_visual_holiday_and_original_title_corrob(self):
        v=vision(theme='Christmas with Santa and reindeer print',pattern='Santa Christmas print')
        x=holiday_signal(v,['Christmas Pjs Women'])
        self.assertIn('christmas',x['corroborated'])
        self.assertTrue(_phrase_suitable('Christmas Pyjamas Women',v,{}))
        # A different season is never borrowed from the source title.
        self.assertFalse(_phrase_suitable('Halloween Pjs Women',v,{}))

    def test_halloween_must_be_visually_supported(self):
        v=vision(theme='Halloween jack o lantern motif',pattern='Pumpkin print')
        self.assertIn('halloween',holiday_signal(v,['Halloween Night Pjs'])['corroborated'])
        self.assertTrue(_phrase_suitable('Halloween Pjs Women',v,{}))

    def test_generic_print_is_not_a_holiday(self):
        v=vision(pattern='red hearts with floral pattern')
        self.assertEqual(holiday_signal(v,['Valentines Nightwear'])['verified'],[])

    def test_similar_category_words_not_a_feature_collision(self):
        self.assertFalse(fragment_collision('Ladies Pyjamas','Womens Nightwear Set'))
        self.assertTrue(fragment_collision('Button Front Pjs','Button Down Ladies Pjs'))
        self.assertTrue(fragment_collision('Long Sleeve Women Pjs','Long Sleeve Sleepwear'))

    def test_trousers_not_shorts_and_dress_not_pyjamas(self):
        v=vision(bottoms='full length trousers',piece_count='two pieces: top and trousers')
        self.assertFalse(_phrase_suitable('Womens Pyjamas Shorts Set',v,{}))
        self.assertFalse(_phrase_suitable('Button Night Gown For Women',v,{}))
        self.assertTrue(_phrase_suitable('Womens Pyjamas Set Trousers',v,{}))

    def test_holiday_tail_priority_and_randomness(self):
        v=vision(theme='Christmas Santa print',pattern='Christmas Santa print',sleeves='long sleeves')
        bank=[{'role':'longtail','phrase':s,'sources':['TEST']} for s in [
            'Womens Pyjamas Set', 'Everyday Sleepwear For Women',
            'Christmas Pjs Women','Christmas Pyjamas Set Women',
            'Womens Christmas Nightwear','Ladies Pjs Christmas']]
        choices,a=rank_sleepwear_tail_pairs(v,bank,original_titles=['Christmas Pjs Women'],
                                          rng=random.Random(12),limit=24)
        self.assertTrue(choices)
        self.assertTrue(choices[0]['holiday_prioritised'])
        self.assertIn('christmas',a['holiday_signal']['corroborated'])
        first={tuple(item['phrases']) for item in choices[:8]}
        other,_=rank_sleepwear_tail_pairs(v,bank,original_titles=['Christmas Pjs Women'],
                                          rng=random.Random(22),limit=24)
        second={tuple(item['phrases']) for item in other[:8]}
        self.assertTrue(first)
        self.assertNotEqual([x['phrases'] for x in choices[:4]], [x['phrases'] for x in other[:4]])

    def test_sourced_full_length_cycle(self):
        from tests.test_v094_hard_rules import PAIR,FACTS,ATTRS,CORES,GROUPS
        title,err=compose(PAIR,GROUPS,TEST_BANK,FACTS)
        # v0.9.6 intentionally rejects the legacy acceptance fixture: two
        # semantically identical core product names and repeated audience.
        self.assertTrue(any('核心词语义复用' in msg for msg in err),err)
        self.assertTrue(any('受众词' in msg for msg in err),err)
        self.assertEqual(len(title),195)

    def test_real_bank_festival_candidates_have_no_short_trouser_claim(self):
        # The actual 1,735 source terms are retained. No screenshot required to
        # exercise the bank against simulated vision evidence.
        source=load_bank()
        v=vision(theme='Christmas Santa motif',pattern='Christmas Santa motif',
                 sleeves='long sleeves',bottoms='long trousers',piece_count='top and trousers')
        pairs,a=rank_sleepwear_tail_pairs(v,source,original_titles=['Christmas Pyjamas For Women'],
                                         rng=random.Random(77),limit=30)
        self.assertTrue(pairs)
        self.assertTrue(pairs[0]['holiday_prioritised'])
        for pair in pairs:
            self.assertFalse(any('shorts' in item.lower() for item in pair['phrases']))

    def test_incomplete_title_is_not_marked_success(self):
        from unittest.mock import patch
        raw={key:{'value':val,'confidence':'high','evidence':'visible'} for key,val in
             {'is_pyjamas_set':'yes','pattern':'floral print','closure':'button front',
              'bottoms':'trousers'}.items()}
        bank=[{**r,'sources':['TEST']} for r in TEST_BANK]
        product={'category':'PAJAMAS','images':['https://example.invalid/x.jpg'],'attributes':{},
                 'source_title_hints':['Cotton Floral Pyjama Set']}
        with patch('app.sleepwear_v089.chat',return_value=json.dumps(raw)) as model:
            title,assigned,issues=generate_pyjamas_listing(SimpleNamespace(vision_model='vision',model='writer'),product,bank)
        self.assertEqual(model.call_count,1)
        self.assertTrue(assigned['v095_unfinished'])
        self.assertTrue(any('错误：' in x for x in issues))
        self.assertLess(len(title),180)

if __name__=='__main__':unittest.main()
