"""Regression checks for UK highlight selection, validation and older drafts."""

from copy import deepcopy

import pytest
from test_uk_head_grades import leggings, parka

from app import pair_contract
from app.uk_quality import Selection, explanation, review_lines
from app.uk_upper_pair import clauses


@pytest.fixture
def contest(monkeypatch):
    monkeypatch.setattr(
        pair_contract,
        'errors',
        lambda title, bullets, assigned: ['invalid'] if 'blocked' in bullets[0] else [],
    )
    grades = {h: {'grade': 'A'} for h in 'abcdef'}
    return Selection({'head_grades': grades}, {'confidence': 'high'}, 'test', set(), set())


def add(contest, title, text, search=25, priority=(5, 0, True, 1)):
    scores = {'search': search, 'distinctive': 18, 'natural': 15, 'novelty': 10}
    contest.offer(priority, title, text, scores, (), ())


STACK = 'Smooth base layers, plain thermals, footed hosiery'
CLEAN = 'Base layers with a close fit, smooth thermals'


def test_flow_breaks_grade_ties_before_score_and_survives_pruning(contest):
    for title in ('A', 'B', 'C'):
        add(contest, title, STACK)
    assert contest.competitive((5, 0, True, 1, 60))
    add(contest, 'D', CLEAN, 10)
    result = contest.result()
    review = result['quality_review']
    first, second, _ = review['shortlist']
    assert first['title'] == 'D' and first['score'] < second['score']
    assert '连续短名词组' in explanation(review)
    assert '连续短名词组' in ' '.join(review_lines(result))
    add(contest, 'E', STACK, 10, (5, 0, True, 2))
    assert contest.choices[0].title == 'E'
    add(contest, 'F', STACK, 10, (6, 0, False, 0))
    assert contest.choices[0].title == 'F'


@pytest.mark.parametrize(
    'text,issue',
    [
        ('Thermals for layering, base layers with a smooth finish', '重复强调叠穿'),
        ('Thermals for layering, leggings with a close fit for everyday wear', '叠加泛用场景'),
        (
            'Base layers with a close fit, tights with covered toes, thermals with a plain finish',
            '重复使用相同连接结构',
        ),
        (
            'Base layers finished with a patch, thermals finished with a wide waistband',
            '重复使用相同连接结构',
        ),
        ('Plain thermals, tights cut for a close fit, smooth base layers', ''),
    ],
)
def test_flow_diagnostics(contest, text, issue):
    add(contest, 'A', text)
    assert contest.result()['quality_review']['shortlist'][0]['flow_issues'] == ([issue] if issue else [])


def test_different_highlights_are_checked_and_never_replace_the_winner(contest):
    add(contest, 'A', CLEAN)
    add(contest, 'B', CLEAN, 24)
    add(contest, 'C', CLEAN, 23)
    add(contest, 'B', 'blocked', 23)
    add(contest, 'B', 'Another highlight', 20)
    add(contest, 'C', 'ANOTHER-HIGHLIGHT', 22)
    add(contest, 'C', 'Third option', 20)
    options = contest.result()['quality_review']['shortlist']
    assert options[0]['title'] == 'A' and options[0]['highlight'] == CLEAN
    assert {item['highlight'] for item in options} == {CLEAN, 'Another highlight', 'Third option'}
    assert '3 条不同亮点' in ' '.join(review_lines(contest.result()))


def test_no_forced_variety_when_alternatives_are_weaker(contest):
    add(contest, 'A', CLEAN)
    add(contest, 'B', CLEAN, 24)
    add(contest, 'B', 'Costly replacement', 19)
    add(contest, 'B', STACK)
    add(contest, 'B', 'Lost a head', 25, (4, 0, True, 1))
    result = contest.result()
    assert [item['highlight'] for item in result['quality_review']['shortlist']] == [CLEAN, CLEAN]
    assert '1 条不同亮点' in ' '.join(review_lines(result))


@pytest.mark.parametrize('generate', [leggings, parka])
def test_previous_review_snapshot_still_displays(generate):
    assigned = deepcopy(generate()['assigned'])
    review = assigned['quality_review']
    assert review['version'] == 2
    assert '亮点检查' in ' '.join(review_lines(assigned))
    review['version'] = 1
    for item in review['shortlist']:
        item.pop('flow_issues')
        item['priority'].pop()
    lines = ' '.join(review_lines(assigned))
    assert '选稿依据' in lines and '亮点检查' not in lines


@pytest.mark.parametrize(
    'features,detail',
    [
        ({'contrast_cuff', 'welt_pockets', 'back_vent'}, 'contrast trim'),
        ({'point_collar', 'button_front', 'drop', 'straight_hem'}, 'pointed collar'),
    ],
)
def test_sentence_details_need_all_their_evidence(features, detail):
    def sentences(facts):
        return {text: keys for text, keys in clauses('jacket', facts) if '. ' in text and detail in text}

    found = sentences(features)
    assert found and all(keys == features for keys in found.values())
    for key in features:
        assert not sentences(features - {key})


def test_repeated_design_words_reduce_naturalness():
    from app.uk_quality import flow_penalty

    start = 'Thermals in a close-fitting pull-on design, base layers with a footless '
    assert flow_penalty(start + 'design') > flow_penalty(start + 'cut')


def test_conjunction_penalty_is_per_sentence():
    from app.uk_quality import flow_penalty

    assert flow_penalty('This jacket has pockets and a vent. It has a collar and buttons.') == 0
    assert flow_penalty('Jacket with pockets and a vent and buttons') > 0


def test_alternative_can_arrive_before_title_enters_shortlist(contest):
    add(contest, 'A', CLEAN)
    add(contest, 'B', 'Other highlight', 24)
    add(contest, 'C', 'Old highlight', 21)
    add(contest, 'D', 'Different highlight', 20)
    add(contest, 'D', CLEAN, 23)
    add(contest, 'E', 'Unselected highlight', 18)
    result = contest.result()['quality_review']['shortlist']
    assert [(c['title'], c['highlight']) for c in result] == [
        ('A', CLEAN),
        ('B', 'Other highlight'),
        ('D', 'Different highlight'),
    ]
