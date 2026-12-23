"""English import, review and the UK batch boundary. Never contact an API."""

import json
from unittest.mock import Mock

import pytest
from openpyxl import Workbook

from app import keyword_index as idx
from app import llm, uk_upper
from app.keyword_library_v102 import read_upload
from app.store import Store
from app.worker import GenerateWorker

CORE = {
    'role': 'core',
    'major': '外套',
    'head': 'jacket',
    'meaning': '衬衫式夹克',
    'applicable': '衬衫式外套',
}
CFG = llm.AIConfig(api_key='mock')


def upload(db, path, rows, sheet='Sheet'):
    book = Workbook()
    book.active.title = sheet
    for row in rows:
        book.active.append(row)
    book.save(path)
    entries, _ = read_upload(path)
    return db.import_keyword_library(path, iter(entries))['library_id']


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, 'chat', Mock(side_effect=AssertionError('unexpected API request')))
    return Store(tmp_path / 'local.db')


def test_parallel_headers_and_distinct_counts(db, tmp_path):
    file = tmp_path / '试用.xlsx'
    lib = upload(
        db,
        file,
        [
            ['大词', '属性词', '长尾词', '搜索量'],
            ['Jackets', 'Fluffy', 'Winter Jackets for Women', 312],
            ['Jacket', 'Zipper', 'Fleece-lined leggings', 109],
        ],
    )
    rows = idx.indexed_rows(db, [lib])
    assert idx.summary(rows) == {'phrases': 6, 'heads': 2, 'attributes': 4, 'longtails': 2, 'pending': 0}
    by_phrase = {r['phrase']: r for r in rows}
    assert by_phrase['Winter Jackets for Women']['heads'] == ['jacket']
    assert by_phrase['Winter Jackets for Women']['attributes'] == ['winter']
    assert by_phrase['Winter Jackets for Women']['roles'] == ['longtail']
    assert by_phrase['Fluffy']['roles'] == ['attribute']
    assert 'B2' in by_phrase['Fluffy']['origins']
    assert by_phrase['Jackets']['roles'] == ['core']
    assert any(r['volume'] == 312 for r in db.keywords_from_libraries([lib]))
    llm.chat.assert_not_called()


@pytest.mark.parametrize(
    'phrase,head,attribute',
    [
        ('Puffer Jacket', 'jacket', 'puffer'),
        ('Jean Jackets', 'jacket', 'jean'),
        ('Legging', 'leggings', None),
        ('Hoodies', 'hoodie', None),
        ('T-Shirts', 't-shirt', None),
        ('Winter Tights', 'tights', 'winter'),
        ('Waterproof Raincoats', 'raincoat', 'waterproof'),
    ],
)
def test_compounds(phrase, head, attribute):
    x = idx.analyse(phrase)
    assert x['heads'] == [head]
    if attribute:
        assert attribute in x['attributes']


def test_outerwear_new_terms_not_lost_or_auto_approved(db, tmp_path):
    words = [
        'Shacket',
        'Shackets',
        'Duster',
        'Winter Anoraks for Women',
        'Peacoat',
        'Cape',
        'Cagoule',
        'Winter Jackets for Women',
    ]
    lib = upload(db, tmp_path / 'UK女士外套词表.xlsx', [['核心词']] + [[t] for t in words], '核心词属性词')
    rows = idx.indexed_rows(db, [lib])
    assert {r['candidate'] for r in rows if r['candidate']} == {
        'shacket',
        'duster',
        'anorak',
        'peacoat',
        'cape',
        'cagoule',
    }
    assert idx.summary(rows)['pending'] == 6
    assert all(r['roles'] == ['core'] for r in rows)
    assert any('核心词属性词!A2' in r['origins'] for r in rows)
    assert any(r['role'] == 'longtail' and r['heads'] == ['jacket'] for r in rows)


def test_migration_replace_shared_decisions_and_clear(db, tmp_path):
    name = tmp_path / 'first.xlsx'
    a = upload(db, name, [['关键词'], ['Shacket'], ['Jacket']])
    idx.confirm(db, 'shacket', CORE)
    b = upload(db, tmp_path / 'second.xlsx', [['关键词'], ['Shackets'], ['Jacket']])
    with db.conn() as c:
        c.execute("UPDATE keyword_analysis SET version=-1, analysis='{}'")
        c.execute("DELETE FROM keyword_analysis WHERE term='shacket'")
    db = Store(db.path)
    rows = idx.indexed_rows(db, [a, b])
    assert len(rows) == 3 and all(r['heads'] == ['jacket'] for r in rows)
    jacket = next(r for r in rows if r['phrase'] == 'Jacket')
    assert 'first.xlsx' in jacket['origins'] and 'second.xlsx' in jacket['origins']
    assert upload(db, name, [['关键词'], ['Cape']]) == a
    assert [r['phrase'] for r in idx.indexed_rows(db, [a])] == ['Cape']
    assert idx.summary(idx.indexed_rows(db, [b]))['pending'] == 0
    idx.confirm(db, 'shacket', None)
    assert idx.summary(idx.indexed_rows(db, [b]))['pending'] == 1
    idx.confirm(db, 'shacket', {'role': 'other', 'major': '其他'})
    db.clear_keywords()
    with db.conn() as c:
        for table in ('keyword_analysis', 'keyword_decisions'):
            assert not c.execute(f'SELECT 1 FROM {table}').fetchone()
    assert not idx.indexed_rows(db, [a, b])


def test_opt_in_suggestions_with_local_validation_and_reuse(db, tmp_path, monkeypatch):
    a = upload(
        db, tmp_path / 'private.xlsx', [['关键词'], ['Winter Shackets for Women'], ['Cape'], ['Peacoat']]
    )
    reply = {
        'items': [
            dict(CORE, term='shacket'),
            dict(CORE, term='peacoat', head='unsupported'),
            dict(CORE, term='cape', meaning='<script>'),
            dict(CORE, term='duster'),
        ]
    }
    fake = Mock(return_value=json.dumps(reply))
    monkeypatch.setattr(llm, 'chat', fake)
    assert idx.suggest(db, CFG, ['shacket', 'shacket', 'cape', 'peacoat', 'duster']) == 1
    args, opts = fake.call_args
    assert opts['max_attempts'] == 1 and opts['model'] == CFG.model
    assert json.loads(args[1][1]['content'])['terms'] == ['shacket', 'cape', 'peacoat']
    assert 'Winter Shackets' not in str(args[1]) and 'private.xlsx' not in str(args[1])
    assert idx.suggest(db, CFG, ['shacket']) == 0
    rows = idx.indexed_rows(db, [a])
    assert idx.summary(rows)['heads'] == 0 and idx.summary(rows)['pending'] == 3
    assert [r['candidate'] for r in rows if r['state'] == 'suggested'] == ['shacket']
    idx.confirm(db, 'shacket', CORE)
    assert idx.suggest(db, CFG, ['shacket']) == 0
    assert fake.call_count == 1
    assert idx.summary(idx.indexed_rows(db, [a]))['longtails'] == 1


def test_no_automatic_promotion_or_override_on_error(db, tmp_path, monkeypatch):
    a = upload(db, tmp_path / 'a.xlsx', [['关键词'], ['Cape'], ['Shackets']])
    for words in ([], ['bad@example.org'], ['bad 123'], ['a' + chr(97 + i) + 'a' for i in range(25)]):
        with pytest.raises(ValueError):
            idx.suggest(db, CFG, words)
    with pytest.raises(llm.AIError):
        idx.suggest(db, llm.AIConfig(demo=True), ['cape'])
    llm.chat.assert_not_called()
    monkeypatch.setattr(llm, 'chat', Mock(return_value='{"items":[]}'))
    with pytest.raises(llm.AIError):
        idx.suggest(db, CFG, ['cape'])
    assert idx.summary(idx.indexed_rows(db, [a]))['pending'] == 2

    def late(*args, **kw):
        idx.confirm(db, 'shacket', CORE)
        return json.dumps({'items': [{'term': 'shacket', 'role': 'other', 'major': '其他'}]})

    monkeypatch.setattr(llm, 'chat', late)
    assert idx.suggest(db, CFG, ['shacket']) == 0
    assert idx.summary(idx.indexed_rows(db, [a]))['heads'] == 1


def test_worker_only_matches_approved_alias_for_supported_item(db, tmp_path, monkeypatch):
    lib = upload(db, tmp_path / 'UK女士外套词表.xlsx', [['关键词'], ['Shacket'], ['Waterproof Shackets']])

    def bank(category='UK女士外套'):
        return GenerateWorker(
            db, 0, [], CFG, selected_categories=[category], selected_library_ids=[lib], mode='short_pair'
        )._batch_bank()

    assert not bank()
    monkeypatch.setattr(llm, 'chat', Mock(return_value=json.dumps({'items': [dict(CORE, term='shacket')]})))
    assert idx.suggest(db, CFG, ['shacket']) == 1
    assert not bank()
    idx.confirm(db, 'shacket', dict(CORE, head=''))
    assert not bank()
    idx.confirm(db, 'shacket', CORE)
    rows = bank()
    assert {r['matched_alias'] for r in rows} == {'jacket', 'waterproof jacket'}
    assert not bank('UK女士上衣')
    facts = {'features': {}, 'eligible': ['jacket', 'coat']}
    assert uk_upper.match_heads(rows, facts) == 1
    assert facts['core_heads'] == ['jacket']
    assert 'Shacket' in facts['head_sources']['jacket']['sources'][0]
    with pytest.raises(llm.AIError):
        uk_upper.match_heads(rows, {'features': {}, 'eligible': ['coat']})
    with pytest.raises(ValueError):
        idx.confirm(db, 'shacket', dict(CORE, major='裤子'))
    idx.confirm(db, 'shacket', {'role': 'attribute', 'major': '外套'})
    assert not bank()
    assert all('shacket' in r['attributes'] for r in idx.indexed_rows(db, [lib]))
    assert all(r['kind'] == 'core' for r in db.keywords_from_libraries([lib]))


@pytest.mark.parametrize(
    'filename,noun', [('UK女士保暖裤词表.xlsx', 'Leggings'), ('UK女士外套词表.xlsx', 'Jackets')]
)
def test_simple_layout_under_legacy_name(db, tmp_path, filename, noun):
    lib = upload(
        db,
        tmp_path / filename,
        [['大词', '属性词', '长尾词'], [noun, 'Warm', 'Winter ' + noun]],
        '核心词属性词',
    )
    assert {r['phrase']: r['roles'] for r in idx.indexed_rows(db, [lib])} == {
        noun: ['core'],
        'Warm': ['attribute'],
        'Winter ' + noun: ['longtail'],
    }


def test_bilingual_grid_with_numeric_header(db, tmp_path):
    lib = upload(
        db,
        tmp_path / 'book.xlsx',
        [['关键词', '释义', '材质', '释义', 120], ['Jacket', '夹克', 'Wool', '羊毛', 99]],
        '词根属性',
    )
    assert {r['phrase'] for r in idx.indexed_rows(db, [lib])} == {'Jacket', 'Wool'}


def test_bottoms_confirmed_alias_is_scoped_and_traceable(db, tmp_path):
    from app.uk_pair import _index

    lib = upload(db, tmp_path / 'trousers.xlsx', [['关键词'], ['Jegging'], ['Winter Jeggings']])
    idx.confirm(db, 'jegging', {'role': 'core', 'major': '裤子', 'head': 'leggings'})
    rows = idx.apply_to_bank(db, db.keywords_from_libraries([lib]), 'UK女士保暖裤')
    pool, _ = _index(rows, {'category': 'leggings', 'features': {}, 'core_heads': ['leggings']}, [])
    assert list(pool) == ['leggings']
    assert any('Jegging' in s for s in pool['leggings'])
