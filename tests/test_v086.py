"""Task #2 (HTTP 401), task #41 (bad derivatives/review) and screenshot-product tests.
All image 'observations' in tests are manually structured/offline inputs, NOT live vision.
"""
import json
import unittest
from unittest.mock import patch
from pathlib import Path
from app.llm import AIConfig, AIAuthError, chat, reset_balance_block
from app.policy_v086 import (tail_issues,attribute_issues,phrase_is_rejected,
                              rank_bank_tails)
from app.excel_io import import_keywords
from app.title_v063 import banks_by_role
from app.title_v073 import VERSION_V086
from app.policy_v077 import variant_safe_tail_bank
from app.ai_title_v073 import _plan_all_pairs

class FakeResponse:
    status_code=401
    text='{"error":{"message":"Incorrect API key provided: secret-test-key"}}'

class FakeClient:
    calls=0
    def __init__(self,*a,**k):pass
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def post(self,*a,**k):
        FakeClient.calls+=1
        return FakeResponse()

class V086Regression(unittest.TestCase):
    def setUp(self):
        self.evidence={'product_type':'UK女卫衣','locale':'en_GB',
                       'verified_visual_observations':{
                        'neckline':'Round crew neck with ribbed collar band',
                        'closure':'No opening; pull-on style',
                        'pattern':'All-over Christmas print with red and black buffalo check ground, white reindeer and Christmas trees',
                        'fit':'Regular relaxed fit, long sleeves with ribbed cuffs, ribbed hem'}}

    def test_task41_visual_pattern_synonyms_keep_source_evidence(self):
        from app.policy_v086 import audit_visual_terms
        vision={'product_type':'UK女卫衣','locale':'en_GB','verified_visual_observations':{
            'pattern':'All-over Christmas print with red and black buffalo check ground, white reindeer and white Christmas trees, Santa Claus motif'}}
        proposed=[{'phrase':'Buffalo Check Pattern','evidence_quote':'red and black buffalo check ground'},
                  {'phrase':'Santa Claus Graphic','evidence_quote':'Santa Claus motif'},
                  {'phrase':'Cotton Lining','evidence_quote':'Santa Claus motif'}]
        accepted,decisions=audit_visual_terms(proposed,vision,{'category':'UK女卫衣'},'attribute')
        self.assertEqual({x['phrase'] for x in accepted},{'Buffalo Check Pattern','Santa Claus Graphic'})
        self.assertEqual(len([x for x in decisions if x['status']=='approved']),2)

    def test_task41_dangling_source_and_high_street(self):
        self.assertIn('dangling_possessive_or_broken_source_edit',tail_issues('‘s long sleeve Top',self.evidence))
        self.assertIn('dangling_possessive_or_broken_source_edit',tail_issues('s long sleeve top',self.evidence))
        self.assertIn('retail_channel_not_product_attribute',attribute_issues('High Street',self.evidence))
        self.assertTrue(phrase_is_rejected('New Fashion High Street Top',{'high street'}))
        self.assertTrue(phrase_is_rejected('‘S Long Sleeve Top',{'s long sleeve top'}))
        self.assertNotIn('dangling_possessive_or_broken_source_edit',tail_issues("women's long sleeve hoodie",{'product_type':'UK女卫衣','verified_visual_observations':{'neckline':'Attached hood with drawstrings'}},{}))
        self.assertFalse(phrase_is_rejected('Long Sleeves With Ribbed Cuffs',{'high street'}))

    def test_photographic_opening_clashes(self):
        self.assertIn('zip_conflicts_with_pull_on_photo',tail_issues('womens hoodies zip up',self.evidence))
        zip_evidence={'product_type':'UK女卫衣',
                      'verified_visual_observations':{'closure':'Full zip front fastening and front pockets',
                        'neckline':'Hood with drawstrings'}}
        self.assertIn('pullover_conflicts_with_full_zip_photo',tail_issues('women pullover hoodie',zip_evidence))
        self.assertNotIn('zip_conflicts_with_pull_on_photo',tail_issues('womens hoodies zip up',zip_evidence))

    def test_task2_401_is_diagnosed_without_secret_and_stops_network(self):
        from app import llm
        reset_balance_block()
        FakeClient.calls=0
        cfg=AIConfig(base_url='https://api.openai.com/v1',api_key='secret-test-key',model='testmodel')
        with patch.object(llm.httpx,'Client',FakeClient):
            with self.assertRaises(AIAuthError) as first:
                chat(cfg,[{'role':'user','content':'hi'}])
            with self.assertRaises(AIAuthError) as second:
                chat(cfg,[{'role':'user','content':'hi'}])
        self.assertIn('HTTP 401',str(first.exception))
        self.assertNotIn('secret-test-key',str(first.exception))
        self.assertEqual(FakeClient.calls,1)
        reset_balance_block()

    def test_real_bank_recall_filters_zip_vs_pullover(self):
        from pathlib import Path
        fixture=Path(__file__).with_name('fixtures')/'UK女卫衣词表.xlsx'
        banks=banks_by_role(import_keywords(str(fixture)))
        base=variant_safe_tail_bank(banks['longtails'],2)
        hood_zip={'product_type':'UK女卫衣','verified_visual_observations':{
                'closure':'Full zip front fastening', 'neckline':'Attached hood with drawstrings',
                'fit':'Relaxed loose shape with front pockets'}}
        ranked,stats=rank_bank_tails(base,hood_zip,{'category':'UK女卫衣'},limit=42)
        self.assertGreater(stats['v086_total_source_rows'],1500)
        self.assertTrue(any('zip' in r['phrase'].lower() for r in ranked))
        self.assertFalse(any('pullover hoodie' in r['phrase'].lower() for r in ranked))
        pullover={'product_type':'UK女卫衣','verified_visual_observations':{
                'closure':'No opening; pull-on style', 'neckline':'Attached hood with drawstrings',
                'fit':'Long sleeves with ribbed cuffs and front kangaroo pocket'}}
        rank2,stats2=rank_bank_tails(base,pullover,{'category':'UK女卫衣'},limit=42)
        self.assertTrue(any('hoodie' in r['phrase'].lower() for r in rank2))
        self.assertFalse(any('zip up' in r['phrase'].lower() for r in rank2))

    def test_task41_real_bank_photo_observations_recover_from_broken_tail(self):
        # Task #41 log: image recognition is cached historical AI output.
        # Reuse it only as a frozen offline input, not proof of visual accuracy.
        from app.ai_title_v073 import _plan_all_pairs,_effective_banks_v081,_make_assigned
        from app.title_v073 import validate_v073_title
        banks=banks_by_role(import_keywords(str(Path(__file__).with_name('fixtures')/'UK女卫衣词表.xlsx')))
        banks['original_longtail_terms']=list(banks['longtails'])
        banks['longtails']=variant_safe_tail_bank(banks['longtails'],2)
        product={'sku':'offline-task41','category':'UK女卫衣','selected_keyword_category':'UK女卫衣',
                 'variant_count':2,'member_skus':['offline-task41'],'images':['cached-vision-placeholder'],
                 'attributes':{'site_locale':'en_GB'}}
        snapshot=json.loads((Path(__file__).with_name('fixtures')/'task41_matched_source_snapshot.json').read_text(encoding='utf8'))
        match={'primary_longtails':['sweatshirts for women uk crew neck','‘s long sleeve Top'],
               'alternate_primary_pairs':[],
               'matched_attributes':snapshot['matched_attributes'],
               'matched_core_terms':[{'phrase':x} for x in ('Sweatshirt','Jumper','Top','Sweaters')],
               'supporting_longtails':[],
               'visual_attribute_suggestions':snapshot['visual_attribute_suggestions'],
               'visual_core_suggestions':snapshot['visual_core_suggestions']}
        evidence=dict(self.evidence)
        evidence['verified_visual_observations']=snapshot['observations']
        result,primary,attrs,cores,support,hero,pairs=_plan_all_pairs(
            match,evidence,banks['attribute'],banks['core'],banks['longtails'],product,
            v080=True,v081=True,v082=True,v083=True,v084=True,v085=True,v086=True,
            original_tails=banks['original_longtail_terms'])
        title,front,selected,parts,used_hero,stats=result
        self.assertTrue(180<=len(title)<=195,(len(title),title))
        self.assertNotIn('‘s long sleeve',title.casefold())
        self.assertNotIn('high street',title.casefold())
        approved=_effective_banks_v081(banks,match,evidence,product,v086=True)
        assigned=_make_assigned(product,evidence,approved,primary,attrs,cores,support,hero,
                    title,front,selected,parts,used_hero,'',[],[],v081=True)
        assigned['writer_rule_version']=VERSION_V086
        assigned['attribute_refill']=stats.get('attribute_refill')
        errors,_=validate_v073_title(title,assigned)
        self.assertEqual(errors,[],(errors,title))

    def test_release_version_is_separate(self):
        self.assertIn('v086',VERSION_V086)
        from app.title_v073 import VERSION_V085
        self.assertNotEqual(VERSION_V085,VERSION_V086)

if __name__=='__main__':unittest.main()
