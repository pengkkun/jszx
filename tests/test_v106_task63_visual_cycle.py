"""Task63 regression uses recorded model TEXT; not a new API call or photo inspection."""
import json
import random
import unittest
from pathlib import Path
from app.winter_bottoms_v101 import (VERSION,_verified,_build_core_cycle,
    _verified_core_shortage,generate_winter_listing,validate_winter_title,
    _candidate_claims_valid)
from app.winter_visual_signature_v103 import (observed_signature,title_claims,visual_claim_errors)
from app.keyword_phrase_derivation_v100 import derive_keyword_phrase
from app.keyword_library_v102 import WINTER_CATEGORY,winter_workbook_rows

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=json.loads((ROOT/'data/uk_winter_bottoms/audit/task63_visual_regression_fixture.json').read_text())

def case(key):
    src=FIXTURE[key]
    out={}
    for k,v in src['confirmed_visual_fields'].items():out[k]={'value':v,'confidence':'high','evidence':v}
    for k,v in src['not_confirmed_fields'].items():out[k]={'value':v,'confidence':'uncertain','evidence':v}
    return out

class Task63Mechanism(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=ROOT/'data/uk_winter_bottoms/sources'
        merged={}
        for name in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            rows,_=winter_workbook_rows(source/name)
            for r in rows:
                if r['normalized'] not in merged:
                    merged[r['normalized']]={'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']}
        cls.bank=list(merged.values())

    def test_animal_claim_cannot_borrow_fluffy_evidence(self):
        facts=_verified(case('christmas_lined_joggers'))
        self.assertNotIn('pattern_cheetah',{x['signature_key'] for x in observed_signature(facts)})
        self.assertIn('cheetah',title_claims('Cheetah Print Fluffy Joggers'))
        self.assertTrue(any('cheetah' in msg for msg in visual_claim_errors('Cheetah Print Fluffy Joggers',facts)))
        self.assertFalse(_candidate_claims_valid('Cheetah Print Fluffy Joggers','UK女士保暖长裤',[],{'lining_fluffy','thermal'},{}))
        edited=derive_keyword_phrase('Cheetah Print Fluffy Joggers',source_ref='example.xlsx!A8',
                                     target_kind='thermal_trousers',verified_features=(),variant_shared=True)
        self.assertTrue(edited['usable'],edited)
        self.assertNotIn('cheetah',edited['derived'].lower())
        self.assertTrue(any(x['feature']=='cheetah' for x in edited['deleted']))
        self.assertTrue(edited['audit_sha256'])

    def test_visible_inner_pile_not_fake_plush_outer(self):
        sig={x['signature_key'] for x in observed_signature(_verified(case('christmas_lined_joggers')))}
        self.assertIn('theme_christmas',sig)
        self.assertIn('lining_fluffy',sig)
        self.assertNotIn('texture_plush',sig)
        self.assertFalse(visual_claim_errors('Christmas Ho Ho Graphic, Visible Fluffy Inner Lining',
                                             _verified(case('christmas_lined_joggers'))))

    def test_real_task63_holiday_result(self):
        title,assigned,errors=self.make_title('christmas_lined_joggers')
        self.assertEqual(errors,[],(title,errors))
        self.assertRegex(title,r'(?i)christmas|ho ho')
        self.assertRegex(title,r'(?i)fluffy inner lining')
        self.assertNotRegex(title,r'(?i)cheetah|leopard|tiger|zebra|fleece joggers|pajamas?')
        self.assertEqual(validate_winter_title(title,assigned),[])

    def test_real_task63_plush_not_animal_print(self):
        title,assigned,errors=self.make_title('plush_embossed_trousers')
        self.assertEqual(errors,[],(title,errors))
        self.assertRegex(title,r'(?i)plush|fluffy|pile')
        self.assertRegex(title,r'(?i)embossed|quilted')
        self.assertNotRegex(title,r'(?i)cheetah|leopard|tiger|tween|teen')
        self.assertEqual(validate_winter_title(title,assigned),[])

    def test_real_task63_checked_keeps_true_check(self):
        title,assigned,errors=self.make_title('checked_lounge_trousers')
        self.assertEqual(errors,[],(title,errors))
        self.assertRegex(title,r'(?i)plaid|checked')
        self.assertNotRegex(title,r'(?i)cheetah|leopard')

    def test_cycle_builder_has_no_fixed_three_core_limit(self):
        tails=["Tail One","Tail Two"]
        attrs=[{"phrase":f"Verified Attribute {i}"} for i in range(1,9)]
        cores=[{"phrase":x} for x in
               ("Flared Trousers","Yoga Pants","Snow Trousers","Lounge Trousers")]
        parts,groups=_build_core_cycle(tails,attrs,cores)
        self.assertEqual(len(groups),4)
        self.assertEqual(parts[-1],cores[-1]["phrase"])
        self.assertEqual(sum(1 for x in groups if len(x["attributes"])==2),4)

    def test_shortage_exception_only_if_true_shortfall_and_ends_core(self):
        title,assigned,issues=self.make_title('christmas_lined_joggers')
        self.assertFalse(issues,issues)
        chosen=assigned['selected_composition']
        # v0.10.11 can now find a real multi-core strict cycle. The old
        # regression assumption that EVERY result must use shortage is stale.
        groups=chosen['cycle_groups']
        self.assertTrue(all(len(g['attributes'])>=2 for g in groups))
        if not chosen['core_shortage_exception']:
            self.assertEqual(len(chosen['attributes']),2*len(chosen['cores']))
        self.assertTrue(title.endswith(chosen['cores'][-1]['phrase'].title()) or
                        title.casefold().endswith(chosen['cores'][-1]['phrase'].casefold()))
        bad=json.loads(json.dumps(assigned))
        bad['selected_composition']['core_shortage_exception']=not bool(chosen['core_shortage_exception'])
        self.assertTrue(validate_winter_title(title,bad))
        self.assertTrue(validate_winter_title(title+', Extra Attribute',assigned))
        a=[{'phrase':'Attr A'},{'phrase':'Attr B'},{'phrase':'Attr C'}]
        k=[{'phrase':'Womens Trousers'}]
        self.assertFalse(_verified_core_shortage(['A' * 100,'B' * 50],a,k,all_core_count=1),
                         'If normal cycle already >= 180, no extra attribute is allowed')
        self.assertFalse(_verified_core_shortage(['Short','Tails'],a,k,all_core_count=1),
                         'A short draft without completed standard search is not shortage proof')
        self.assertTrue(_verified_core_shortage(['Short','Tails'],a,k,
                         all_core_count=1,standard_search_exhausted=True))
        self.assertFalse(_verified_core_shortage(['Short','Tails'],a,k,all_core_count=2),
                         'An unused independent core family must be tried before extra attributes')

    def make_title(self,name):
        title,assigned,issues=generate_winter_listing(
            None,{'images':[],'attributes':{},'source_title_hints':[]},
            self.bank,WINTER_CATEGORY,vision_facts=case(name),rng=random.Random(63))
        self.assertEqual(assigned['writer_rule_version'],VERSION)
        self.assertTrue(180<=len(title)<=195,(name,len(title),title,issues))
        self.assertEqual(title[-len(assigned['selected_composition']['cores'][-1]['phrase']):].casefold(),
                         assigned['selected_composition']['cores'][-1]['phrase'].casefold())
        return title,assigned,issues

if __name__=='__main__':unittest.main()
