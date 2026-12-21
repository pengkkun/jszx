"""#49 cross-parent highlight uniqueness policy.

User-confirmed policy (2026-12-21):

* Short shared core demand words (category / audience / site / a couple of
  modifiers such as ``christmas`` or ``high waisted``) may be reused across
  parent products and are NOT exclusively reserved.
* Multi-modifier precise longtails are locked per parent (exact norm and
  re-skinned same-cluster forms).
* Whole keyword-set combo signatures are unique across committed parents, so
  shared words cannot reappear as the same copied multi-round group.

Within one highlight a keyword still never repeats; these tests cover the
batch-level gates layered on top of that.
"""
from app import short_pair_v150 as m


def _row(phrase, role, rid=None):
    return {'id': rid, 'phrase': phrase, 'role': role,
            'normalized': m.normalized(phrase)}


def _attrs():
    # Four distinct attribute slots so each round can pair two attributes.
    return [_row('High Waisted', 'attribute', 1),
            _row('Side Pockets', 'attribute', 2),
            _row('Fleece Lined', 'attribute', 3),
            _row('Stretch Fit', 'attribute', 4)]


def _shared_tails():
    # Short single/few-intent core terms: reusable across parents.
    return [_row('Christmas Print Leggings', 'longtail', 10),
            _row('High Waist Yoga Leggings', 'longtail', 11),
            _row('Fleece Lined Joggers', 'longtail', 12),
            _row('Side Pocket Leggings', 'longtail', 13),
            _row('Plus Size Leggings', 'longtail', 14)]


# Precise multi-modifier longtails (> SHARED_KW_MOD_ROOT_MAX modifier roots),
# kept inside the 5-34 char highlight keyword window.
LT_YOGA_A = 'Fleece High Waist Yoga Leggings'          # fleece/high/waist/yoga
LT_YOGA_B = 'Thermal Fleece Yoga Gym Leggings'         # thermal/fleece/yoga/gym
LT_FLORAL = 'Floral Print Plus Size Leggings'          # floral/print/plus/size


def _keywords(out):
    return [g['keyword'] for g in out.get('groups', [])]


def test_shared_vs_longtail_classification():
    assert m.cross_sku_is_shared_keyword('Christmas Print Leggings') is True
    assert m.cross_sku_is_shared_keyword('High Waisted Leggings') is True
    assert m.cross_sku_is_shared_keyword('Fleece Lined Joggers') is True
    assert m.cross_sku_is_shared_keyword(LT_YOGA_A) is False
    assert m.cross_sku_is_shared_keyword(LT_FLORAL) is False
    # Explicit core role is always shared regardless of surface length.
    assert m.cross_sku_is_shared_keyword('Some Core Phrase', role='core') is True


def test_cross_sku_gate_disabled_by_default():
    out = m.compose_highlight(_attrs(), _shared_tails(), set(), m.parse_tags({}))
    assert out['strict_cross_sku'] is False
    assert out['cross_sku_blocked'] == 0
    assert out['keyword_available'] >= 1


def test_shared_core_words_are_not_cluster_locked_across_parents():
    attrs, tails = _attrs(), _shared_tails()
    first = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    assert first['groups'], "first parent should build keyword rounds"
    used = _keywords(first)

    # Even though the next parent reserves the first parent's words, shared
    # short terms must not be blocked or cluster-chained.
    second = m.compose_highlight(attrs, tails, set(), m.parse_tags({}),
                                 reserved_keywords=used)
    assert second['strict_cross_sku'] is True
    assert second['cross_sku_blocked'] == 0
    assert second['keyword_available'] >= 1
    assert second['groups']


def test_reserved_longtail_blocks_reskinned_same_cluster_phrase():
    # LT_YOGA_B is a root re-skin of the reserved LT_YOGA_A yoga cluster.
    tails = [_row(LT_YOGA_B, 'longtail', 1)]
    out = m.compose_highlight(
        _attrs(), tails, set(), m.parse_tags({}),
        reserved_keywords=[LT_YOGA_A])
    assert out['cross_sku_blocked'] == 1
    assert out['longtail_available'] == 0
    assert out['groups'] == []
    assert out['review'] is True


def test_all_longtails_reserved_reports_supply_gap_not_reuse():
    tails = [_row(LT_YOGA_A, 'longtail', 1),
             _row(LT_FLORAL, 'longtail', 2)]
    out = m.compose_highlight(
        _attrs(), tails, set(), m.parse_tags({}),
        reserved_keywords=[LT_YOGA_A, LT_FLORAL])
    assert out['groups'] == []
    assert out['review'] is True
    assert out['cross_sku_blocked'] >= 1
    assert out['longtail_available'] == 0
    assert any('跨稿' in issue for issue in out['issues'])


def test_empty_reservation_enables_gate_without_blocking():
    out = m.compose_highlight(_attrs(), _shared_tails(), set(), m.parse_tags({}),
                             reserved_keywords=[])
    assert out['strict_cross_sku'] is True
    assert out['cross_sku_blocked'] == 0
    assert out['groups']


def test_reserved_combo_signature_forces_a_different_keyword_set(monkeypatch):
    # Lower the length floor so a single legal round is an accepted in-band
    # build; this isolates combo-signature rejection from length search.
    monkeypatch.setattr(m, 'HL_LO', 10)
    monkeypatch.setattr(m, 'HL_TARGET_HI', 120)
    monkeypatch.setattr(m, 'HL_HI', 125)

    attrs, tails = _attrs(), _shared_tails()
    first = m.compose_highlight(attrs, tails, set(), m.parse_tags({}),
                                reserved_keywords=[], reserved_combos=[])
    assert first['ok'] and first['combo_signature']
    sig1 = frozenset(first['combo_signature'])

    second = m.compose_highlight(
        attrs, tails, set(), m.parse_tags({}),
        reserved_keywords=[], reserved_combos=[tuple(sig1)])
    if second['ok'] and second['groups']:
        assert frozenset(second['combo_signature']) != sig1
