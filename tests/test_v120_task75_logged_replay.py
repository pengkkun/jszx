"""Offline task75 regression. Replays saved AI observations, NOT real photographs/API."""
import json
import random
import unittest
from pathlib import Path

from app.keyword_library_v102 import winter_workbook_rows, WINTER_CATEGORY
from app.attribute_priority_v120 import fleece_lining_proof
from app.winter_bottoms_v101 import generate_winter_listing, validate_winter_title
from app.title_word_cap import overused_words

ROOT=Path(__file__).resolve().parents[1]

class V120Task75OfflineReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        merged={}
        for name in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            rows,_=winter_workbook_rows(ROOT/'data/uk_winter_bottoms/sources'/name)
            for row in rows:
                merged.setdefault(row['normalized'],{'phrase':row['phrase'],
                    'role':row['kind'],'sources':row['sources']})
        cls.bank=list(merged.values())
        cls.cases=json.loads((ROOT/'tests/fixtures/task75_logged_ai_observations.json').read_text())

    def test_task75_three_titles_without_generic_filler(self):
        self.assertEqual(len(self.cases),3)
        for case in self.cases:
            with self.subTest(sku=case['sku']):
                facts={key:{'value':value,'confidence':'high',
                    'evidence':'Stored model observation: '+value}
                    for key,value in case['confirmed_visual_fields'].items()}
                title,assigned,issues=generate_winter_listing(None,
                    {'images':[],'attributes':{}},self.bank,WINTER_CATEGORY,
                    vision_facts=facts,rng=random.Random(75))
                self.assertFalse(issues,(case['sku'],issues))
                self.assertTrue(180<=len(title)<=195,(case['sku'],title))
                self.assertFalse(overused_words(title))
                self.assertFalse(validate_winter_title(title,assigned))
                self.assertNotIn('Opaque Appearance',title)
                self.assertNotIn('Smooth Fabric Surface',title)
                self.assertNotIn('Visible Fluffy Inner Lining',title)
                selected=assigned['selected_composition']
                self.assertEqual(selected['search_phase'],'standard')
                self.assertTrue(all(len(x['attributes'])==2 for x in selected['cycle_groups']))
                # v121 permits fleece wording for clearly observed inner pile,
                # although no fibre composition is independently certified.
                if 'inner_lining_visible' in facts and 'fluff' in facts['inner_lining_visible']['value'].casefold():
                    self.assertIsNotNone(fleece_lining_proof(facts,{}))
                self.assertGreaterEqual(selected.get('source_backed_attribute_count',0),1)

    def test_task75_loose_fit_still_accepts_workout_style(self):
        # No arbitrary ban is introduced because the seller accepts the
        # existing workout style compatibility for the loose balloon cut.
        case=next(x for x in self.cases if 'YSX2410' in x['sku'])
        facts={key:{'value':value,'confidence':'high',
                    'evidence':'Stored model observation: '+value}
                    for key,value in case['confirmed_visual_fields'].items()}
        title,assigned,issues=generate_winter_listing(None,
            {'images':[],'attributes':{}},self.bank,WINTER_CATEGORY,
            vision_facts=facts,rng=random.Random(75))
        self.assertFalse(issues)
        self.assertIn('Workout',title)
        self.assertNotIn('Workout Workout',title)

if __name__=='__main__':unittest.main()
