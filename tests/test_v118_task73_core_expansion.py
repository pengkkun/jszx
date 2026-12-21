"""Task73 archived model text replay; not independent photographic validation."""
from pathlib import Path
import json,random,re,unittest

from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
from app.winter_bottoms_v101 import (
    generate_winter_listing,validate_winter_title,_rank_core_paths,
    _candidate_claims_valid,_conflicts_with_verified_construction,_core_semantic_family)
from app.two_stage_format_v117 import audit, reconstruct
from app.universal_title_contract import validate_universal_title

ROOT=Path(__file__).resolve().parents[1]
OBS=json.loads((ROOT/'tests/fixtures/task73_logged_ai_observations.json').read_text())


def vision(e):
    return {k:{'value':str(v),'confidence':'high',
               'evidence':'Archived model text, not image verification: '+str(v)}
            for k,v in e['confirmed_visual_fields'].items()}


class Task73CoreSourceRepair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store={}
        for filename in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            records,_=winter_workbook_rows(ROOT/'data/uk_winter_bottoms/sources'/filename)
            for r in records:
                store.setdefault(r['normalized'],{'phrase':r['phrase'],
                                 'role':r['kind'],'sources':r['sources']})
        cls.bank=list(store.values())

    def test_all_three_logged_items_reach_real_standard_cycle(self):
        for case in OBS:
            with self.subTest(sku=case['sku']):
                title,assigned,issues=generate_winter_listing(
                    None,{'images':[],'attributes':{}},self.bank,
                    WINTER_CATEGORY,vision_facts=vision(case),rng=random.Random(73))
                self.assertFalse(issues,(case['sku'],issues))
                self.assertGreaterEqual(len(title),180)
                self.assertLessEqual(len(title),195)
                self.assertFalse(validate_winter_title(title,assigned))
                self.assertFalse(validate_universal_title(title,assigned))
                selected=assigned['selected_composition']
                self.assertEqual(selected['search_phase'],'standard')
                self.assertFalse(selected['core_shortage_exception'])
                self.assertEqual(len(selected['attributes']),len(selected['cores'])*2)
                self.assertGreaterEqual(len(selected['cores']),2)
                self.assertTrue(all(len(g['attributes'])==2 for g in selected['cycle_groups']))
                self.assertTrue(title.endswith(selected['cores'][-1]['phrase']))
                self.assertTrue(all((r.get('source') or '').strip() for r in selected['cores']))
                self.assertFalse(re.search(r'(?i)\b(?:scrunch[ -]?butt|tracksuit[ -]?bottoms?)\b',title))
                # v119: confirmed fitted leggings may legitimately use Yoga/Gym/Workout *style* vocabulary.
                if case['sku'].endswith('9503'):
                    self.assertNotRegex(title,r'(?i)\bwide[ -]?leg\b')
                if case['sku'].endswith('3502'):
                    self.assertRegex(title,r'(?i)\bflared?\b')

    def test_longtail_subspan_can_supply_provenanced_core(self):
        facts={'garment_type':{'value':'Pajama/lounge trousers'},
               'visual_type':{'value':'Lounge trousers'},
               'leg_shape':{'value':'Straight'}}
        rows=[{'phrase':'Soft Pyjama Trousers for Women', 'role':'longtail',
               'source':'user.xlsx!E15', 'original':'Soft Pyjama Trousers for Women'}]
        cores,_=_rank_core_paths(rows,'UK女士保暖长裤',facts,
                'Womens Trousers',[],{'thermal'}, {})
        extracted=[x for x in cores if x['phrase']=='Pyjama Trousers']
        self.assertEqual(len(extracted),1,cores)
        self.assertEqual(extracted[0]['source'],'user.xlsx!E15')
        self.assertEqual(extracted[0]['core_derivation']['matched_subspan'],'Pyjama Trousers')
        self.assertEqual(extracted[0]['source_role'],'longtail')

    def test_no_promote_wrong_shape_or_unverified_sports_queries(self):
        straight={'leg_shape':{'value':'Loose straight leg'},
                  'garment_type':{'value':'Pajama trousers'}}
        self.assertTrue(_conflicts_with_verified_construction('Wide-leg Pants',straight))
        leggings={'garment_type':{'value':'Leggings'},'visual_type':{'value':'Leggings'}}
        self.assertTrue(_conflicts_with_verified_construction('Womens Tracksuit Bottoms',leggings))
        self.assertFalse(_candidate_claims_valid('Sports Leggings','UK女士紧身裤',[],set(),{}))
        self.assertFalse(_candidate_claims_valid('Scrunch Butt Leggings','UK女士紧身裤',[],set(),{}))

    def test_distinct_feature_queries_are_not_alias_stuffing(self):
        self.assertNotEqual(_core_semantic_family('High Waisted Leggings'),
                            _core_semantic_family('Leggings for Women'))
        self.assertEqual(_core_semantic_family('Winter Leggings'),
                         _core_semantic_family('Warm Leggings'))
        self.assertEqual(_core_semantic_family('Womens Trousers'),
                         _core_semantic_family('Trousers for Women'))

    def test_core_modifier_repetition_blocked_independent_of_generator(self):
        tails=['Womens High Waist Trousers','Full Length Straight Bottoms']
        groups=[{'attributes':['Elastic Waist','Pleated Front'],'core':'High Waisted Trousers'},
                {'attributes':['Side Pockets','Plain Hems'],'core':'Ladies Lounge Trousers'}]
        title=reconstruct(tails,groups)
        checked=audit(title,tails,groups,mode='standard',family=_core_semantic_family)
        self.assertIn('高腰',' '.join(checked.errors))

if __name__=='__main__':unittest.main()
