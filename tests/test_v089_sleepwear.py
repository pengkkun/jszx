"""Independent v0.8.9 tests; never call the real paid AI or image URL."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.category_profiles_v088 import resolve_profile
from app.sleepwear_sources_v089 import read_pyjama_subjects,build_pyjama_keyword_bank
from app.sleepwear_v089 import (manual_override_valid, validate_pyjamas_title,
                               generate_pyjamas_listing,select_keywords)
from app.store import Store
ROOT=Path(__file__).resolve().parent.parent
XLSM=ROOT/'data/uk_pyjamas/sources/英国站女士睡衣商品模板.xlsm'
XLSX=ROOT/'data/uk_pyjamas/sources/UK女士睡衣词表.xlsx'

def product(sku='TEST-100',**extra):
    row={'sku':sku,'parent_sku':'','name':'Reference Womens Pyjamas',
         'category':'PAJAMAS','attributes':{'site_locale':'en_GB'},
         'images':['https://example.invalid/product.jpg']}
    row.update(extra)
    return row


def facts():
    return {x:{'value':v,'confidence':'high','evidence':'Visible in actual product photo'} for x,v in {
        'is_pyjamas_set':'yes','sleeves':'long sleeves','bottoms':'trousers',
        'closure':'buttons','pattern':'checked','pockets':'yes',
        'colour':'blue','piece_count':'2 pieces'}.items()}

class RealSourceTests(unittest.TestCase):
    def test_every_parent_title_link_and_skus(self):
        subjects,rows=read_pyjama_subjects(XLSM,include_records=True)
        self.assertEqual((len(subjects),len(rows)),(51,1311))
        self.assertEqual(sum(s['n_skus'] for s in subjects),len(rows))
        self.assertTrue(all(s['title'] and s['main_image'] and s['main_image'].startswith('http') for s in subjects))
        self.assertTrue(all(s['source_cells'] for s in subjects))

    def test_wordbank_provenance(self):
        terms,stats=build_pyjama_keyword_bank(XLSX)
        self.assertEqual(stats['unique_relevant_terms'],len(terms))
        self.assertGreaterEqual(len(terms),1500)
        self.assertTrue(all(x.get('sources') for x in terms))
        self.assertFalse(any('nightdress' in x['phrase'].casefold() for x in terms))

    def test_category_ready_and_does_not_change_legacy_profile(self):
        profile=resolve_profile('uk_womens_pyjamas')
        # v0.9.6: legacy flexible pyjama policy is superseded by strict
        # source-backed double-longtail and attribute/core cycles.
        self.assertFalse(profile['title_policy']['flexible_title'])
        self.assertEqual(profile['title_policy']['ending_role'],'core')


def structurally_valid_draft():
    tails=[{'phrase':'Womens Flared Winter Pants','sources':['fixture.xlsx!A2']},
           {'phrase':'Bootcut Trousers With Stretch','sources':['fixture.xlsx!A3']}]
    attrs=[{'phrase':'Flexible High Stretch Fabric','sources':['fixture.xlsx!B2']},
           {'phrase':'Full Length Leg Shape','sources':['fixture.xlsx!B3']},
           {'phrase':'Soft Brushed Surface','sources':['fixture.xlsx!B4']},
           {'phrase':'Elasticated Waistband Detail','sources':['fixture.xlsx!B5']}]
    cores=[{'phrase':'Flared Trousers','sources':['fixture.xlsx!C2']},
           {'phrase':'Bootcut Pants','sources':['fixture.xlsx!C3']}]
    title=' '.join([tails[0]['phrase'],tails[1]['phrase'],attrs[0]['phrase'],attrs[1]['phrase'],
                    cores[0]['phrase'],attrs[2]['phrase'],attrs[3]['phrase'],cores[1]['phrase']])
    assigned={'selected_composition':{'tails':tails,'attributes':attrs,'cores':cores,
        'core_shortage_exception':False,'cycle_groups':[
            {'attributes':attrs[:2],'core':cores[0]}, {'attributes':attrs[2:],'core':cores[1]}]}}
    return title,assigned

class GuardsAndHumanOverrideTests(unittest.TestCase):
    def test_soft_title_len_and_strict_claims(self):
        self.assertTrue(any('统一要求' in x for x in validate_pyjamas_title('Womens Pyjamas for Women'))) # v093 全品类严格长度
        issues=validate_pyjamas_title('Womens Blue Cotton Long Sleeve 2 Piece Christmas Pyjamas',
                                     {'vision_facts':facts()})
        self.assertTrue(any('材质' in x for x in issues))
        self.assertTrue(any('Christmas' in x for x in issues))
        self.assertFalse(any('颜色' in x for x in issues))
        self.assertFalse(any('两件套' in x for x in issues))

    def test_unverified_colours_sizes_pieces(self):
        issues=validate_pyjamas_title('Pink Plus Size 2 Piece Pyjamas for Women',
            {'vision_facts':{'is_pyjamas_set':facts()['is_pyjamas_set']}})
        self.assertTrue(any('颜色' in x for x in issues))
        self.assertTrue(any('尺码' in x for x in issues))
        self.assertTrue(any('两件套' in x for x in issues))

    def test_manual_approval_cannot_override_universal_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'db.sqlite')
            store.upsert_products([product()])
            store.save_draft('TEST-100','Womens Pyjamas '+'A'*165,[],{'copy_mode':'long_title'},['错误：AI不合格'],False)
            with self.assertRaisesRegex(ValueError,'全品类标题结构硬规则'):
                store.manual_approve_draft('TEST-100',expected_title='Womens Pyjamas '+'A'*165)
            draft=store.draft('TEST-100')
            self.assertFalse(draft['approved'])
            self.assertEqual(draft['issues'],['错误：AI不合格'])

    def test_changed_main_image_invalidates_manual(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'db.sqlite')
            store.upsert_products([product()])
            title,assigned=structurally_valid_draft()
            store.save_draft('TEST-100',title,[],assigned,[],False)
            store.manual_approve_draft('TEST-100')
            self.assertTrue(manual_override_valid(store.draft('TEST-100')))
            store.replace_images_existing({'TEST-100':'https://example.invalid/new.jpg'})
            self.assertFalse(manual_override_valid(store.draft('TEST-100')))

    def test_no_image_never_fake_visual(self):
        with self.assertRaises(ValueError):
            generate_pyjamas_listing(SimpleNamespace(vision_model='x',model='x'),product(images=[]),[])

    def test_generation_requires_distinctive_source_backed_tails(self):
        # v094: a core plus an unverified cotton tail must not produce a
        # generic/model-authored title, even when an old mocked AI returns one.
        fake_bank=[{'phrase':'Pyjamas for Women','role':'core','sources':['test A2']},
                   {'phrase':'Cotton Pyjamas','role':'longtail','sources':['test C2']}]
        with patch('app.sleepwear_v089.chat',return_value=json.dumps(facts())) as mock:
            with self.assertRaisesRegex(Exception,'双长尾'):
                generate_pyjamas_listing(SimpleNamespace(vision_model='vision',model='writer'),product(),fake_bank)
        self.assertEqual(mock.call_count,1)

if __name__=='__main__':unittest.main()
