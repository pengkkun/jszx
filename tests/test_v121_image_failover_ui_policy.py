"""v121 no-live-API test: same-SKU failover, partial vision, bounded thumbnails."""
import base64
import io
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from app.image_transport_v121 import prepare_images_for_vision,read_small_previews,image_bytes,_compact_image
from app.families import common_facts
from app.winter_image_policy_v104 import winter_three_images
from app.winter_bottoms_v101 import generate_winter_listing,validate_winter_title
from app.attribute_priority_v120 import fleece_lining_proof
from tests.test_v103_visual_signatures import CHECKED,BASIC_BANK
from app.keyword_library_v102 import WINTER_CATEGORY


def image_file(path):
    Image.new('RGB',(1200,800),'navy').save(path,format='JPEG')

class ImagePolicyV121(unittest.TestCase):
    def test_thumbnail_is_downsampled_before_ui(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'huge.jpg';image_file(path)
            small=image_bytes(str(path),thumbnail=True)
            with Image.open(io.BytesIO(small)) as im:
                self.assertLessEqual(im.width,240);self.assertLessEqual(im.height,180)
            self.assertLess(len(small),100_000)

    def test_fallback_skips_bad_image_and_fills_three(self):
        with tempfile.TemporaryDirectory() as temp:
            good=[str(Path(temp)/f'{i}.jpg') for i in range(3)]
            for path in good:image_file(path)
            urls=['/missing.jpg',good[0],good[1],good[2]]
            parts,used,failed=prepare_images_for_vision(urls,target=3)
            self.assertEqual(used,good)
            self.assertEqual(len(parts),3)
            self.assertEqual(len(failed),1)
            self.assertTrue(all(x['image_url']['url'].startswith('data:image/jpeg;base64,') for x in parts))

    def test_only_one_surviving_image_still_sent(self):
        with tempfile.TemporaryDirectory() as temp:
            photo=str(Path(temp)/'photo.jpg');image_file(photo)
            parts,used,failed=prepare_images_for_vision(['missing.png',photo,'broken.png'],target=3)
            self.assertEqual(len(parts),1)
            self.assertEqual(used,[photo]);self.assertEqual(len(failed),2)
            captures=[]
            def mock_chat(cfg,messages,**kwargs):
                captures.extend(x for m in messages for x in (m.get('content') or [])
                                if isinstance(x,dict) and x.get('type')=='image_url')
                return json.dumps(CHECKED)
            with patch('app.winter_bottoms_v101.chat',side_effect=mock_chat):
                title,assigned,issues=generate_winter_listing(
                    type('C',(),{'vision_model':'test','model':'test'})(),
                    {'images':['missing.png',photo,'broken.png'],'attributes':{}},
                    BASIC_BANK,WINTER_CATEGORY,rng=random.Random(7))
            self.assertEqual(len(captures),1)
            self.assertEqual(assigned['inspection_image_count'],1)
            self.assertEqual(assigned['inspection_target_count'],3)
            self.assertEqual(len(assigned['inspection_failed_links']),2)

    def test_never_mix_variant_images(self):
        members=[{'sku':'parent','images':[]},
                 {'sku':'red','images':['red1','red2','red3','red4']},
                 {'sku':'blue','images':['blue1','blue2','blue3','blue4']}]
        group=common_facts(members,'parent')
        sel=winter_three_images(members,group['image_representative_sku'])
        self.assertEqual(sel['images'],['red1','red2','red3'])
        self.assertEqual(sel['candidate_urls'],['red1','red2','red3','red4'])
        self.assertFalse(sel['other_variant_images_mixed'])

    def test_plush_real_inner_lining_is_fleece_wording_but_outer_only_not(self):
        facts={'inner_lining_visible':{'confidence':'high','value':'white fluffy inner lining visible',
                                      'evidence':'Photo 2 shows actual inner cuff turned out, fluffy pile visible'}}
        self.assertIsNotNone(fleece_lining_proof(facts))
        self.assertIsNone(fleece_lining_proof({'surface_texture':facts['inner_lining_visible']}))
        self.assertIsNone(fleece_lining_proof({}))

    def test_three_submitted_with_one_failed_only_two_real_images(self):
        with tempfile.TemporaryDirectory() as temp:
            first=str(Path(temp)/'a.jpg');third=str(Path(temp)/'c.jpg')
            image_file(first);image_file(third)
            actual=[]
            def mock_chat(cfg,messages,**kwargs):
                actual.extend(x for m in messages for x in m.get('content',[])
                              if isinstance(x,dict) and x.get('type')=='image_url')
                return json.dumps(CHECKED)
            with patch('app.winter_bottoms_v101.chat',side_effect=mock_chat):
                _,assigned,_=generate_winter_listing(type('C',(),{'vision_model':'test','model':'test'})(),
                    {'images':[first,'broken.jpg',third],'attributes':{}},
                    BASIC_BANK,WINTER_CATEGORY,rng=random.Random(7))
            self.assertEqual(len(actual),2)
            self.assertEqual(assigned['inspection_image_count'],2)
            self.assertEqual(assigned['inspection_image_urls'],[first,third])
            self.assertEqual(len(assigned['inspection_failed_links']),1)

    def test_same_variant_many_views_beats_single_photo_parent(self):
        members=[{'sku':'parent','images':['parent.jpg']},
                 {'sku':'child-A','images':['child1','child2','child3']},
                 {'sku':'child-B','images':['other1','other2']}]
        sel=winter_three_images(members,'parent')
        self.assertEqual(sel['representative_sku'],'child-A')
        self.assertEqual(sel['images'],['child1','child2','child3'])

    def test_generic_single_image_fallback(self):
        from app.llm import recognize_images
        with tempfile.TemporaryDirectory() as temp:
            good=str(Path(temp)/'good.jpg');image_file(good)
            observed=[]
            def mock_chat(cfg,messages,**kwargs):
                observed.extend(x for m in messages for x in m.get('content',[])
                                if isinstance(x,dict) and x.get('type')=='image_url')
                return json.dumps({'name':'trousers','attributes':{},'detail_evidence':[]})
            with patch('app.llm.chat',side_effect=mock_chat):
                result=recognize_images(type('C',(),{'demo':False,'vision_model':'test','model':'test'})(),
                    {'images':['notfound.png'],'image_candidates':['notfound.png',good]})
            self.assertEqual(len(observed),1)
            self.assertTrue(observed[0]['image_url']['url'].startswith('data:image/jpeg;base64,'))
            self.assertEqual(result['name'],'trousers')

    def test_empty_urls_fail_without_calling_model(self):
        with patch('app.winter_bottoms_v101.chat') as call:
            with self.assertRaisesRegex(Exception,'图片下载/送检准备均失败'):
                generate_winter_listing(type('C',(),{'vision_model':'test','model':'test'})(),
                    {'images':['/no/such/file.jpg'],'attributes':{}},BASIC_BANK,WINTER_CATEGORY)
            call.assert_not_called()

if __name__=='__main__':unittest.main()
