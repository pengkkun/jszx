"""Tests for the reserved LAN repository/API and Gitee update seams."""
import json
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from app.store import Store
from app import xiyou_system as xs
from app.lan.word_repo import (
    LocalWordRepository, HttpWordRepository, build_standalone_wordbank,
)
from app.lan.server import create_server
from app.lan.updater import (
    GiteeUpdateProvider, check_for_updates, is_newer, parse_version,
)

CAT = 'UK女士保暖裤'


@pytest.fixture()
def repo(tmp_path):
    db = tmp_path / 'studio.db'
    store = Store(str(db))
    xs.set_words(store, CAT, 'keyword',
                 ['thermal leggings', 'fleece lined'])
    xs.set_words(store, CAT, 'longtail',
                 ['womens thermal leggings for winter'])
    xs.set_words(store, CAT, 'attribute', [])
    return LocalWordRepository(str(db))


@pytest.fixture()
def http_server(repo):
    srv = create_server(repo, '127.0.0.1', 0, token='secret')
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f'http://127.0.0.1:{port}', srv
    srv.shutdown()
    srv.server_close()


def test_local_repo_reads_kv_words_and_rows(repo):
    assert 'thermal leggings' in repo.words(CAT, 'keyword')
    assert repo.words(CAT, 'longtail') == ['womens thermal leggings for winter']
    cats = repo.categories()
    assert any(c['category'] == CAT and c['country'] == 'UK' for c in cats)
    rows = repo.bank_rows(CAT)
    assert rows and all(r['sources'] == ['xiyou_system'] for r in rows)
    assert any(r['role'] == 'traffic' for r in rows)
    st = repo.status(CAT)
    assert st['keyword_count'] == 2 and st['longtail_count'] == 1


def test_standalone_wordbank_export(tmp_path, repo):
    dest = tmp_path / 'shared' / 'wordbank.db'
    result = build_standalone_wordbank(str(dest), repo.db_path)
    assert result['kv_rows'] >= 3 and dest.exists()
    shared = LocalWordRepository(str(dest))
    assert 'thermal leggings' in shared.words(CAT, 'keyword')
    assert shared.status(CAT)['longtail_count'] == 1


def test_http_repo_and_bearer_auth(http_server):
    base, _ = http_server
    client = HttpWordRepository(base, token='secret')
    assert client.categories()[0]['category'] == CAT
    assert 'fleece lined' in client.words(CAT, 'keyword')
    assert client.bank_rows(CAT)

    bad = HttpWordRepository(base, token='wrong')
    with pytest.raises(PermissionError):
        bad.categories()


def test_http_401_without_token(http_server):
    base, _ = http_server
    req = urllib.request.Request(base + '/api/v1/categories')
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req, timeout=5)
    assert ei.value.code == 401


def test_health_is_open_and_refresh_reserved(http_server):
    base, _ = http_server
    with urllib.request.urlopen(base + '/api/v1/health', timeout=5) as r:
        payload = json.loads(r.read().decode())
    assert payload['ok'] and payload['data']['read_only'] is True

    req = urllib.request.Request(
        base + '/api/v1/wordbank/refresh?category=' + urllib.parse.quote(CAT),
        data=b'{}', method='POST',
        headers={'Authorization': 'Bearer secret'})
    try:
        urllib.request.urlopen(req, timeout=5)
        assert False, 'refresh should be 501'
    except urllib.error.HTTPError as e:
        assert e.code == 501


def test_http_repo_connection_error_is_clear():
    client = HttpWordRepository('http://127.0.0.1:1', timeout=0.2)
    with pytest.raises(ConnectionError):
        client.categories()


def test_version_compare():
    assert parse_version('v0.10.41') == (0, 10, 41)
    assert is_newer('0.10.42', '0.10.41')
    assert not is_newer('0.10.41', '0.10.41')
    assert is_newer('1.0', '0.10.99')


def test_manifest_url_shape():
    p = GiteeUpdateProvider()
    assert p.manifest_url == (
        'https://gitee.com/JXXJSZX/jszx-title-generation/raw/master/update.json')
    assert 'releases/latest' in p.latest_release_api


def test_check_update_available(monkeypatch):
    p = GiteeUpdateProvider()
    monkeypatch.setattr(p, 'fetch_remote', lambda: {
        '_channel': 'gitee-manifest', 'version': '9.9.9',
        'notes': 'test', 'package_url': 'https://x/a.zip', 'sha256': 'abc'})
    info = p.check('0.10.41')
    assert info.available and info.status == 'update_available'
    assert info.package_url.endswith('a.zip') and info.sha256 == 'abc'


def test_check_latest_and_offline(monkeypatch):
    p = GiteeUpdateProvider()
    monkeypatch.setattr(p, 'fetch_remote',
                        lambda: {'version': '0.0.1'})
    info = p.check('0.10.41')
    assert not info.available and info.status == 'latest'

    def boom():
        raise OSError('network down')
    monkeypatch.setattr(p, 'fetch_remote', boom)
    offline = p.check('0.10.41')
    assert not offline.available and offline.status == 'unavailable'
    assert offline.error


def test_apply_is_reserved_not_destructive():
    p = GiteeUpdateProvider()
    with pytest.raises(NotImplementedError):
        p.download_and_stage(object(), '.')
    with pytest.raises(NotImplementedError):
        p.apply_staged('x.zip')


def test_convenience_check_never_raises_without_network(monkeypatch):
    class Fake(GiteeUpdateProvider):
        def fetch_remote(self):
            raise RuntimeError('no release')
    monkeypatch.setattr('app.lan.updater.GiteeUpdateProvider', Fake)
    info = check_for_updates('0.10.41')
    assert info.status == 'unavailable'
