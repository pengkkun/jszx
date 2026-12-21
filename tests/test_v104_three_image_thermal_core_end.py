"""v0.10.4 focused offline tests; never call the user's actual visual API."""
import json
import random
import unittest
from unittest.mock import patch
from app.image_transport_v121 import prepare_images_for_vision
from app.families import common_facts
from app.winter_image_policy_v104 import winter_three_images
from app.winter_bottoms_v101 import (
    VERSION, generate_winter_listing, validate_winter_title,
    _candidate_claims_valid, _evidence_summary, _verified, compose_from_bank)
from app.keyword_phrase_derivation_v100 import derive_keyword_phrase
from app.llm import AIError
from tests.test_v103_visual_signatures import BASIC_BANK, CHECKED
from app.keyword_library_v102 import WINTER_CATEGORY


def product_three():
    return {'images':['https://example.org/p1.jpg','https://example.org/p2.jpg',
                      'https://example.org/p3.jpg'],
            'attributes':{},'source_title_hints':['Plaid Womens Winter Trousers']}

class ThreeImageThermalCoreEndTests(unittest.TestCase):
    def test_single_parent_variant_three_from_same_sku(self):
        members=[{'sku':'parent','images':[]},{'sku':'child-A','images':[
            'https://example.org/1.jpg','https://example.org/2.jpg',
            'https://example.org/2.jpg','https://example.org/3.jpg','https://example.org/4.jpg']},
            {'sku':'child-B','images':['https://example.org/different-colour.jpg']}]
        base=common_facts(members,'parent')
        self.assertEqual(len(base['images']),1,'Shared logic must remain single-photo')
        selection=winter_three_images(members,base['image_representative_sku'])
        self.assertEqual(selection['representative_sku'],'child-A')
        self.assertEqual(selection['images'],[
            'https://example.org/1.jpg','https://example.org/2.jpg','https://example.org/3.jpg'])
        self.assertFalse(selection['other_variant_images_mixed'])

    def test_legacy_specific_category_keeps_single_photo_policy(self):
        capture=[]
        def mock_chat(config,messages,**kwargs):
            capture.extend(part for m in messages for part in (m.get('content') or [])
                           if isinstance(part,dict) and part.get('type')=='image_url')
            return json.dumps(CHECKED)
        with patch('app.winter_bottoms_v101.chat',side_effect=mock_chat), patch(
                'app.image_transport_v121.image_bytes',return_value=b'VALID_IMAGE_BYTES'):
            _,assigned,_=generate_winter_listing(
                type('C',(),{'vision_model':'vision','model':'main'})(),
                product_three(),BASIC_BANK,'UK女士保暖长裤',rng=random.Random(2))
        self.assertEqual(len(capture),1)
        self.assertEqual(assigned['inspection_image_count'],1)
        self.assertFalse(assigned['thermal_category_bound'])

    def test_winter_one_or_two_valid_photos_continue_without_padding(self):
        p={'images':['https://example.org/a.jpg','https://example.org/b.jpg'],'attributes':{}}
        def reply(config,messages,**kwargs):return json.dumps(CHECKED)
        with patch('app.winter_bottoms_v101.chat',side_effect=reply), patch(
                'app.image_transport_v121.image_bytes',return_value=b'IMG'):
            title,assigned,issues=generate_winter_listing(
                type('C',(),{'vision_model':'vision','model':'main'})(),p,
                BASIC_BANK,WINTER_CATEGORY,rng=random.Random(7))
        self.assertEqual(assigned['inspection_image_count'],2)
        self.assertEqual(assigned['inspection_target_count'],3)
        self.assertFalse(assigned['vision_injected_for_offline_testing'])

    def test_three_images_are_actually_sent_with_detail_high_for_two_views(self):
        captured=[]
        def mock_chat(config,messages,**kwargs):
            image_parts=[part for m in messages for part in (m.get('content') or [])
                         if isinstance(part,dict) and part.get('type')=='image_url']
            captured.extend(image_parts)
            return json.dumps(CHECKED)
        with patch('app.winter_bottoms_v101.chat',side_effect=mock_chat), patch(
                'app.image_transport_v121.image_bytes',return_value=b'VALID_IMAGE_BYTES'):
            title,assigned,issues=generate_winter_listing(
                type('C',(),{'vision_model':'vision','model':'main'})(),
                product_three(),BASIC_BANK,WINTER_CATEGORY,rng=random.Random(7))
        self.assertEqual(len(captured),3)
        self.assertEqual([x['image_url']['detail'] for x in captured],['low','high','high'])
        self.assertEqual(assigned['inspection_image_count'],3)
        self.assertTrue(assigned['thermal_category_bound'])
        self.assertFalse(assigned['vision_injected_for_offline_testing'])
        self.assertEqual(issues,[],(title,issues))
        self.assertTrue(180<=len(title)<=195)
        self.assertTrue(title.casefold().endswith(assigned['selected_composition']['cores'][-1]['phrase'].casefold()))
        self.assertEqual(validate_winter_title(title,assigned),[])

    def test_thermal_category_allows_warm_winter_thermal_without_photographic_proof(self):
        p={'images':['https://example.org/p1.jpg'],'attributes':{}}
        _,diag=compose_from_bank(BASIC_BANK,'UK女士保暖长裤',CHECKED,p,
                                 rng=random.Random(2),thermal_category=True)
        self.assertTrue(any(x['feature']=='thermal' for x in
                            (diag.get('selected') or {}).get('verified_attributes',[])))
        self.assertTrue(_candidate_claims_valid('Womens Winter Trousers','UK女士保暖长裤',[],{'thermal'},{}))
        self.assertTrue(_candidate_claims_valid('Womens Thermal Pants','UK女士保暖长裤',[],{'thermal'},{}))
        self.assertTrue(_candidate_claims_valid('Womens Warm Trousers','UK女士保暖长裤',[],{'thermal'},{}))
        self.assertFalse(_candidate_claims_valid('Womens Fleece Lined Trousers','UK女士保暖长裤',[],{'thermal'},{}))
        self.assertFalse(_candidate_claims_valid('Womens Ultra Warm Thick Trousers','UK女士保暖长裤',[],{'thermal'},{}))
        derived=derive_keyword_phrase('Black Warm Winter Trousers for Women',
                   source_ref='wordbank.xlsx!C8',target_kind='thermal_trousers',
                   verified_features=('thermal','warm','winter'),variant_shared=True)
        self.assertTrue(derived['usable'],derived)
        self.assertIn('Warm Winter',derived['derived'])
        self.assertNotIn('Black',derived['derived'])

    def test_no_post_core_added_descriptors_can_be_approved(self):
        title,assigned,issues=generate_winter_listing(None,
            {'images':['https://example.org/p1.jpg'],'attributes':{}},
            BASIC_BANK,'UK女士保暖长裤',vision_facts=CHECKED,rng=random.Random(7))
        self.assertEqual(issues,[],issues)
        last_core=assigned['selected_composition']['cores'][-1]['phrase']
        self.assertTrue(title.casefold().endswith(last_core.casefold()))
        tampered=title+' Warm'
        self.assertTrue(any('核心商品词结尾' in x for x in validate_winter_title(tampered,assigned)))

if __name__=='__main__':unittest.main()
