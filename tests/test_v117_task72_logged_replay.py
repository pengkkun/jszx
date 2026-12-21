"""Task72 offline replays; the archived vision model is NOT photo ground truth."""
from __future__ import annotations
import json,unittest,random
from pathlib import Path
from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
from app.winter_bottoms_v101 import generate_winter_listing,validate_winter_title
from app.universal_title_contract import validate_universal_title

ROOT=Path(__file__).resolve().parents[1]
DATA=json.loads((ROOT/'tests/fixtures/task72_logged_ai_observations.json').read_text())

class Task72Replays(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=ROOT/'data/uk_winter_bottoms/sources';pool={}
        for filename in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            records,_=winter_workbook_rows(source/filename)
            for row in records:
                pool.setdefault(row['normalized'],{'phrase':row['phrase'],'role':row['kind'],
                                                    'sources':row['sources']})
        cls.bank=list(pool.values())

    def test_both_logged_products_obey_actual_saved_cycle(self):
        for e in DATA:
            with self.subTest(sku=e['sku']):
                facts={key:{'value':value,'confidence':'high',
                       'evidence':'Archived model text (not independent photograph validation): '+str(value)}
                       for key,value in e['confirmed_visual_fields'].items()}
                title,assigned,issues=generate_winter_listing(None,{'images':[],'attributes':{}},
                      self.bank,WINTER_CATEGORY,vision_facts=facts,rng=random.Random(72))
                self.assertFalse(issues,(title,issues))
                self.assertTrue(180<=len(title)<=195,len(title))
                self.assertEqual(validate_winter_title(title,assigned),[])
                self.assertEqual(validate_universal_title(title,assigned),[])
                selected=assigned['selected_composition']
                self.assertEqual(selected['search_phase'],'standard')
                self.assertEqual(len(selected['attributes']),2*len(selected['cores']))
                self.assertTrue(all(len(g['attributes'])==2 for g in selected['cycle_groups']))
                self.assertEqual(selected['standard_candidate_count'],0)
                self.assertTrue(title.casefold().endswith(selected['cores'][-1]['phrase'].casefold()))
                self.assertLessEqual(len(' '.join(x['phrase'] for x in selected['tails'])),75)

if __name__=='__main__':unittest.main()
