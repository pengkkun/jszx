"""v0.5.7: strict no-root-reuse and first-result quality gate tests."""
import unittest
from unittest.mock import patch
from app.longtitle import (merge, validate_long_title, repeated_mobile_roots,
                           repeated_extension_roots, repeated_roots)
from app.copywriter import generate_listing, _prompt_write, _prepare_keyword_budget
from app.llm import AIConfig
from test_v045 import MOBILE, EXT, ASSIGN, PRODUCT, TITLE


class StrictFirstPassTests(unittest.TestCase):
    def test_previous_mobile_quarter_zip_cannot_reappear_in_extension(self):
        front='Womens Quarter Zip Sweatshirt Stand Collar Front Kangaroo Pocket Detail'
        ext='Ribbed Cuffs Straight Hem Lightweight Layers and Button Free Front Easy Fit Quarter Zip Top for Weekend Errands Daily Wear'
        changed={**ASSIGN,'title_longtails':[
            {'phrase':'Womens Quarter Zip Sweatshirt'},
            {'phrase':'Stand Collar Front Kangaroo Pocket'}],
            'hero_feature':'Stand Collar',
            'extension_groups':[
                {'attribute1':'Ribbed Cuffs','attribute2':'Straight Hem','keyword':'Lightweight Layers'},
                {'attribute1':'Button Free Front','attribute2':'Easy Fit','keyword':'Quarter Zip Top'}]}
        title=merge(front,ext)
        errors=validate_long_title(PRODUCT,title,changed,mobile_part=front,extension=ext)
        self.assertTrue(any('禁止复用词根' in x and 'quarter' in x and 'zip' in x for x in errors),errors)

    def test_sleeved_and_sleeve_morphology_are_the_same_root(self):
        self.assertEqual(repeated_roots('Womens Long Sleeve T Shirt Ruffled Hem Long-Sleeved Lightweight Layers',
            mobile_part='Womens Long Sleeve T Shirt Ruffled Hem',
            extension='Long-Sleeved Lightweight Layers'),{'long','sleeve'})

    def test_repetition_in_non_keyword_attribute_still_fails(self):
        extension=EXT.replace('Straight Hem','Floral Hem')
        issue=validate_long_title(PRODUCT,merge(MOBILE,extension),ASSIGN,
                                  mobile_part=MOBILE,extension=extension)
        self.assertTrue(any('禁止复用词根' in x and 'floral' in x for x in issue),issue)

    def test_front_repeats_are_blocking_even_if_not_adjacent(self):
        self.assertIn('sweatshirt',repeated_mobile_roots('Womens Sweatshirt Stand Collar Pullover Sweatshirts'))
        self.assertIn('woman',repeated_mobile_roots('Womens Quarter Zip Pullover for Women'))

    def test_extension_repetition_between_attributes_or_prose_rejected(self):
        extension=EXT.replace('Daily Wear','Casual Wear')
        self.assertIn('casual',repeated_extension_roots(extension))
        problems=validate_long_title(PRODUCT,merge(MOBILE,extension),ASSIGN,
                                     mobile_part=MOBILE,extension=extension)
        self.assertTrue(any('后段内部' in x and 'casual' in x for x in problems),problems)

    def test_length_above_195_always_blocks(self):
        title=TITLE+' Extra Words'
        self.assertTrue(any('必须 180–195' in x for x in validate_long_title(PRODUCT,title,ASSIGN)))
        self.assertFalse(any(x.startswith('错误：') for x in validate_long_title(
            PRODUCT,TITLE,ASSIGN,mobile_part=MOBILE,extension=EXT)))

    def test_prompt_prevents_reuse_before_model_is_called(self):
        evidence={'locale':'en_GB','product_type':'Sweatshirt','verified_visual_observations':{'pattern':'Floral'},
                  'documented_attributes':{'pattern':'Floral'},'visual_uncertainties':[]}
        picked={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral',
                'extension_keywords':['Womens Sweatshirt','Weekend Outfits'],
                'extension_attributes':['Floral Print','Ribbed Cuffs','Weekend Outfits']}
        prepared=_prepare_keyword_budget(picked,'en_GB')
        self.assertIn('sweatshirt',prepared['forbidden_extension_roots'])
        self.assertNotIn('Womens Sweatshirt',prepared['safe_extension_keywords'])
        self.assertNotIn('Floral Print',prepared['safe_extension_attributes'])
        with patch('app.copywriter._json_call',return_value={}) as call:
            _prompt_write(AIConfig(model='mock'),evidence,picked,[],None,[],[])
            role=call.call_args.args[1];payload=call.call_args.args[2]
            self.assertIn('NO REUSE AT ALL',role)
            self.assertIn('sweatshirt',payload['chosen']['forbidden_extension_roots'])
            self.assertEqual(payload['length']['complete_title'],[180,195])

    def test_one_generation_action_performs_focused_repair_then_review(self):
        evidence={'locale':'en_GB','product_type':'Sweatshirt','verified_visual_observations':{'pattern':'Floral'},
                  'documented_attributes':{'pattern':'Floral'},'visual_uncertainties':[]}
        chosen={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral',
                'extension_keywords':[],'extension_attributes':[],'uncertainties':[]}
        bad_extension=EXT.replace('Straight Hem','Floral Hem')
        bad_groups=[dict(g) for g in ASSIGN['extension_groups']]
        bad_groups[0]['attribute2']='Floral Hem'
        bad={'mobile_title':MOBILE,'extension':bad_extension,'extension_groups':bad_groups}
        good={'mobile_title':MOBILE,'extension':EXT,'extension_groups':ASSIGN['extension_groups']}
        with patch('app.copywriter.collect_evidence',return_value=evidence), \
             patch('app.copywriter.select_terms',return_value=chosen), \
             patch('app.copywriter._prompt_write',return_value=bad) as write, \
             patch('app.copywriter._repair_repetition',return_value=good) as repair, \
             patch('app.copywriter._quality_review',return_value={'pass':True,'problems':[],'unsupported_claims':[]}) as review:
            title,bullet,assigned,issues=generate_listing(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(title,TITLE)
        self.assertFalse([x for x in issues if x.startswith('错误：')],issues)
        self.assertEqual(write.call_count,1)
        self.assertEqual(repair.call_count,1)
        self.assertEqual(review.call_count,1)

    def test_clean_first_response_needs_no_repair(self):
        evidence={'locale':'en_GB','product_type':'Sweatshirt','verified_visual_observations':{'pattern':'Floral'},
                  'documented_attributes':{'pattern':'Floral'},'visual_uncertainties':[]}
        chosen={'title_longtails':ASSIGN['title_longtails'],'hero_feature':'Floral',
                'extension_keywords':[],'extension_attributes':[],'uncertainties':[]}
        good={'mobile_title':MOBILE,'extension':EXT,'extension_groups':ASSIGN['extension_groups']}
        with patch('app.copywriter.collect_evidence',return_value=evidence), \
             patch('app.copywriter.select_terms',return_value=chosen), \
             patch('app.copywriter._prompt_write',return_value=good) as write, \
             patch('app.copywriter._repair_repetition') as repair, \
             patch('app.copywriter._quality_review',return_value={'pass':True,'problems':[],'unsupported_claims':[]}) as review:
            title,_,_,issues=generate_listing(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(title,TITLE)
        self.assertFalse([x for x in issues if x.startswith('错误：')])
        write.assert_called_once();repair.assert_not_called();review.assert_called_once()

if __name__=='__main__':unittest.main()
