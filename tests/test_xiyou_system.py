# -*- coding: utf-8 -*-
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta

import pytest

from app import xiyou_system as xs
from app import xiyou_keywords as xk


class FakeStore:
    def __init__(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        xk.ensure_schema(self.db)
        self.kv = {}

    @contextmanager
    def conn(self):
        try:
            yield self.db
            self.db.commit()
        finally:
            pass

    def setting(self, key, default=''):
        return self.kv.get(key, default)

    def save_setting(self, key, val):
        self.kv[key] = val

    def keywords(self, **kwargs):
        return []


def test_parse_country_prefix_and_default():
    assert xs.parse_category('DE女士保暖裤') == ('DE', '女士保暖裤')
    assert xs.parse_category('fr 女士保暖裤') == ('FR', '女士保暖裤')
    assert xs.parse_category('UK女士外套') == ('UK', '女士外套')
    assert xs.parse_category('女士保暖裤') == ('UK', '女士保暖裤')
    assert xs.locale_for('IT女士保暖裤') == 'it_IT'


def test_batch_never_synced_then_active_then_expired():
    s = FakeStore()
    st = xs.batch_status(s, 'DE女士保暖裤', today=date(2026, 12, 19))
    assert st['status'] == 'never_synced' and st['needs_sync'] is True
    assert st['expires_at'] is None

    st = xs.mark_synced(s, 'DE女士保暖裤', longtail_count=10, attribute_count=3,
                        credits=1.2)
    assert st['status'] == 'active' and st['days_left'] == 30
    assert st['longtail_count'] == 10 and st['attribute_count'] == 3

    future = date.fromisoformat(st['last_sync']) + timedelta(days=31)
    expired = xs.batch_status(s, 'DE女士保暖裤', today=future)
    assert expired['status'] == 'expired' and expired['needs_sync'] is True
    assert expired['days_left'] == -1


def test_batch_falls_back_to_snapshot_country_fetch():
    s = FakeStore()
    s.db.execute("""INSERT INTO xiyou_keyword_snapshots
        (normalized,phrase,seed,country,match_type,fetched_at)
        VALUES ('a','thermo leggings','seed','FR','exact','2026-12-01T10:00:00')""")
    s.db.commit()
    st = xs.batch_status(s, 'FR女士保暖裤', today=date(2026, 12, 19))
    assert st['last_sync'] == '2026-12-01'
    assert st['expires_at'] == '2026-12-31'
    assert st['status'] == 'active'


def test_system_switch_default_on_and_persist_per_category():
    s = FakeStore()
    assert xs.system_enabled(s, 'UK女士保暖裤') is True
    xs.set_system_enabled(s, 'UK女士保暖裤', False)
    xs.set_system_enabled(s, 'DE女士保暖裤', True)
    assert xs.system_enabled(s, 'UK女士保暖裤') is False
    assert xs.system_enabled(s, 'DE女士保暖裤') is True


def test_boost_and_merge_folds_sources_and_priority():
    base = [{'phrase': 'Fleece Lined Leggings', 'norm': 'fleece lined leggings',
             'sources': ['local.xlsx'], 'priority': 0.8}]
    xy = [{'phrase': 'fleece lined leggings', 'norm': 'fleece lined leggings',
           'sources': ['xiyou'], 'priority': 1.1},
          {'phrase': 'thermal leggings with pockets',
           'norm': 'thermal leggings with pockets', 'sources': ['xiyou'],
           'priority': 0.4}]
    merged = xs.merge_system_bank(base, xy)
    by_norm = {r['norm']: r for r in merged}
    assert len(merged) == 2
    same = by_norm['fleece lined leggings']
    assert 'xiyou' in same['sources'] and 'local.xlsx' in same['sources']
    assert same['xiyou_system'] is True
    assert same['priority'] == xs.SYSTEM_PRIORITY  # boosted above both
    new = by_norm['thermal leggings with pockets']
    assert new['priority'] == xs.SYSTEM_PRIORITY and new['xiyou_system'] is True


@pytest.mark.parametrize('cc,phrase', [
    ('DE', 'gefütterte thermo leggings damen winter'),
    ('FR', 'legging thermique polaire femme hiver'),
    ('IT', 'leggings termici felpati donna inverno'),
])
def test_local_filter_accepts_native_bottom_terms(cc, phrase):
    ok, why = xs._local_filter(cc, phrase)
    assert ok, (cc, why)


@pytest.mark.parametrize('cc,phrase', [
    ('DE', 'herren winter jacke mantel'),
    ('FR', 'manteau homme hiver veste'),
    ('IT', 'giacca uomo invernale cappotto'),
])
def test_local_filter_rejects_men_outerwear(cc, phrase):
    ok, why = xs._local_filter(cc, phrase)
    assert not ok


def test_local_role_attribute_vs_longtail():
    assert xs._local_role('DE', 'gefüttert warm fleece')[0] == 'attribute'
    kind, sub = xs._local_role('FR', 'legging thermique femme taille haute poche')
    assert kind == 'longtail' and sub == '西柚长尾'


def test_kv_key_format_and_classify_buckets():
    assert xs.kv_key('UK女士保暖裤', 'keyword') == 'xiyou:UK:女士保暖裤:keyword'
    assert xs.classify_word('fleece leggings', 'UK') == 'keyword'
    assert xs.classify_word('fleece lined warm', 'UK') == 'attribute'
    long_phrase = ('high waisted fleece lined thermal leggings with pockets '
                   'for women winter yoga running')
    assert len(long_phrase) > xs.KW_MAX_LEN
    assert xs.classify_word(long_phrase, 'UK') == 'longtail'


def test_kv_set_get_dedupe_ttl_and_status():
    s = FakeStore()
    xs.set_words(s, 'UK女士保暖裤', 'keyword',
                 ['Fleece Leggings', 'fleece leggings', '  ', 'warm tights'])
    got = xs.get_words(s, 'UK女士保暖裤', 'keyword')
    assert got == ['Fleece Leggings', 'warm tights']  # norm dedupe, order kept

    st = xs.kv_status(s, 'UK女士保暖裤')
    assert st['status'] == 'active' and st['keyword_count'] == 2
    assert st['expires_at']

    # All reads discard expired stock, including the legacy default read.
    with s.conn() as conn:
        conn.execute("UPDATE xiyou_word_kv SET expires_at='2020-01-01'")
        conn.commit()
    assert xs.kv_status(s, 'UK女士保暖裤')['status'] == 'expired'
    assert xs.get_words(s, 'UK女士保暖裤', 'keyword') == []
    assert xs.get_words(s, 'UK女士保暖裤', 'keyword', fresh_only=True) == []
    assert s.db.execute('SELECT COUNT(*) FROM xiyou_word_kv').fetchone()[0] == 0


def test_kv_bank_rows_are_v150_compatible():
    s = FakeStore()
    xs.set_words(s, 'UK女士保暖裤', 'keyword', ['fleece leggings'])
    xs.set_words(s, 'UK女士保暖裤', 'attribute', ['fleece lined'])
    rows = xs.kv_bank_rows(s, 'UK女士保暖裤')
    by = {r['phrase']: r for r in rows}
    kw = by['fleece leggings']
    assert kw['role'] == 'traffic' and kw['kind'] == 'traffic'
    assert isinstance(kw['id'], int) and kw['id'] < 0
    assert kw['xiyou_system'] is True and kw['priority'] == xs.SYSTEM_PRIORITY
    assert by['fleece lined']['role'] == 'attribute'


def test_system_bank_rows_prefers_kv_over_legacy():
    s = FakeStore()
    assert xs.system_bank_rows(s, 'UK女士保暖裤') == []  # no KV, empty legacy
    xs.set_words(s, 'UK女士保暖裤', 'keyword', ['thermal leggings'])
    rows = xs.system_bank_rows(s, 'UK女士保暖裤')
    assert [r['phrase'] for r in rows] == ['thermal leggings']


@pytest.mark.parametrize('phrase', [
    'wide leg boots for women uk',      # plural boots must be blocked
    'wide leg jeans for women uk',      # denim bottoms, off-category
    'christmas leg warmers for women',  # accessory, not leggings
    'fabletics leggings for women uk', # unlisted brand
])
def test_kv_blocks_plural_off_category(phrase):
    ok, why = xs.kv_accepted(phrase, 'UK')
    assert not ok, (phrase, why)


def test_kv_accepts_target_bottom_phrase():
    ok, _ = xs.kv_accepted('fleece lined leggings women', 'UK')
    assert ok


def test_five_token_search_sentence_is_longtail_not_keyword():
    p = 'warm leggings for women uk'  # 27 chars, 5 tokens
    assert len(p) <= xs.KW_MAX_LEN
    assert xs.classify_word(p, 'UK') == 'longtail'
