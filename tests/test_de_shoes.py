"""DE shoe import, cache, local generation and export contract without network calls."""

import json
from unittest.mock import Mock

import pytest
from openpyxl import Workbook

from app import de_shoes as de
from app import pair_contract, short_pair_v150
from app.de_shoe_bank import heads
from app.keyword_index import indexed_rows
from app.keyword_library_v102 import read_upload
from app.llm import AIConfig, AIError
from app.store import Store
from app.worker import GenerateWorker


def shoe_bank(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.title = '关键词、属性词'
    sheet.append(['关键词', None, None, None, '属性词', None, '适用情形'])
    sheet.append(['Sneaker', '运动鞋', 'Schnürschuhe', '系带鞋', 'Mesh', '网面', 'für Outdoor & Alltag'])
    sheet.append(['Sneakers', '运动鞋', 'Schlupfschuhe', '套脚鞋', 'Leder'])
    sheet.append(['Freizeitschuhe', '休闲鞋', 'Halbschuhe', '低帮鞋'])
    sheet.append(['Wanderschuhe', '徒步鞋', 'Arbeitsschuhe', '工作鞋'])
    sheet.append(['Schuhe', '鞋'])
    sheet = book.create_sheet('节点、关键词、五点、埋词')
    sheet.append(['节点', None, None, '关键词', None, None, '五点', None, None, '埋词'])
    sheet.append(
        [
            1434,
            None,
            None,
            'Sneaker Herren,Halbschuhe Herren,Sneaker Herren Ohne Schnürsenkel,Schuhe Herren Sommer Leicht',
            452,
            None,
            'Falsche Angaben',
            None,
            None,
            'Schnürschuhe Herren',
        ]
    )
    sheet = book.create_sheet('西柚找词')
    sheet.append(
        ['Sportschuhe Herren', '男运动鞋', None, '2026.1', None, None, None, None, None, 'B00ABC1234']
    )
    path = tmp_path / '男士运动鞋词表.xlsx'
    book.save(path)
    entries, aux = read_upload(path)
    assert not aux
    db = Store(tmp_path / 'local.db')
    lib = db.import_keyword_library(path, entries)['library_id']
    return db, lib


def test_import_keeps_both_head_columns_and_skips_competitor_copy(tmp_path):
    db, lib = shoe_bank(tmp_path)
    assert db.libraries()[0]['writing_category'] == de.CATEGORY
    rows = {r['phrase']: r for r in indexed_rows(db, [lib])}
    assert rows['Sneakers']['heads'] == ['Sneaker']
    assert rows['Schnürschuhe']['heads'] == ['Schnürschuhe']
    assert 'C2' in rows['Schnürschuhe']['origins']
    assert rows['Mesh']['attributes'] == ['mesh']
    assert rows['für Outdoor & Alltag']['scenes'] == ['outdoor', 'alltag']
    assert 'Falsche Angaben' not in rows and 'B00ABC1234' not in rows
    assert 'Halbschuhe Herren' in rows and 'Sportschuhe Herren' in rows
    assert heads('Barfussschuhe und Barfußschuhe') == ['Barfußschuhe']
    assert heads('Herren-Sneakers') == ['Sneaker']


def test_worker_reuses_observation_and_rechecks_edited_german(tmp_path, monkeypatch):
    from app.de_suggestions import import_records
    db, lib = shoe_bank(tmp_path)
    entries = [dict(site='Amazon.de', phrase=phrase, prefix=phrase.rsplit(' ', 1)[0],
                    observed='2025-01-01', delivery='测试', rank=1)
               for phrase in ('sneaker herren ohne schnürsenkel', 'schuhe herren sommer leicht')]
    import_records(db, entries[:1])
    db.upsert_products([{'sku': 'P', 'name': '男士运动鞋夏季轻便透气休闲', 'images': ['a', 'b', 'c', 'd', 'e']}])
    obs = {
        'category': 'casual',
        'confidence': 'high',
        'visible': ['mesh', 'round', 'grooves', 'slip', 'padded', 'low', 'heel_loop', 'flat', 'heel_panel', 'stitching', 'side_panels'],
    }
    chat = Mock(return_value=json.dumps(obs))
    photo = {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,AA=='}}
    prep = Mock(return_value=([photo] * 3, ['a', 'e', 'd'], []))
    monkeypatch.setattr(short_pair_v150, 'chat', chat)
    monkeypatch.setattr(short_pair_v150, 'prepare_images_for_vision', prep)
    w = GenerateWorker(
        db,
        db.create_task(['P'], 'test'),
        ['P'],
        AIConfig(),
        selected_categories=[de.CATEGORY],
        selected_library_ids=[lib],
        mode='short_pair',
    )
    bank = w._batch_bank()
    status, msg = w.process_one('P', bank)
    assert status == '失败' and '需补词' in msg and db.draft('P') is None
    chat.assert_not_called()
    import_records(db, entries[1:])
    for cached in (False, True):
        status, msg = w.process_one('P', bank)
        assert status == '完成', msg
        d = db.draft('P')
        a = d['assigned']
        assert a['cache_hit'] == cached
        assert a['fact_evidence']['selling_points'][:2] == ['slip', 'mesh']
        assert a['fact_evidence']['attribute_grades']['mesh']['keywords'][0]['phrase'] == 'Mesh'
        for candidate in a['quality_review']['shortlist']:
            assert candidate['title'].startswith('Sneaker Herren Ohne Schnürsenkel Schuhe Herren Sommer Leicht ')
            assert ' - ' not in candidate['title']
        old_title = 'Schlupfschuhe für Herren - Freizeitschuhe mit Obermaterial in Mesh-Optik'
        assert pair_contract.errors(old_title, d['bullets'], a)
        assert a['selected_composition']['tails'] == ['Sneaker Herren Ohne Schnürsenkel', 'Schuhe Herren Sommer Leicht']
        assert [q['suggestion'] for q in a['search_queries']] == entries
        for proof in (None, a['search_queries'][:1], a['search_queries'][::-1], [a['search_query']] * 2):
            assert pair_contract.errors(d['title'], d['bullets'], dict(a, search_queries=proof))
        assert pair_contract.errors(d['title'].replace('Sommer Leicht', 'Leicht Sommer'), d['bullets'], a)
        assert pair_contract.errors(d['title'], d['bullets'], dict(a, selected_composition={}))
        assert not {'mit', 'und', 'aus', 'zum', 'für'} & set(d['title'].lower().split())
        assert not pair_contract.errors(d['title'], d['bullets'], a)
        assert 'Sneaker' in d['title'] and 'Schnürschuhe' not in a['core_words']
        assert len(a['core_words']) == len(set(a['core_words'])) >= 3
        assert pair_contract.errors(d['title'].replace('Sneaker', 'Arbeitsschuhe'), d['bullets'], a)
        detail_head = a['core_words'][2]
        assert detail_head in d['bullets'][0]
        assert pair_contract.errors(d['title'], [d['bullets'][0].replace(detail_head, 'Sneaker')], a)
        assert pair_contract.errors(
            d['title'], [d['bullets'][0].replace(detail_head, 'Wasserdichte ' + detail_head)], a
        )
    assert prep.call_args.args[0][:3] == ['a', 'e', 'd']
    assert chat.call_count == 1 and chat.call_args.kwargs['max_attempts'] == 1
    assert chat.call_args.args[1][0]['content'] == de.PROMPT
    assert 'Halbschuhe Herren' not in str(chat.call_args.args[1])


def test_reject_unverified_features_and_unsafe_sources():
    obs = de.parse(
        {
            'category': 'casual',
            'confidence': 'high',
            'visible': ['low', 'laces', 'slip', 'leather', 'waterproof', 'zip'],
            'absent': ['zip'],
        }
    )
    assert obs['visible'] == ['low']
    assert not de.source_heads(
        [{'phrase': x} for x in ['Nike Sneaker', 'Sneaker Damen', 'Laufschuhe Kinder', 'Sportschuhe 42']]
    )
    with pytest.raises(AIError):
        de.parse({})
    with pytest.raises(AIError):
        de.facts_for({}, [], dict(obs, confidence='low'))
    with pytest.raises(AIError):
        de.facts_for({}, [], dict(obs, category='boot'))


def test_head_first_requires_original_query_order_and_recognises_compound():
    from app.de_search import anchors

    rows = [{'phrase': p, 'sources': ['bank']} for p in (
        'Outdoor Schuhe Herren Leicht', 'Leichte Outdoor Schuhe Herren',
        'Sneaker Herren Ohne Schnürsenkel', 'Slip On Sneaker Herren',
        'Sneaker Sommer Herren Atmungsaktiv', 'Sneaker Herren Sommer Luftig',
    )]
    facts = dict(core_heads=['Outdoorschuhe', 'Sneaker'],
                 features={'light': True, 'slip': True, 'summer': True})
    matching = anchors(rows, facts, '', slots=True)
    assert [(q['original'], q['head_first']) for q in matching] == [
        ('Outdoor Schuhe Herren Leicht', True), ('Leichte Outdoor Schuhe Herren', False),
        ('Sneaker Herren Ohne Schnürsenkel', True), ('Slip On Sneaker Herren', False)]


def test_supplier_claims_require_positive_evidence():
    from app.de_slots import named_features

    obs = {'category': 'casual', 'visible': ['mesh'], 'absent': []}
    assert 'breathable' not in named_features('网面运动鞋', obs)
    assert 'breathable' not in named_features('网面不透气', obs)
    assert 'summer' not in named_features('秋季轻便帆布鞋', obs)
    assert named_features('夏季透气帆布鞋', obs) == {
        'summer': '夏季', 'breathable': '透气', 'canvas': '帆布'}


def test_two_queries_need_separate_evidence_and_different_search_intents():
    from app.de_slots import compatible_pair

    def lead(phrase, head, *attrs):
        check = dict(site='Amazon.de', delivery='测试', observed='2025-01-01', rank=1,
                     prefix=phrase.rsplit(' ', 1)[0], phrase=phrase)
        return dict(phrase=phrase, original=phrase, head=head, attrs=list(attrs), suggestion=check,
                    sources=['test.xlsx!A1'], uploaded_sources=['test.xlsx!A1'])

    spec = dict(nouns={'Schuhe': 'Schuhe', 'Sneaker': 'Sneaker'}, families={}, implicit={})
    summer = lead('Schuhe Herren Sommer Leicht', 'Schuhe', 'summer', 'light')
    slip = lead('Sneaker Herren Ohne Schnürsenkel', 'Sneaker', 'slip')
    airy = lead('Sneaker Herren Sommer Luftig', 'Sneaker', 'summer', 'breathable')
    assert compatible_pair(spec, slip, summer)
    assert not compatible_pair(spec, slip, airy)
    assert not compatible_pair(spec, summer, airy)
    assert not compatible_pair(spec, slip, dict(summer, suggestion=None))
    assert not compatible_pair(spec, slip, dict(summer, uploaded_sources=[]))
    outdoor = lead('Outdoor Schuhe Herren Leicht', 'Outdoorschuhe', 'light')
    generic = lead('Schuhe Herren Ohne Schnürsenkel', 'Schuhe', 'slip')
    spec['nouns']['Outdoorschuhe'] = 'Outdoorschuhe'
    spec['check_shared_words'] = True
    assert not compatible_pair(spec, outdoor, generic)
    assert compatible_pair(spec, slip, summer)
    assert not compatible_pair(spec, slip, dict(summer, head='unknown'))


def test_single_verified_phrase_cannot_be_completed_with_attributes():
    from app.de_slots import keyword_titles
    phrase = 'Low Top Sneaker Herren'
    proof = dict(site='Amazon.de', delivery='测试', observed='2025-01-01', rank=1,
                 prefix='low top sneaker', phrase=phrase)
    hit = dict(phrase=phrase, original=phrase, head='Sneaker', attrs=['low'], suggestion=proof,
               sources=['test.xlsx!A1'], uploaded_sources=['test.xlsx!A1'])
    spec = dict(queries=[hit], dual_first=True, families={}, implicit={}, nouns={'Sneaker': 'Sneaker'},
                required=['canvas'], title_forms={'canvas': ['Canvas'], 'light': ['Leicht'],
                'chunky': ['Mit Dicker Sohle'], 'autumn': ['Herbst'], 'casual': ['Freizeit']})
    assert not list(keyword_titles(spec, hit, {'low'}))


def test_qualified_trekking_and_airiness_queries_preserve_source_order():
    from app.de_search import anchors

    terms = ('Trekking Schuhe Herren Leicht', 'Leichte Trekking Schuhe Herren',
             'Leichte Luftige Schuhe Herren', 'Trekking Schuhe Herren Wasserdicht')
    rows = [dict(phrase=p) for p in terms]
    facts = dict(core_heads=['Trekkingschuhe', 'Schuhe'], features={'light': True})
    matches = anchors(rows, facts, '', slots=True)
    assert [(q['original'], q['head_first']) for q in matches] == [(terms[0], True), (terms[1], False)]
    facts['features']['breathable'] = True
    assert [q['original'] for q in anchors(rows, facts, '', slots=True)] == list(terms[:3])


def test_same_family_is_not_the_same_selling_point():
    from app.de_slots import point_locations
    from app.slot_writer import claims

    spec = dict(implicit=de.IMPLIED, families={**de.FAMILY, 'elastic_laces': 'laces'},
                selling_points=['chunky', 'elastic_laces', 'mesh'])
    assert claims(spec, ['tread']) == claims(spec, ['chunky'])
    assert point_locations(spec, [], ['tread', 'laces']) == {}
    assert claims(spec, ['elastic_laces'], 'Schnürschuhe') is None
    spec['qualifiers'] = {'Schnürschuhe': 'elastic_laces'}
    assert claims(spec, ['elastic_laces'], 'Schnürschuhe') == {'laces'}
    assert claims(spec, ['elastic_laces', 'laces'], 'Schnürschuhe') is None
    groups = [('', 'Schnürschuhe', {'laces'}, ('elastic_laces',), None)]
    assert point_locations(spec, [], ['chunky'], groups) == {'chunky': '标题属性', 'elastic_laces': '亮点 1'}


def test_reference_can_order_but_not_invent_product_facts():
    from app.de_slots import sample_layout

    forms, layout = sample_layout(
        'Schuhe Herren Sommer Leicht Canvas Mit Dicker Sohle Bequem Freizeit',
        {'canvas', 'chunky', 'casual', 'autumn'})
    assert list(forms) == ['canvas', 'chunky', 'autumn', 'casual']
    assert layout['preferred'] == {'canvas': 'Canvas', 'chunky': 'Mit Dicker Sohle', 'casual': 'Freizeit'}
    assert layout['ending'] == 'Freizeit'
    assert forms['chunky'][0] == 'Mit Dicker Sohle'
    forms, layout = sample_layout('Sneaker Herren Ohne Schnürsenkel Wasserdicht', {'laces', 'mesh'})
    assert set(forms) == {'laces', 'mesh'}
    assert layout['preferred'] == {} and not layout['ending']


def test_highlight_signature_uses_attribute_families_and_ignores_order():
    from app.slot_writer import group_signature

    spec = dict(families=de.FAMILY, implicit=de.IMPLIED)
    first = [('Freizeitschuhe', ['round']), ('Schnürschuhe', ['heel_panel'])]
    equivalent = [('Schnürschuhe', ['heel_contrast']), ('Freizeitschuhe', ['round'])]
    different = [('Freizeitschuhe', ['round']), ('Schnürschuhe', ['tread'])]
    assert group_signature(spec, first) == group_signature(spec, equivalent)
    assert group_signature(spec, first) != group_signature(spec, different)


def test_de_suggestion_is_not_a_workbook_or_a_search_result(tmp_path):
    from app import de_suggestions as suggestions
    store = Store(tmp_path / 'proof.db')
    term = 'sneaker herren ohne schnürsenkel'
    row = dict(site='Amazon.de', delivery='测试', observed='2025-01-01',
               prefix='sneaker herren ohne', phrase=term, rank=1)
    with pytest.raises(ValueError):
        suggestions.import_records(store, [row, dict(row, prefix=term)])
    assert not suggestions.load(store)
    with pytest.raises(ValueError):
        suggestions.checked(dict(row, site='Amazon.co.uk'))
    assert suggestions.uploaded([dict(phrase=term, sources=['xiyou_system'])]) == {}
    hit = dict(phrase=term.title(), original=term, suggestion=row, sources=['book.xlsx!sheet!A1'])
    assert not suggestions.verified(hit)
    hit['uploaded_sources'] = hit['sources']
    assert suggestions.verified(hit)
    assert not suggestions.verified(dict(hit, phrase='Sneaker Ohne Schnürsenkel Herren'))
    assert not suggestions.verified(dict(hit, original='sneaker-herren ohne schnürsenkel'))


@pytest.mark.parametrize(
    'name', ['男士安全鞋', '女鞋', '儿童运动鞋', '男士高帮短靴', '高尔夫男鞋', '劳保鞋']
)
def test_unsupported_categories_are_flagged(name):
    with pytest.raises(AIError):
        de.check_name({'name': name})


def test_search_queries_require_complete_safe_modifiers():
    from app.de_search import parse_query
    from app.xiyou_catalog import bank_category, bucket, seeds_for

    assert bank_category(de.CATEGORY) == de.CATEGORY
    assert set(seeds_for(de.CATEGORY)) == {'sneaker herren', 'slip on sneaker herren'}
    assert bucket('slip on sneaker herren', 'DE', '男士运动鞋') == 'longtail'
    assert bucket('slip on sneaker herren', 'DE', '鞋子') is None
    assert parse_query('Slip On Sneaker Herren') == ('Sneaker', ['slip'])
    for phrase in ('Brand Sneaker Herren', 'Sneaker Herren 42', 'Sneaker Damen Low Top',
                   'Sneaker Herren Wasserdicht', 'On Sneaker Herren', 'Sneaker - Herren'):
        assert parse_query(phrase) is None


def test_search_query_is_not_product_evidence():
    from app.de_search import anchors

    rows = [{'phrase': p} for p in ('Slip On Sneaker Herren', 'Low Top Sneaker Herren')]
    facts = {'features': {'laces': 'Schnürung', 'low': 'niedrigem Schaft'},
             'head_grades': {'Sneaker': {'grade': 'S'}}, 'core_heads': ['Sneaker']}
    hits = anchors(rows, facts, 'Slip On Sneaker Herren Mesh')
    assert [q['phrase'] for q in hits] == ['Low Top Sneaker Herren']
    assert not hits[0]['reference']
