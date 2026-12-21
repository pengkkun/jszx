"""v0.10.2 offline checks: source workbook ownership, category tree and multi-bank generation.

Real user workbooks are read locally. Photo model responses are SYNTHETIC and
must never be represented as actual remote-image visual verification.
"""
import tempfile
import unittest
from pathlib import Path

from app.store import Store
from app.keyword_library_v102 import (
    WINTER_CATEGORY, winter_workbook_rows, classify_library, source_workbook)
from app.category_scope import scope_product
from app.winter_category_v101 import bank_from_catalogue
from app.winter_bottoms_v101 import (
    _resolve_winter_umbrella_category, _conflicts_with_verified_construction,
    generate_winter_listing,validate_winter_title)
from app.keywords import make_keyword
from tests.test_v101_phase2_winter_integration import REAL_VISION

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data'/'uk_winter_bottoms'/'sources'
FILES=('UK女士保暖裤词表11.3.xlsx','旧8.14女士保暖裤词表uk.xlsx')


class SourceWorkbookTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache={name:winter_workbook_rows(SOURCE/name)[0] for name in FILES}

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dbfile=Path(self.temp.name)/'test.db'
        self.store=Store(self.dbfile)

    def import_two(self):
        for name in FILES:
            self.store.import_keyword_library(SOURCE/name,self.cache[name])
        return self.store.libraries()

    def test_one_uploaded_file_remains_one_bank(self):
        libs=self.import_two()
        self.assertEqual(len(libs),2)
        self.assertEqual([x['file_name'] for x in libs],list(FILES))
        self.assertTrue(all(x['clothing_major']=='裤子' for x in libs))
        self.assertTrue(all(x['clothing_minor']=='保暖裤' for x in libs))
        self.assertTrue(all(x['writing_category']==WINTER_CATEGORY for x in libs))
        self.assertEqual([x['word_count'] for x in libs],[1296,2673])

    def test_edit_role_only_in_selected_library(self):
        libs=self.import_two()
        both=self.store.keywords_from_libraries([x['id'] for x in libs],WINTER_CATEGORY)
        shared=next(x for x in both if len(x['library_ids'])==2)
        first,second=libs[0]['id'],libs[1]['id']
        changed=self.store.update_library_keyword_roles(first,[shared['id']],'attribute','测试属性')
        self.assertEqual(changed,1)
        a=next(x for x in self.store.keywords_from_libraries([first],WINTER_CATEGORY)
               if x['id']==shared['id'])
        b=next(x for x in self.store.keywords_from_libraries([second],WINTER_CATEGORY)
               if x['id']==shared['id'])
        self.assertEqual(a['major'],'attribute')
        self.assertEqual(a['subcategory'],'测试属性')
        self.assertNotEqual(b['subcategory'],'测试属性')

    def test_one_two_multiple_bank_scope_and_provenance(self):
        libs=self.import_two()
        one=self.store.keywords_from_libraries([libs[0]['id']],WINTER_CATEGORY)
        two=self.store.keywords_from_libraries([libs[1]['id']],WINTER_CATEGORY)
        both=self.store.keywords_from_libraries([x['id'] for x in libs],WINTER_CATEGORY)
        self.assertEqual((len(one),len(two),len(both)),(1296,2673,3073))
        duplicates=[x for x in both if len(x['library_ids'])==2]
        self.assertGreater(len(duplicates),800)
        self.assertEqual(len({(x['normalized'],x['major']) for x in both}),len(both))
        role_map={}
        for row in both:role_map.setdefault(row['normalized'],set()).add(row['major'])
        # Same phrase can legitimately be a core in one workbook and a
        # longtail/attribute in another. Do not collapse these role subsets.
        self.assertGreater(sum(len(roles)>1 for roles in role_map.values()),100)
        self.assertTrue(all(x['sources'] for x in both))
        self.assertTrue(all(p['category']==WINTER_CATEGORY for x in both for p in x['placements']))
        # A keyword is not physically duplicated just because the Excel lists
        # different wear styles or belongs to two source workbooks.
        self.assertEqual(len(self.store.libraries()),2)

    def test_reimport_same_file_no_new_virtual_bank(self):
        libs=self.import_two()
        again=self.store.import_keyword_library(SOURCE/FILES[0],self.cache[FILES[0]])
        self.assertEqual(again['library_id'],libs[0]['id'])
        self.assertEqual(len(self.store.libraries()),2)
        self.assertEqual(self.store.libraries()[0]['word_count'],1296)

    def test_same_named_changed_content_updates_bank_not_duplicated(self):
        path=Path(self.temp.name)/'补充词库.csv'
        path.write_text('Hello One',encoding='utf8')
        a=self.store.import_keyword_library(path,[make_keyword('First Unique Term',str(path))])
        path.write_text('Hello Two',encoding='utf8')
        b=self.store.import_keyword_library(path,[make_keyword('Second Unique Term',str(path))])
        self.assertEqual(a['library_id'],b['library_id'])
        words=self.store.keywords_from_libraries([a['library_id']],'test')
        self.assertEqual([w['phrase'] for w in words],['Second Unique Term'])

    def test_tree_move_does_not_mutate_word_or_source(self):
        libs=self.import_two()
        original=self.store.keywords_from_libraries([libs[0]['id']],WINTER_CATEGORY)
        self.store.update_library_group(libs[0]['id'],'裤子','牛仔裤')
        changed={x['id']:x for x in self.store.libraries()}
        self.assertEqual(changed[libs[0]['id']]['clothing_minor'],'牛仔裤')
        self.assertEqual(changed[libs[1]['id']]['clothing_minor'],'保暖裤')
        after=self.store.keywords_from_libraries([libs[0]['id']],'UK女士牛仔裤')
        self.assertEqual([x['phrase'] for x in original],[x['phrase'] for x in after])
        self.assertEqual([x['sources'] for x in original],[x['sources'] for x in after])

    def test_legacy_three_category_placements_migrate_to_two_sources(self):
        samples=[]
        for name in FILES:
            # Existing v0.10.1 records are already split into subtype placements,
            # but the embedded provenance refers to only TWO uploaded workbooks.
            for entry in self.cache[name][:30]:
                x=dict(entry)
                x['product_category']='UK女士连裤袜' if '旧' in name else 'UK女士紧身裤'
                samples.append(x)
        self.store.upsert_keywords(samples)
        with self.store.conn() as c:
            c.execute("DELETE FROM settings WHERE key='v102_library_migration_done'")
        restored=Store(self.dbfile)
        libs=restored.libraries()
        self.assertEqual(len(libs),2)
        self.assertTrue(all(l['clothing_minor']=='保暖裤' for l in libs))
        self.assertTrue(all(l['word_count']>0 for l in libs))
        self.assertEqual(len(restored.keyword_tree())>2,True) # old placements preserved for history

    def test_all_pants_book_selection_maps_to_one_title_category(self):
        libs=self.import_two()
        rows=self.store.keywords_from_libraries([x['id'] for x in libs],WINTER_CATEGORY)
        item,scope=scope_product({'sku':'PANTS_A','category':'PANTS','attributes':{},'images':[]},
                                 rows,[WINTER_CATEGORY])
        self.assertEqual(item['selected_keyword_category'],WINTER_CATEGORY)
        self.assertEqual(len(scope),3073)
        self.assertGreater(len(bank_from_catalogue(scope,WINTER_CATEGORY)),1500)

    def test_product_subtype_is_chosen_after_photo_not_import(self):
        self.assertEqual(_resolve_winter_umbrella_category({'is_footed':{'value':'yes'}}),'UK女士连裤袜')
        self.assertEqual(_resolve_winter_umbrella_category({'leg_fit':{'value':'close fitting'}}),'UK女士紧身裤')
        self.assertEqual(_resolve_winter_umbrella_category({'leg_shape':{'value':'wide leg'}}),'UK女士保暖长裤')
        self.assertTrue(_conflicts_with_verified_construction('Capri Length',{'leg_length':{'value':'Full Length'}}))

    def test_real_wordbooks_synthetic_vision_all_three_180_195(self):
        libs=self.import_two()
        rows=self.store.keywords_from_libraries([l['id'] for l in libs],WINTER_CATEGORY)
        pool=bank_from_catalogue(rows,WINTER_CATEGORY)
        product={'images':['https://example.com/photo.jpg'],'attributes':{'verified_thermal':'yes'},
                 'source_title_hints':['Winter Thermal High Waist With Pockets']}
        for expected,vision in REAL_VISION.items():
            with self.subTest(style=expected):
                title,assigned,errors=generate_winter_listing(None,product,pool,WINTER_CATEGORY,
                                                               vision_facts=vision)
                self.assertEqual(assigned['visual_subtype_used'],expected)
                self.assertTrue(180<=len(title)<=195,(expected,title,errors))
                self.assertEqual(errors,[])
                self.assertEqual(validate_winter_title(title,assigned),[])
                self.assertEqual(assigned['selected_keyword_category'],WINTER_CATEGORY)
                self.assertEqual(len(assigned['selected_composition']['tails']),2)
                self.assertTrue(all('source' in x for x in assigned['selected_composition']['tails']))

    def test_clear_and_restart_does_not_restore_old_libs(self):
        self.import_two()
        self.store.clear_keywords()
        self.assertEqual(self.store.libraries(),[])
        self.assertEqual(Store(self.dbfile).libraries(),[])

    def test_core_legacy_and_source_parser(self):
        self.assertEqual(source_workbook('new:UK女士保暖裤词表11.3.xlsx!Sheet1!B13'),FILES[0])
        self.assertEqual(classify_library(FILES[1]),('裤子','保暖裤',WINTER_CATEGORY))
        self.assertEqual(classify_library('UK牛仔裤词库.xlsx')[:2],('裤子','牛仔裤'))
        self.assertEqual(classify_library('UK女士睡衣词表.xlsx')[:2],('家居服','睡衣'))

    def test_original_product_import_unchanged(self):
        from app.excel_io import import_products
        from app.families import family_groups
        ps,warnings=import_products(SOURCE/'hn20%保暖裤上架表11.10.xlsm')
        self.assertEqual(len(ps),1415)
        self.assertEqual(len(family_groups(ps)),42)
        self.assertEqual(warnings,[])


if __name__=='__main__':unittest.main()
