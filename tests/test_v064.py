"""Regressions for evidence-anchored user-requested attribute self-writing."""
import unittest
from unittest.mock import patch

from app.custom_attributes import approve_custom_attributes, evidence_anchors
from app.copywriter import _extend_attributes_from_evidence_v064
from app.llm import AIConfig
from app.title_v063 import compile_title, generate_local_candidates


def ev():
    return {
        'sku': 'STYLE-1', 'locale': 'en_GB',
        'documented_attributes': {'cut': 'Relaxed fit with straight cut'},
        'verified_visual_observations': {
            'cuff': 'Ribbed cuffs and hem',
            'collar': 'Stand collar with seam detail',
            'pocket': 'Side pockets with woven trim',
            'panel': 'Smooth front panel with tonal stitching',
            'zip': 'Metal pull tab with front zip',
            'shoulder': 'Flat shoulder seam with decorative piping',
            'texture': 'Waffle texture with raised pattern',
        },
    }


def proposal(p, field, quote, src='图片可见特征'):
    return {'phrase': p, 'evidence_field': field, 'evidence_quote': quote,
            'evidence_source': src}


class UserCustomAttributeTests(unittest.TestCase):
    def test_anchored_self_written_attribute_accepted(self):
        additions = approve_custom_attributes([
            proposal('Ribbed hem', 'cuff', 'Ribbed cuffs and hem'),
            proposal('Stand collar', 'collar', 'Stand collar with seam detail'),
            proposal('Straight cut', 'cut', 'Relaxed fit with straight cut', '可信属性列'),
        ], ev())
        self.assertEqual([x['phrase'] for x in additions],
                         ['Ribbed hem', 'Stand collar', 'Straight cut'])
        self.assertTrue(all(x['custom'] and x['evidence_quote'] for x in additions))
        self.assertTrue(all(x['provenance'].startswith('自拟属性') for x in additions))

    def test_no_unverified_claims_or_fake_anchor(self):
        bogus = [
            proposal('Cotton fabric', 'cuff', 'Ribbed cuffs and hem'),
            proposal('V neckline', 'collar', 'Stand collar with seam detail'),
            proposal('Waterproof finish', 'panel', 'Smooth front panel with tonal stitching'),
            proposal('Ribbed hem', 'cuff', 'invented quote'),
            proposal('Ribbed hem', 'made_up_field', 'Ribbed cuffs and hem'),
            proposal('Daily weekend layering', 'cuff', 'Ribbed cuffs and hem'),
            proposal('Ribbed hem', 'cuff', 'Ribbed cuffs and hem', '可信属性列'),
        ]
        self.assertEqual(approve_custom_attributes(bogus, ev()), [])

    def test_does_not_disguise_keyword_as_attribute(self):
        additions = approve_custom_attributes([
            proposal('Sweatshirt', 'cuff', 'Ribbed cuffs and hem')
        ], ev())
        self.assertFalse(additions)

    def test_model_fallback_persisted_and_deduplicated(self):
        prompts = [
            proposal('Ribbed hem', 'cuff', 'Ribbed cuffs and hem'),
            proposal('Ribbed hem', 'cuff', 'Ribbed cuffs and hem'),
            proposal('Front zip', 'zip', 'Metal pull tab with front zip'),
        ]
        cfg = AIConfig(model='mock')
        with patch('app.copywriter._prompt_custom_attributes_v064', return_value=prompts) as model, \
             patch('app.copywriter.cache_load', return_value=None), \
             patch('app.copywriter.cache_save') as save:
            attrs, generated = _extend_attributes_from_evidence_v064(cfg, ev(), [], store=object())
        self.assertEqual(len(generated), 2)
        self.assertEqual([x['phrase'] for x in attrs], ['Ribbed hem', 'Front zip'])
        model.assert_called_once()
        save.assert_called_once()
        self.assertEqual(save.call_args.args[0].__class__.__name__, 'object')

    def test_full_pipeline_invokes_custom_attribute_fallback(self):
        from app.copywriter import generate_listing_v063
        from app.keywords import make_keyword
        cfg = AIConfig(model='mock')
        product = {'sku':'STYLE-1','category':'SWEATSHIRT','images':['photo'],
                   'attributes':{'site_locale':'en_GB'}}
        evidence=ev()
        bank=[]
        for word,kind in [('womens zip sweatshirt','longtail'),
                          ('long sleeve pullover top','traffic'),
                          ('Activewear','core')]:
            item=make_keyword(word,'词根属性!A2')
            item['kind']=kind
            bank.append(item)
        selected={'title_longtails':[{'phrase':'womens zip sweatshirt'},
                                     {'phrase':'long sleeve pullover top'}],
                  'hero_feature':'', 'uncertainties':[]}
        proposed=[proposal('Ribbed hem','cuff','Ribbed cuffs and hem'),
                  proposal('Stand collar','collar','Stand collar with seam detail')]
        def fake_compiler(front, groups, attrs, cores, locale):
            if len(attrs) < 3:
                return None
            return {'title':'X'*188, 'mobile_title':front,
                    'extension':'X'*(188-len(front)-1),
                    'extension_groups':[{'attribute1':'Ribbed hem',
                                         'attribute2':'Stand collar','keyword':'Activewear'}],
                    'ending_keyword':'Activewear'}
        with patch('app.copywriter.collect_evidence',return_value=evidence), \
             patch('app.copywriter.select_terms',return_value=selected), \
             patch('app.title_v063.get_verified_attribute_pool',return_value=[{'phrase':'Ribbed cuffs'}]), \
             patch('app.title_v063.get_core_pool',return_value=[{'phrase':'Activewear'}]), \
             patch('app.copywriter._prompt_custom_attributes_v064',return_value=proposed) as writer, \
             patch('app.title_v063.compile_title',side_effect=fake_compiler), \
             patch('app.copywriter._prompt_cycle_v063',return_value={'extension_groups':[]}), \
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}), \
             patch('app.copywriter.validate_long_title',return_value=[]):
            title, _, assigned, issues=generate_listing_v063(cfg,product,bank)
        self.assertEqual(len(title),188)
        self.assertEqual(len(assigned['custom_attributes']),2)
        writer.assert_called_once()
        self.assertFalse(issues)

    def test_compiler_failure_triggers_custom_attribute_retry(self):
        from app.copywriter import generate_listing_v063
        from app.keywords import make_keyword
        cfg=AIConfig(model='mock')
        product={'sku':'STYLE-1','category':'SWEATSHIRT','images':['photo'],
                 'attributes':{'site_locale':'en_GB'}}
        evidence=ev()
        items=[]
        for w,k in [('womens zip sweatshirt','longtail'),
                    ('long sleeve pullover top','traffic'),('Activewear','core')]:
            row=make_keyword(w,'sample');row['kind']=k;items.append(row)
        selection={'title_longtails':[{'phrase':'womens zip sweatshirt'},
                                      {'phrase':'long sleeve pullover top'}],
                   'hero_feature':'','uncertainties':[]}
        observed=[{'phrase':x} for x in
                  ('Ribbed cuffs','Curved hem','Side pockets','Tonal stitching','Stand collar')]
        proposals=[proposal('Metal pull tab','zip','Metal pull tab with front zip'),
                   proposal('Waffle texture','texture','Waffle texture with raised pattern')]
        def compiler(front,groups,attrs,cores,locale):
            if len(attrs)<7:return None
            return {'title':'X'*188,'mobile_title':front,'extension':'X'*140,
                    'extension_groups':[], 'ending_keyword':'Activewear'}
        with patch('app.copywriter.collect_evidence',return_value=evidence), \
             patch('app.copywriter.select_terms',return_value=selection), \
             patch('app.title_v063.get_verified_attribute_pool',return_value=observed), \
             patch('app.title_v063.get_core_pool',return_value=[{'phrase':'Activewear'}]), \
             patch('app.copywriter._prompt_custom_attributes_v064',return_value=proposals) as writer, \
             patch('app.title_v063.compile_title',side_effect=compiler), \
             patch('app.copywriter._prompt_cycle_v063',return_value={'extension_groups':[]}), \
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}), \
             patch('app.copywriter.validate_long_title',return_value=[]):
            _,_,assigned,_=generate_listing_v063(cfg,product,items)
        self.assertEqual(len(assigned['custom_attributes']),2)
        writer.assert_called_once()

    def test_local_assembly_accepts_anchored_custom_attribute_pools(self):
        # The evidence-derived custom attribute is not listed in seller's
        # attribute bank, yet it is an approved slot candidate for the compiler.
        front='womens zip sweatshirt long sleeve pullover top'
        proposals = [
            proposal('Ribbed hem', 'cuff', 'Ribbed cuffs and hem'),
            proposal('Stand collar', 'collar', 'Stand collar with seam detail'),
            proposal('Side pockets', 'pocket', 'Side pockets with woven trim'),
            proposal('Tonal stitching', 'panel', 'Smooth front panel with tonal stitching'),
            proposal('Metal pull tab', 'zip', 'Metal pull tab with front zip'),
            proposal('Flat shoulder seam', 'shoulder', 'Flat shoulder seam with decorative piping'),
            proposal('Waffle texture', 'texture', 'Waffle texture with raised pattern'),
            proposal('Straight cut', 'cut', 'Relaxed fit with straight cut', '可信属性列'),
        ]
        attrs = approve_custom_attributes(proposals, ev())
        self.assertGreaterEqual(len(attrs), 7)
        cores = ['Activewear', 'Outdoorwear', 'Sportswear', 'Clothing', 'Fashionwear']
        candidates = generate_local_candidates(front, attrs, cores)
        self.assertTrue(candidates)
        # A bank with only eight distinct supported facts may be genuinely
        # insufficient for a 180–195-char no-reuse title. Do not invent filler.
        self.assertIsNone(compile_title(front, candidates, attrs, cores))
        # Once additional *verified* facts exist, the same contract works.
        from tests.test_v063 import ATTRS
        expanded = attrs + [{'phrase':x} for x in ATTRS]
        result = compile_title(front, generate_local_candidates(front, expanded, cores), expanded, cores)
        self.assertIsNotNone(result)
        self.assertTrue(180 <= len(result['title']) <= 195)
        self.assertIn(result['ending_keyword'], cores)


if __name__ == '__main__':
    unittest.main()
