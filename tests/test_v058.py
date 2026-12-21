"""v0.5.8 seller-cycle hard contract regression tests."""
import unittest
from unittest.mock import patch
from app.title_cycle import COPY_MODE, compile_cycle, canonical_extension, validate_cycle, category_locale
from app.longtitle import validate_long_title
from app.category_scope import scope_product, pick_category
from app.copywriter import generate_listing_v058
from app.llm import AIConfig, AIError

FRONT='Quarter Zip Sweatshirt Women Pink Pullover with Pockets'
GROUPS=[
 {'attribute1':'Long Sleeves','attribute2':'Ribbed Cuffs','keyword':'Casual Daywear'},
 {'attribute1':'Straight Hem','attribute2':'Soft Touch','keyword':'Relaxed Weekend Styling'},
 {'attribute1':'Stand Collar','attribute2':'Easy Care','keyword':'Outdoor Activities'},
 {'attribute1':'Lightweight Feel','attribute2':'Loose Fit','keyword':'Daily Leisure Outfits'},
 {'attribute1':'Simple Design','attribute2':'Comfortable Shape','keyword':'Travel Essentials'},
 {'attribute1':'Neat Finish','attribute2':'Breathable Texture','keyword':'Home Lounge Essentials'},
]
PRODUCT={'sku':'P01','name':'Original Bad Product Name','category':'Sweatshirts',
         'images':['https://example.invalid/image.jpg'],'attributes':{'site_locale':'en_GB','neck':'stand'}}
SELECTION={'title_longtails':[{'phrase':'Quarter Zip Sweatshirt Women'},
                              {'phrase':'Pink Pullover with Pockets'}],
           'hero_feature':'Pocket', 'extension_keywords':[],
           'extension_attributes':[],'uncertainties':[]}
EVIDENCE={'locale':'en_GB','product_type':'Sweatshirts',
          'verified_visual_observations':{'neck':'Stand Collar','pocket':'Kangaroo'},
          'documented_attributes':{'zip':'Quarter Zip','pattern':'Solid'},
          'visual_uncertainties':[]}

class SellerCycleTests(unittest.TestCase):
    def make_assignment(self,result):
        return {**SELECTION,'copy_mode':COPY_MODE,
                'extension_groups':result['extension_groups'],
                'mobile_title':result['mobile_title'],
                'extension':result['extension']}

    def test_149_char_short_draft_recompiled_to_valid_keyword_ending(self):
        short=FRONT+' '+canonical_extension(GROUPS[:2])
        self.assertLess(len(short),180)
        r=compile_cycle(FRONT,GROUPS)
        self.assertIsNotNone(r)
        self.assertEqual(len(r['title']),187)
        self.assertLess(len(r['mobile_title']),65)  # former front minimum removed
        self.assertTrue(r['title'].endswith(r['extension_groups'][-1]['keyword']))
        self.assertEqual(r['extension'],canonical_extension(r['extension_groups']))
        errors=validate_long_title(PRODUCT,r['title'],self.make_assignment(r),
                                    mobile_part=FRONT,extension=r['extension'])
        self.assertFalse([e for e in errors if e.startswith('错误：')],errors)

    def test_reject_additional_freeform_words_and_keyword_not_at_end(self):
        r=compile_cycle(FRONT,GROUPS)
        a=self.make_assignment(r)
        t=r['title']+' for walking'
        issues=validate_long_title(PRODUCT,t,a,mobile_part=FRONT,extension=r['extension']+' for walking')
        self.assertTrue(any('严格按' in e or '必须以' in e for e in issues),issues)
        self.assertTrue(validate_cycle(FRONT,r['extension']+' filler',r['extension_groups']))

    def test_reject_reused_attribute_behind_first_75(self):
        bad=list(GROUPS)
        bad[2]={'attribute1':'Quarter Detail','attribute2':'Easy Care','keyword':'Outdoor Activities'}
        result=compile_cycle(FRONT,bad)
        self.assertIsNotNone(result)
        self.assertFalse(any('quarter' in r['extension'].lower() for r in [result]))
        self.assertTrue(any('复用' in e for e in validate_cycle(FRONT,
            canonical_extension([bad[2],GROUPS[0]]),[bad[2],GROUPS[0]])))

    def test_not_enough_factual_groups_fails_without_padding(self):
        self.assertIsNone(compile_cycle(FRONT,GROUPS[:2]))
        self.assertIsNone(compile_cycle(FRONT,GROUPS, min_chars=300,max_chars=310))

    def test_end_slot_keyword_not_arbitrary_context(self):
        r=compile_cycle(FRONT,GROUPS)
        self.assertEqual(r['title'].split()[-1],r['extension_groups'][-1]['keyword'].split()[-1])

    def test_batch_category_locks_language_and_bank(self):
        rows=[]
        for category in ('UK女卫衣','DE女毛衣'):
            for n in range(3):
                rows.append({'phrase':f'Long precise phrase {n} {category}', 'kind':'longtail',
                             'placements':[{'category':category,'major':'longtail','subcategory':'精准长尾'}]})
        uk,ukrows=scope_product(PRODUCT,rows,['UK女卫衣'])
        self.assertEqual(uk['attributes']['site_locale'],'en_GB')
        self.assertEqual(len(ukrows),3)
        de,derows=scope_product(PRODUCT,rows,['DE女毛衣'])
        self.assertEqual(de['attributes']['site_locale'],'de_DE')
        self.assertEqual(len(derows),3)
        self.assertTrue(all(p['placements'][0]['category']=='DE女毛衣' for p in derows))
        self.assertEqual(category_locale('US女卫衣'),'en_US')
        with self.assertRaises(ValueError):pick_category({**PRODUCT,'category':'Novelty Radios','attributes':{'site_locale':'en_US'}},['UK女卫衣','DE女毛衣'])

    def test_one_click_can_succeed_in_one_model_generation_when_candidates_valid(self):
        response={'mobile_title':FRONT,'extension_groups':GROUPS,'uncertainties':[]}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE), \
             patch('app.copywriter.select_terms',return_value=SELECTION), \
             patch('app.copywriter._prompt_cycle_v058',return_value=response) as model, \
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}) as review:
            title,_,assigned,issues=generate_listing_v058(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(len(title),187)
        self.assertEqual(assigned['copy_mode'],COPY_MODE)
        self.assertFalse([x for x in issues if x.startswith('错误：')])
        model.assert_called_once();review.assert_called_once()

    def test_insufficient_slots_never_approved_even_if_api_claims_success(self):
        response={'mobile_title':FRONT,'extension_groups':GROUPS[:2]}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE), \
             patch('app.copywriter.select_terms',return_value=SELECTION), \
             patch('app.copywriter._prompt_cycle_v058',return_value=response) as model, \
             patch('app.copywriter._quality_review') as review:
            with self.assertRaises(AIError):
                generate_listing_v058(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(model.call_count,4)
        review.assert_not_called()

if __name__=='__main__':unittest.main()
