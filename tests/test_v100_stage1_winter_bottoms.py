import unittest
from pathlib import Path
from app.keyword_phrase_derivation_v100 import derive_keyword_phrase as derive
from app.category_assignment_v100 import evaluate_selected_category
from app.category_profiles_v088 import load_profile,validate_profile,CategoryProfileError
from app.winter_bottoms_sources_v100 import read_keyword_references,combine_references,read_parent_listing

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'/'uk_winter_bottoms'/'sources'

class DerivationTests(unittest.TestCase):
    def test_strip_unverified_colour_and_size_keep_lining_and_pockets(self):
        r=derive('Black Size 12 Fleece Lined Leggings With Pockets',target_kind='leggings',
           verified_features=('fleece lined','pockets'),variant_shared=True, source_ref='new:sheet!B4')
        self.assertTrue(r['usable']);self.assertEqual(r['derived'],'Fleece Lined Leggings With Pockets')
        self.assertEqual({x['dimension'] for x in r['deleted']},{'colour','size'})
        self.assertEqual(r['source_ref'],'new:sheet!B4');self.assertTrue(r['audit_sha256'])
    def test_unverified_any_other_property_can_be_removed(self):
        r=derive('Red Waterproof Christmas High Waisted Leggings',target_kind='leggings',
          verified_features=('high waist',))
        self.assertTrue(r['usable']);self.assertEqual(r['derived'],'High Waisted Leggings')
        self.assertEqual({x['feature'] for x in r['deleted']},{'red','waterproof','christmas'})
    def test_verified_feature_kept_not_seller_title(self):
        r=derive('High Waisted Leggings With Pockets',target_kind='leggings',
           verified_features=('high waist',))
        self.assertTrue(r['usable']);self.assertEqual(r['derived'],'High Waisted Leggings')
    def test_parent_colour_requires_consensus(self):
        r=derive('Black Leggings',target_kind='leggings',verified_colours=('black',),variant_shared=True)
        self.assertEqual(r['derived'],'Leggings')
        r=derive('Black Leggings',target_kind='leggings',verified_colours=('black',),variant_shared=True,variant_consensus=True)
        self.assertEqual(r['derived'],'Black Leggings')
    def test_tights_not_convertible_to_leggings(self):
        r=derive('Black Fleece Tights for Women',target_kind='leggings')
        self.assertFalse(r['usable']);self.assertIn('商品类别词冲突',r['issues'][0])
    def test_leggings_not_convertible_to_tights(self):
        self.assertFalse(derive('Winter Leggings',target_kind='tights')['usable'])
    def test_negative_phrase_never_inverted(self):
        self.assertFalse(derive('Not Fleece Lined Leggings',target_kind='leggings')['usable'])
    def test_category_word_not_explicitly_deletable(self):
        r=derive('Tights For Women',target_kind='tights',explicit_unverified=('tights',))
        self.assertFalse(r['usable'])
    def test_genuine_two_piece_not_misread_as_pack(self):
        r=derive('Two Piece Women Leggings',target_kind='leggings')
        self.assertNotIn('pack_count',{x['dimension'] for x in r['deleted']})
        r=derive('2 Piece Women Leggings',target_kind='leggings')
        self.assertNotIn('pack_count',{x['dimension'] for x in r['deleted']})
    def test_pack_must_have_supplier_evidence(self):
        r=derive('Women Leggings 3 Pack Black',target_kind='leggings')
        self.assertTrue(r['usable']);self.assertEqual(r['derived'],'Women Leggings')
        self.assertIn('pack_count',{x['dimension'] for x in r['deleted']})
    def test_custom_descriptor_reviewed(self):
        r=derive('With Thumb Hole Leggings',target_kind='leggings',explicit_unverified=('Thumb Hole',))
        self.assertEqual(r['derived'],'Leggings')
        # A grammatically poor result is NOT auto-authorized to publish.
        self.assertEqual(r['status'],'derived')

class CategoryTests(unittest.TestCase):
    def test_user_selected_category_accepted_with_broad_visual_label(self):
        r=evaluate_selected_category('uk_womens_pyjamas',user_selected=True,visual_labels=('loungewear',))
        self.assertFalse(r['manual_review']);self.assertEqual(r['classification'],'user_declared')
    def test_conflicting_visual_category_goes_to_manual(self):
        r=evaluate_selected_category('uk_womens_tights',user_selected=True,high_confidence_conflicts=('leggings',))
        self.assertTrue(r['manual_review'])
    def test_phase_two_profiles_are_now_ready(self):
        for category in ['uk_womens_thermal_trousers','uk_womens_leggings','uk_womens_tights']:
            p=load_profile(category)
            self.assertEqual(p['status'],'ready');self.assertFalse(validate_profile(p))
            self.assertEqual(load_profile(category,require_ready=True)['status'],'ready')

class SourceAuditTests(unittest.TestCase):
    def test_real_book_parent_mapping(self):
        p=read_parent_listing(DATA/'hn20%保暖裤上架表11.10.xlsm')
        self.assertEqual(len(p),42);self.assertEqual(sum(x['n_skus'] for x in p),1415)
        self.assertEqual(len({x['parent_sku'] for x in p}),42)
        self.assertTrue(all(x['title'] and x['first_image_url'] for x in p))
    def test_sources_dedup_and_tags(self):
        a,_=read_keyword_references(DATA/'UK女士保暖裤词表11.3.xlsx',period='new')
        b,_=read_keyword_references(DATA/'旧8.14女士保暖裤词表uk.xlsx',period='old')
        merged,stats=combine_references(a,b)
        self.assertGreater(len(merged),1500)
        self.assertIn('tights',stats['category_tags'])
        self.assertTrue(all(x['sources'] and x['status']=='reference_only_until_product_match' for x in merged))

if __name__=='__main__':unittest.main()
