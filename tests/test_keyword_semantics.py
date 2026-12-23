"""User libraries, local suggestions and batch filtering. No external service."""

from unittest.mock import Mock

import pytest
from test_keyword_index import upload

from app import keyword_index as idx
from app import llm, shared_bank
from app.store import Store
from app.worker import GenerateWorker


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, 'chat', Mock(side_effect=AssertionError('unexpected API request')))
    return Store(tmp_path / 'semantic.db')


def by_phrase(db, *ids):
    return {x['phrase']: x for x in idx.indexed_rows(db, ids)}


def worker(db, ids, shared=False):
    return GenerateWorker(
        db,
        0,
        [],
        llm.AIConfig(),
        selected_categories=['UK女士外套'],
        selected_library_ids=ids,
        mode='short_pair',
        use_xiyou_system=shared,
        word_repo=object(),
    )


def test_fresh_shoe_library_learns_from_distinct_contexts(db, tmp_path):
    assert idx.indexed_rows(db, []) == []
    words = [
        'Loafers',
        'Black Loafers',
        'Leather Loafer',
        'Platform',
        'Platform Boots',
        'Platform Shoes',
        'Padel',
        'Trainers for Padel',
        'Shoes for Padel',
        'Winter Hiking Boots for Women',
        'Soft Leather Moccasins',
        'Dog Walking Boots',
        'Wedding Guest Dresses',
    ]
    lib = upload(db, tmp_path / 'UK鞋子.xlsx', [['关键词']] + [[w] for w in words])
    rows = by_phrase(db, lib)
    assert rows['Loafers']['candidate'] == 'loafer' and rows['Loafers']['hint'] == 'core'
    assert rows['Platform']['hint'] == 'attribute'
    assert rows['Padel']['hint'] == 'scene'
    assert rows['Soft Leather Moccasins']['hint'] == ''
    assert rows['Dog Walking Boots']['scenes'] == ['dog walking']
    assert rows['Wedding Guest Dresses']['scenes'] == ['wedding guest']
    r = rows['Winter Hiking Boots for Women']
    assert (r['heads'], r['attributes'], r['scenes'], r['role']) == (
        ['boot'],
        ['winter'],
        ['hiking'],
        'longtail',
    )
    assert r['roles'] == ['core']
    assert idx.semantic_summary(list(rows.values()))['hints'] == 3
    assert not rows['Loafers']['heads']
    for t, role in [('loafer', 'core'), ('padel', 'scene'), ('platform', 'attribute')]:
        idx.confirm(db, t, {'role': role, 'major': '鞋子'})
    rows = by_phrase(Store(db.path), lib)
    assert rows['Black Loafers']['heads'] == ['loafer']
    assert rows['Platform Boots']['attributes'] == ['platform']
    assert rows['Shoes for Padel']['scenes'] == ['padel']
    assert rows['Padel']['state'] == 'confirmed'
    idx.confirm(db, 'padel', None)
    assert by_phrase(db, lib)['Padel']['hint'] == 'scene'
    llm.chat.assert_not_called()


def test_conflicting_roles_and_scoped_evidence(db, tmp_path):
    a = upload(
        db, tmp_path / 'a.xlsx', [['关键词'], ['Platform'], ['Leather Platform'], ['Platform Boots']]
    )
    b = upload(db, tmp_path / 'b.xlsx', [['关键词'], ['Black Platform'], ['Platform Shoes']])
    assert not by_phrase(db, a)['Platform']['hint']
    mixed = by_phrase(db, a, b)['Platform']
    assert not mixed['hint'] and '冲突' in mixed['reason']
    assert not mixed['heads']


def test_custom_columns_filter_on_selection_replacement_and_after_merge(db, tmp_path, monkeypatch):
    labels = tmp_path / 'rules.xlsx'
    a = upload(db, labels, [['场景词', '禁用词'], ['Trail Race', 'Magic Fit']])
    b = upload(
        db,
        tmp_path / 'other.xlsx',
        [
            ['关键词'],
            ['Trail Race Jacket'],
            ['Magic-Fit Jacket'],
            ['Magic Fitness Jacket'],
            ['Nike Jacket'],
            ['Under-Armour Coat'],
            ['Pumace Coat'],
        ],
    )
    rows = by_phrase(db, a, b)
    assert rows['Trail Race Jacket']['scenes'] == ['trail race']
    assert rows['Magic-Fit Jacket']['blocked'] == ['magic fit']
    assert rows['Magic-Fit Jacket']['heads'] == []
    assert rows['Under-Armour Coat']['blocked'] == ['under armour']
    assert not rows['Pumace Coat']['blocked']
    assert not by_phrase(db, b)['Magic-Fit Jacket']['blocked']
    assert rows['Magic Fit']['origins'].endswith('B2')

    def fake_merge(base, *args):
        return (
            base + [{'phrase': 'Magic Fit Coat'}, {'phrase': 'Adidas Coat'}, {'phrase': 'Green Jacket'}],
            'UK',
            3,
            {'expires_at': 'later'},
        )

    monkeypatch.setattr(shared_bank, 'supplement', fake_merge)
    merged = {r['phrase'] for r in worker(db, [a, b], True)._batch_bank()}
    assert merged == {'Green Jacket', 'Magic Fitness Jacket', 'Trail Race Jacket', 'Pumace Coat'}
    assert 'Magic-Fit Jacket' in {r['phrase'] for r in worker(db, [b])._batch_bank()}
    assert upload(db, labels, [['禁用词'], ['Other Brand']]) == a
    assert not by_phrase(db, a, b)['Magic-Fit Jacket']['blocked']


def test_accessories_do_not_supply_clothing_heads(db, tmp_path):
    negative = [
        'Coat Rack',
        'Black Coat Hooks',
        'Trouser Hangers',
        'Hangers for Trousers',
        'Car Boot Liner',
        'Waterproof Coating for Wood',
    ]
    positives = ['Coat with Stand Collar', 'Coat Stand Collar', 'Tracksuit', 'Walking Boots']
    a = upload(db, tmp_path / 'words.xlsx', [['关键词']] + [[t] for t in negative + positives])
    rows = by_phrase(db, a)
    assert all(rows[t]['role'] == 'unrelated' and not rows[t]['heads'] for t in negative)
    assert all(rows[t]['heads'] for t in positives)
    assert not set(negative).intersection(r['phrase'] for r in worker(db, [a])._batch_bank())


def test_earlier_confirmation_of_a_new_scene_survives_upgrade(db, tmp_path):
    a = upload(db, tmp_path / 'a.xlsx', [['关键词'], ['Padel'], ['Wedding']])
    with db.conn() as c:
        c.execute(
            "UPDATE keyword_analysis SET version=5,term='wedding',analysis='{}' WHERE keyword_id IN (SELECT id FROM keywords WHERE normalized='wedding')"
        )
    idx.confirm(db, 'wedding', {'role': 'attribute', 'major': '其他'})
    db = Store(db.path)
    r = by_phrase(db, a)['Wedding']
    assert r['state'] == 'confirmed' and r['attributes'] == ['wedding']
    idx.confirm(db, 'wedding', None)
    assert by_phrase(db, a)['Wedding']['scenes'] == ['wedding']


@pytest.mark.parametrize('filename', ['UK女士外套词表.xlsx', 'UK女士保暖裤词表.xlsx'])
def test_explicit_rules_in_flat_workbooks_with_special_names(db, tmp_path, filename):
    lib = upload(
        db,
        tmp_path / filename,
        [
            ['大词', '场景词', '禁用词', '长尾词'],
            ['Boots', 'Trail Running', 'Example Brand', 'Example Brand Boots'],
        ],
        '核心词属性词',
    )
    rows = by_phrase(db, lib)
    assert rows['Trail Running']['scenes'] == ['trail running']
    assert rows['Example Brand Boots']['role'] == 'blocked'
    assert rows['Boots']['heads'] == ['boot']


def test_separate_rule_sheet_in_specialist_workbook(db, tmp_path):
    from openpyxl import Workbook

    from app.keyword_library_v102 import read_upload

    path = tmp_path / 'UK女士外套词表.xlsx'
    book = Workbook()
    book.active.title = '核心词属性词'
    book.active.append(['核心词', '中文'])
    book.active.append(['Jacket', '夹克'])
    book.active.append(['Magic Jacket', '夹克'])
    book.create_sheet('词表规则').append(['禁用词'])
    book['词表规则'].append(['Magic'])
    book.save(path)
    entries, _ = read_upload(path)
    lib = db.import_keyword_library(path, entries)['library_id']
    rows = by_phrase(db, lib)
    assert rows['Magic Jacket']['blocked'] == ['magic']
    assert rows['Jacket']['roles'] == ['core']
