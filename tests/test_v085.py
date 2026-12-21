"""v0.8.5 full-path offline regressions from task #38 log and real XLSX bank.

The visual observations are historical DeepSeek OUTPUT, not revalidated photos.
These tests exercise LOCAL recall, phrase provenance, composition and export
rules. They DO NOT claim live DeepSeek semantic-review approval.
"""
import json
import re
import unittest
from pathlib import Path

from app.excel_io import import_keywords
from app.title_v063 import banks_by_role
from app.policy_v077 import variant_safe_tail_bank
from app.policy_v085 import (tail_issues,attribute_issues,rank_bank_tails,
                              image_attribute_expansions)
from app.title_v073 import validate_v073_title,VERSION_V085,_render_parts
from app.ai_title_v073 import _plan_all_pairs,_effective_banks_v081,_make_assigned

FIX=Path(__file__).with_name('fixtures')

class Task38RealKeywordIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((FIX/'task38_vision.json').read_text(encoding='utf-8'))
        rows=import_keywords(str(FIX/'UK女卫衣词表.xlsx'))
        cls.banks=banks_by_role(rows)
        cls.banks['original_longtail_terms']=list(cls.banks['longtails'])
        cls.banks['longtails']=variant_safe_tail_bank(cls.banks['longtails'],2)

    def _sample(self,sku):
        sample=self.data[sku]
        evidence={'product_type':'UK女卫衣','locale':'en_GB',
                  'verified_visual_observations':sample['observations'],
                  'documented_attributes':{}}
        product={'sku':sku,'category':'UK女卫衣','selected_keyword_category':'UK女卫衣',
                 'variant_count':2,'images':['offline-photo-reference'],
                 'attributes':{'site_locale':'en_GB'},'member_skus':[sku]}
        match={'primary_longtails':['womens quarter zip top','mock neck sweatshirt'],
               'alternate_primary_pairs':[],
               'matched_attributes':sample['matched_attributes'],
               'matched_core_terms':['Top','Jumper','Sweatshirt','Sweaters'],
               'supporting_longtails':[],
               'visual_attribute_suggestions':sample['visual_attribute_suggestions'],
               'visual_core_suggestions':sample['visual_core_suggestions']}
        return match,evidence,product

    def test_real_bank_metadata(self):
        self.assertGreaterEqual(len(self.banks['longtails']),1800)
        self.assertGreaterEqual(len(self.banks['attribute']),140)
        self.assertEqual(len(self.banks['core']),20)

    def test_real_task38_skus_produce_source_verified_180_195_drafts(self):
        for sku in sorted(self.data):
            with self.subTest(sku=sku):
                match,evidence,product=self._sample(sku)
                result,primary,attrs,cores,support,hero,pairs=_plan_all_pairs(
                    match,evidence,self.banks['attribute'],self.banks['core'],
                    self.banks['longtails'],product,v080=True,v081=True,v082=True,
                    v083=True,v084=True,v085=True,
                    original_tails=self.banks['original_longtail_terms'])
                title,front,selected,parts,hero_used,stats=result
                self.assertTrue(180<=len(title)<=195,(sku,title,stats))
                self.assertEqual(title,_render_parts(parts))
                self.assertEqual(parts[-1]['type'],'ending_core')
                self.assertEqual(len(primary),2)
                self.assertLessEqual(len(front),75)
                self.assertFalse(re.search(r'\b(?:hoodie|blazer|robe|t\s*shirt|crew\s*neck|turtle\s*neck)\b',title,re.I),title)
                banks=_effective_banks_v081(self.banks,match,evidence,product)
                assigned=_make_assigned(product,evidence,banks,primary,attrs,cores,support,
                     hero,title,front,selected,parts,hero_used,'',[],[],v081=True)
                assigned['writer_rule_version']=VERSION_V085
                assigned['attribute_refill']=stats.get('attribute_refill')
                errors,warnings=validate_v073_title(title,assigned)
                self.assertEqual(errors,[],(sku,errors,title))

    def test_real_photo_recall_has_no_hoodie_without_hood(self):
        match,evidence,product=self._sample('JUY-5MzexKEK')
        ranked,diag=rank_bank_tails(self.banks['longtails'],evidence,product,30)
        self.assertGreater(diag['scanned'],1500)
        self.assertGreater(diag['compatible'],30)
        self.assertFalse(any(re.search('hoodie',x['phrase'],re.I) for x in ranked))
        for phrase in ('Changing Robe','Oversized Blazer Women',
                       'Crew Neck Sweatshirt','Turtleneck Pullover','Zip Up Hoodies For Women'):
            self.assertTrue(tail_issues(phrase,evidence,product),phrase)

    def test_photo_attribute_suggestions_are_source_quotable(self):
        _,e,_=self._sample('JUY-OJB1ErgX')
        proposals=image_attribute_expansions(e)
        self.assertTrue(any(x['phrase']=='Solid Plain Surface' for x in proposals))
        from app.policy_v081 import approve_visual_terms
        approved=approve_visual_terms(proposals,e,{'category':'UK女卫衣'},'attribute')
        self.assertTrue(any(x['phrase']=='Solid Plain Surface' for x in approved))
        self.assertTrue(all(x.get('evidence_quote') for x in approved))

    def test_bare_category_and_unobserved_scenario_are_not_attributes(self):
        _,e,_=self._sample('JUY-OJB1ErgX')
        for word in ['Pullover','Zipper','Pockets','Work','Travel','Outdoor']:
            self.assertTrue(attribute_issues(word,e),word)
        self.assertEqual(attribute_issues('Kangaroo Pocket',e),[])

if __name__=='__main__':unittest.main()
