"""No external API calls: model-flow tests prevent a rejected draft from being approved."""
import unittest
from unittest.mock import patch
from app import copywriter
from app.llm import AIConfig

class ModelFlowTests(unittest.TestCase):
    def setUp(self):
        self.product={'sku':'P','name':'catalog unverified', 'attributes':{'style':'Printed'},
                      'description':'Printed sweatshirt','images':[], 'member_skus':['P','C']}
        self.evidence={'documented_attributes':{'style':'Printed'},'seller_description':'Printed sweatshirt',
                       'verified_visual_observations':{},'images_supplied':False}
        self.selection={'title_longtails':[{'phrase':'womens printed sweatshirt','sources':['A']},
                                         {'phrase':'relaxed graphic pullover top','sources':['B']}],
                        'hero_feature':'Printed front','uncertainties':[]}
        self.draft={'mobile_title':'womens printed sweatshirt relaxed graphic pullover top',
                    'extension':'short draft',
                    'extension_groups':[{'attribute1':'A','attribute2':'B','keyword':'C'},
                                        {'attribute1':'D','attribute2':'E','keyword':'F'}]}

    def test_structural_failures_remain_blocking_after_three_retries(self):
        with patch.object(copywriter,'collect_evidence',return_value=self.evidence), \
             patch.object(copywriter,'select_terms',return_value=self.selection), \
             patch.object(copywriter,'_prompt_write',return_value=self.draft), \
             patch.object(copywriter,'_quality_review') as judge:
            _,_,_,issues=copywriter.generate_listing(AIConfig(),self.product,[],[])
        self.assertTrue(any(s.startswith('错误：') for s in issues))
        judge.assert_not_called()

    def test_semantic_rejection_never_becomes_approved_by_later_bad_drafts(self):
        with patch.object(copywriter,'collect_evidence',return_value=self.evidence), \
             patch.object(copywriter,'select_terms',return_value=self.selection), \
             patch.object(copywriter,'_prompt_write',return_value=self.draft), \
             patch.object(copywriter,'validate_long_title',side_effect=[[],['错误：字符过短'],['错误：字符过短']]), \
             patch.object(copywriter,'_quality_review',return_value={'pass':False,'problems':['Hero Feature 错误'],
                                                                       'unsupported_claims':[]}) as judge:
            _,_,_,issues=copywriter.generate_listing(AIConfig(),self.product,[],[])
        self.assertTrue(any('AI 语义审校未通过' in s for s in issues))
        self.assertTrue(any(s.startswith('错误：') for s in issues))
        judge.assert_called_once()

if __name__=='__main__':unittest.main()
