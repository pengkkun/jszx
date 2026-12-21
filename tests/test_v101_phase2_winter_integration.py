"""Stage-2: no API/network required. Real word-source files + synthetic visible facts.

Tests are carefully described as offline. They do not claim to see 42 remote URLs.
"""
import tempfile
import unittest
from pathlib import Path
from app.winter_category_v101 import (
    CATEGORIES,import_winter_keywords,bank_from_catalogue,profile_for_category)
from app.winter_bottoms_v101 import (
    VERSION,generate_winter_listing,validate_winter_title,_label_conflicts,
    _candidate_claims_valid)
from app.keyword_phrase_derivation_v100 import derive_keyword_phrase
from app.store import Store
from app.excel_io import import_products,export_template

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data'/'uk_winter_bottoms'/'sources'
def observed(value):return {'value':value,'confidence':'high','evidence':'Observed '+value}

REAL_VISION={
    'UK女士紧身裤':{
        'leg_fit':observed('close fitting'), 'leg_length':observed('full length'),
        'rise':observed('high rise'), 'waistband':observed('elastic waistband'),
        'pockets':observed('side pockets'), 'surface_texture':observed('ribbed'),
        'pattern':observed('striped'), 'fit':observed('slim'),
        'leg_cuffs':observed('uncuffed plain hem'), 'inner_lining_visible':observed('fleece lining')},
    'UK女士保暖长裤':{
        'leg_shape':observed('wide leg'), 'leg_length':observed('full length'),
        'rise':observed('high rise'), 'waistband':observed('elastic waistband'),
        'pockets':observed('side pockets'), 'fabric_surface':observed('ribbed'),
        'pattern':observed('striped'), 'fit':observed('relaxed'),
        'leg_cuffs':observed('uncuffed plain hem'), 'inner_lining_visible':observed('fleece lining')},
    'UK女士连裤袜':{
        'is_footed':observed('yes'), 'foot_coverage':observed('foot and toes'),
        'rise':observed('high rise'), 'waistband':observed('elastic waistband'),
        'surface_texture':observed('ribbed'), 'pattern':observed('floral print'),
        'fit':observed('slim'), 'opacity_visible':observed('opaque non see through'),
        'leg_length':observed('full length'), 'lining_visible':observed('fleece lining')},
}

class Phase2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=[]
        for name in ('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx'):
            entries,info=import_winter_keywords(SOURCE/name)
            assert entries
            cls.rows.extend(entries)
        cls.bank={category:[{'phrase':row['phrase'],'role':row['kind'],'sources':row['sources']}
                    for row in cls.rows if row['product_category']==category] for category in CATEGORIES}
        cls.product={'source_title_hints':['Fleece Lined Thermal Leggings High Waist With Pockets'],
                     'attributes':{'verified_thermal':'yes'}, 'images':['https://example.org/sample.jpg']}

    def test_profiles_ready_no_new_page(self):
        for cat in CATEGORIES:
            p=profile_for_category(cat)
            self.assertEqual(p['status'],'ready');self.assertEqual(p['title_policy']['min_chars'],180)

    def test_real_import_three_independent_banks(self):
        self.assertGreater(len(self.bank['UK女士保暖长裤']),100)
        self.assertGreater(len(self.bank['UK女士紧身裤']),100)
        self.assertGreater(len(self.bank['UK女士连裤袜']),30)
        self.assertFalse(any('leggings' in x['phrase'].lower() for x in self.bank['UK女士连裤袜'] if x['role']=='longtail'))

    def test_unsupported_colour_size_derivation_traced(self):
        r=derive_keyword_phrase('Black Size 12 Fleece Lined Leggings With Pockets',
            source_ref='new:Sheet!C12',target_kind='leggings',verified_features=('fleece lined','pockets'),
            variant_shared=True)
        self.assertTrue(r['usable']);self.assertEqual(r['derived'],'Fleece Lined Leggings With Pockets')
        self.assertEqual({x['dimension'] for x in r['deleted']},{'size','colour'})
        self.assertTrue(r['audit_sha256'])

    def test_wrong_category_not_promoted_by_trimming(self):
        self.assertFalse(derive_keyword_phrase('Black Leggings',target_kind='tights')['usable'])
        self.assertFalse(derive_keyword_phrase('Not Thermal Tights',target_kind='tights')['usable'])

    def test_unverified_hard_claims_rejected(self):
        self.assertFalse(_candidate_claims_valid('waterproof compression leggings','UK女士紧身裤',[],set(),{}))
        self.assertFalse(_candidate_claims_valid('thick black leggings','UK女士紧身裤',[],set(),{}))
        self.assertFalse(_candidate_claims_valid('womens boot cut trousers','UK女士保暖长裤',[],set(),{}))

    def test_theme_specific_evidence_not_generic_holiday(self):
        # A verified Halloween motif never authorises Christmas words.
        cat='UK女士连裤袜'
        self.assertFalse(_candidate_claims_valid('Christmas thermal tights',cat,[],{'theme_halloween','thermal'},{}))
        self.assertTrue(_candidate_claims_valid('Halloween thermal tights',cat,[],{'theme_halloween','thermal'},{}))
        self.assertFalse(_candidate_claims_valid('England flag tights',cat,[],{'theme_halloween'},{}))

    def test_conflicting_footless_tights_needs_review(self):
        facts={'is_footless':observed('yes'), 'is_footed':observed('no'),
               'leg_length':observed('ankle length')}
        self.assertIn('leggings',_label_conflicts('UK女士连裤袜',facts))

    def test_unverified_foot_shape_does_not_reverse_user_category(self):
        facts={'leg_length':observed('full length')}
        self.assertEqual(_label_conflicts('UK女士连裤袜',facts),[])

    def test_uses_real_source_banks_and_offline_images(self):
        for category in CATEGORIES:
            with self.subTest(category=category):
                title,assigned,issues=generate_winter_listing(
                   None,self.product,self.bank[category],category,vision_facts=REAL_VISION[category])
                self.assertTrue(180<=len(title)<=195,(category,len(title),title,issues))
                self.assertEqual(issues,[])
                self.assertEqual(assigned['writer_rule_version'],VERSION)
                self.assertEqual(len(assigned['selected_composition']['tails']),2)
                self.assertTrue(all(x.get('source') for x in assigned['selected_composition']['tails']))
                self.assertFalse('black' in title.lower() or 'size 12' in title.lower())

    def test_synthetic_compliant_title_cannot_be_edited_without_review(self):
        category='UK女士紧身裤'
        title,assigned,issues=generate_winter_listing(None,self.product,self.bank[category],category,
                                                         vision_facts=REAL_VISION[category])
        self.assertEqual(issues,[])
        self.assertTrue(any('与原词槽' in e for e in validate_winter_title(title.replace('Leggings','Tights',1),assigned)))

    def test_unknown_facts_cannot_fabricate_a_valid_title(self):
        cat='UK女士连裤袜'
        title,assigned,issues=generate_winter_listing(None,self.product,self.bank[cat],cat,
                vision_facts={'rise':{'value':'high rise','confidence':'uncertain','evidence':'perhaps'}})
        self.assertTrue(issues)
        self.assertFalse(180<=len(title)<=195)

    def test_real_product_import_1415_and_parent_count_42(self):
        from app.families import family_groups
        products,warnings=import_products(SOURCE/'hn20%保暖裤上架表11.10.xlsm')
        self.assertEqual(len(products),1415)
        self.assertEqual(len(family_groups(products)),42)
        self.assertEqual(warnings,[])

    def test_sqlite_category_scoped_and_exact_audit(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/'test.db');store.upsert_keywords(self.rows[:220])
            out=store.keywords()
            for cat in CATEGORIES:
                bank=bank_from_catalogue(out,cat)
                self.assertEqual({x['role'] for x in bank}-{ 'core','attribute','longtail','hot','traffic'},set())
            self.assertTrue(any('!' in src for row in out for src in row['sources']))

    def test_original_xlsm_parent_child_title_round_trip(self):
        import zipfile
        from app.families import family_groups
        all_products,_=import_products(SOURCE/'hn20%保暖裤上架表11.10.xlsm')
        groups=family_groups(all_products)
        parent=next(k for k,v in groups.items() if len(v)>=2)
        category='UK女士紧身裤'
        title,assigned,issues=generate_winter_listing(None,self.product,self.bank[category],category,
                                                        vision_facts=REAL_VISION[category])
        self.assertFalse(issues)
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/'db.sqlite3')
            store.upsert_products(groups[parent])
            store.save_draft(parent,title,[],assigned,[],approved=False)
            store.manual_approve_draft(parent,expected_title=title)
            exported=Path(d)/'copy.xlsm'
            result=export_template(SOURCE/'hn20%保暖裤上架表11.10.xlsm',exported,
                [store.draft(parent)],approved_only=True,copy_mode='long_title',sync_variations=True)
            self.assertTrue(exported.is_file())
            before=zipfile.ZipFile(SOURCE/'hn20%保暖裤上架表11.10.xlsm')
            after=zipfile.ZipFile(exported)
            self.assertEqual('xl/vbaProject.bin' in before.namelist(),
                             'xl/vbaProject.bin' in after.namelist())
            # Open saved result through the application's existing importer.
            imported,_=import_products(exported)
            values=[p['name'] for p in imported if p['sku'] in {x['sku'] for x in groups[parent]}]
            self.assertTrue(values)
            self.assertTrue(all(v==title for v in values))

if __name__=='__main__':unittest.main()
