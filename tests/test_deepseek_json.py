"""Deterministic API protocol tests; no external API key or network required."""
import unittest
from unittest.mock import Mock, patch
from app.llm import AIConfig, AIError, chat, extract_json
from app.copywriter import _json_call


class DeepSeekJSONTests(unittest.TestCase):
    def setUp(self):
        self.cfg = AIConfig(base_url='https://api.deepseek.com', api_key='FAKE_TEST_KEY', model='deepseek-flash')

    def client(self, responses):
        mock_client=Mock()
        mock_client.post.side_effect=responses
        cm=Mock()
        cm.__enter__=Mock(return_value=mock_client)
        cm.__exit__=Mock(return_value=False)
        return cm,mock_client

    @staticmethod
    def response(content,finish_reason='stop'):
        r=Mock(status_code=200)
        r.json.return_value={'choices':[{'message':{'content':content},'finish_reason':finish_reason}]}
        return r

    def test_json_mode_and_thinking_disabled_on_deepseek(self):
        cm,c=self.client([self.response('{"title":"Hello"}')])
        with patch('app.llm.httpx.Client',return_value=cm):
            val=_json_call(self.cfg,'Return JSON',{'x':1})
        self.assertEqual(val,{'title':'Hello'})
        payload=c.post.call_args.kwargs['json']
        self.assertEqual(payload['model'],'deepseek-flash')
        self.assertEqual(payload['response_format'],{'type':'json_object'})
        self.assertEqual(payload['thinking'],{'type':'disabled'})
        self.assertNotIn('reasoning_effort',payload)
        self.assertGreaterEqual(payload['max_tokens'],2200)
        self.assertNotIn('temperature',payload)

    def test_connection_test_not_forced_json(self):
        cm,c=self.client([self.response('OK')])
        with patch('app.llm.httpx.Client',return_value=cm):
            self.assertEqual(chat(self.cfg,[{'role':'user','content':'Reply OK'}]),'OK')
        self.assertNotIn('response_format',c.post.call_args.kwargs['json'])
        self.assertEqual(c.post.call_args.kwargs['json']['thinking'],{'type':'disabled'})
        self.assertNotIn('reasoning_effort',c.post.call_args.kwargs['json'])

    def test_empty_response_retried_once(self):
        cm,c=self.client([self.response(''),self.response('{"passed":true}')])
        with patch('app.llm.httpx.Client',return_value=cm):
            val=_json_call(self.cfg,'Return JSON',{})
        self.assertEqual(val['passed'],True)
        self.assertEqual(c.post.call_count,2)

    def test_invalid_json_retried_once(self):
        cm,c=self.client([self.response('Hello!'),self.response('{"passed":true}')])
        with patch('app.llm.httpx.Client',return_value=cm):
            self.assertEqual(_json_call(self.cfg,'Return JSON',{}),{'passed':True})
        self.assertEqual(c.post.call_count,2)

    def test_truncated_response_gives_specific_error(self):
        cm,c=self.client([self.response('{"incomplete":',finish_reason='length'),
                          self.response('{"incomplete":',finish_reason='length'),
                          self.response('{"incomplete":',finish_reason='length')])
        with patch('app.llm.httpx.Client',return_value=cm):
            with self.assertRaisesRegex(AIError, '输出被截断'):
                _json_call(self.cfg,'Return JSON',{})

    def test_fenced_and_prose_json(self):
        self.assertEqual(extract_json('```json\n{"good": 1}\n```'),{'good':1})
        self.assertEqual(extract_json('Result: {"good": 2}\nOther text'),{'good':2})

    def test_wrong_json_top_level_is_explained(self):
        with self.assertRaisesRegex(AIError, '顶层不是对象'):
            extract_json('[1, 2, 3]')

if __name__ == '__main__':unittest.main()
