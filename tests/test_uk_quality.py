"""Offline checks for whole-pair ranking, evidence and audit snapshots."""

import itertools
import json

import pytest
from test_uk_head_grades import leggings, parka

from app import pair_contract, uk_quality
from app.uk_grammar import DETAIL_ENDINGS, group_forms, parse_group
from app.uk_quality import CAPS, History, Selection, flow_penalty, review_lines


@pytest.mark.parametrize('generate', [leggings, parka])
def test_shortlist_is_safe_and_matches_selected_draft(generate):
    result = generate()
    assigned = json.loads(json.dumps(result['assigned']))
    review = assigned['quality_review']
    options = review['shortlist']
    assert 1 < len(options) <= 3 and len({o['title'] for o in options}) == len(options)
    assert options[0]['title'] == result['result']['title']
    assert options[0]['highlight'] == result['result']['highlight']
    assert options[0]['score'] == assigned['score']
    assert options[0]['breakdown'] == assigned['score_breakdown']
    assert review['coverage'][0] == len(set(assigned['core_words']))
    for item in options:
        assert not pair_contract.errors(item['title'], [item['highlight']], assigned)
        assert item['score'] == sum(item['breakdown'].values())
        assert all(0 <= item['breakdown'][k] <= v for k, v in CAPS.items())
    assert all(
        (a['priority'], a['score']) >= (b['priority'], b['score']) for a, b in itertools.pairwise(options)
    )
    assert any('备选 1' in s for s in review_lines(assigned))
    assert not review_lines({})


def test_fragment_history_normalizes_hyphens_and_keeps_title_and_highlight_separate():
    history = History(
        {"Women's High-Waisted Thermal Leggings - Fleece-Lined Pants for Winter"},
        {'Smooth base layers, footed hosiery, thermals with a wide waistband'},
    )
    assert history.title_penalty('High Waisted Thermal Leggings Fleece Lined Pants for Winter') == 4
    assert history.highlight_penalty('Smooth base layers, a new ending') > 0
    assert history.highlight_penalty('Plain thermals with a wide waistband') > 0
    assert history.highlight_penalty('Wide leg trousers in a relaxed fit') == 0
    assert History(set(), set()).highlight_penalty('Smooth base layers, a new ending') == 0


def test_deductions_for_lists_and_repeated_connectors():
    clean = 'Smooth base layers, hosiery cut for a close fit, pull-on thermals'
    assert flow_penalty(clean) < flow_penalty('Smooth base layers, footed hosiery, pull-on thermals')
    assert flow_penalty(clean) < flow_penalty('Top featuring a collar, blouse featuring front buttons')


def test_priority_validation_and_replacement(monkeypatch):
    # Exercise the ordering independently of the grammar enumerators.
    monkeypatch.setattr(
        pair_contract, 'errors', lambda title, bullets, assigned: ['blocked'] if title == 'bad' else []
    )
    grades = {h: {'grade': g} for h, g in zip('abcdefgh', 'SAABBBCC')}
    contest = Selection({'head_grades': grades}, {'confidence': 'high'}, 'test', set(), set())

    def add(n, title, text, search):
        contest.offer(
            (n, 0, True, 1),
            title,
            text,
            {'search': search, 'distinctive': 18, 'natural': 15, 'novelty': 10},
            (),
            (),
        )

    add(5, 'less coverage', 'clean version', 25)
    add(6, 'chosen', 'Smooth base layers, plain thermals, footed hosiery', 21)
    add(6, 'chosen', 'Base layers with a close fit, smooth thermals', 21)
    add(6, 'bad', 'This should never appear', 25)
    add(6, 'lower', 'Other words', 20)
    add(6, 'lowest', 'Last choice', 11)
    result = contest.result()['quality_review']
    assert [c['title'] for c in result['shortlist']] == ['chosen', 'lower', 'lowest']
    assert result['shortlist'][0]['highlight'].startswith('Base layers with')
    assert '词库匹配' in uk_quality.explanation(result)


@pytest.mark.parametrize('attrs', list(DETAIL_ENDINGS))
def test_new_grammar_round_trips_and_rejects_unknown_facts(attrs):
    phrase = 'bottoms ' + DETAIL_ENDINGS[attrs]
    assert phrase in group_forms('bottoms', *attrs)
    assert parse_group(phrase) == ('bottoms', list(attrs))
    assert parse_group('waterproof ' + phrase) == ('', [])
    if attrs == ('pull_on',):
        assert parse_group(phrase + ' for everyday wear') == ('bottoms for everyday wear', list(attrs))


def test_rejected_high_rank_does_not_displace_winner():
    rep = parka()
    a = rep['assigned']
    contest = Selection(a['fact_evidence'], a['vision_tags'], a['writer_rule_version'], set(), set())
    t, h = rep['result']['title'], rep['result']['highlight']
    contest.offer((4, 0, True, 0), t, h, a['score_breakdown'], (), ())
    contest.offer((4, 0, True, 0), t.replace('Coat', 'Robe'), h, dict(CAPS), (), ())
    assert len(contest.choices) == 1 and contest.choices[0].title == t


def test_footed_details_describe_hosiery_only():
    from app.uk_pair import _choices

    facts = {'features': {'footed': 'photo', 'smooth': 'photo'}}
    options = [(noun, None, 1, 0) for noun in ('Legwear', 'Base Layers', 'Thermals', 'Hosiery')]
    groups = _choices(facts, 'Tights - Pantyhose', set(), options)
    for head in ('legwear', 'hosiery'):
        assert any('footed' in g.claims for g in groups[head])
    for head in ('thermals', 'base layers'):
        assert groups[head] and not any('footed' in g.claims for g in groups[head])
