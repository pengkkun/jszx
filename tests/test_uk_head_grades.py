"""Product-level grading and actual allocation, including legacy draft review."""

from copy import deepcopy

import pytest

from app import pair_contract, uk_head_grades, uk_upper
from app.uk_heads import family
from app.uk_pair import compose as trousers
from app.uk_upper_pair import compose as upper

OUTER = 'UK女士外套'
TOP = 'UK女士上衣'


def bank(words):
    return [{'phrase': term, 'sources': ['original.xlsx!A2']} for term in words]


def match(kind, words, visible='long_sleeve', cat=OUTER, name='女士'):
    facts = uk_upper.facts_for(
        {'selected_keyword_category': cat, 'name': name},
        {'category': kind, 'confidence': 'high', 'visible': visible.split(), 'absent': []},
    )
    uk_upper.match_heads(bank(words), facts)
    return facts


@pytest.mark.parametrize(
    'kind,expected', [('jacket', 'S'), ('blazer', 'A'), ('gilet', 'B'), ('cardigan', 'C')]
)
def test_jacket_is_graded_per_product(kind, expected):
    facts = match(kind, ['Jackets', 'Jean Jacket', 'Gilet', 'Blazer', 'Cardigan', 'Outerwear'], 'plain')
    assert facts['head_grades']['jacket']['grade'] == expected
    assert ('jacket' in facts['core_heads']) == (expected != 'C')
    assert 'jackets' not in facts['head_grades']


def test_features_and_complete_phrases_required_before_grading():
    names = ['Hoodie', 'Jacket', 'Sweatshirt', 'Top', 'Activewear']
    closed = match('hoodie', names, cat=TOP)
    zipped = match('hoodie', names, 'full_zip', TOP, '女士运动服')
    for h in ('jacket', 'activewear'):
        assert closed['head_grades'][h]['grade'] == 'C'
        assert zipped['head_grades'][h]['grade'] == 'B'
    bad = match('hoodie', ['Hoodie', 'Kids Jacket', 'Waterproof Jacket'], 'full_zip', TOP)
    assert bad['head_grades']['jacket']['grade'] == 'C'
    assert '核验' in bad['head_grades']['jacket']['reason']
    assert 'jacket' not in bad['head_sources']


def parka():
    rows = bank(['Parka', 'Coat', 'Outerwear', 'Raincoat'])
    rows.append({'phrase': 'Jackets', 'xiyou_system': True, 'kind': 'core', 'volume': 900000})
    obs = {
        'category': 'parka',
        'visible': [
            'plush_hood',
            'elastic_cuff',
            'snap',
            'waist_toggles',
            'mid_length',
            'curved_hem',
            'long_sleeve',
        ],
        'absent': [],
        'confidence': 'high',
        'evidence': 'photo',
    }
    return upper(
        {'selected_keyword_category': OUTER, 'name': '女士棉衣'},
        rows,
        obs,
        {},
        (set(), set(), set()),
        set(),
    )


def leggings():
    rows = bank(
        [
            'Leggings',
            'Yoga Pants',
            'Bottoms',
            'Thermals',
            'Tights',
            'Joggers',
            'Fleece Lined Leggings',
            'Legging',
        ]
    )
    obs = {
        'category': 'leggings',
        'visible': ['footless', 'logo_patch', 'pull_on', 'smooth', 'tapered'],
        'fit': 'skinny',
        'length': 'full',
        'material': 'fleece',
        'pattern': 'plain',
        'confidence': 'high',
        'holiday': 'none',
    }
    return trousers(
        {'selected_keyword_category': 'UK女士保暖裤', 'name': '女士加绒高腰瑜伽裤', 'attributes': {}},
        rows,
        obs,
        {},
        (set(), set(), set()),
        set(),
    )


def test_grade_changes_real_assignment_without_losing_coverage():
    a = parka()['assigned']
    assert a['core_words'][:2] == ['parka', 'coat']
    assert set(a['core_words'][2:]) == {'jacket', 'outerwear'}
    assert [n['grade'] for n in a['source_notes']] == ['S', 'A', 'B', 'B']
    facts = a['fact_evidence']
    assert facts['head_grades']['raincoat']['grade'] == 'C'
    assert 'xiyou_system' in facts['head_sources']['jacket']['sources']
    lines = uk_head_grades.grade_lines(facts['head_grades'], a['core_words'])
    assert any('A · coat · 标题 2' in line for line in lines)
    assert any('raincoat' in line and '排除' in line for line in lines)


def test_bottoms_collapse_variants_and_explain_extensions():
    a = leggings()['assigned']
    grades = a['fact_evidence']['head_grades']
    assert a['core_words'][:2] == ['leggings', 'pants']
    assert grades['pants']['grade'] == 'A'
    assert grades['leggings']['grade'] == 'S'
    assert grades['base layers']['grade'] == 'B' and not grades['base layers']['phrase']
    assert grades['tights']['grade'] == grades['joggers']['grade'] == 'C'
    assert not {'legging', 'yoga pants'} & grades.keys()
    assert len(set(map(family, a['core_words']))) == len(a['core_words'])
    assert a['score'] == sum(a['score_breakdown'].values())


@pytest.mark.parametrize('generate', [parka, leggings])
def test_review_export_fail_closed_and_old_drafts_remain_readable(generate):
    rep = generate()
    a = deepcopy(rep['assigned'])
    title = rep['result']['title']
    bullets = [rep['result']['highlight']]
    assert not pair_contract.errors(title, bullets, a)
    grades = a['fact_evidence']['head_grades']
    grades[a['core_words'][1]]['grade'] = 'C'
    assert any('分级' in s for s in pair_contract.errors(title, bullets, a))
    del a['fact_evidence']['head_grades']
    assert not pair_contract.errors(title, bullets, a)
    assert not uk_head_grades.grade_lines({}, a['core_words'])


def test_review_positions_use_family_and_current_order():
    grades = {
        'jacket': {'grade': 'S', 'reason': '主品名'},
        'outerwear': {'grade': 'B', 'reason': '泛称'},
        'coat': {'grade': 'A', 'reason': '同类'},
    }
    lines = uk_head_grades.grade_lines(grades, ['jackets', 'outerwear', 'jacket'])
    assert any('标题 1（jackets）、亮点 1' in line for line in lines)
    assert any('coat · 未采用' in line for line in lines)
