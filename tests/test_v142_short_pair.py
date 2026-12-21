import copy
import json
from unittest.mock import patch

from app import short_pair_v142 as m
from app.llm import AIError, AIConfig
from tests.test_v136_short_writer import OBJ, ROWS, P, IMG


def _cfg():
    return AIConfig(api_key='mock')


def test_candidates_are_local_shortlist_with_full_snapshot():
    candidates, snap, stats = m._candidates(ROWS, P)
    assert len(snap) == 1
    assert candidates and candidates[0]['phrase'] == snap[0]['phrase']
    assert {'id', 'role', 'phrase'} <= set(candidates[0].keys())


def test_tail_skew_skews_budget_to_longtails_and_floors_long_phrases():
    from app.prefilter_v078 import shortlist
    from app.keywords import tokens

    def row(phrase, kind):
        return {'phrase': phrase, 'kind': kind, 'sources': ['x!A1'], 'subcategory': 'style'}

    banks = {
        'attribute': [row(f'Attr {i}', 'attribute') for i in range(30)],
        'core': [row(f'core term {i}', 'core') for i in range(20)],
        'longtails': [row(f'longtail phrase number {i} women uk', 'longtail') for i in range(40)],
    }
    skew, _ = shortlist(banks, P, total=60, tail_skew=True)
    plain, _ = shortlist(banks, P, total=60)
    # Skew does not cut longtails back and reserves room for multi-word phrases.
    assert len(skew['longtails']) >= len(plain['longtails'])
    assert len(skew['core']) <= len(plain['core'])
    assert any(len(tokens(x['phrase'])) >= 4 for x in skew['longtails'])


def _obj_rows():
    """Bank rows covering every term used in the synthetic OBJ highlight groups."""
    words = ['Dropped Shoulders', 'Ribbed Cuffs', 'Casual Jumper',
             'Crew Neck', 'Relaxed Fit', 'Winter Top', 'Long Sleeves',
             'Contrast Hem', 'Everyday Knitwear', 'Christmas Sweatshirts for Women',
             'Festive Reindeer Graphic Pullovers']
    out = []
    for i, w in enumerate(words):
        kind = 'core' if i in (2, 5, 8) else ('longtail' if i in (9, 10) else 'attribute')
        out.append(_bank_row(w, kind, 'UK女士卫衣', kind))
    return out


def _obj_with_source(rows=ROWS):
    snap = m.snapshot(rows)
    row = snap[0]
    return {**OBJ, 'source_notes': [{'id': row['id'], 'phrase': row['phrase'], 'operation': 'exact'}]}


def test_direct_backend_single_image_and_shortlist_payload():
    rows = _obj_rows()
    obj = _obj_with_source(rows)
    with patch('app.short_pair_v142.prepare_images_for_vision',
               return_value=([IMG], ['url'], [])), \
         patch('app.short_pair_v142.chat', return_value=json.dumps(obj)) as chat:
        rep = m.run_short_pair(_cfg(), P, rows, backend='deepseek')

    result = rep['result']
    assert result['mechanical_pass'], result['issues']
    assert result['characters'] == 66
    assert result['highlight_characters'] == 123

    messages = chat.call_args_list[0].args[1]
    payload = json.loads(messages[1]['content'][0]['text'])
    assert 'candidate_bank' in payload
    assert 'complete_selected_bank' not in payload
    # Only one main image is sent.
    assert len(messages[1]['content']) == 2

    assigned = rep['assigned']
    assert assigned['writer_rule_version'] == m.SHORT_PAIR_REVISION
    assert assigned['backend'] == 'deepseek'
    assert assigned['selected_composition']['tails'] == [
        OBJ['first_longtail'], OBJ['second_longtail']]
    assert rep['image_count'] == 1


def test_two_text_only_reworks_accumulate_history_then_pass():
    rows = _obj_rows()
    good = _obj_with_source(rows)
    bad = copy.deepcopy(good)
    bad['highlight_groups'] = [good['highlight_groups'][0]]  # one group only -> rejected
    with patch('app.short_pair_v142.prepare_images_for_vision',
               return_value=([IMG], ['url'], [])), \
         patch('app.short_pair_v142.chat',
               side_effect=[json.dumps(bad), json.dumps(bad), json.dumps(good)]) as chat:
        rep = m.run_short_pair(_cfg(), P, rows, backend='deepseek')

    assert rep['result']['mechanical_pass']
    assert chat.call_count == 3
    third_messages = chat.call_args_list[2].args[1]
    user_msgs = [m for m in third_messages if m['role'] == 'user']
    assert len(user_msgs) == 3  # base prompt + two accumulated reworks
    assert rep['result']['rework_rounds'] == 2


def test_fabricated_source_id_is_rejected():
    bad = {**OBJ, 'source_notes': [{'id': 999, 'phrase': 'fabricated', 'operation': 'exact'}]}
    snap = m.snapshot(ROWS)
    snap_by_id = {r['id']: r for r in snap}
    issues, resolved = m._source_issues(bad, snap_by_id, P)
    assert any('来源ID无效' in x for x in issues)
    assert resolved == []


def test_structured_source_notes_accept_exact_and_self_written():
    snap = m.snapshot(ROWS)
    row = snap[0]
    notes = [
        {'id': row['id'], 'phrase': row['phrase'], 'operation': 'exact'},
        {'id': None, 'phrase': 'self written expression', 'operation': 'self_written'},
    ]
    obj = {**OBJ, 'source_notes': notes}
    snap_by_id = {r['id']: r for r in snap}
    issues, resolved = m._source_issues(obj, snap_by_id, P)
    assert not any('无效来源' in x or '来源ID无效' in x for x in issues)
    assert len(resolved) == 2


def test_exact_source_phrase_must_match():
    row = snap = m.snapshot(ROWS)[0]
    bad = {**OBJ, 'source_notes': [{'id': row['id'], 'phrase': 'different phrase', 'operation': 'exact'}]}
    issues, _ = m._source_issues(bad, {row['id']: row}, P)
    assert any('原词不匹配' in x for x in issues)


def test_kimi_backend_delegates_and_adapts_report():
    rep_report = {
        'verification': {'verified': True},
        'result': {'mechanical_pass': True, 'title': OBJ['title'],
                   'highlight': OBJ['highlight'], 'characters': 66,
                   'highlight_characters': 123, 'assigned': _obj_with_source(), 'issues': []},
        'session': {'session_id': 'sesn_test', 'reused': False},
        'keyword_calls': [],
    }
    with patch('app.short_pair_v142.prepare_images_for_vision',
               return_value=([IMG], ['url'], [])), \
         patch('app.kimi_hosted_v138.generate', return_value=rep_report) as kimi_gen:
        rep = m.run_short_pair(_cfg(), P, ROWS, backend='kimi',
                               kimi_cfg=object())

    assert rep['backend'] == 'kimi'
    assert rep['assigned']['backend'] == 'kimi'
    assert rep['assigned']['kimi_session']['session_id'] == 'sesn_test'
    assert kimi_gen.called


def test_empty_bank_raises_before_paid_call():
    try:
        m.run_short_pair(_cfg(), P, [], backend='deepseek')
        assert False, 'expected AIError'
    except AIError as exc:
        assert '词库为空' in str(exc)


def _bank_row(phrase, kind, category, major):
    return {'phrase': phrase, 'kind': kind, 'sources': ['demo.xlsx!A1'],
            'placements': [{'category': category, 'major': major,
                            'subcategory': '核心商品词' if major == 'core' else '长尾词'}]}


def test_scope_rows_trims_to_selected_category():
    pants = [
        _bank_row('fleece leggings for women uk', 'longtail', 'UK女士保暖裤', 'longtail'),
        _bank_row('leggings for women', 'longtail', 'UK女士保暖裤', 'longtail'),
    ]
    coat = _bank_row('quilted jacket women', 'longtail', 'UK女士外套', 'longtail')
    prod = {'selected_keyword_category': 'UK女士保暖裤'}
    scoped = m._scope_rows(pants + [coat], prod)
    assert [r['phrase'] for r in scoped] == [r['phrase'] for r in pants]


def test_scope_rows_falls_back_when_rows_have_no_placements():
    rows = [{'phrase': 'unrelated bank reference', 'kind': 'longtail', 'sources': ['x!A1']}]
    # No placements to scope against: must not silently empty the bank.
    assert m._scope_rows(rows, P) == rows


def test_candidates_preserve_bank_core_role():
    core = _bank_row('leggings for women', 'core', 'UK女士保暖裤', 'core')
    tail = _bank_row('fleece leggings for women uk', 'longtail', 'UK女士保暖裤', 'longtail')
    candidates, _, _ = m._candidates([core, tail], P)
    roles = {c['phrase']: c['role'] for c in candidates}
    assert roles['leggings for women'] == 'core'
    assert roles['fleece leggings for women uk'] == 'longtail'


def test_prefilter_chinese_name_maps_family_terms():
    from app.prefilter_v078 import _context
    product = {'name': '女士休闲紧身高腰竖条纹仿牛仔打底裤瑜伽裤九分裤',
               'attributes': {}}
    context, _ = _context(product)
    assert {'leggings', 'trousers', 'pants'} <= context


def test_prefilter_chinese_name_maps_sleepwear_modifiers():
    from app.prefilter_v078 import _context
    product = {'name': '睡裤女冬季珊瑚绒加绒加厚宽松大码', 'attributes': {}}
    context, _ = _context(product)
    assert {'winter', 'fleece', 'warm', 'thick', 'loose', 'lounge'} <= context


def test_prefilter_chinese_name_maps_bottoms_modifiers():
    from app.prefilter_v078 import _context
    product = {'name': '女士紧身高腰仿牛仔瑜伽裤九分裤', 'attributes': {}}
    context, _ = _context(product)
    assert {'high', 'tight', 'denim', 'yoga'} <= context


# --- Deterministic local highlight composition ---

GROUPS_OK = [
    {'attributes': ['High Waisted', 'Comfy Fit'], 'keyword': 'Fleece Warm Leggings for Women UK'},
    {'attributes': ['Stretch Elastic', 'Soft Cosy'], 'keyword': 'Winter Thermal Joggers Trousers Casual'},
]
HIGHLIGHT_OK = ('High Waisted Comfy Fit Fleece Warm Leggings for Women UK, '
                'Stretch Elastic Soft Cosy Winter Thermal Joggers Trousers Casual')
TITLE_OK = 'Christmas Reindeer Graphic Pullover Sweatshirt'


def _snap_norm(phrases):
    rows = [{'phrase': p, 'kind': 'attribute', 'sources': ['x!A1'],
             'placements': [{'category': 'UK女士卫衣', 'major': 'attribute'}]}
            for p in phrases]
    snap = m.snapshot(rows)
    return ({m.normalized(r['phrase']): r for r in snap},
            {r['id']: r for r in snap})


def _comp_obj(groups, title=TITLE_OK, notes=None):
    return {
        'title': title,
        'highlight_groups': groups,
        'vision_facts': {'garment_type': {'value': 'winter legging',
                                          'confidence': 'high', 'evidence': 'photo'}},
        'source_notes': notes or [],
    }


def _all_phrases(groups):
    return [p for g in groups for p in (*g['attributes'], g['keyword'])]


def test_builder_assembles_two_bank_groups_in_range():
    snap, by_id = _snap_norm(_all_phrases(GROUPS_OK))
    comp = m._build_highlight(_comp_obj(GROUPS_OK), snap, by_id, TITLE_OK)
    assert comp['composed']
    assert comp['review'] is False
    assert comp['highlight'] == HIGHLIGHT_OK
    assert comp['highlight_characters'] == 122
    assert not comp['issues'], comp['issues']


def test_builder_rejects_fewer_than_two_groups_without_padding():
    one = [GROUPS_OK[0]]
    snap, by_id = _snap_norm(_all_phrases(one))
    comp = m._build_highlight(_comp_obj(one), snap, by_id, TITLE_OK)
    assert comp['composed'] is False
    assert comp['highlight'] == ''
    assert comp['review'] is True
    assert any('不足两组' in x for x in comp['issues'])


def test_builder_rejects_off_bank_term_unlabeled():
    groups = [
        {'attributes': ['High Waisted', 'Made Up Fluffy'], 'keyword': 'Fleece Leggings'},
        {'attributes': ['Stretch Elastic', 'Soft Cosy'], 'keyword': 'Winter Thermal Joggers'},
    ]
    snap, by_id = _snap_norm(_all_phrases(groups)[2:])  # first group attrs not in bank
    comp = m._build_highlight(_comp_obj(groups), snap, by_id, TITLE_OK)
    assert comp['composed'] is False
    assert comp['highlight'] == ''
    assert any('不在候选库' in x for x in comp['issues'])


def test_builder_allows_self_written_term_but_flags_review():
    groups = [
        {'attributes': ['High Waisted', 'Soft Cosy'], 'keyword': 'Fleece Leggings for Women'},
        {'attributes': ['Stretch Elastic', 'Comfy Fit'], 'keyword': 'Winter Thermal Trousers'},
    ]
    bank_phrases = ['High Waisted', 'Fleece Leggings for Women', 'Stretch Elastic',
                    'Comfy Fit', 'Winter Thermal Trousers']
    notes = [{'id': None, 'phrase': 'Soft Cosy', 'operation': 'self_written'}]
    snap, by_id = _snap_norm(bank_phrases)
    comp = m._build_highlight(_comp_obj(groups, notes=notes), snap, by_id, TITLE_OK)
    assert comp['composed'] is True
    assert comp['review'] is True
    assert not any('不在候选库' in x for x in comp['issues'])


def test_builder_flags_highlight_length_out_of_range():
    groups = [
        {'attributes': ['High Waisted', 'Comfy Fit'], 'keyword': 'Fleece Warm Leggings for Women UK Winter'},
        {'attributes': ['Stretch Elastic', 'Soft Cosy'], 'keyword': 'Winter Thermal Joggers Trousers Casual'},
    ]
    snap, by_id = _snap_norm(_all_phrases(groups))
    comp = m._build_highlight(_comp_obj(groups), snap, by_id, TITLE_OK)
    assert comp['composed'] is True
    assert comp['review'] is True
    assert any('字符' in x and '120–125' in x for x in comp['issues'])


def test_builder_traces_spelling_variant_back_to_bank_row():
    groups = [
        {'attributes': ['Soft Cosy', 'Full Length'], 'keyword': 'pyjama trousers women'},
        {'attributes': ['Baggy Thick', 'Comfy Fit'], 'keyword': 'lounge pants ladies'},
    ]
    bank_phrases = ['Soft Cosy', 'Full Length', 'pajama trousers women',
                    'Baggy Thick', 'Comfy Fit', 'lounge pants ladies']
    snap, by_id = _snap_norm(bank_phrases)
    # Locate the bank row id for the US-spelled note phrase.
    row = next(r for r in by_id.values() if r['phrase'] == 'pajama trousers women')
    notes = [{'id': row['id'], 'phrase': 'pajama trousers women', 'operation': 'exact'}]
    comp = m._build_highlight(_comp_obj(groups, notes=notes), snap, by_id, TITLE_OK)
    assert not any('不在候选库' in x for x in comp['issues']), comp['issues']


def test_builder_traces_variant_with_extra_modifier():
    groups = [
        {'attributes': ['Soft Cosy', 'Full Length'], 'keyword': 'casual sport leggings for women uk'},
        {'attributes': ['Baggy Thick', 'Comfy Fit'], 'keyword': 'lounge pants ladies'},
    ]
    bank_phrases = ['Soft Cosy', 'Full Length', 'sports leggings for women uk',
                    'Baggy Thick', 'Comfy Fit', 'lounge pants ladies']
    snap, by_id = _snap_norm(bank_phrases)
    row = next(r for r in by_id.values() if r['phrase'] == 'sports leggings for women uk')
    notes = [{'id': row['id'], 'phrase': 'sports leggings for women uk', 'operation': 'adapted'}]
    comp = m._build_highlight(_comp_obj(groups, notes=notes), snap, by_id, TITLE_OK)
    assert not any('不在候选库' in x for x in comp['issues']), comp['issues']


def test_builder_flags_title_highlight_root_overlap():
    groups = [
        {'attributes': ['High Waisted', 'Comfy Fit'], 'keyword': 'Fleece Warm Leggings for Women UK'},
        {'attributes': ['Stretch Elastic', 'Soft Cosy'], 'keyword': 'Winter Thermal Joggers Trousers Casual'},
    ]
    snap, by_id = _snap_norm(_all_phrases(groups))
    # Title reuses the "legging" root already used in the highlight.
    comp = m._build_highlight(_comp_obj(groups, title='Warm Fleece Leggings For Women'), snap, by_id,
                              'Warm Fleece Leggings For Women')
    assert comp['review'] is True
    assert any('重复词根' in x for x in comp['issues'])


# --- Deterministic local title composition ---

def _title_obj(first, second, notes=None, facts=None):
    return {
        'first_longtail': first,
        'second_longtail': second,
        'vision_facts': facts or {'garment_type': {'value': 'legging',
                                                   'confidence': 'high', 'evidence': 'photo'}},
        'source_notes': notes or [],
    }


def test_title_builds_two_sourced_longtails_in_range():
    first, second = 'Fleece Leggings for Women UK', 'Winter Thermal Joggers Trousers Casual'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id)
    assert t['composed']
    assert t['review'] is False
    assert t['title'] == first + ' ' + second
    assert 65 <= t['title_characters'] <= 75
    assert not t['issues'], t['issues']


def test_title_rejects_off_bank_term_unlabelled():
    first = 'Fleece Leggings for Women UK'
    snap, by_id = _snap_norm([first])
    t = m._build_title(_title_obj(first, 'Made Up Ski Pants'), snap, by_id)
    assert t['composed'] is False
    assert t['review'] is True
    assert any('不在候选库' in x for x in t['issues'])


def test_title_flags_missing_female_audience():
    first, second = 'Thermal Joggers Trousers Casual', 'Fleece Warm Leggings Women'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id)
    assert any('女性受众' in x for x in t['issues'])


def test_title_flags_mutual_root_between_longtails():
    first, second = 'Fleece Leggings for Women UK', 'Warm Fleece Leggings'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id)
    assert any('两条长尾词根重复' in x for x in t['issues'])


def test_title_flags_highlight_root_overlap():
    first, second = 'Fleece Leggings for Women UK', 'Winter Thermal Joggers Casual'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id,
                       highlight_roots={'fleece'})
    assert any('标题与亮点重复词根' in x for x in t['issues'])


def test_title_flags_length_out_of_range():
    first, second = 'Tights', 'Joggers'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id)
    assert t['composed'] is True
    assert any('字符' in x and '65–75' in x for x in t['issues'])


def test_title_exempts_shared_category_and_audience_roots():
    first, second = 'Fleece Leggings for Women UK', 'Winter Thermal Joggers Casual'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id,
                       highlight_roots={'legging', 'woman', 'trouser'})
    assert not any('标题与亮点重复词根' in x for x in t['issues'])


def test_title_self_written_term_flags_review_but_keeps_composed():
    first = 'Fleece Leggings for Women UK'
    notes = [{'id': None, 'phrase': 'Cosy Winter Joggers', 'operation': 'self_written'}]
    snap, by_id = _snap_norm([first])
    t = m._build_title(_title_obj(first, 'Cosy Winter Joggers', notes=notes), snap, by_id)
    assert t['composed'] is True
    assert t['review'] is True
    assert not any('不在候选库' in x for x in t['issues'])


# --- Conservative local pad: same-root longer bank terms only ---

def _pad_row(i, phrase, role):
    return {'id': i, 'role': role, 'phrase': phrase, 'sources': [], 'volume': 0}


def test_pad_lengthens_keyword_with_same_root_longer_bank_term():
    groups = [
        {'attributes': ['High Waisted', 'Comfy Fit'], 'keyword': 'Fleece Leggings'},
        {'attributes': ['Stretch Elastic', 'Soft Cosy'], 'keyword': 'Winter Joggers Casual'},
    ]
    rows = [
        _pad_row(1, 'High Waisted', 'attribute'),
        _pad_row(2, 'Comfy Fit', 'attribute'),
        _pad_row(3, 'Stretch Elastic', 'attribute'),
        _pad_row(4, 'Soft Cosy', 'attribute'),
        _pad_row(5, 'Fleece Leggings', 'core'),
        _pad_row(6, 'Winter Joggers Casual', 'longtail'),
        _pad_row(7, 'Fleece Lined Leggings Women Warm UK', 'longtail'),
        _pad_row(8, 'Denim Jacket Men Casual', 'longtail'),
    ]
    padded_groups, padded = m._pad_groups(copy.deepcopy(groups), rows, set())
    # Same-root longer bank term replaces the short keyword.
    assert padded_groups[0]['keyword'] == 'Fleece Lined Leggings Women Warm UK'
    # Unrelated-root long candidate is never pulled in.
    assert not any('Denim Jacket' in p['phrase'] for p in padded)
    assert padded[0]['id'] == 7
    # The other group has no same-root longer option, so it stays untouched.
    assert padded_groups[1]['keyword'] == 'Winter Joggers Casual'


def test_resolve_adapted_variant_shared_stems_without_full_cover():
    rows = [{'phrase': 'ladies thick fleece lounge pants', 'kind': 'longtail',
             'sources': ['x!A1'],
             'placements': [{'category': 'UK女士保暖裤', 'major': 'longtail'}]}]
    snap = m.snapshot(rows)
    by_norm = {m.normalized(r['phrase']): r for r in snap}
    by_id = {r['id']: r for r in snap}
    obj = {'source_notes': [{'id': snap[0]['id'], 'phrase': 'ladies thick fleece lounge pants',
                             'operation': 'reference'}]}
    notes = m._parse_notes(obj, by_id)
    # Variant adds "coral" and drops ladies/thick; shared >=2 stems still traces
    # back to the bank row instead of being rejected as off-bank.
    status = m._resolve_term('coral fleece lounge pants', notes, by_norm)
    assert status == 'bank'


def test_title_flags_repeated_gender_in_second_longtail_without_stripping():
    first, second = 'Fleece Leggings for Women UK', 'Warm Joggers Ladies Thick'
    snap, by_id = _snap_norm([first, second])
    t = m._build_title(_title_obj(first, second), snap, by_id)
    # Flagged for review, but the second phrase is kept as the model wrote it.
    assert any('次条长尾重复女性受众词' in x for x in t['issues'])
    assert t['review'] is True
    assert 'ladies' in t['title'].casefold()


def test_pad_leaves_groups_when_no_same_root_candidate():
    groups = [
        {'attributes': ['High Waisted', 'Comfy Fit'], 'keyword': 'Fleece Leggings'},
        {'attributes': ['Stretch Elastic', 'Soft Cosy'], 'keyword': 'Winter Joggers Casual'},
    ]
    rows = [
        _pad_row(1, 'High Waisted', 'attribute'),
        _pad_row(2, 'Comfy Fit', 'attribute'),
        _pad_row(5, 'Fleece Leggings', 'core'),
        _pad_row(6, 'Winter Joggers Casual', 'longtail'),
        _pad_row(8, 'Denim Jacket Men Casual', 'longtail'),
    ]
    padded_groups, padded = m._pad_groups(copy.deepcopy(groups), rows, set())
    assert padded_groups == groups
    assert padded == []
