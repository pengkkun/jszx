"""v0.7.8 token budget, two-stage no-repeat-photo matching and shareable logs."""
import json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from app.prefilter_v078 import shortlist,active_shortlist
from app.ai_title_v073 import _catalog_match
from app.llm import AIConfig
from app.testlog_v078 import track_task,stage,event,export_task,summary_text

def row(i,kind='attribute',cat='style'):
    return {'phrase':f'{kind} feature {i}', 'kind':kind,'subcategory':cat,'sources':['test-bank!A1']}

class TokenWorkflowTests(unittest.TestCase):
    def setup_bank(self):
        bank={'attribute':[row(i,cat=['style','fit','cuff','neck'][i%4]) for i in range(160)],
              'core':[{'phrase':p,'kind':'core'} for p in ['Sweatshirt','Top','Jumper']]+
                     [row(i,'core') for i in range(17)],
              'longtails':[row(i,'longtail') for i in range(2200)]}
        return bank

    def product(self):
        return {'sku':'TEST-STYLE','category':'UK女卫衣',
                'name':'Long Sleeve Stand Collar Sweatshirt',
                'images':['https://example.com/fake-main-photo.jpg'],
                'attributes':{'site_locale':'en_GB'},'variant_count':2}

    def test_python_scans_all_and_only_forwards_budget(self):
        bank=self.setup_bank()
        selected,stats=shortlist(bank,self.product(),total=90)
        self.assertEqual(sum(stats['whole_catalogue'].values()),2380)
        self.assertLessEqual(sum(stats['forwarded'].values()),90)
        self.assertEqual(len(selected['core']),20)
        self.assertGreater(len({x['subcategory'] for x in selected['attribute']}),2)
        broad,stats2=shortlist(bank,self.product(),
            {'verified_visual_observations':{'neck':'stand collar'}},total=150)
        self.assertLessEqual(sum(stats2['forwarded'].values()),150)
        self.assertGreater(len(broad['attribute']),len(selected['attribute']))

    def test_first_call_has_one_photo_followup_has_none(self):
        bank=self.setup_bank()
        first,_=shortlist(bank,self.product(),total=90)
        second,_=shortlist(bank,self.product(),
            {'verified_visual_observations':{'collar':'Stand collar visible'}},total=150)
        canned={'visual_observations':{'collar':'Stand collar visible'},'matched_attributes':[],
                'matched_core_terms':['Sweatshirt'],'primary_longtails':[],
                'alternate_primary_pairs':[],'supporting_longtails':[]}
        calls=[]
        def fake_chat(cfg,messages,**kwargs):
            calls.append((messages,kwargs))
            return json.dumps(canned)
        with patch('app.ai_title_v073.chat',side_effect=fake_chat), \
             patch('app.ai_title_v073._image_content',return_value={
                 'type':'image_url','image_url':{'url':'https://example.com/fake-main-photo.jpg'}}):
            with active_shortlist(first):
                _,evidence,attrs,cores,tails=_catalog_match(AIConfig(model='mock',vision_model='vision-mock'),
                                                               self.product(),bank)
            with active_shortlist(second,evidence['verified_visual_observations']):
                response,_,_,_,_=_catalog_match(AIConfig(model='mock',vision_model='vision-mock'),
                                                       self.product(),bank,feedback='补充')
        self.assertEqual(len(calls),2)
        first_content=calls[0][0][1]['content']
        second_content=calls[1][0][1]['content']
        self.assertEqual(sum(x['type']=='image_url' for x in first_content),1)
        self.assertEqual(sum(x['type']=='image_url' for x in second_content),0)
        self.assertEqual(calls[1][1]['model'],'mock')
        self.assertEqual(len(attrs),160)
        self.assertEqual(len(tails),2200)
        self.assertEqual(response['visual_observations'],canned['visual_observations'])
        prompt1=json.loads(first_content[0]['text'])
        prompt2=json.loads(second_content[0]['text'])
        self.assertLessEqual(len(prompt1['LONGTAIL_CATALOG']),30)
        self.assertLessEqual(len(prompt2['LONGTAIL_CATALOG']),60)

    def test_log_export_works_and_redacts_api_key(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch('app.testlog_v078.app_dir',return_value=Path(temp)):
                with track_task(37,'SKU-TEST'):
                    with stage('词库筛选'):
                        event('prefilter',round=1,whole_catalogue={'attribute':154},
                              secret='sk-ABCDEFGHIJKLMNPQRST')
                    with stage('模型判断'):
                        event('api_call',input_tokens=420,output_tokens=210,sent_image=True)
                    event('planner',best_characters=187,pairs_considered=9)
                    event('result',status='完成',detail='完成')
                result=Path(temp)/'send_log.zip'
                export_task(37,result)
                self.assertTrue(result.is_file())
                with zipfile.ZipFile(result) as z:
                    records=z.read('task_events.jsonl').decode()
                    summary=z.read('任务测试摘要.txt').decode()
                    self.assertNotIn('sk-ABCDEFGHIJKLMNPQRST',records)
                    self.assertIn('[REDACTED]',records)
                    self.assertIn('已知输入 Token: 420',summary)
                    self.assertIn('SKU-TEST',summary)

    def test_token_counts_unknown_when_provider_omits_usage(self):
        with tempfile.TemporaryDirectory() as d:
            with patch('app.testlog_v078.app_dir',return_value=Path(d)):
                with track_task(38,'SKU-Z'):
                    event('api_call',model='mock',input_tokens=None,output_tokens=None)
                self.assertIn('提供完整 usage 的请求: 0',summary_text(38))
                self.assertIn('可能低估',summary_text(38))

    def test_real_provider_usage_is_captured_and_no_secret_prompt(self):
        from unittest.mock import Mock
        from app.llm import chat
        with tempfile.TemporaryDirectory() as folder:
            with patch('app.testlog_v078.app_dir',return_value=Path(folder)):
                response=Mock(status_code=200)
                response.json.return_value={'choices':[{'message':{'content':'OK'},
                    'finish_reason':'stop'}],
                    'usage':{'prompt_tokens':512,'completion_tokens':90,'total_tokens':602}}
                client=Mock()
                client.post.return_value=response
                context=Mock()
                context.__enter__=Mock(return_value=client)
                context.__exit__=Mock(return_value=False)
                cfg=AIConfig(base_url='https://api.example.com/v1',api_key='sk-CREDENTIAL1234',model='mock')
                with track_task(79,'STYLE-SKU'):
                    with stage('单主图识图'):
                        with patch('app.llm.httpx.Client',return_value=context):
                            result=chat(cfg,[{'role':'user','content':'test prompt'}])
                self.assertEqual(result,'OK')
                from app.testlog_v078 import read_records
                records=read_records(79)
                api=[r for r in records if r['kind']=='api_call']
                self.assertEqual(len(api),1)
                self.assertEqual(api[0]['input_tokens'],512)
                self.assertEqual(api[0]['output_tokens'],90)
                self.assertEqual(api[0]['stage'],'单主图识图')
                log=json.dumps(records)
                self.assertNotIn('CREDENTIAL1234',log)
                self.assertNotIn('test prompt',log)

    def test_task_window_exposes_export_button_and_candidate_limits(self):
        from pathlib import Path
        source=Path(__file__).parents[1].joinpath('app/window.py').read_text()
        self.assertIn('导出选中任务测试日志 ZIP',source)
        self.assertIn('self.candidate_cap.setRange(60,120)',source)
        self.assertIn('self.review_cap.setRange(1,2)',source)
        self.assertIn('self.extra_match_passes.setRange(0,1)',source)

    def test_model_settings_have_budgets(self):
        cfg=AIConfig(model='mock')
        self.assertEqual(cfg.candidate_cap,90)
        self.assertEqual(cfg.review_cap,2)
        self.assertEqual(cfg.extra_match_passes,1)

if __name__=='__main__':unittest.main()
