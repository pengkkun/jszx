"""Offline release gates: replay the user's Task66 confirmed visual TEXT against both real Excel banks.

These are NOT new image recognitions. The vision fields are reproduced from
Task66 logging; model evidence is marked high only in this controlled replay.
"""
from __future__ import annotations
import json
from pathlib import Path
import random
import re
import unittest
from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
from app.winter_bottoms_v101 import (generate_winter_listing,validate_winter_title,
    _candidate_claims_valid,_conflicts_with_verified_construction,
    _primary_verified_product,_verified,_rank_pairs_full_library)

ROOT=Path(__file__).resolve().parents[1]
CASES=json.loads((ROOT/'data/uk_winter_bottoms/audit/task66_confirmed_photo_words.json').read_text(encoding='utf-8'))


def high(v):return {'value':v,'confidence':'high','evidence':'Task66 logged vision: '+v}

class Task66ProactiveReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        merged={}
        source=ROOT/'data/uk_winter_bottoms/sources'
        for filename in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            rows,_=winter_workbook_rows(source/filename)
            for r in rows:
                kw=merged.setdefault(r['normalized'],{'phrase':r['phrase'],'role':r['kind'],'sources':[]})
                kw['sources'].extend(r['sources'])
        cls.bank=list(merged.values())
        assert len(cls.bank)>2500

    def make(self,suffix):
        sku=next(k for k in CASES if k.endswith(suffix))
        visual={k:high(v) for k,v in CASES[sku].items()}
        title,assigned,errors=generate_winter_listing(
            None,{'attributes':{},'source_title_hints':[]},self.bank,
            WINTER_CATEGORY,vision_facts=visual,rng=random.Random(42))
        return title,assigned,errors,visual

    def check_common(self,title,assigned,errors):
        self.assertEqual(errors,[],(title,errors))
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertNotIn(',',title)
        selected=assigned['selected_composition']
        self.assertEqual(len(selected['tails']),2)
        self.assertTrue(all(t['source'] and t['derivation']['audit_sha256'] for t in selected['tails']))
        self.assertTrue(title.casefold().endswith(selected['cores'][-1]['phrase'].casefold()))
        self.assertEqual(validate_winter_title(title,assigned),[])
        self.assertEqual(selected['cycle_groups'][-1]['core'],selected['cores'][-1])
        self.assertTrue(all(len(g['attributes'])>=2 for g in selected['cycle_groups']))
        self.assertEqual(assigned['composition_diagnostics']['attribute_sources']['source_terms_scanned'],len(self.bank))
        self.assertTrue(assigned['composition_diagnostics']['lexicon_full_scan'])
        self.assertFalse(re.search(r'(?i)base layer|jeggings|sleepwear|pyjamas|cheetah|leopard',title),title)

    def test_christmas_joggers_hero_tail_and_core_not_generic(self):
        title,assigned,errors,visual=self.make('14504')
        self.check_common(title,assigned,errors)
        self.assertEqual(_primary_verified_product(_verified(visual)),'joggers')
        self.assertRegex(assigned['selected_composition']['tails'][0]['phrase'],r'(?i)joggers?|sweatpants?|jogging bottoms|track pants')
        self.assertRegex(' '.join(x['phrase'] for x in assigned['selected_composition']['cores']),r'(?i)joggers?|sweatpants?|track pants')
        self.assertRegex(title,r'(?i)christmas|ho ho')
        self.assertRegex(title,r'(?i)fluffy inner lining')
        self.assertNotRegex(title,r'(?i)short leg|straight leg|slim fit|checked|plaid|animal print')

    def test_flared_trousers_hero_tail_and_core(self):
        title,assigned,errors,visual=self.make('13502')
        self.check_common(title,assigned,errors)
        self.assertEqual(_primary_verified_product(_verified(visual)),'flared')
        self.assertRegex(assigned['selected_composition']['tails'][0]['phrase'],r'(?i)flared?|boot ?cut|bell bottom')
        # v119 supersedes the old requirement to repeat Flared in both tail
        # and core: the same distinguishing feature cannot be occupied twice.
        self.assertFalse(re.search(r'(?i)flared?|boot ?cut|bell bottom',
            ' '.join(x['phrase'] for x in assigned['selected_composition']['cores'])))
        self.assertRegex(title,r'(?i)flared?|boot ?cut')
        self.assertNotRegex(title,r'(?i)joggers?|tights?|plaid|checked|straight leg|short leg|base layer')

    def test_photo_conflicts_rejected_before_title_search(self):
        _,_,_,jogger=self.make('14504')
        _,_,_,flare=self.make('13502')
        self.assertTrue(_conflicts_with_verified_construction('Slim Fit Joggers',_verified(jogger)))
        self.assertTrue(_conflicts_with_verified_construction('Joggers Short Leg',_verified(jogger)))
        self.assertTrue(_conflicts_with_verified_construction('Straight Leg Leggings',_verified(flare)))
        self.assertFalse(_candidate_claims_valid('Sweatpants Womens','UK女士保暖长裤',[],{'thermal'},{}))
        self.assertFalse(_candidate_claims_valid('Pants High Waist','UK女士保暖长裤',[],{'thermal'},{}))
        self.assertFalse(_candidate_claims_valid('Base Layer Bottoms','UK女士保暖长裤',[],{'thermal'},{}))

    def test_reviewer_rechecks_primary_core_instead_of_trusting_zero_issues(self):
        title,assigned,errors,_=self.make('14504')
        self.assertFalse(errors)
        import copy
        changed=copy.deepcopy(assigned)
        changed['selected_composition']['cores']=[{'phrase':'Base Layer Bottoms','role':'core','source':'fake.xlsx!B1'}]
        issues=validate_winter_title(title,changed)
        # The current contract rejects a forged core via slot reconstruction
        # even when the photographed primary style remains in a genuine tail.
        self.assertTrue(any('词槽' in x or '循环' in x or '结尾' in x for x in issues),issues)

    def test_full_bank_late_hero_longtail_has_priority(self):
        longs=[{'phrase':f'Warm Trousers Womens Variant {i}','source':'x.xlsx!A1'} for i in range(260)]
        longs += [{'phrase':'Winter Joggers for Women','source':'late.xlsx!A999'},
                  {'phrase':'Elastic Waist Trousers for Women','source':'late.xlsx!B999'}]
        ranked,diag=_rank_pairs_full_library(longs,[],'Womens Trousers',[],focus='joggers')
        self.assertEqual(diag['source_longtails_examined'],262)
        self.assertTrue(any('Winter Joggers for Women' in (a['phrase'],b['phrase']) for _,a,b in ranked[:20]))
        self.assertTrue(diag['lexicon_full_scan'])

if __name__=='__main__':unittest.main()
