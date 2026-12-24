"""Contract examples for the catalogue writer. No paid calls in this file."""
from app import slot_writer, uk_slots, uk_facts
from app.pair_contract import precise_tail


def test_query_order_and_whitespace_count():
    assert uk_slots.natural_order('Fleece Lined Yoga Leggings for Women', False)
    assert uk_slots.natural_order('Ladies Padded Jackets with Hood', True)
    assert not uk_slots.natural_order('Pants Women', False)
    assert not uk_slots.natural_order('Ladies Fleece Lined Leggings Thermal', False)
    assert not precise_tail('Ladies Fleece-Lined Leggings')
    assert precise_tail('Ladies Fleece Lined Leggings')


def test_uk_lead_keeps_original_coordinates_and_one_specific_trait():
    product = {'name': '女士加绒紧身裤', 'selected_keyword_category': 'UK女士保暖裤'}
    obs = {'category': 'leggings', 'confidence': 'high', 'length': 'full', 'material': 'fleece'}
    rows = [
        {'phrase': phrase, 'sources': [f'bank!A{i}']}
        for i, phrase in enumerate([
            'leggings for women uk', 'waterproof fleece leggings for women',
            'fleece lined leggings women', 'fleece lined leggings for women',
            'high waisted leggings for women', 'fleece lined leggings',
        ])
    ]
    queries = uk_slots.specifications(product, rows, obs)['slots']['queries']
    assert [q['original'] for q in queries] == ['fleece lined leggings for women']
    assert queries[0]['sources'] == ['bank!A3']
    assert queries[0]['attrs'] == ['fleece']


def test_no_unsupported_modifier_salvaged_from_source():
    rows = [{'phrase': 'fleece lined kids leggings for women'},
            {'phrase': 'fleece lined leggings for women', 'matched_alias': 'leggings'}]
    assert not uk_slots.matches(rows, ['leggings'], ['fleece'], uk_facts.LEXICON, False)


def test_source_scope_distinguishes_whole_group_from_partial_matches():
    assert slot_writer.source_kind('Fleece Pants', 'fleece pants', True) == (True, '亮点整组命中词库')
    assert slot_writer.source_kind('Fleece Pants with ankle-length hems', 'fleece pants', True) == (False, '词库原词加商品属性')
    assert slot_writer.source_kind('Glatte Sportschuhe Herren', 'Sportschuhe Herren', True) == (False, '词库原词加商品属性')
    assert slot_writer.source_kind('Pull-On Base Layers', 'thermal base layers women', False)[1].startswith('仅品类词')
