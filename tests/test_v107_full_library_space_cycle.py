"""Full-source search and punctuation-free title-slot regression.

No remote images or API calls.  Synthetic signals exercise the code path.
"""
import random
import unittest
from app.winter_bottoms_v101 import (
    _rank_pairs_full_library,_format_title,_build_core_cycle,
    generate_winter_listing,validate_winter_title)
from app.winter_visual_signature_v103 import observed_signature
from tests.test_v103_visual_signatures import CHECKED,BASIC_BANK


class FullLibrarySpaceCycleTests(unittest.TestCase):
    def test_late_high_relevance_phrase_is_examined_and_ranked(self):
        fillers=[{'phrase':f'Ladies Thermal Trousers Option {i}',
                  'source':f'dummy.xlsx!A{i}'} for i in range(270)]
        hero={'phrase':'Womens Plaid Checked Trousers','source':'last.xlsx!D400'}
        pool=fillers+[hero,{'phrase':'Womens Full Length Relaxed Trousers','source':'last.xlsx!E400'}]
        sig=observed_signature(CHECKED)
        ranked,diag=_rank_pairs_full_library(pool,[{'phrase':'Plaid Check Pattern'}],
                                            'Plaid Trousers for Women',sig)
        self.assertEqual(diag['source_longtails_examined'],272)
        self.assertTrue(diag['lexicon_full_scan'])
        self.assertGreater(diag['pair_comparisons'],270)
        self.assertTrue(any(hero['phrase'] in (a['phrase'],b['phrase'])
                            for _,a,b in ranked[:120]))

    def test_title_cycle_spaces_only_and_terminal_core(self):
        def slot(t):return {'phrase':t,'source':'source.xlsx!D9','feature':t}
        attrs=[slot(x) for x in ('Elastic Waistband','Full Length Legs',
                                 'Visible Pockets','Open Leg Hems')]
        cores=[slot('Womens Trousers'),slot('Womens Joggers')]
        parts,groups=_build_core_cycle(['Seasonal Warm Bottoms','Long Leg Trousers'],attrs,cores)
        text=_format_title(parts)
        self.assertEqual(len(groups),2)
        self.assertIn('Elastic Waistband Full Length Legs Womens Trousers',text)
        self.assertIn('Visible Pockets Open Leg Hems Womens Joggers',text)
        self.assertNotIn(',',text)
        self.assertTrue(text.endswith('Womens Joggers'))

    def test_real_two_winter_banks_do_not_insert_delimiters(self):
        from tests.test_v101_phase2_winter_integration import Phase2Tests,REAL_VISION
        Phase2Tests.setUpClass()
        cat='UK女士保暖长裤'
        title,assigned,issues=generate_winter_listing(
            None,Phase2Tests.product,Phase2Tests.bank[cat],cat,
            vision_facts=REAL_VISION[cat],rng=random.Random(8))
        self.assertEqual(issues,[])
        self.assertTrue(180<=len(title)<=195)
        self.assertNotIn(',',title)
        self.assertTrue(title.endswith(assigned['selected_composition']['cores'][-1]['phrase']))
        self.assertTrue(assigned['composition_diagnostics']['lexicon_full_scan'])
        self.assertGreater(assigned['composition_diagnostics']['source_longtails_examined'],100)
        self.assertEqual(validate_winter_title(title,assigned),[])

if __name__=='__main__':unittest.main()
