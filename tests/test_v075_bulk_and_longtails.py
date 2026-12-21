"""v0.7.5 regression: pair selection, checked bulk deletion and data safety."""
import ast
import tempfile
import unittest
from pathlib import Path

from app.longtail_selection import feature_terms, longtail_pair_errors
from app.store import Store


class LongtailSelectionTests(unittest.TestCase):
    def test_uk_sweatshirt_and_audience_can_repeat_when_features_differ(self):
        self.assertEqual(longtail_pair_errors('womens zip sweatshirt', 'long sleeve sweatshirt'), [])
        self.assertEqual(longtail_pair_errors('women zip sweatshirt', 'womens ribbed sweatshirt'), [])

    def test_singular_plural_are_not_a_blocking_root_rule(self):
        self.assertEqual(longtail_pair_errors('womens long sleeve sweatshirt', 'women pockets sweatshirt'), [])
        self.assertEqual(longtail_pair_errors('womens sleeve sweatshirt', 'women sleeves with pockets sweatshirt'), [])

    def test_repeated_real_feature_is_rejected_during_selection(self):
        issues=longtail_pair_errors('womens zip sweatshirt', 'zip pocket sweatshirt')
        self.assertTrue(any('zip' in x for x in issues), issues)
        issues=longtail_pair_errors('womens zipper sweatshirt', 'zip sweatshirt for women')
        self.assertTrue(issues)
        self.assertTrue(longtail_pair_errors('mock neck sweatshirt women','mock neck top women'))

    def test_generic_synonyms_do_not_count_as_independent_information(self):
        self.assertTrue(longtail_pair_errors('womens sweatshirt','women sweatshirt'))
        self.assertTrue(longtail_pair_errors('sweatshirt women','top women'))
        self.assertEqual(longtail_pair_errors('womens sweatshirt', 'long sleeve pullover'), [])
        self.assertEqual(longtail_pair_errors('womens zip sweatshirt', 'ribbed cuff pullover'), [])
        self.assertNotIn('s',feature_terms("Women's Zip Sweatshirt"))

    def test_identical_longtail_is_rejected(self):
        self.assertTrue(longtail_pair_errors('womens zip sweatshirt','Womens Zip Sweatshirt'))


class BulkDeleteSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'product.sqlite')
        self.store.upsert_products([
            {'sku':'PA','name':'Parent A'},
            {'sku':'VA','parent_sku':'PA','name':'Child A'},
            {'sku':'PB','name':'Parent B'},
        ])
        for sku in ('PA','VA','PB'):
            self.store.save_draft(sku,f'title for {sku}',[],{},[],approved=False)
        self.task_id=self.store.create_task(['PA','PB'],'history should remain')

    def test_bulk_drafts_only_delete_checked_records(self):
        count=self.store.delete_drafts(['PA','PA','VA'])
        self.assertEqual(count,2)
        self.assertIsNone(self.store.draft('PA'))
        self.assertIsNone(self.store.draft('VA'))
        self.assertIsNotNone(self.store.draft('PB'))
        self.assertIsNotNone(self.store.product('PA'))
        self.assertIsNotNone(self.store.product('VA'))
        self.assertEqual(self.store.tasks()[0]['id'],self.task_id)
        self.assertEqual(self.store.delete_drafts([]),0)

    def test_bulk_products_delete_family_and_related_drafts(self):
        deleted=self.store.delete_products(['PA','VA','VA'])
        self.assertEqual(deleted,2)
        for sku in ('PA','VA'):
            self.assertIsNone(self.store.product(sku))
            self.assertIsNone(self.store.draft(sku))
        self.assertIsNotNone(self.store.product('PB'))
        self.assertIsNotNone(self.store.draft('PB'))
        self.assertEqual(self.store.tasks()[0]['id'],self.task_id)
        self.assertEqual(self.store.delete_products([]),0)


class UiWiringStaticTests(unittest.TestCase):
    """Static checks because CI Linux image does not have PySide6."""
    def test_checkbox_and_two_compact_buttons_present_in_actual_ui_code(self):
        src=(Path(__file__).resolve().parents[1]/'app/window.py').read_text(encoding='utf-8')
        tree=ast.parse(src)
        funcs={node.name for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        for name in ('checkable_sku_item','compact_button','on_review_checkbox_changed',
                     'on_product_checkbox_changed','toggle_review_checks','on_bulk_delete_reviews',
                     'select_all_products','on_delete_products','clear_review_display'):
            self.assertIn(name,funcs)
        self.assertIn("compact_button('全选',self.toggle_review_checks)",src)
        self.assertIn("compact_button('删除',self.on_bulk_delete_reviews)",src)
        self.assertIn("checkable_sku_item(v,v in self._checked_review_skus)",src)
        self.assertIn("checkable_sku_item(p['sku'],p['sku'] in self._checked_product_skus)",src)
        self.assertIn('self.store.delete_drafts(skus)',src)
        self.assertIn('self.store.delete_products(victims)',src)
        self.assertIn('item.checkState()==Qt.CheckState.Checked',src)


if __name__=='__main__':unittest.main()
