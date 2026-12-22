"""Isolated disks and an offline Xiyou provider. Never consume account credits."""
from unittest.mock import Mock
import sqlite3
from pathlib import Path

import pytest

from app import shared_bank, short_pair_v150 as engine, wordbank_path as paths
from app import xiyou_keywords as mcp, xiyou_system as xs
from app.lan.word_repo import ManagedWordRepository
from app.store import Store
from app.sync_uk import sync_uk, main
from app.worker import GenerateWorker
from app.xiyou_catalog import seeds_for


@pytest.fixture
def drives(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    target = tmp_path / 'E' / '西柚系统词库' / 'xiyou.db'
    monkeypatch.setattr(paths, 'fixed_disk', lambda path: True)
    monkeypatch.setattr(paths, 'e_bank', lambda: target)
    monkeypatch.setattr(shared_bank.BankSettings, 'secret', lambda *args: '')
    return Store(), target


def test_copy_once_preserves_ttl_and_original(drives, monkeypatch):
    store, target = drives
    legacy = Path(store.path).with_name('xiyou.db')
    old = ManagedWordRepository(legacy, '')
    xs.set_words(old._store, 'UK裤子', 'keyword', ['thermal leggings'])
    before = old.status('UK裤子')
    settings = shared_bank.BankSettings(store)
    assert settings.path == target
    repo = settings.start()
    assert repo.status('UK裤子') == before
    assert old.words('UK裤子') == ['thermal leggings']
    xs.set_words(repo._store, 'UK裤子', 'keyword', ['warm leggings'])
    assert shared_bank.BankSettings(store).start().words('UK裤子') == ['warm leggings']
    assert old.words('UK裤子') == ['thermal leggings']
    monkeypatch.setattr(paths, 'fixed_disk', lambda path: False)
    with pytest.raises(OSError, match='E 盘'):
        shared_bank.BankSettings(store).start()
    assert main([]) == 1


def test_no_e_disk_and_client_do_not_create_e_bank(drives, monkeypatch):
    store, target = drives
    store.save_setting('wordbank_mode', 'client')
    settings = shared_bank.BankSettings(store)
    monkeypatch.setattr(settings, 'secret', lambda name: 'local-test')
    settings.start()
    assert not target.exists()
    monkeypatch.setattr(paths, 'fixed_disk', lambda path: False)
    assert paths.desktop_path(store) == Path(store.path).with_name('xiyou.db')


def test_no_accidental_business_database_migration(drives):
    store, target = drives
    with pytest.raises(ValueError, match='其他数据表'):
        paths.prepare_e_bank(target, Path(store.path))
    assert not target.exists()


def test_sync_fetch_reopen_and_use_in_title(drives, monkeypatch, capsys):
    store, target = drives
    monkeypatch.setenv('XIYOU_MCP_TOKEN', 'test-only')
    assert mcp.env_mcp_url() == 'https://mcp.xydc.com/mcp?mcp_token=test-only'
    terms = ['Fleece Lined Leggings for Women UK', 'High Waisted Warm Thermal Trousers',
             'thermal leggings', 'High Waisted', 'mens trousers', 'thermal jackets']
    fetch = Mock(return_value={'data': {'list': [{'searchTerm': p} for p in terms]}})
    monkeypatch.setattr(mcp, 'fetch_related', fetch)
    assert main([]) == 0
    output = capsys.readouterr().out
    assert 'test-only' not in output and '回读成功' in output
    assert [call.args[1] for call in fetch.call_args_list] == list(seeds_for('UK裤子'))
    assert all(c.kwargs['country'] == 'UK' for c in fetch.call_args_list)
    with sqlite3.connect(target) as db:
        assert db.execute('pragma integrity_check').fetchone() == ('ok',)
        assert db.execute('select distinct country,base_category from xiyou_word_kv').fetchall() == [('UK','裤子')]
    assert len(sync_uk(target, lambda: pytest.fail('warm cache requested a secret'))) == 4
    settings = shared_bank.BankSettings(store)
    worker = GenerateWorker(store, 1, [], None, selected_categories=['UK女士保暖裤'],
                            use_xiyou_system=True, word_repo=settings.start())
    rows = worker._batch_bank()
    assert {r['phrase'] for r in rows} == set(terms[:4])
    tags = engine.parse_tags({'material': 'fleece'})
    slots, _, _ = engine.build_slots(rows, {'name': '女士高腰加绒保暖裤'}, tags)
    sourced = [r for r in slots['tails'] if r.get('xiyou_system')]
    result = engine.compose_title(sourced, tags)
    assert result['ok'] and {result['t1'], result['t2']} == set(terms[:2])
    assert fetch.call_count == len(seeds_for('UK裤子'))


def test_sync_no_credits_no_partial_rows(drives, monkeypatch, capsys):
    _, target = drives
    monkeypatch.setenv('XIYOU_MCP_TOKEN', 'test-only')
    fetch = Mock(side_effect=[{'data': {'list': [{'searchTerm': 'thermal leggings'}]}},
                              {'success': False, 'message': '额度不足'}])
    monkeypatch.setattr(mcp, 'fetch_related', fetch)
    assert main([]) == 1
    assert '额度不足' in capsys.readouterr().out
    assert not ManagedWordRepository(target, '').bank_rows('UK裤子')


def test_attributes_alone_are_not_a_usable_package(drives, monkeypatch):
    _, target = drives
    monkeypatch.setenv('XIYOU_MCP_TOKEN', 'test-only')
    monkeypatch.setattr(mcp, 'fetch_related', Mock(return_value={
        'data': {'list': [{'searchTerm': 'High Waisted'}]}}))
    assert main([]) == 1
    assert ManagedWordRepository(target, '').status('UK裤子')['needs_sync']
