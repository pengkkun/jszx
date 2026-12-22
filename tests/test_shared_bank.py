import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock

import pytest

from app import xiyou_keywords as mcp, xiyou_system as xs, short_pair_v150 as engine
from app.lan.server import create_server
from app.lan.word_repo import HttpWordRepository, ManagedWordRepository
from app.shared_bank import supplement, BankSettings
from app.store import Store
from app.worker import GenerateWorker
from app.xiyou_catalog import bank_category, seeds_for, bucket


def package(*phrases):
    return {'data': {'list': [{'searchTerm': p} for p in phrases]}, 'cost_credits': 1}


@pytest.fixture
def host(tmp_path):
    return ManagedWordRepository(tmp_path / 'xiyou.db', 'https://example.invalid/mcp')


@pytest.fixture
def client(host):
    srv = create_server(host, port=0, token='test')
    thread = threading.Thread(target=srv.serve_forever)
    thread.start()
    try:
        yield HttpWordRepository(f'http://127.0.0.1:{srv.server_port}', 'test')
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join()


@pytest.mark.parametrize('category,expected', [
    ('UK女士保暖裤', 'UK裤子'), ('英国女士紧身裤','UK裤子'), ('UK女士连裤袜','UK裤子'),
    ('UK女士卫衣','UK上衣'), ('DE女士外套','DE外套'), ('FR女士运动鞋','FR鞋子'),
    ('意大利睡衣','IT家居服'), ('裤子·保暖裤','DE裤子')])
def test_country_and_major(category, expected):
    assert bank_category(category, 'de_DE') == expected
    assert seeds_for(expected)


@pytest.mark.parametrize('category', ['US女士保暖裤', '男士卫衣', 'UK家具', 'JP女士运动鞋'])
def test_unknown_never_uses_uk_leggings(category):
    with pytest.raises(ValueError):
        bank_category(category)


def test_seeds_isolated():
    assert bucket('winter jackets for women', 'UK', '外套') == 'keyword'
    assert bucket('warm thermal leggings', 'UK', '外套') is None
    assert bucket('warm winter shoes', 'UK', '裤子') is None
    assert bucket('thermal leggings for women uk', 'UK', '裤子') == 'longtail'
    assert bucket('chaussures femme', 'FR', '鞋子') == 'keyword'
    assert bucket('sweatshirt damen', 'DE', '上衣') == 'keyword'
    assert bucket('giacca uomo', 'IT', '外套') is None


def test_lan_cold_concurrent_and_warm(client, host, monkeypatch):
    fetch = Mock(return_value=package('Fleece Leggings', 'warm jackets for women', 'High Waisted'))
    monkeypatch.setattr(mcp, 'fetch_related', fetch)
    personal = [{'phrase': 'fleece leggings', 'kind':'longtail', 'sources':['mine.xlsx']}]
    def run(category):
        return supplement(personal, client, category, 'en_GB')
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(run, ['UK女士保暖裤','UK女士紧身裤','UK女士连裤袜']))
    for merged, key, count, status in results:
        assert key == 'UK裤子' and count == 2 and status['status'] == 'active'
        assert len(merged) == 2
        assert merged[0]['sources'] == ['mine.xlsx', 'xiyou_system']
        assert merged[0]['priority'] == xs.SYSTEM_PRIORITY
        assert not any('jackets' in r['phrase'] for r in merged)
    assert personal[0]['sources'] == ['mine.xlsx']
    assert fetch.call_count == len(seeds_for('UK裤子'))
    assert len(client.categories()) == 1
    assert client.bank_rows('DE裤子') == []
    assert client.bank_rows('UK外套') == []
    assert client.status('UK裤子')['days_left'] == 30
    assert ManagedWordRepository(host.db_path, '').refresh('UK裤子')['keyword_count'] == 1
    assert fetch.call_count == len(seeds_for('UK裤子'))
    with pytest.raises(PermissionError):
        HttpWordRepository(client.base_url, 'bad').refresh('UK裤子')
    with pytest.raises(RuntimeError):
        client.refresh('UK任意词')
    assert fetch.call_count == len(seeds_for('UK裤子'))
    with sqlite3.connect(host.db_path) as db:
        assert db.execute('select distinct base_category from xiyou_word_kv').fetchall() == [('裤子',)]
        assert not db.execute("select 1 from sqlite_master where name in ('products','settings')").fetchone()


def test_exact_expiry_delete_and_retrieve(host, monkeypatch):
    xs.save_buckets(host._store, 'UK裤子', {'keyword':['old'], 'attribute':['old attr']})
    xs.set_words(host._store, 'IT裤子', 'keyword', ['leggings donna'], ttl_days=40)
    with sqlite3.connect(host.db_path) as db:
        start, end = db.execute("SELECT updated_at,expires_at FROM xiyou_word_kv WHERE country='UK'").fetchone()
        assert datetime.fromisoformat(end)-datetime.fromisoformat(start) == timedelta(days=30)
        xs.purge_expired(db, datetime.fromisoformat(end) - timedelta(microseconds=1))
        assert db.execute('SELECT COUNT(*) FROM xiyou_word_kv').fetchone()[0] == 3
        xs.purge_expired(db, datetime.fromisoformat(end))
        assert db.execute('SELECT country FROM xiyou_word_kv').fetchall() == [('IT',)]
    fetch = Mock(return_value=package('winter leggings women'))
    monkeypatch.setattr(mcp, 'fetch_related', fetch)
    host.refresh('UK裤子')
    assert host.words('UK裤子') == ['winter leggings women']
    assert fetch.call_count == len(seeds_for('UK裤子'))


@pytest.mark.parametrize('error', [{'error': 'insufficient_credits'}, {'success': False, 'message':'账户余额不足'}])
def test_no_credits_discards_expired_and_partial_results(host, client, monkeypatch, error):
    xs.set_words(host._store, 'UK裤子', 'keyword', ['old'], ttl_days=-1)
    fetch = Mock(side_effect=[package('warm leggings'), error])
    monkeypatch.setattr(mcp, 'fetch_related', fetch)
    with pytest.raises(mcp.CreditsExhausted, match='额度不足'):
        client.refresh('UK裤子')
    assert fetch.call_count == 2
    assert not client.bank_rows('UK裤子')
    with sqlite3.connect(host.db_path) as db:
        assert db.execute('SELECT count(*) FROM xiyou_word_kv').fetchone()[0] == 0


def test_disabled_and_failed_fallback(tmp_path, host, monkeypatch):
    store = Store(tmp_path/'studio.db')
    personal = [{'phrase':'my term'}]
    monkeypatch.setattr(store,'keywords', lambda:personal)
    worker = GenerateWorker(store,1,[],None,selected_categories=['UK女士保暖裤'],word_repo=host)
    warnings = []
    worker.bank_warning.connect(warnings.append)
    fetch = Mock(side_effect=RuntimeError('quota exceeded'))
    monkeypatch.setattr(mcp, 'fetch_related', fetch)
    assert worker._batch_bank() == personal
    fetch.assert_not_called()
    worker.use_xiyou_system = True
    assert worker._batch_bank() == personal
    assert len(warnings)==1 and '额度不足' in warnings[0]
    assert fetch.call_count == 1
    fetch.side_effect = OSError('network down')
    assert worker._batch_bank() == personal
    assert '网络' in warnings[-1] and '额度不足' not in warnings[-1]


def test_source_boost_and_evidence():
    raw = [{'phrase':'Fleece Leggings for Women', 'sources':['xiyou_system'], 'kind':'longtail'},
           {'phrase':'Waterproof', 'kind':'attribute'}, {'phrase':'Lace Trim','kind':'attribute'},
           {'phrase':'Petite','kind':'attribute'}, {'phrase':'Wide Legged','kind':'attribute'}]
    tags = engine.parse_tags({'category':'leggings'})
    slots, _, _ = engine.build_slots(raw, {'name':'女士保暖裤'}, tags)
    assert not set(r['phrase'] for r in slots['attributes']) & {r['phrase'] for r in raw[1:]}
    term = slots['tails'][0]
    assert engine._xiyou_boost(term)==0
    assert engine._tail_rank(term,tags) < engine._tail_rank(dict(term,sources=[],xiyou_system=False), tags)
    slots,_,_=engine.build_slots(raw,{'name':'女士蕾丝阔腿裤'},tags)
    assert {'Lace Trim','Wide Legged'} <= {r['phrase'] for r in slots['attributes']}


def test_mcp_stream_protocol(tmp_path):
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            item=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append(item)
            if item['method']=='initialize':
                body=b'{"jsonrpc":"2.0","id":1,"result":{}}'
            elif item['method']=='notifications/initialized':
                body=b''
            else:
                res={'content':[{'type':'text','text':json.dumps(package('winter coats for women'))}]}
                body=('data: '+json.dumps({'id':2,'result':res})+'\r\n\r\n').encode()
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream' if body.startswith(b'data') else 'application/json')
            self.end_headers()
            self.wfile.write(body)
    srv=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    t=threading.Thread(target=srv.serve_forever)
    t.start()
    try:
        repo=ManagedWordRepository(tmp_path/'bank.db',f'http://127.0.0.1:{srv.server_port}/mcp')
        repo.refresh('UK外套')
        assert repo.words('UK外套')==['winter coats for women']
        calls=[r['params'] for r in requests if r['method']=='tools/call']
        assert [r['arguments']['keyword'] for r in calls]==list(seeds_for('UK外套'))
        assert all(r['name']=='find_related_keywords' and r['arguments']['country']=='UK' for r in calls)
    finally:
        srv.shutdown()
        srv.server_close()
        t.join()


def test_real_upload_merge_priority_and_roles(tmp_path, host):
    store=Store(tmp_path/'studio.db')
    path=tmp_path/'UK女士保暖裤词库.csv'
    phrase='High Waisted'
    path.write_text(phrase)
    entries=[{'kind':role, 'major':role, 'sources':[path.name], 'normalized':phrase.lower(),
              'phrase':phrase} for role in ('attribute','longtail')]
    lib=store.import_keyword_library(path,entries)
    xs.set_words(host._store,'UK裤子','attribute',[phrase])
    worker=GenerateWorker(store,1,[],None,selected_categories=['UK女士保暖裤'],word_repo=host,
                          use_xiyou_system=True,selected_library_ids=[lib['library_id']])
    merged=worker._batch_bank()
    assert {r['kind'] for r in merged}=={'attribute','longtail'}
    slots, _, _=engine.build_slots(merged, {}, {})
    assert slots['attributes'][0]['xiyou_system']
    assert engine._xiyou_boost(slots['attributes'][0])==0
    assert all('xiyou_system' not in r['sources'] for r in store.keywords())


def test_desktop_shared_settings_and_reconnect(tmp_path, monkeypatch):
    import keyring
    import secrets
    saved={}
    monkeypatch.setattr(keyring, 'set_password', lambda service,name,value: saved.update({name:value}))
    monkeypatch.setattr(keyring, 'get_password', lambda service,name: saved.get(name))
    monkeypatch.delenv('JSZX_LAN_TOKEN',raising=False)
    monkeypatch.delenv('XIYOU_MCP_URL',raising=False)
    main=BankSettings(Store(tmp_path/'studio.db'))
    # Bind the desktop's service to a loopback address in this test.
    monkeypatch.setattr('app.shared_bank.create_server',
                        lambda repo, address, port, token:create_server(repo,'127.0.0.1',0,token))
    other=tmp_path/'client'
    other.mkdir()
    peer=BankSettings(Store(other/'studio.db'))
    key=secrets.token_hex(16)
    try:
        assert main.apply('host','',8765,key,'https://example.invalid/mcp')
        xs.set_words(main.repo._store,'UK裤子','keyword',['thermal leggings'])
        main.stop()
        main=BankSettings(main.store)
        main.start()
        assert main.server
        peer.apply('client',f'http://127.0.0.1:{main.server.server_port}',8765,key)
        rows,_,_,_=supplement([],peer.repo,'UK女士保暖裤','en_GB')
        assert [r['phrase'] for r in rows]==['thermal leggings']
        assert not peer.path.exists()
        assert not main.store.setting('xiyou_mcp_url')
    finally:
        peer.stop()
        main.stop()


@pytest.mark.parametrize('name,key', [
    ('DE女士保暖裤词库.xlsx','DE裤子'), ('FR女士外套.xlsx','FR外套'),
    ('IT女士卫衣.xlsx','IT上衣'), ('UK女鞋词库.xlsx','UK鞋子')])
def test_uploaded_market_does_not_default_to_uk(name,key):
    from app.keyword_library_v102 import classify_library
    assert bank_category(classify_library(name)[2]) == key


def test_expired_refresh_network_failure_stays_empty_and_next_retry_recovers(host, client, monkeypatch):
    xs.set_words(host._store,'UK外套','keyword',['womens coat'],ttl_days=-1)
    fetch=Mock(side_effect=OSError('network down'))
    monkeypatch.setattr(mcp,'fetch_related',fetch)
    with pytest.raises(RuntimeError, match='网络'):
        client.refresh('UK外套')
    assert not client.bank_rows('UK外套')
    fetch.side_effect=None
    fetch.return_value=package('winter coats for women')
    client.refresh('UK外套')
    assert client.words('UK外套')==['winter coats for women']


def test_tights_and_leggings_share_one_package_with_distinct_tags(host):
    assert any('tights' in seed for seed in seeds_for('UK裤子'))
    assert bucket('fleece lined tights for women', 'UK', '裤子') == 'longtail'
    xs.save_buckets(host._store, 'UK裤子', {'keyword':['thermal tights','thermal leggings']})
    personal = [dict(phrase='thermal tights', sources=['mine'])]
    rows, key, count, _ = supplement(personal, host, 'UK女士连裤袜', 'en_GB')
    assert key == 'UK裤子' and count == 2
    assert [(r['xiyou_subcategory'],r['xiyou_position']) for r in rows] == [('tights',1), ('leggings',2)]
    assert rows[0]['sources'] == ['mine','xiyou_system']
