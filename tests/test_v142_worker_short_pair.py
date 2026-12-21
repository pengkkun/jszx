from unittest.mock import patch

from app.store import Store
from app.worker import GenerateWorker
from app.families import common_facts
from tests.test_v136_short_writer import OBJ, TITLE, HIGHLIGHT


def _worker(tmp_path, backend='deepseek'):
    store = Store(tmp_path / 'worker.db')
    store.upsert_products([{
        'sku': 'test', 'name': 'Test Product', 'category': 'UK女士卫衣',
        'attributes': {'site_locale': 'en_GB'}, 'images': ['https://example.invalid/y.jpg'],
    }])
    worker = GenerateWorker(store, 1, ['test'], None, mode='short_pair', backend=backend)
    return store, worker


def test_short_pair_persists_title_and_highlight(tmp_path):
    store, worker = _worker(tmp_path)
    members = store.products()
    group = common_facts(members, 'test')
    rep = {
        'result': {'title': TITLE, 'highlight': HIGHLIGHT, 'mechanical_pass': True,
                   'issues': [], 'characters': 66, 'highlight_characters': 123, 'assigned': OBJ},
        'assigned': {'writer_rule_version': 'v142_short_pair_comma_groups', 'backend': 'deepseek'},
        'candidates': [], 'image_count': 1,
    }
    with patch('app.short_pair_v142.run_short_pair', return_value=rep), \
         patch('app.worker.SHORT_PAIR_ENGINE', 'v142'):
        status, detail = worker._process_short_pair('test', members, group, [])
    assert status == '完成', detail
    draft = store.draft('test')
    assert draft['title'] == TITLE
    assert draft['bullets'] == [HIGHLIGHT]
    assert draft['assigned']['backend'] == 'deepseek'
    assert not draft['issues']


def test_short_pair_failure_keeps_draft_with_issues(tmp_path):
    store, worker = _worker(tmp_path)
    members = store.products()
    group = common_facts(members, 'test')
    rep = {
        'result': {'title': 'Bad', 'highlight': 'x' * 120, 'mechanical_pass': False,
                   'issues': ['标题 3 字符，要求 65–75'], 'assigned': OBJ},
        'assigned': {'writer_rule_version': 'v142_short_pair_comma_groups'},
        'candidates': [], 'image_count': 1,
    }
    with patch('app.short_pair_v142.run_short_pair', return_value=rep), \
         patch('app.worker.SHORT_PAIR_ENGINE', 'v142'):
        status, detail = worker._process_short_pair('test', members, group, [])
    assert status == '失败'
    draft = store.draft('test')
    assert any('65–75' in x for x in draft['issues'])
