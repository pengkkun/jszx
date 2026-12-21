from app.xiyou_keywords import (
    source_filter, map_role, priority_from_rank, merge_bank, DEFAULT_CATEGORY,
)
from app.keywords import normalized


def test_accepts_bottoms_longtail():
    ok, why = source_filter('fleece lined leggings for women uk')
    assert ok and why == 'bottom'
    assert map_role('fleece lined leggings women')[0] == 'longtail'


def test_accepts_short_attribute_phrase():
    ok, why = source_filter('high waisted fleece')
    assert ok and why == 'attribute_phrase'
    assert map_role('high waisted fleece') == ('attribute', '西柚属性')


def test_rejects_brand():
    ok, why = source_filter('baleaf fleece lined leggings women')
    assert not ok and why.startswith('brand')


def test_rejects_men_but_keeps_women_token():
    assert not source_filter('mens thermal leggings')[0]
    assert not source_filter('boys fleece leggings')[0]
    # "women" must not be mistaken for the substring "men"
    assert source_filter('women fleece leggings')[0]


def test_rejects_opposing_garment_class():
    ok, why = source_filter('fleece lined coat women')
    assert not ok and 'opposing_class' in why


def test_rejects_cjk_and_symbols_and_length():
    assert not source_filter('加绒打底裤')[0]
    assert not source_filter('leggings?!')[0]
    assert not source_filter('lg')[0]


def test_priority_bounded_and_monotonic():
    assert priority_from_rank(None) == 0.3
    assert 0.15 <= priority_from_rank(10 ** 7) <= 1.2
    assert priority_from_rank(3000) > priority_from_rank(400000)


def test_merge_bank_dedupes_by_normalized():
    base = [{'id': 1, 'phrase': 'Fleece Lined Leggings Women'}]
    extra = [
        {'id': 2, 'phrase': 'fleece lined leggings women'},  # same norm, skipped
        {'id': 3, 'phrase': 'thermal yoga leggings uk'},
    ]
    merged = merge_bank(base, extra)
    assert len(merged) == 2
    assert merged[0]['id'] == 1 and merged[1]['id'] == 3
    # normalized equality sanity
    assert normalized('Fleece Lined Leggings Women') == normalized('fleece lined leggings women')
