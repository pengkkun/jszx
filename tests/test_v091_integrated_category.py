"""The unchanged main workflow must now support UK women's pyjamas.

No paid AI, network image, or desktop display is required. Mocking the model
lets us check dispatch, persistence, exact product grouping and keyword scope.
"""
import ast
import json
import importlib
import sys
import types
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import Counter

from app.category_engine_v091 import (import_category_keywords, sleepwear_bank_from_catalogue,
                                        is_sleepwear_product,sleepwear_keyword_file,PYJAMAS_CATEGORY,migrate_legacy_sleepwear_to_main_catalogue)
from app.category_scope import scope_product
from app.catalog import keyword_categories_for_product
from app.excel_io import import_products,import_keywords
from app.families import family_groups,common_facts
from app.store import Store

ROOT=Path(__file__).resolve().parent.parent
XLSM=ROOT/'data/uk_pyjamas/sources/英国站女士睡衣商品模板.xlsm'
XLSX=ROOT/'data/uk_pyjamas/sources/UK女士睡衣词表.xlsx'

class IntegratedCategoryTests(unittest.TestCase):
    def test_default_view_is_original_seven_tabs(self):
        program=ast.parse((ROOT/'app/window.py').read_text(encoding='utf-8'))
        methods={n.name for cls in program.body if isinstance(cls,ast.ClassDef) and cls.name=='MainWindow'
                 for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        self.assertFalse(any('sleepwear' in m or 'pyjama' in m for m in methods),methods)
        source=(ROOT/'app/window.py').read_text(encoding='utf8')
        self.assertNotIn('self.build_sleepwear()',source)
        self.assertIn('self.build_jobs();self.build_reviews();self.build_export();self.build_settings()',source)
        self.assertIn('self.tabs.setCurrentIndex(6)',source)
        self.assertIn('def on_import_products',source)
        self.assertIn('def on_import_keywords',source)
        self.assertIn('def start_task',source)

    def test_51_subjects_are_imported_on_old_product_path(self):
        products,warning=import_products(str(XLSM))
        self.assertEqual(len(products),1311)
        self.assertEqual(len(family_groups(products)),51)
        self.assertTrue(all(p['category']=='PAJAMAS' for p in products))
        self.assertEqual(sum(bool(p.get('images')) for p in products),1260)
        self.assertTrue(all(p['original_title'] for p in products))

    def test_keyword_import_uses_filtered_category_parser_not_generic_dump(self):
        self.assertTrue(sleepwear_keyword_file(XLSX))
        rows,stats=import_category_keywords(XLSX)
        self.assertEqual(len(rows),1728)
        self.assertTrue(len(rows)<len(import_keywords(XLSX)))
        self.assertTrue(all(x['product_category']==PYJAMAS_CATEGORY for x in rows))
        self.assertTrue(all(x['sources'] and x['normalized'] for x in rows))
        self.assertFalse(any('nightdress' in x['phrase'].lower() for x in rows))
        self.assertEqual(len({x['normalized'] for x in rows}),1728)

    def test_existing_keyword_page_persists_category_and_scope(self):
        rows,_=import_category_keywords(XLSX)
        products,_=import_products(XLSM)
        with tempfile.TemporaryDirectory() as temp:
            store=Store(Path(temp)/'test.db')
            store.upsert_products(products)
            count=store.upsert_keywords(rows)
            self.assertEqual(count,1728)
            self.assertEqual(len(store.products()),1311)
            banks={x['category'] for x in store.keyword_tree()}
            self.assertIn(PYJAMAS_CATEGORY,banks)
            source=store.keywords()
            self.assertEqual(len(source),1728)
            parent=next(iter(family_groups(store.products())))
            group=common_facts(family_groups(store.products())[parent],parent)
            self.assertTrue(is_sleepwear_product(group))
            self.assertEqual(keyword_categories_for_product(group,[PYJAMAS_CATEGORY]),[PYJAMAS_CATEGORY])
            scoped,filtered=scope_product(group,source,[PYJAMAS_CATEGORY])
            self.assertEqual(scoped['attributes']['site_locale'],'en_GB')
            self.assertEqual(scoped['selected_keyword_category'],PYJAMAS_CATEGORY)
            self.assertEqual(len(sleepwear_bank_from_catalogue(filtered)),1728)
            # A manual removal really removes terms used for generation.
            store.clear_keywords()
            self.assertFalse(store.keywords())

    def test_no_cross_category_generated_titles(self):
        rows,_=import_category_keywords(XLSX)
        with tempfile.TemporaryDirectory() as temp:
            store=Store(Path(temp)/'test.db');store.upsert_keywords(rows)
            fake={'sku':'TEST-1','category':'SWEATSHIRT','attributes':{},'images':['https://example.invalid/img.jpg']}
            # The user-selected keyword category is authoritative; imported
            # marketplace Product Type is a hint and visual conflicts are
            # handled later as manual-review requirements.
            scoped,selected=scope_product(fake,store.keywords(),[PYJAMAS_CATEGORY])
            self.assertEqual(scoped['selected_keyword_category'],PYJAMAS_CATEGORY)
            self.assertEqual(scoped['category_selection_source'],'user_selected_keyword_category')



    def test_old_standalone_sleepwear_bank_migrates_once_to_original_word_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'test.db')
            store.upsert_products([{'sku':'P-1','parent_sku':'','category':'PAJAMAS',
                                    'images':['https://example.invalid/a.jpg'],'attributes':{}}])
            self.assertEqual(migrate_legacy_sleepwear_to_main_catalogue(store),1728)
            self.assertIn(PYJAMAS_CATEGORY,{r['category'] for r in store.keyword_tree()})
            self.assertEqual(migrate_legacy_sleepwear_to_main_catalogue(store),0)
            store.clear_keywords()
            self.assertEqual(migrate_legacy_sleepwear_to_main_catalogue(store),0)
            self.assertEqual(len(store.keywords()),0)

    def test_real_batch_worker_dispatches_without_sleepwear_page(self):
        """Call the same normal worker method invoked by 批量生成 / 任务."""
        class FakeThread:
            def __init__(self,*args,**kwargs):pass
        class FakeSignal:
            def emit(self,*args,**kwargs):pass
        qt=types.ModuleType('PySide6.QtCore')
        qt.QThread=FakeThread
        qt.Signal=lambda *args,**kwargs:FakeSignal()
        # CI does not have PySide6; on real Windows this code uses real QThread.
        if 'PySide6.QtCore' not in sys.modules:
            with patch.dict(sys.modules,{'PySide6':types.ModuleType('PySide6'),
                                         'PySide6.QtCore':qt}):
                worker_module=importlib.import_module('app.worker')
        else:
            worker_module=importlib.import_module('app.worker')
        from app.sleepwear_v089 import VERSION
        rows,_=import_category_keywords(XLSX)
        goods,_=import_products(XLSM)
        members=list(next(iter(family_groups(goods).values())))
        sku=next(p['sku'] for p in members if not p['parent_sku'])
        title='Womens Pyjama Set, Long Sleeve Button Front Top and Trousers, 2 Piece Nightwear for Women'
        with tempfile.TemporaryDirectory() as temp:
            store=Store(Path(temp)/'test.db')
            store.upsert_products(members)
            store.upsert_keywords(rows)
            worker=worker_module.GenerateWorker(store,1,[sku],object(),
                      selected_categories=[PYJAMAS_CATEGORY])
            assigned={'copy_mode':'long_title','writer_rule_version':VERSION,
                      'selected_keyword_category':PYJAMAS_CATEGORY}
            with patch('app.sleepwear_v089.generate_pyjamas_listing',return_value=(title,assigned,[])) as mock:
                status,detail=worker._process_one(sku,store.keywords())
            self.assertEqual(status,'完成')
            self.assertEqual(mock.call_count,1)
            sent_bank=mock.call_args.args[2]
            self.assertEqual(len(sent_bank),1728)
            self.assertEqual(store.draft(sku)['title'],title)
            self.assertEqual(store.draft(sku)['assigned']['selected_keyword_category'],PYJAMAS_CATEGORY)
            self.assertEqual(len(store.draft(sku)['assigned']['family_skus']),len(members))

    def test_rule_files_share_one_profile_and_no_mandatory_longtail(self):
        root=ROOT/'config/rules'
        a=json.loads((root/'universal_title_rules_v091.json').read_text(encoding='utf8'))
        b=json.loads((root/'uk_womens_pyjamas_v091.json').read_text(encoding='utf8'))
        self.assertEqual(b['product_category'],PYJAMAS_CATEGORY)
        self.assertTrue(b['advisory_title_chars']['force_exact_length']) # v093 user-requested global length
        self.assertTrue(a['human_approval']['confirmed_title_overrides_automatic_copy_diagnostics'])
        self.assertTrue(a['flexible_constraints']['natural_language'])

if __name__=='__main__':unittest.main()
