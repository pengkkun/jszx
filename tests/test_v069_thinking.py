"""v0.7.3: official DeepSeek thinking is explicitly disabled."""
import unittest
from unittest.mock import Mock, patch

from app.llm import AIConfig, chat, extract_json, AIError


def fake_response(text, reason='stop', thoughts='internal reasoning text'):
    r = Mock(status_code=200)
    r.json.return_value = {'choices': [{
        'message': {'content': text, 'reasoning_content': thoughts},
        'finish_reason': reason,
    }]}
    return r


def client_with(responses):
    client = Mock()
    client.post.side_effect = responses
    manager = Mock()
    manager.__enter__ = Mock(return_value=client)
    manager.__exit__ = Mock(return_value=False)
    return manager, client


class ThinkingModeTests(unittest.TestCase):
    def setUp(self):
        self.ds = AIConfig(base_url='https://api.deepseek.com',
                           api_key='TEST_NOT_REAL', model='deepseek-flash')
        self.msg = [{'role': 'system', 'content': 'Return JSON.'},
                    {'role': 'user', 'content': 'Return JSON.'}]

    def test_thinking_is_disabled_for_title_json_and_reasoning_not_parsed(self):
        cm, client = client_with([fake_response('{"title":"Womens Sweatshirt"}',
                                                thoughts='ignore this explanation {bad}')])
        with patch('app.llm.httpx.Client', return_value=cm):
            data = extract_json(chat(self.ds, self.msg, json_mode=True, max_tokens=750))
        self.assertEqual(data['title'], 'Womens Sweatshirt')
        body = client.post.call_args.kwargs['json']
        self.assertEqual(body['thinking'], {'type': 'disabled'})
        self.assertNotIn('reasoning_effort', body)
        self.assertEqual(body['response_format'], {'type': 'json_object'})
        self.assertGreaterEqual(body['max_tokens'], 2200)
        self.assertNotIn('temperature', body)

    def test_thinking_disabled_for_nonjson_image_or_connection_requests(self):
        cm, client = client_with([fake_response('OK')])
        with patch('app.llm.httpx.Client', return_value=cm):
            self.assertEqual(chat(self.ds, self.msg, thinking_effort='low'), 'OK')
        body = client.post.call_args.kwargs['json']
        self.assertEqual(body['thinking'], {'type': 'disabled'})
        self.assertNotIn('reasoning_effort', body)
        self.assertNotIn('response_format', body)

    def test_reasoning_budget_exhausted_retries_with_larger_budget(self):
        cm, client = client_with([
            fake_response(None, reason='length'),
            fake_response('{"ok":true}', reason='stop'),
        ])
        with patch('app.llm.httpx.Client', return_value=cm):
            result = chat(self.ds, self.msg, max_tokens=700, json_mode=True)
        self.assertEqual(extract_json(result), {'ok': True})
        calls = client.post.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertGreater(calls[1].kwargs['json']['max_tokens'],
                           calls[0].kwargs['json']['max_tokens'])

    def test_thought_only_empty_answer_retries(self):
        cm, client = client_with([
            fake_response('', reason='stop'),
            fake_response('{"valid":true}', reason='stop'),
        ])
        with patch('app.llm.httpx.Client', return_value=cm):
            self.assertEqual(extract_json(chat(self.ds, self.msg, json_mode=True)),
                             {'valid': True})
        self.assertEqual(client.post.call_count, 2)

    def test_non_deepseek_gateway_keeps_compatible_old_request(self):
        cfg = AIConfig(base_url='https://custom-example.com/v1',
                       api_key='TEST_NOT_REAL', model='custom-ai')
        cm, client = client_with([fake_response('{"ok":true}')])
        with patch('app.llm.httpx.Client', return_value=cm):
            chat(cfg, self.msg, json_mode=True)
        body = client.post.call_args.kwargs['json']
        self.assertNotIn('thinking', body)
        self.assertNotIn('reasoning_effort', body)
        self.assertEqual(body['temperature'], 0.35)
        self.assertEqual(body['max_tokens'], 1800)

    def test_cached_stage_version_prevents_reusing_nonthinking_selection(self):
        from app.stage_cache import key
        self.assertEqual(len(key('select_terms', {'name':'Sweatshirt'})), 64)
        from app.stage_cache import CACHE_VERSION
        self.assertIn('thinking-disabled', CACHE_VERSION)


if __name__ == '__main__':
    unittest.main()
