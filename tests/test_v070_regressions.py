"""Regression tests for real user incidents: HTTP402, stale v067 drafts,
unsupported observations, insufficient/over-limit lengths, low effort.
No network requests or production credentials.
"""
import unittest
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

from app.llm import (AIConfig, chat, AIBalanceError, reset_balance_block,
                     is_balance_error)
from app.copywriter import _json_call
from app.ai_title_v070 import (_from_groups, _front, _writer_prompt,
                               _make_evidence_attributes, generate_listing_v070)
from app.ai_title_v065 import TitleDraftError
from app.title_v070 import COPY_MODE_V070, first_window, style_problems, validate_bank_title
from app.longtitle import validate_long_title
from app.keywords import make_keyword


def bank_term(s,kind):
    row=make_keyword(s,'UK女卫衣词表/词根属性');row['kind']=kind
    return row


TAILS={'title_longtails':[
    {'phrase':'womens zip sweatshirt','sources':['bank!A63']},
    {'phrase':'long sleeve pullover','sources':['bank!E145']}],
    'uncertainties':[]}
FACTS={'sku':'P1','locale':'en_GB','verified_visual_observations':{
    'collar':'Stand collar','cuffs':'Ribbed cuffs','hem':'Curved hem'},
    'documented_attributes':{}}
PRODUCT={'sku':'P1','member_skus':['P1','V1'],'variant_count':2,
         'category':'UK女卫衣','images':['image.jpg'],
         'attributes':{'site_locale':'en_GB'}}


def fake_reply(status=200, text='{"extension_groups":[]}'):
    reply=Mock();reply.status_code=status;reply.text=text
    reply.json.return_value={'choices':[{'message':{'content':text,
        'reasoning_content':'not part of JSON'},'finish_reason':'stop'}]}
    return reply


class ModelAndQuota(unittest.TestCase):
    def setUp(self):
        self.cfg=AIConfig(base_url='https://api.deepseek.com',model='deepseek-flash',api_key='TEST_V070_ONLY')
        reset_balance_block(self.cfg)

    def tearDown(self):
        reset_balance_block(self.cfg)

    def test_thinking_is_disabled_for_every_json_stage(self):
        manager=Mock();client=Mock()
        manager.__enter__=Mock(return_value=client)
        manager.__exit__=Mock(return_value=False)
        client.post.return_value=fake_reply()
        with patch('app.llm.httpx.Client',return_value=manager):
            _json_call(self.cfg,'Return valid JSON.',{'x':1},stage='标题生成')
        payload=client.post.call_args.kwargs['json']
        self.assertEqual(payload['thinking'],{'type':'disabled'})
        self.assertNotIn('reasoning_effort',payload)
        self.assertNotIn('temperature',payload)

    def test_402_blocks_later_calls_without_network(self):
        manager=Mock();client=Mock()
        manager.__enter__=Mock(return_value=client)
        manager.__exit__=Mock(return_value=False)
        client.post.return_value=fake_reply(402,'{"error":{"message":"Insufficient Balance", "type":"insufficient_balance_error"}}')
        with patch('app.llm.httpx.Client',return_value=manager):
            with self.assertRaises(AIBalanceError):
                _json_call(self.cfg,'JSON',{},stage='关键词筛选')
            with self.assertRaises(AIBalanceError):
                chat(self.cfg,[{'role':'user','content':'Hi'}])
        self.assertEqual(client.post.call_count,1)

    def test_new_batch_reset_allows_request_again(self):
        manager=Mock();client=Mock()
        manager.__enter__=Mock(return_value=client)
        manager.__exit__=Mock(return_value=False)
        client.post.side_effect=[fake_reply(402,'Insufficient Balance'),fake_reply()]
        with patch('app.llm.httpx.Client',return_value=manager):
            with self.assertRaises(AIBalanceError):chat(self.cfg,[{'role':'user','content':'Hi'}])
            reset_balance_block(self.cfg)
            result=chat(self.cfg,[{'role':'user','content':'Hi'}])
        self.assertTrue(result)
        self.assertEqual(client.post.call_count,2)


class HardContract(unittest.TestCase):
    def setUp(self):
        self.attrs=[bank_term(x,'attribute') for x in (
            'Stand collar','Ribbed cuffs','Curved hem','Side pockets','Textured front panel',
            'Contrast decorative stitching','Smooth back finish','Raised fabric pattern',
            'Relaxed silhouette','Wide waistband','Dropped shoulders','Decorative side seams')]
        self.cores=[bank_term('Top','core')]

    def test_hero_must_be_complete_original_bank_phrase(self):
        front=_front(TAILS,'en_GB',FACTS,[])
        self.assertEqual(front,'Womens Zip Sweatshirt Long Sleeve Pullover')
        self.assertNotIn('Stand Collar',front)
        chosen=first_window('Womens Zip Sweatshirt Long Sleeve Pullover',self.attrs)
        self.assertTrue(chosen.endswith('Stand collar'),chosen)

    def test_unsafe_observation_words_always_rejected(self):
        for banned in ('no visible pockets','short visible extent',
                       'topstitching along placket edge','4 visible buttons',
                       'ribbed corduroy-like texture'):
            with self.subTest(banned=banned):
                title='Womens Zip Sweatshirt '+banned.title()+' Top'
                self.assertTrue(style_problems('Womens Zip Sweatshirt',
                    [{'attributes':['Ribbed cuffs',banned],'keyword':'Top'}],title),title)

    def test_custom_attribute_is_rejected_even_if_image_mentions_it(self):
        groups=[{'attributes':['Stand collar','no visible pockets'],'keyword':'Top'}]
        p,_=validate_bank_title('Womens Zip Sweatshirt',
            'Stand collar no visible pockets Top',groups,self.attrs,self.cores,self.attrs)
        self.assertTrue(any('不在当前品类词库' in problem for problem in p),p)

    def test_185_char_legacy_observation_draft_is_not_new_mode(self):
        title=('womens sweatshirt button long sleeve sweatshirt collared V opening '
               'curved shirttail hem Female no visible pockets ribbed corduroy-like texture '
               'topstitching along placket edge Sweatshirt')
        self.assertTrue(style_problems(title[:60],[],title))
        self.assertNotEqual('single_long_title_v067_evidence_flexible_core',COPY_MODE_V070)

    def test_short_draft_is_not_accepted(self):
        groups=[{'attributes':['Ribbed cuffs','Curved hem'],'keyword':'Top'}]
        d=_from_groups(groups,TAILS,PRODUCT,FACTS,self.attrs,self.cores,source_attrs=self.attrs)
        self.assertTrue(any('180' in x for x in d['issues'] if x.startswith('错误：')))

    def test_complete_source_bank_187_length_is_checked_locally(self):
        # A 187-character title can be composed entirely of bank source rows;
        # linguistic quality still requires the independent review stage.
        attrs=[bank_term(x,'attribute') for x in (
            'Ribbed cuffs','Textured front and side panels','Contrast decorative stitching',
            'Smooth back finish','Raised fabric pattern','Relaxed silhouette')]
        groups=[{'attributes':[x['phrase'] for x in attrs],'keyword':'Top'}]
        d=_from_groups(groups,TAILS,PRODUCT,FACTS,attrs,self.cores,source_attrs=attrs)
        self.assertIsNotNone(d)
        self.assertTrue(180<=len(d['title'])<=195)
        self.assertEqual(d['assigned']['custom_attributes'],[])
        self.assertEqual(d['assigned']['copy_mode'],COPY_MODE_V070)

    def test_new_mode_export_parent_variants_keeps_h_column(self):
        from openpyxl import Workbook, load_workbook
        from app.excel_io import export_template
        attrs=[bank_term(x,'attribute') for x in (
            'Ribbed cuffs','Textured front and side panels','Contrast decorative stitching',
            'Smooth back finish','Raised fabric pattern','Relaxed silhouette')]
        groups=[{'attributes':[x['phrase'] for x in attrs],'keyword':'Top'}]
        draft=_from_groups(groups,TAILS,PRODUCT,FACTS,attrs,self.cores,source_attrs=attrs)
        self.assertFalse([i for i in draft['issues'] if i.startswith('错误：')])
        draft['assigned']['semantic_review']={'pass':True,'problems':[],'unsupported_claims':[]}
        with TemporaryDirectory() as directory:
            src=Path(directory)/'input.xlsx';dst=Path(directory)/'output.xlsx'
            wb=Workbook();tab=wb.active;tab.title='Template'
            tab.append(['settings=contentLanguageTag=en_GB']);tab.append([]);tab.append([])
            tab.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            tab.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                        'item_name#1.value','item_highlight#1.value'])
            tab.append(['SAMPLE','','Example','Example H'])
            tab.append(['P1','','Old title','Keep H'])
            tab.append(['V1','P1','Old variant','Keep variant H'])
            wb.save(src);wb.close()
            data={'sku':'P1','title':draft['title'],'assigned':draft['assigned'],
                  'issues':draft['issues'],'approved':True}
            # v0.7.0 slot-joined content is historical and must NOT bypass the
            # v0.7.1 AI-authored-title export gate, even with prior approval.
            with self.assertRaisesRegex(ValueError,'未匹配到任何可回填'):
                export_template(src,dst,[data],copy_mode='long_title',sync_variations=True)

    def test_over_limit_cannot_be_exported(self):
        from app.title_v070 import bounded_groups
        front=_front(TAILS,'en_GB',FACTS,[])
        too_many=[{'attributes':[x['phrase'] for x in self.attrs], 'keyword':'Top'}]
        from app.title_v067 import canonical
        corrected=bounded_groups(too_many,front)
        self.assertLessEqual(len(front+' '+canonical(corrected)),195)
        self.assertNotEqual(len(corrected[0]['attributes']),len(self.attrs))

    def test_prompt_explicitly_forbids_self_authored_phrases(self):
        with patch('app.ai_title_v070._json_call',return_value={'extension_groups':[]}) as call:
            _writer_prompt(AIConfig(model='dummy'),FACTS,TAILS,self.attrs,self.cores)
        system=call.call_args.args[1]
        self.assertIn('NEVER invent',system)
        self.assertIn('Hero Feature',system)
        self.assertIn('180',system)
        self.assertIn('195',system)
        self.assertIn('ALLOWED_CORE_WORDS',system)

    def test_missing_qualified_model_output_stays_blocked(self):
        input_rows=self.attrs+self.cores+[
            bank_term('womens zip sweatshirt','longtail'),
            bank_term('long sleeve pullover','longtail')]
        with patch('app.ai_title_v070.collect_evidence',return_value=FACTS),\
             patch('app.ai_title_v070.select_terms',return_value=TAILS),\
             patch('app.ai_title_v070.support_bank_attributes',return_value=self.attrs),\
             patch('app.ai_title_v070._writer_prompt',return_value={
                 'extension_groups':[{'attributes':['Ribbed cuffs','Curved hem'],
                                      'keyword':'Top'}]}):
            with self.assertRaises(TitleDraftError):
                generate_listing_v070(AIConfig(model='dummy'),PRODUCT,input_rows)


if __name__=='__main__':unittest.main()
