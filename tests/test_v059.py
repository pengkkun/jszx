"""Strict v0.5.9 evidence, keyword provenance and truthfulness regression tests."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from app.title_contract import observed_attribute_inventory, keyword_inventory, make_contract
from app.title_cycle import compile_cycle, canonical_extension, COPY_MODE_V059
from app.longtitle import validate_long_title
from app.copywriter import generate_listing_v059
from app.llm import AIConfig, AIError
from app.keywords import make_keyword
from test_v058 import FRONT, GROUPS, PRODUCT, SELECTION, EVIDENCE


def registry():
    return {'allowed_attributes':[{'phrase':g[k],'source':'图片可见特征','field':k}
                  for g in GROUPS for k in ('attribute1','attribute2')],
            'allowed_keywords':[{'phrase':g['keyword'],'kind':'core','source':['测试样例']} for g in GROUPS],
            'locale':'en_GB'}


class EvidenceSlotContractTests(unittest.TestCase):
    def assignment(self,r):
        contract=registry()
        return {**SELECTION,'copy_mode':COPY_MODE_V059,
                'mobile_title':r['mobile_title'],'extension':r['extension'],
                'extension_groups':r['extension_groups'],**contract}

    def test_visual_details_used_not_image_guessed_fabric_composition(self):
        e={'verified_visual_observations':{'neck':'Stand Collar','zip':'Upper Chest Zip',
             'cuffs':'Ribbed Cuffs','surface_texture':'Fine Ribbed Surface',
             'fabric_composition':'Polyester','color':'Pink'},
           'documented_attributes':{'material':'Cotton', 'size':'M'}}
        values={x['phrase'] for x in observed_attribute_inventory(e)}
        self.assertIn('Upper Chest Zip',values)
        self.assertIn('Stand Collar',values)
        self.assertIn('Fine Ribbed Surface',values)
        self.assertIn('Cotton',values)
        self.assertNotIn('Polyester',values)
        self.assertNotIn('Pink',values)
        self.assertNotIn('M',values)

    def test_keyword_must_really_exist_in_keyword_bank_not_generated_lifestyle_phrase(self):
        e={'locale':'en_GB','verified_visual_observations':{'cuffs':'Ribbed Cuffs'},
           'documented_attributes':{'sleeves':'Long Sleeves'}}
        rows=[make_keyword('Ribbed Top','词库：核心词'),
              make_keyword('Casual Daywear','词库：关键词'),
              make_keyword('Long Sleeve Top','词库：长尾词')]
        # Mark kinds explicitly as actual imported source classes.
        rows[0]['kind']='core';rows[1]['kind']='core';rows[2]['kind']='longtail'
        vals={x['phrase'] for x in keyword_inventory(PRODUCT,rows,e,{})}
        self.assertIn('Ribbed Top',vals)
        self.assertNotIn('Casual Daywear',vals)
        self.assertNotIn('Imaginary Trending Top',vals)

    def test_full_verified_cycle_can_compile_and_keep_180_to_195(self):
        bank=registry()
        r=compile_cycle(FRONT,GROUPS,allowed_attributes=bank['allowed_attributes'],
                        allowed_keywords=bank['allowed_keywords'])
        self.assertIsNotNone(r)
        self.assertEqual(len(r['title']),187)
        self.assertTrue(r['title'].endswith(r['extension_groups'][-1]['keyword']))
        issues=validate_long_title(PRODUCT,r['title'],self.assignment(r),
                     mobile_part=FRONT,extension=r['extension'])
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)

    def test_fake_keyword_cannot_appear_even_if_model_calls_it_keyword(self):
        bank=registry()
        bad=[dict(g) for g in GROUPS]
        bad[1]['keyword']='My Fake Relaxed Weekend Keyword'
        title=compile_cycle(FRONT,bad,allowed_attributes=bank['allowed_attributes'],
                            allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(title is None or 'My Fake' not in title['title'])

    def test_two_attributes_cannot_be_combined_in_one_slot(self):
        bank=registry()
        bad=[dict(g) for g in GROUPS]
        bad[0]['attribute1']='Long Sleeves Ribbed Cuffs'
        r=compile_cycle(FRONT,bad,allowed_attributes=bank['allowed_attributes'],
                        allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(r is None or 'Long Sleeves Ribbed Cuffs' not in r['title'])

    def test_repeated_front_attribute_rejected_regardless_of_keyword_slot(self):
        bank=registry()
        bad=[dict(g) for g in GROUPS]
        bad[0]['attribute1']='Quarter Zip'
        bank['allowed_attributes'].append({'phrase':'Quarter Zip','source':'图片可见特征'})
        r=compile_cycle(FRONT,bad,allowed_attributes=bank['allowed_attributes'],
                        allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(r is None or 'Quarter Zip Quarter Zip' not in r['title'])

    def test_parent_shared_colour_blocked_even_when_length_and_cycle_good(self):
        from test_v058 import SELECTION
        front=FRONT
        r=compile_cycle(front,GROUPS)
        a={**self.assignment(r),**SELECTION}
        p={**PRODUCT,'variant_count':4}
        issues=validate_long_title(p,r['title'],a,mobile_part=front,extension=r['extension'])
        self.assertTrue(any('子体的颜色' in x for x in issues),issues)

    def test_missing_provenance_always_rejects_persisted_approved_draft(self):
        r=compile_cycle(FRONT,GROUPS)
        a=self.assignment(r)
        del a['allowed_keywords']
        issues=validate_long_title(PRODUCT,r['title'],a,mobile_part=FRONT,extension=r['extension'])
        self.assertTrue(any('缺少商品证据' in x for x in issues),issues)

    def test_real_generator_uses_whitelist_not_free_prose(self):
        from app.copywriter import _prompt_cycle_v059
        response={'mobile_title':FRONT,'extension_groups':GROUPS,'uncertainties':[]}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE), \
             patch('app.copywriter.select_terms',return_value=SELECTION), \
             patch('app.title_contract.make_contract',return_value=registry()), \
             patch('app.copywriter._prompt_cycle_v059',return_value=response) as request, \
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v059(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(len(title),187)
        self.assertEqual(assigned['copy_mode'],COPY_MODE_V059)
        self.assertFalse(any(x.startswith('错误：') for x in issues))
        request.assert_called_once()

    def test_no_valid_groups_refuses_to_invent_filler(self):
        response={'mobile_title':FRONT,'extension_groups':GROUPS[:1]}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE), \
             patch('app.copywriter.select_terms',return_value=SELECTION), \
             patch('app.title_contract.make_contract',return_value=registry()), \
             patch('app.copywriter._prompt_cycle_v059',return_value=response) as request, \
             patch('app.copywriter._quality_review') as review:
            with self.assertRaises(AIError):
                generate_listing_v059(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(request.call_count,3)
        review.assert_not_called()

    def test_three_user_rejected_titles_all_fail_new_contract(self):
        titles=[
            'Quarter Zip Sweatshirt Women Pink Pullover with Pockets Long Sleeve Ribbed Cuffs and Hem Solid Everyday Layer for Casual Outings and Relaxed Weekends',
            'Quarter Zip Sweatshirt Women Brown Pullover with Pockets solid long sleeve top for casual everyday wear, soft-touch comfort for lounging or running errands, easy layering piece for transitional weather',
            'Ribbed Sweatshirt Women Black Long Sleeve Top Collared Henley Neckline Button Placket Rolled Cuffs Curved Hem Relaxed Fit Pullover for Casual Everyday Layering and Easy Weekend Outfits',
        ]
        self.assertEqual([len(x) for x in titles],[149,201,184])
        for title in titles:
            broken={**SELECTION,'copy_mode':COPY_MODE_V059,
                    'mobile_title':title[:55],'extension':title[56:],
                    'extension_groups':[],**registry()}
            issues=validate_long_title({**PRODUCT,'variant_count':3},title,broken)
            self.assertTrue(any(x.startswith('错误：') for x in issues),title)

    def test_local_fallback_still_only_chooses_exact_approved_slot_entries(self):
        from app.title_cycle import candidate_groups_from_banks
        bank=registry()
        fallback=candidate_groups_from_banks(FRONT,bank['allowed_attributes'],
                                              bank['allowed_keywords'])
        self.assertGreaterEqual(len(fallback),2)
        self.assertLessEqual(len(fallback),15)
        a={x['phrase'] for x in bank['allowed_attributes']}
        k={x['phrase'] for x in bank['allowed_keywords']}
        for g in fallback:
            self.assertIn(g['attribute1'],a)
            self.assertIn(g['attribute2'],a)
            self.assertIn(g['keyword'],k)

    def test_review_panel_does_not_dump_every_child_sku(self):
        text=Path(__file__).parents[1].joinpath('app/window.py').read_text()
        self.assertNotIn("texts.append('主体及变体：'",text)

if __name__=='__main__':unittest.main()
