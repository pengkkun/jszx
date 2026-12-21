"""In-highlight garment centre-noun repetition cap (#49 follow-up).

User-confirmed policy (2026-12-21): one highlight may repeat the same garment
centre noun (e.g. ``leggings``) at most twice across its keyword slots; the
title keeps its own single noun and is not counted together. Later rounds
must switch centre noun (tights / pants / joggers / ...) or stop and route to
manual review instead of emitting a third ``... leggings`` group.
"""
from app import short_pair_v150 as m


def _row(phrase, role='longtail', rid=None):
    return {'id': rid, 'phrase': phrase, 'role': role,
            'normalized': m.normalized(phrase)}


def _six_attrs():
    # Six short, root-distinct attributes so three standard rounds are possible.
    return [_row('Soft Warm', 'attribute', 1),
            _row('High Rise', 'attribute', 2),
            _row('Deep Pockets', 'attribute', 3),
            _row('Stretchy Fit', 'attribute', 4),
            _row('Breathable', 'attribute', 5),
            _row('Lightweight', 'attribute', 6)]


def _sport_leggings():
    # Different sport intents so the keyword-cluster gate does not treat them
    # as re-skinned copies; every phrase still carries the legging noun.
    return [_row('Yoga Gym Leggings', rid=10),
            _row('Running Fitness Leggings', rid=11),
            _row('Cycling Workout Leggings', rid=12)]


def _nouns(out):
    counts = {}
    for g in out.get('groups', []):
        for n in m.highlight_category_nouns(g['keyword']):
            counts[n] = counts.get(n, 0) + 1
    return counts


def test_category_noun_extraction_stems_and_groups():
    assert m.highlight_category_nouns('High Waisted Yoga Leggings') == {'legging'}
    assert m.highlight_category_nouns('Fleece Lined Joggers') == {'jogger'}
    # Ambiguous length word "short" is intentionally not a counted centre noun.
    assert 'short' not in m.highlight_category_nouns('Short Sleeve Top')


def test_fill_attribute_must_stand_alone_without_garment_noun():
    # Noun-led features close a keyword-less group cleanly...
    for p in ('High Waisted', 'Side Pockets', 'Tummy Control',
              'Ankle Length', 'Drawstring Waist'):
        assert m.fill_attr_standalone(p) is True, p
    # ...bare fabric/pattern modifiers would dangle after the last comma group.
    for p in ('Fleece Lined', 'Printed', 'Thermal Warm', 'Breathable'):
        assert m.fill_attr_standalone(p) is False, p


def test_default_cap_is_two():
    assert m.HL_CATEGORY_NOUN_CAP == 2


def test_highlight_never_exceeds_configured_noun_cap():
    for cap in (1, 2):
        out = m.compose_highlight(
            _six_attrs(), _sport_leggings(), set(), m.parse_tags({}),
            category_noun_cap=cap)
        counts = _nouns(out)
        assert all(n <= cap for n in counts.values()), (cap, counts, out['highlight'])
        assert out['category_noun_cap'] == cap
        assert counts == out['category_noun_counts']


def test_attribute_fill_round_closes_gap_without_repeating_noun(monkeypatch):
    # cap=1 blocks every second legging keyword; spare compatible attributes
    # must close the small length gap as a keyword-less final group instead of
    # forcing a second legging or leaving the build short.
    monkeypatch.setattr(m, 'HL_LO', 70)
    monkeypatch.setattr(m, 'HL_TARGET_HI', 120)
    monkeypatch.setattr(m, 'HL_HI', 125)
    out = m.compose_highlight(
        _six_attrs(), _sport_leggings(), set(), m.parse_tags({}),
        category_noun_cap=1)
    assert out['ok'] is True
    assert _nouns(out).get('legging', 0) <= 1
    assert out['attr_fill_rounds'] >= 1
    fill_group = out['groups'][-1]
    assert fill_group['keyword'] == ''
    assert all(m.fill_attr_standalone(a) for a in fill_group['attributes'])
    assert out['highlight'] and not out['highlight'].endswith((',', ' '))
    assert m.HL_LO <= out['chars'] <= m.HL_HI


def test_no_spare_attribute_for_fill_still_routes_to_review(monkeypatch):
    # With only the two attributes consumed by the single keyword round, no
    # fill group exists: the noun cap leaves a short build routed to review.
    monkeypatch.setattr(m, 'HL_LO', 70)
    monkeypatch.setattr(m, 'HL_TARGET_HI', 120)
    monkeypatch.setattr(m, 'HL_HI', 125)
    out = m.compose_highlight(
        _six_attrs()[:2], _sport_leggings(), set(), m.parse_tags({}),
        category_noun_cap=1)
    assert _nouns(out).get('legging', 0) <= 1
    assert out.get('attr_fill_rounds', 0) == 0
    assert out['review'] is True
    assert any('人工' in issue for issue in out['issues'])


def test_different_centre_noun_is_allowed_after_cap(monkeypatch):
    # A low floor lets a two-round build be accepted; after one legging round a
    # jogger keyword must remain selectable under cap=1.
    monkeypatch.setattr(m, 'HL_LO', 70)
    monkeypatch.setattr(m, 'HL_TARGET_HI', 120)
    monkeypatch.setattr(m, 'HL_HI', 125)
    tails = _sport_leggings()[:1] + [_row('Loose Fit Joggers', rid=20)]
    out = m.compose_highlight(
        _six_attrs(), tails, set(), m.parse_tags({}),
        category_noun_cap=1)
    counts = _nouns(out)
    assert counts.get('legging', 0) <= 1
    if len(out.get('groups', [])) >= 2:
        assert counts.get('jogger', 0) >= 1
