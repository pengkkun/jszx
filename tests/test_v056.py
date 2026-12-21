"""v0.5.6 targeted tests: deterministic character budget and review layout contract."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from app.longtitle import merge, balance_long_title, validate_long_title
from app.copywriter import generate_listing
from app.llm import AIConfig
from test_v045 import MOBILE, EXT, ASSIGN, PRODUCT


class PrecisionTitleTests(TestCase):
    def test_199_chars_balanced_locally_in_two_edits_without_touching_slots(self):
        # Two removable punctuation joiners add six characters to a 193-char
        # compliant title, reproducing a 199-char initial result.
        ext=EXT.replace(' and Button',' - and Button').replace(' for Weekend',' - for Weekend').replace(' Daily Wear',' - Daily Wear')
        before=merge(MOBILE,ext)
        self.assertEqual(len(before),199)
        after,fixed_ext,log=balance_long_title(before,PRODUCT,ASSIGN,mobile_part=MOBILE,extension=ext)
        self.assertTrue(180<=len(after)<=195,(len(after),after))
        self.assertEqual(after[:len(MOBILE)],MOBILE)
        self.assertTrue(log)
        self.assertFalse([x for x in validate_long_title(PRODUCT,after,ASSIGN,mobile_part=MOBILE,extension=fixed_ext)
                          if x.startswith('错误：')])

    def test_repeated_gender_words_before_75_are_blocking(self):
        title='Quarter Zip Sweatshirt Women Womens Pullover '+('Very '+('Soft ' * 35))
        errs=validate_long_title(PRODUCT,title,ASSIGN)
        self.assertTrue(any('重复的人群词' in x for x in errs))

    def test_199_chars_do_not_need_an_extra_ai_edit_request_if_locally_fixable(self):
        ext=EXT.replace(' and Button',' - and Button').replace(' for Weekend',' - for Weekend').replace(' Daily Wear',' - Daily Wear')
        draft={'mobile_title':MOBILE,'extension':ext,'extension_groups':ASSIGN['extension_groups']}
        evidence={'locale':'en_GB','documented_attributes':{'pattern':'Floral'},
                  'verified_visual_observations':{'pattern':'Floral'},'visual_uncertainties':[]}
        selected={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral'}
        with patch('app.copywriter.collect_evidence',return_value=evidence), \
             patch('app.copywriter.select_terms',return_value=selected), \
             patch('app.copywriter._prompt_write',return_value=draft), \
             patch('app.copywriter._repair_length') as expensive, \
             patch('app.copywriter._quality_review',return_value={'pass':True,'problems':[],
                                                                   'unsupported_claims':[]}):
            result,_,assigned,issues=generate_listing(AIConfig(model='mock'),PRODUCT,[])
        self.assertTrue(180<=len(result)<=195)
        self.assertFalse([x for x in issues if x.startswith('错误：')])
        self.assertTrue(assigned['length_repair_log'])
        expensive.assert_not_called()

    def test_review_page_has_one_white_main_image_and_scrollable_layout(self):
        source=(Path(__file__).resolve().parents[1]/'app'/'window.py').read_text(encoding='utf-8')
        build=source.split('def build_reviews(self):',1)[1].split('def build_export(self):',1)[0]
        self.assertIn('QScrollArea()',build)
        self.assertIn("self.preview_labels.append(photo)",build)
        self.assertNotIn('for i in range(4)',build)
        self.assertIn("photo.setObjectName('reviewImage')",build)
        self.assertIn('background:#ffffff',source)

if __name__=='__main__':
    import unittest
    unittest.main()
