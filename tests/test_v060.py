"""v0.6.0: adaptive 3-attribute cycle, exact source evidence and export gate."""
import unittest
from unittest.mock import patch
from app.title_flexible import (
    compile_flexible, validate_flexible, canonical_flexible,
    candidate_flexible_from_banks, COPY_MODE_V060
)
from app.copywriter import generate_listing_v060
from app.longtitle import validate_long_title
from app.llm import AIConfig, AIError
from test_v058 import FRONT, GROUPS, PRODUCT, EVIDENCE, SELECTION
from test_v059 import registry


def candidates():
    return [
        {'attributes':[g['attribute1'],g['attribute2'],GROUPS[(i+2)%len(GROUPS)]['attribute1']],
         'keyword':g['keyword']} for i,g in enumerate(GROUPS)
    ]


def permitted():
    return {
        'allowed_attributes':[{'phrase':g[k]} for g in GROUPS for k in ('attribute1','attribute2')],
        'allowed_keywords':[{'phrase':g['keyword']} for g in GROUPS],
    }


class VariableCycleTests(unittest.TestCase):
    def test_real_selection_187_and_adjustable_1_2_3(self):
        bank=permitted()
        r=compile_flexible(FRONT,candidates(),allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        self.assertIsNotNone(r)
        self.assertEqual(len(r['title']),187)
        self.assertEqual(r['attribute_count'],[3,1,2])
        self.assertTrue(r['title'].endswith(r['extension_groups'][-1]['keyword']))
        self.assertEqual(r['extension'],canonical_flexible(r['extension_groups']))
        self.assertEqual(validate_flexible(FRONT,r['extension'],r['extension_groups'],
                         allowed_attributes=bank['allowed_attributes'],allowed_keywords=bank['allowed_keywords']),[])

    def test_full_title_validation_recognizes_new_mode(self):
        bank=permitted()
        r=compile_flexible(FRONT,candidates(),allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        assignment={**SELECTION,**bank,'copy_mode':COPY_MODE_V060,
                    'mobile_title':FRONT,'extension':r['extension'],
                    'extension_groups':r['extension_groups']}
        problems=validate_long_title(PRODUCT,r['title'],assignment,
                                      mobile_part=FRONT,extension=r['extension'])
        self.assertFalse([p for p in problems if p.startswith('错误：')],problems)

    def test_bad_keyword_from_model_does_not_pass(self):
        g=candidates()
        g[1]['keyword']='Fake Lifestyle Expression'
        bank=permitted()
        r=compile_flexible(FRONT,g,allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(r is None or 'Fake Lifestyle' not in r['title'])

    def test_bad_extra_attribute_not_in_bank_disallowed(self):
        g=candidates();g[0]['attributes'].append('Lovely Stylish Fabulous')
        bank=permitted()
        r=compile_flexible(FRONT,g,allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(r is None or 'Fabulous' not in r['title'])

    def test_no_reused_front_or_between_groups(self):
        g=candidates();g[0]['attributes'][0]='Quarter Zip'
        bank=permitted()
        bank['allowed_attributes'].append({'phrase':'Quarter Zip'})
        r=compile_flexible(FRONT,g,allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(r is None or 'Quarter Zip Quarter Zip' not in r['title'])

    def test_bad_structure_and_trailing_attribute_rejected(self):
        bank=permitted()
        r=compile_flexible(FRONT,candidates(),allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        issues=validate_flexible(FRONT,r['extension']+' Filler',r['extension_groups'],
                                 allowed_attributes=bank['allowed_attributes'],allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(any('循环' in x or '末尾' in x for x in issues),issues)
        wrong=[dict(g) for g in r['extension_groups']]
        wrong[0]['attributes']=wrong[0]['attributes']+['Unproven Softness']
        issues=validate_flexible(FRONT,r['extension'],wrong,allowed_attributes=bank['allowed_attributes'],
                                 allowed_keywords=bank['allowed_keywords'])
        self.assertTrue(any('来源' in x for x in issues),issues)

    def test_no_valid_length_returns_none_not_padding(self):
        bank=permitted()
        r=compile_flexible(FRONT,candidates()[:1],allowed_attributes=bank['allowed_attributes'],
                           allowed_keywords=bank['allowed_keywords'])
        self.assertIsNone(r)
        r=compile_flexible(FRONT,candidates(),min_chars=500,max_chars=510)
        self.assertIsNone(r)

    def test_only_whole_existing_phrase_selection(self):
        bank=permitted()
        fallback=candidate_flexible_from_banks(FRONT,bank['allowed_attributes'],bank['allowed_keywords'])
        self.assertTrue(fallback)
        attrs={x['phrase'] for x in bank['allowed_attributes']}
        keywords={x['phrase'] for x in bank['allowed_keywords']}
        for group in fallback:
            self.assertTrue(all(a in attrs for a in group['attributes']))
            self.assertIn(group['keyword'],keywords)

    def test_no_legacy_drafts_allowed_on_export(self):
        from pathlib import Path
        code=Path(__file__).parents[1].joinpath('app/excel_io.py').read_text()
        self.assertIn('from .title_v073 import COPY_MODE_V073',code)
        self.assertIn('copy_mode',code)

    def test_end_to_end_mock_ai_review_and_model_call(self):
        bank=permitted()
        response={'mobile_title':FRONT,'extension_groups':candidates(),'uncertainties':[]}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE), \
             patch('app.copywriter.select_terms',return_value=SELECTION), \
             patch('app.title_contract.make_contract',return_value=bank), \
             patch('app.copywriter._prompt_cycle_v060',return_value=response) as request, \
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v060(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(len(title),187)
        self.assertEqual(assigned['copy_mode'],COPY_MODE_V060)
        self.assertFalse(any(x.startswith('错误：') for x in issues),issues)
        request.assert_called_once()


if __name__=='__main__':unittest.main()
