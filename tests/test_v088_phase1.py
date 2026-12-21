"""Standalone UK multi-category phase-1 interface and safety contracts."""
import json
import tempfile
import unittest
from pathlib import Path
from app.category_profiles_v088 import (load_profile, registered_profiles, resolve_profile,
    validate_profile, CategoryProfileError)
from app.category_bank_v088 import adapt_keyword_rows, readiness_issues, KeywordBankError
from app.category_facts_v088 import Fact, validate_facts, evidenced_values


class ProfileTests(unittest.TestCase):
    def test_legacy_profile_remains_legacy(self):
        p=load_profile('uk_womens_sweatshirt_legacy')
        self.assertEqual(p['title_policy']['min_chars'],180)
        self.assertEqual(p['status'],'legacy_baseline')
        with self.assertRaises(CategoryProfileError):
            resolve_profile('uk_womens_sweatshirt_legacy')

    def test_draft_visible_but_cannot_generate(self):
        p=load_profile('uk_womens_new_category_draft')
        self.assertIsNone(p['title_policy']['min_chars'])
        with self.assertRaises(CategoryProfileError):
            resolve_profile('uk_womens_new_category_draft')

    def test_never_guess_category(self):
        with self.assertRaises(CategoryProfileError):
            resolve_profile(None)
        with self.assertRaises(CategoryProfileError):
            resolve_profile('../../app/worker')

    def test_registry(self):
        ids={p['profile_id'] for p in registered_profiles()}
        self.assertIn('uk_womens_sweatshirt_legacy',ids)
        self.assertIn('uk_womens_new_category_draft',ids)

    def test_new_profile_requires_confirmed_policy(self):
        draft=load_profile('uk_womens_new_category_draft')
        draft['status']='ready'
        self.assertTrue(validate_profile(draft))
        draft['product_type_en']='Women Dress'
        draft['vision_fields']=['neckline','sleeve','length']
        draft['title_policy'].update(min_chars=100,max_chars=160,front_longtails=1,max_front_chars=65,ending_role='core')
        self.assertEqual(validate_profile(draft),[])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/(draft['profile_id']+'.json')
            path.write_text(json.dumps(draft,ensure_ascii=False),encoding='utf-8')
            self.assertEqual(resolve_profile(draft['profile_id'],root=Path(d))['status'],'ready')

    def test_uk_only_phase(self):
        p=load_profile('uk_womens_sweatshirt_legacy');p['marketplace']='DE'
        self.assertTrue(any('UK' in e for e in validate_profile(p)))

    def test_source_mutation_isolated(self):
        p=load_profile('uk_womens_sweatshirt_legacy');p['vision_fields'].append('xyz')
        self.assertNotIn('xyz',load_profile('uk_womens_sweatshirt_legacy')['vision_fields'])


class BankTests(unittest.TestCase):
    def row(self,role,phrase,cell='A2',category='uk_dress'):
        return {'category_id':category,'role':role,'phrase':phrase,'source_file':'dress.xlsx',
                'source_sheet':'longtails','source_cell':cell}

    def test_role_is_never_promoted(self):
        pools,meta=adapt_keyword_rows([self.row('traffic','dress summer'),
                                      self.row('core','Dress'),
                                      self.row('attribute','V Neck')],category_id='uk_dress')
        self.assertEqual(len(pools['traffic']),1)
        self.assertEqual(len(pools['core']),1)
        self.assertEqual(len(pools['longtail']),0)
        self.assertEqual(readiness_issues(pools),['缺少精准长尾'])

    def test_duplicate_sources_kept(self):
        pools,_=adapt_keyword_rows([self.row('longtail','Women Dress','A2'),
                                   self.row('longtail','Women  Dress','A6')],category_id='uk_dress')
        self.assertEqual(len(pools['longtail']),1)
        self.assertEqual(len(pools['longtail'][0]['sources']),2)

    def test_other_category_excluded(self):
        pools,meta=adapt_keyword_rows([self.row('核心词','Dress'),
                     self.row('core','Jacket',category='uk_jacket')],category_id='uk_dress')
        self.assertEqual([x['phrase'] for x in pools['core']],['Dress'])
        self.assertEqual(meta['rejected_count'],1)

    def test_unknown_origin_rejected(self):
        row=self.row('longtail','Summer Dress');row.pop('source_cell')
        with self.assertRaises(KeywordBankError):
            adapt_keyword_rows([row],category_id='uk_dress')

    def test_no_fixed_keyword_quantity_floor(self):
        pools,_=adapt_keyword_rows([self.row('core','Dress')],category_id='uk_dress')
        self.assertEqual(readiness_issues(pools),['缺少属性词','缺少精准长尾'])

    def test_no_implicit_core_derived_from_longtail(self):
        pools,_=adapt_keyword_rows([self.row('精准长尾','Women Dress')],category_id='uk_dress')
        self.assertFalse(pools['core'])
        self.assertEqual(len(pools['longtail']),1)


class FactTests(unittest.TestCase):
    def setUp(self):
        self.profile=load_profile('uk_womens_sweatshirt_legacy')

    def test_evidence_required(self):
        facts=[Fact('hood','hooded','main_image','')]
        self.assertTrue(validate_facts(facts,self.profile))
        self.assertFalse(evidenced_values(facts))

    def test_uncertain_cannot_become_attribute(self):
        facts=[Fact('hood','hooded','main_image','possibly hood','uncertain')]
        self.assertEqual(validate_facts(facts,self.profile),[])
        self.assertFalse(evidenced_values(facts))

    def test_contradictory_facts(self):
        facts=[Fact('hood','hooded','main_image','visible hood'),
               Fact('hood','no hood','trusted_field','hood absent','documented')]
        self.assertTrue(any('矛盾' in e for e in validate_facts(facts,self.profile)))

    def test_wrong_category_field_rejected(self):
        self.assertTrue(validate_facts([Fact('skirt_length','midi','main_image','mid calf')],self.profile))


if __name__=='__main__':
    unittest.main()


class OnboardingTests(unittest.TestCase):
    def test_new_category_draft_not_runnable(self):
        from app.category_onboarding_v088 import preflight_category
        p=load_profile('uk_womens_new_category_draft')
        row={'category_id':p['profile_id'],'role':'core','phrase':'Dress',
             'source_file':'bank.xlsx','source_sheet':'cores','source_cell':'A2'}
        out=preflight_category(p,[row])
        self.assertFalse(out['ready_for_engine_integration'])
        self.assertTrue(out['issues'])

    def test_ready_category_with_real_sources_and_no_facts(self):
        from app.category_onboarding_v088 import preflight_category
        p=load_profile('uk_womens_new_category_draft')
        p.update(status='ready',product_type_en='Dress',vision_fields=['neckline'])
        p['title_policy'].update(min_chars=90,max_chars=170,front_longtails=1,
                                 max_front_chars=60,ending_role='core')
        rows=[]
        for i,(role,phrase) in enumerate([('core','Dress'),('attribute','V Neck'),
                                           ('longtail','Women Summer Dress')],2):
            rows.append({'category_id':p['profile_id'],'role':role,'phrase':phrase,
                         'source_file':'bank.xlsx','source_sheet':'words','source_cell':f'A{i}'})
        result=preflight_category(p,rows)
        self.assertTrue(result['ready_for_engine_integration'])
        self.assertEqual(result['bank_diagnostics']['accepted_count'],3)
