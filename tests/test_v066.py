"""Tests for the v0.6.6 stage budget / collision / exact-bank completion."""
import unittest
from unittest.mock import patch
from app.ai_title_v065 import (
    _source_budget, _bank_only_verified_attributes, _candidate_from_response,
    _augment_from_verified_bank, generate_listing_v065, TitleDraftError,
)
from app.keywords import make_keyword
from app.llm import AIConfig


def kw(text, kind):
    r = make_keyword(text, 'verified_bank'); r['kind'] = kind
    return r


class V066BudgetAndRepairTests(unittest.TestCase):
    BAD_TAILS = ['womens zip sweatshirt', 'long sleeve pullover top']
    ATTRS = ['Ribbed cuffs', 'Curved hem', 'Side pockets',
             'Flat shoulder seam', 'Textured front panel',
             'Contrast decorative stitching', 'Smooth back finish',
             'Raised fabric pattern', 'Relaxed silhouette', 'Wide waistband']
    CORES = ['Activewear', 'Outdoorwear', 'Clothing', 'Sportswear', 'Fashionwear']

    def evidence(self):
        return {'locale': 'en_GB',
                'verified_visual_observations': {'details': ' '.join(self.ATTRS)},
                'documented_attributes': {}}

    def selection(self):
        return {'title_longtails': [{'phrase': x, 'sources':['kw']} for x in self.BAD_TAILS],
                'hero_feature': '', 'uncertainties': []}

    def product(self):
        return {'sku':'STYLE', 'category':'Sweatshirt', 'images':['mock.jpg'],
                'attributes':{'site_locale':'en_GB'}, 'member_skus':['STYLE']}

    def test_core_collision_before_writing(self):
        bank = [kw('Sweatshirt','core'), kw('Top','core')]
        budget = _source_budget(' '.join(self.BAD_TAILS), [], bank)
        self.assertEqual(len(budget['eligible_cores']),0)
        self.assertEqual(budget['max_groups'],0)
        self.assertLess(budget['optimistic_max_chars'],180)

    def test_verified_bank_only_no_invented_fabric(self):
        attrs = [kw(a,'attribute') for a in self.ATTRS] + [kw('Cotton','attribute')]
        verified = _bank_only_verified_attributes(attrs, self.evidence())
        self.assertEqual(len(verified), len(self.ATTRS))
        self.assertNotIn('Cotton', [x['phrase'] for x in verified])
        negated = {'verified_visual_observations': {'detail':'not cotton'},
                   'documented_attributes': {}}
        self.assertNotIn('Cotton', [x['phrase'] for x in _bank_only_verified_attributes(attrs,negated)])

    def test_short_model_groups_extended_from_exact_bank_to_188(self):
        attrs=[kw(a,'attribute') for a in self.ATTRS]
        cores=[kw(c,'core') for c in self.CORES]
        response={'mobile_title':' '.join(self.BAD_TAILS),'extension_groups':[
            {'attribute1':'Ribbed cuffs','attribute2':'Curved hem','keyword':'Activewear'},
            {'attribute1':'Side pockets','attribute2':'Flat shoulder seam','keyword':'Outdoorwear'}]}
        candidate, errors = _candidate_from_response(response, self.selection(),
                         self.evidence(), attrs, cores, self.product(), [])
        self.assertLess(len(candidate['title']),180)
        repaired=_augment_from_verified_bank(candidate,self.selection(),self.evidence(),
                                             attrs,cores,self.product(),[])
        self.assertTrue(180 <= len(repaired['title']) <= 195, repaired['title'])
        self.assertFalse([x for x in repaired['issues'] if x.startswith('错误：')],repaired['issues'])
        self.assertTrue(repaired['title'].endswith(repaired['assigned']['extension_groups'][-1]['keyword']))
        self.assertEqual(repaired['assigned'].get('local_bank_completion'), '词库原词＋已确认商品证据')


    def test_three_actual_bad_titles_remain_invalid(self):
        from app.longtitle import repeated_roots
        samples = [
            ('womens zip sweatshirt long sleeve pullover with pockets',
             'Casual Long-Sleeved Sweatshirt Solid Ribbed Top', 103),
            ('womens zip sweatshirt long sleeve pullover top',
             'Half Zip Ribbed Sweatshirt Casual Long-Sleeved Top', 97),
            ("women's ribbed button sweatshirt long sleeve collared pullover",
             'Ribbed Button Sweatshirt Long-Sleeved Collar Top', 111),
        ]
        for front, back, expected_len in samples:
            with self.subTest(front=front):
                title = front + ' ' + back
                self.assertEqual(len(title), expected_len)
                self.assertLess(len(title),180)
                self.assertTrue(repeated_roots(title,mobile_part=front,extension=back))

    def test_reselect_bad_tails_instead_of_three_wasteful_drafts(self):
        attrs=[kw(a,'attribute') for a in self.ATTRS]
        cores=[kw('Sweatshirt','core'),kw('Top','core')]
        bank=attrs+cores+[kw(a,'longtail') for a in self.BAD_TAILS]
        selection1=self.selection()
        selection2={'title_longtails':[{'phrase':'womens half zip style'},
                                          {'phrase':'relaxed casual weekend wear'}],
                    'hero_feature':'','uncertainties':[]}
        one={'mobile_title':'womens half zip style relaxed casual weekend wear',
             'extension_groups':[{'attribute1':'Ribbed cuffs','attribute2':'Curved hem',
                                  'keyword':'Sweatshirt'}]}
        with patch('app.ai_title_v065.collect_evidence',return_value=self.evidence()), \
             patch('app.ai_title_v065.select_terms',side_effect=[selection1,selection2]) as selected, \
             patch('app.title_v063.get_core_pool',return_value=cores), \
             patch('app.ai_title_v065._prompt_v065',return_value=one) as written:
            with self.assertRaises(TitleDraftError):
                generate_listing_v065(AIConfig(model='mock'),self.product(),bank)
        self.assertEqual(selected.call_count,2)
        self.assertLessEqual(written.call_count,3)

if __name__=='__main__':unittest.main()
