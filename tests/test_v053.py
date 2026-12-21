"""Focused regression tests for parent-only catalog and nested keyword storage."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.catalog import parent_catalog, major_for_kind, product_category_from_source
from app.keywords import make_keyword
from app.store import Store


class ParentAndKeywordCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/'studio.db'
        self.store=Store(self.db)

    def test_parent_only_display_does_not_delete_children(self):
        self.store.upsert_products([
            {'sku':'P-100','name':'Women Hoody', 'category':'UK女卫衣', 'images':['parent.jpg']},
            {'sku':'C-101','parent_sku':'P-100','name':'blue size S','images':['blue.jpg']},
            {'sku':'C-102','parent_sku':'P-100','name':'blue size M','images':['blue.jpg']},
            {'sku':'SOLO','name':'Single garment'},
        ])
        rows=parent_catalog(self.store.products())
        self.assertEqual({x['sku'] for x in rows},{'P-100','SOLO'})
        self.assertEqual(len(self.store.products()),4)
        p=next(x for x in rows if x['sku']=='P-100')
        self.assertEqual(p['variant_count'],2)
        self.assertEqual(p['images'][0],'parent.jpg')

    def test_child_sku_search_locates_only_its_parent(self):
        self.store.upsert_products([
            {'sku':'P-1','name':'Parent'},
            {'sku':'C-1','parent_sku':'P-1','name':'variant with stripes'},
            {'sku':'P-2','name':'Other'},
        ])
        self.assertEqual([x['sku'] for x in parent_catalog(self.store.products(),'C-1')],['P-1'])
        self.assertEqual([x['sku'] for x in parent_catalog(self.store.products(),'stripes')],['P-1'])

    def test_virtual_parent_when_parent_record_is_absent(self):
        self.store.upsert_products([{'sku':'child-1','parent_sku':'P-missing','name':'Sweatshirt',
                                     'images':['one.png']}])
        parents=parent_catalog(self.store.products())
        self.assertEqual(len(parents),1)
        self.assertEqual(parents[0]['sku'],'P-missing')
        self.assertFalse(parents[0]['parent_exists'])
        self.assertEqual(parents[0]['sku_members'],['child-1'])
        self.assertIsNone(self.store.product('P-missing'))

    def test_taxonomy_main_categories_and_subcategories(self):
        samples=[
            ('longtail','长尾词'),('core','核心词'),('attribute','属性词'),
            ('hot','其他'),('traffic','其他'),('amazon_suggest','其他')
        ]
        from app.catalog import MAJOR_LABELS
        self.assertEqual([MAJOR_LABELS[major_for_kind(k)] for k,_ in samples],
                         [v for _,v in samples])
        self.assertEqual(product_category_from_source('UK女卫衣词表.xlsx / 词根属性!C9'),'UK女卫衣')

    def test_same_phrase_can_belong_to_multiple_product_categories(self):
        k=make_keyword('round neck womens top','UK女卫衣词表.xlsx / 长尾词!A3',declared='longtail')
        k['product_category']='UK女卫衣';k['subcategory']='精准长尾'
        self.store.upsert_keywords([k])
        another=dict(k,product_category='DE女毛衣',sources=['DE女毛衣词表.xlsx / 长尾词!A4'])
        self.store.upsert_keywords([another])
        self.assertEqual(len(self.store.keywords()),1)
        self.assertEqual(len(self.store.keywords(category='UK女卫衣')),1)
        self.assertEqual(len(self.store.keywords(category='DE女毛衣')),1)
        self.assertEqual(len(self.store.keyword_tree()),2)
        self.assertEqual(len(self.store.keywords()[0]['sources']),2)

    def test_manual_assignment_preserves_original_category_and_source(self):
        self.store.upsert_keywords([make_keyword('cotton summer hoodie','seed.csv')])
        original=self.store.keywords()[0]
        self.store.add_keyword_placement([original['id']],'UK女卫衣','attribute','材质')
        results=self.store.keywords(category='UK女卫衣',major='attribute',subcategory='材质')
        self.assertEqual(len(results),1)
        self.assertEqual(results[0]['phrase'],'cotton summer hoodie')
        self.assertEqual(results[0]['sources'],['seed.csv'])
        self.assertEqual(len(self.store.keywords()),1)

    def test_remove_last_placement_does_not_erase_keyword(self):
        self.store.upsert_keywords([make_keyword('cotton sweater','seed.csv')])
        row=self.store.keywords()[0]
        pl=row['placements'][0]
        self.store.remove_keyword_placement([row['id']],pl['category'],pl['major'],pl['subcategory'])
        self.assertEqual(len(self.store.keywords()),1)
        self.assertEqual(len(self.store.keyword_tree()),1)

    def test_existing_database_auto_migrates_legacy_keyword_rows(self):
        self.store.upsert_keywords([make_keyword('long sleeve knit cardigan','UK女卫衣词表.xlsx / 长尾词!A7')])
        with sqlite3.connect(self.db) as conn:
            conn.execute('DROP TABLE keyword_placements')
            # Remove index first on old installation; SQLite already dropped it with table.
        migrated=Store(self.db)
        self.assertEqual(len(migrated.keywords()),1)
        self.assertEqual(migrated.keywords()[0]['product_category'],'UK女卫衣')

    def test_missing_volume_never_increases_keyword_priority(self):
        from app.keywords import make_keyword
        a=make_keyword('women hoodies with zip','words.csv',volume=0)
        b=make_keyword('women hoodies with zip','words.csv',volume=250000)
        self.assertEqual(a['priority'],b['priority'])


class CategoryScopedAIKeywordTests(unittest.TestCase):
    def test_machine_category_resolves_single_uk_sweatshirt_bank(self):
        from app.catalog import keyword_categories_for_product
        product={'category':'SWEATSHIRT','attributes':{'site_locale':'en_GB'}}
        self.assertEqual(keyword_categories_for_product(product,['UK女卫衣','DE女毛衣']),['UK女卫衣'])

    def test_ambiguous_gender_banks_do_not_force_match(self):
        from app.catalog import keyword_categories_for_product
        product={'category':'SWEATSHIRT','attributes':{'site_locale':'en_GB'}}
        self.assertEqual(keyword_categories_for_product(product,['UK女卫衣','UK男卫衣']),[])

    def test_empty_category_falls_back_to_chinese_product_name(self):
        from app.catalog import keyword_categories_for_product
        product={'category':'', 'name': '女士时尚休闲圣诞节印花打底裤',
                 'original_title': '女士时尚休闲圣诞节印花打底裤'}
        banks=['UK女士保暖裤', 'UK女士外套']
        self.assertEqual(keyword_categories_for_product(product, banks), ['UK女士保暖裤'])

    def test_empty_category_ambiguous_name_stays_unscoped(self):
        from app.catalog import keyword_categories_for_product
        product={'category':'', 'name': 'Crew Neck Top', 'original_title': 'Crew Neck Top'}
        self.assertEqual(keyword_categories_for_product(product, ['UK女士保暖裤', 'UK女士外套']), [])

    def test_store_uses_relevant_bank_and_keeps_unclassified_terms(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(Path(folder)/'studio.db')
            for cat in ('UK女卫衣','UK女毛衣','未分类'):
                for word in ('women loose sweatshirt long sleeve','women cotton sweatshirt hooded'):
                    term=make_keyword(cat+' '+word,cat+'.csv',declared='longtail')
                    term.update(product_category=cat,subcategory='精准长尾')
                    store.upsert_keywords([term])
            product={'category':'SWEATSHIRT','attributes':{'site_locale':'en_GB'}}
            found=store.keywords_for_product(product)
            self.assertEqual(len(found),4)
            self.assertFalse(any(x['phrase'].startswith('UK女毛衣') for x in found))


if __name__=='__main__':unittest.main()
