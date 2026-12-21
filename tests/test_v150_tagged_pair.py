from app import short_pair_v150 as m


def _row(phrase, role, rid=None):
    return {'id': rid, 'phrase': phrase, 'role': role, 'normalized': m.normalized(phrase)}


def test_parse_tags_keeps_legal_and_falls_back_other():
    tags = m.parse_tags({'category': 'leggings', 'fit': 'skinny', 'material': 'fleece',
                         'pattern': 'striped', 'length': 'full', 'holiday': 'christmas',
                         'confidence': 'high'})
    assert tags['category'] == 'leggings'
    assert tags['fit'] == 'skinny'
    assert tags['material'] == 'fleece'
    # striped is not in the pattern enum -> other
    assert tags['pattern'] == 'other'
    assert tags['holiday'] == 'christmas'
    assert tags['confidence'] == 'high'


def test_parse_tags_unknown_confidence_defaults_medium():
    tags = m.parse_tags({'confidence': 'certain'})
    assert tags['confidence'] == 'medium'
    assert tags['category'] == 'other'


def test_features_of_classifies_material_fit_pattern_holiday():
    f = m.features_of('Fleece Lined Loose Floral Christmas Leggings for Women')
    assert 'fleece' in f['material']
    assert 'loose' in f['fit']
    assert 'floral' in f['pattern']
    assert 'christmas' in f['holiday']


def test_slot_bank_buckets_by_role():
    rows = [_row('High Waisted', 'attribute', 1),
            _row('Fleece Leggings for Women', 'longtail', 2),
            _row('Warm Thermal Trousers', 'core', 3)]
    slots = m.slot_bank(rows)
    assert len(slots['attributes']) == 1
    assert len(slots['tails']) == 2


def test_is_bottoms_gate_excludes_outerwear():
    assert m.is_bottoms('Fleece Leggings for Women')
    assert m.is_bottoms('Lounge Pyjama Pants')
    assert not m.is_bottoms('Padded Winter Coat Women')
    assert not m.is_bottoms('Fleece Lined Hoodie')


def test_compose_title_picks_audience_first_and_bands_length():
    tails = [
        _row('Fleece Lined Leggings for Women UK', 'longtail', 1),
        _row('High Waisted Warm Thermal Trousers', 'longtail', 2),
    ]
    tags = m.parse_tags({'material': 'fleece'})
    out = m.compose_title(tails, tags)
    assert out['ok']
    assert m.TITLE_LO <= out['chars'] <= m.TITLE_HI
    assert 'women' in out['t1'].lower()
    assert not m._roots(out['t1']) & m._roots(out['t2'])


def test_compose_title_reviews_when_no_audience_tail():
    tails = [_row('Warm Thermal Trousers', 'longtail', 1),
             _row('Slim Fit Joggers', 'longtail', 2)]
    out = m.compose_title(tails, m.parse_tags({}))
    assert not out['ok']
    assert out['review']


def test_compose_highlight_two_distinct_groups():
    attrs = [_row('High Waisted', 'attribute', 1),
             _row('Side Pockets', 'attribute', 2),
             _row('Fleece Lined', 'attribute', 3),
             _row('Stretch Fit', 'attribute', 4)]
    tails = [_row('Warm Thermal Lounge Trousers', 'longtail', 5),
             _row('Relaxed Slim Yoga Joggers', 'longtail', 6)]
    out = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    assert len(out['groups']) == 2
    kws = [g['keyword'] for g in out['groups']]
    assert len(set(kws)) == 2
    # keyword roots must not collide with each other
    assert not (m._roots(kws[0]) & m._roots(kws[1]))


def test_audience_root_exempt_from_clash():
    a = 'Fleece Joggers for Women'
    b = 'Yoga Leggings Ladies UK'
    assert (m._roots(a) & m._roots(b)) - m.EXEMPT_ROOTS == set()


def test_attribute_slots_partition_fabric_fit_waist():
    assert m.attr_slot('Skinny Fit') == 'fit'
    assert m.attr_slot('Baggy Fit') == 'fit'
    assert m.attr_slot('High Waisted') == 'waist'
    assert m.attr_slot('Fleece Lined') == 'fabric'


def test_same_slot_attribute_pair_is_rejected():
    attrs = [_row('Skinny Fit', 'attribute', 1), _row('Baggy Fit', 'attribute', 2)]
    tails = [_row('Warm Thermal Lounge Trousers', 'longtail', 3),
             _row('Relaxed Slim Yoga Joggers', 'longtail', 4)]
    out = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    # Two fit-only attributes cannot form a valid pair: no composed group.
    assert out['groups'] == []


def test_other_slot_attributes_not_mutually_exclusive():
    # Two unclassified ('other') attributes are not a conflicting slot pair;
    # only two attributes sharing a concrete slot (fit/fabric/...) reject each other.
    attrs = [_row('Elegant', 'attribute', 1), _row('Casual', 'attribute', 2),
             _row('Trendy', 'attribute', 3), _row('Fashion', 'attribute', 4)]
    tails = [_row('Warm Thermal Lounge Trousers Women', 'longtail', 5),
             _row('Relaxed Slim Yoga Joggers Women', 'longtail', 6)]
    out = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    assert len(out['groups']) == 2


def test_cross_direction_keywords_preferred():
    attrs = [_row('High Waisted', 'attribute', 1), _row('Fleece Lined', 'attribute', 2),
             _row('Side Pockets', 'attribute', 3), _row('Stretch Fit', 'attribute', 4)]
    tails = [_row('Fleece Thermal Joggers Women', 'longtail', 5),
             _row('Yoga Gym Running Leggings Women', 'longtail', 6),
             _row('Warm Fluffy Trousers Ladies', 'longtail', 7)]
    out = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    assert len(out['groups']) == 2
    kws = [g['keyword'] for g in out['groups']]
    dirs = [m.direction_of(k) for k in kws]
    assert not (dirs[0] & dirs[1])


def test_oversized_keyword_excluded_from_highlight_pool():
    # A stuffed 60+ char longtail must not occupy the keyword slot; the group
    # budget only fits a 18–44 char keyword next to two short attributes.
    attrs = [_row('High Waisted', 'attribute', 1), _row('Fleece Lined', 'attribute', 2),
             _row('Side Pockets', 'attribute', 3), _row('Stretch Fit', 'attribute', 4)]
    long = ('Fleece Lined Joggers Womens Straight Leg Thermal Warm Winter Trousers '
            'Flared Wide Leg High Waisted Pockets Cotton')
    tails = [_row(long, 'longtail', 5),
             _row('Yoga Gym Running Leggings Women', 'longtail', 6),
             _row('Warm Fluffy Lounge Trousers Women', 'longtail', 7)]
    out = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    assert len(out['groups']) == 2
    for g in out['groups']:
        assert len(g['keyword']) <= m.KW_MAX_LEN
        assert g['keyword'] != long


def test_pool_keeps_all_bottoms_tails_context_free():
    # The v150 slot pool is local-only (bank is never sent to the tag model),
    # so an unrelated-context bottoms tail must not be squeezed out by scoring.
    product = {'selected_keyword_category': 'UK女士保暖裤', 'name': '保暖裤'}
    rows = [
        {'id': 1, 'phrase': 'Fleece Lined Leggings for Women', 'kind': 'longtail'},
        {'id': 2, 'phrase': 'Yoga Gym Running Joggers Women', 'kind': 'longtail'},
        {'id': 3, 'phrase': 'Warm Pyjama Lounge Bottoms Women', 'kind': 'longtail'},
        {'id': 4, 'phrase': 'Padded Winter Coat Women', 'kind': 'longtail'},
    ]
    pool, snap, _ = m._pool(rows, product)
    phrases = {r['phrase'] for r in pool if r['role'] == 'longtail'}
    assert 'Fleece Lined Leggings for Women' in phrases
    assert 'Yoga Gym Running Joggers Women' in phrases
    assert 'Warm Pyjama Lounge Bottoms Women' in phrases
    assert 'Padded Winter Coat Women' not in phrases


def test_category_tag_boosts_and_penalises_garment_nouns():
    tags = m.parse_tags({'category': 'pyjama', 'confidence': 'high'})
    pyjama = _row('Fleece Fluffy Pyjama Lounge Bottoms Women', 'longtail', 1)
    yoga = _row('Bootcut Yoga Pants with Pockets Women', 'longtail', 2)
    denim = _row('High Waisted Flare Denim Jeans Women', 'longtail', 3)
    assert m.tag_match_score(pyjama, tags) > m.tag_match_score(yoga, tags)
    assert m.tag_match_score(yoga, tags) < m.tag_match_score(pyjama, tags)
    assert m.tag_match_score(denim, tags) < m.tag_match_score(pyjama, tags)


def test_merge_tags_visual_wins_local_fills_other():
    visual = m.parse_tags({'category': 'leggings', 'pattern': 'other'})
    local = {'category': 'pyjama', 'pattern': 'floral', 'fit': 'loose'}
    merged = m._merge_tags(local, visual)
    assert merged['category'] == 'leggings'   # visual wins
    assert merged['pattern'] == 'floral'      # local fills other
    assert merged['fit'] == 'loose'           # local fills missing


def test_local_name_tags_parse_chinese_clues():
    p = {'name': '睡裤女冬季珊瑚绒加绒加厚宽松大码', 'original_title': ''}
    tags = m._local_name_tags(p)
    assert tags['category'] == 'pyjama'
    assert tags['material'] == 'fleece'
    assert tags['fit'] == 'loose'


def test_material_conflict_excludes_foreign_fabric():
    # A concrete material tag must not pair a foreign-fabric phrase (wool/merino)
    # onto a cotton item; a pure wool phrase is also kept off an unseen-fabric
    # (other) item, while a cotton phrase survives an other tag.
    attrs = [_row('High Waisted', 'attribute', 1), _row('Side Pockets', 'attribute', 2),
             _row('Stretch Fit', 'attribute', 3), _row('Slim Fit', 'attribute', 4)]
    tails = [_row('Cotton Thermal Leggings for Women UK', 'longtail', 5),
             _row('Merino Wool Base Layer Leggings Women', 'longtail', 6)]
    tags = m.parse_tags({'material': 'cotton'})
    out = m.compose_highlight(attrs, tails, set(), tags)
    kws = [g['keyword'] for g in out['groups']]
    assert not any(('wool' in k or 'merino' in k) for k in kws)
    assert m._material_conflict('Merino Wool Base Layer Leggings Women', 'other') is True
    assert m._material_conflict('Cotton Thermal Leggings for Women UK', 'other') is False
    assert m._material_conflict('Merino Wool Base Layer Leggings Women', 'wool') is False


def test_pattern_conflict_excludes_wrong_motif():
    plain = m.parse_tags({'pattern': 'plain'})
    floral = m.parse_tags({'pattern': 'floral'})
    assert m._pattern_conflict('Leopard Print Gym Leggings Women', plain) is True
    assert m._pattern_conflict('Floral Printed Leggings Women', plain) is True
    assert m._pattern_conflict('Leopard Print Leggings Women', floral) is True
    assert m._pattern_conflict('Floral Leggings Women', floral) is False
    assert m._pattern_conflict('Thermal Leggings Women', plain) is False
    assert m._pattern_conflict('Floral Leggings Women', m.parse_tags({'pattern': 'other'})) is False


def test_color_gate_blocks_unsupported_colour():
    unknown = {'known': False, 'allow': set()}
    brown = {'known': True, 'allow': {'brown', 'chocolate', 'coffee', 'camel'}}
    assert m._color_conflict('Black Thermal Leggings Women', unknown) is True
    assert m._color_conflict('Chocolate Brown Leggings Women', unknown) is True
    assert m._color_conflict('Chocolate Brown Leggings Women', brown) is False
    assert m._color_conflict('Black Leggings Women', brown) is True
    # Phrases without a colour word are never blocked.
    assert m._color_conflict('Thermal Leggings Women', unknown) is False
    assert m._color_conflict('Black Leggings Women', None) is False


def test_fact_synthesis_uses_only_observed_clues():
    from app import fact_compose_v150 as fc
    # Minimal name: no pocket / waist clue -> those phrases must not be invented.
    product = {'name': '女士加绒打底裤', 'original_title': ''}
    facts = fc.extract_extended_facts(product, 'UK女士保暖裤')
    tags = m.parse_tags({'category': 'leggings'})
    syn = fc.build_synthetic_rows(tags, facts)
    joined = ' '.join(r['phrase'] for r in syn['attributes'] + syn['tails'])
    assert 'pocket' not in joined
    assert 'tummy' not in joined
    assert facts.get('warmth_en')
    assert any('leggings for women uk' in t['phrase'] for t in syn['tails'])
    assert all(r['synthetic'] for r in syn['attributes'] + syn['tails'])


def test_fact_synthesis_holiday_and_motif_phrases():
    from app import fact_compose_v150 as fc
    product = {'name': '女士万圣节印花打底裤', 'original_title': ''}
    facts = fc.extract_extended_facts(product, 'UK女士保暖裤')
    tags = m._merge_tags(m._local_name_tags(product), m.parse_tags({'confidence': 'high'}))
    syn = fc.build_synthetic_rows(tags, facts)
    tails = ' '.join(t['phrase'] for t in syn['tails'])
    assert 'halloween' in tails
    assert 'printed' in tails


def test_build_slots_marks_synthetic_rows():
    product = {'name': '女士花卉显瘦打底裤', 'original_title': ''}
    tags = m._merge_tags(m._local_name_tags(product), m.parse_tags({'confidence': 'high'}))
    slots, snap, extra = m.build_slots([], product, tags, 'UK女士保暖裤')
    assert extra['color_policy'] is not None
    syn_tails = [r for r in slots['tails'] if r.get('synthetic')]
    assert syn_tails
    assert any('floral' in r['phrase'] for r in syn_tails)


def test_highlight_allows_attribute_roots_shared_with_title():
    # Fleece / high-waisted are core attribute words and may recur in the
    # highlight even when the title already used them; the two highlight groups
    # themselves still must not share the keyword root.
    attrs = [_row('Fleece Lined', 'attribute', 1), _row('High Waisted', 'attribute', 2),
             _row('Side Pockets', 'attribute', 3), _row('Slim Fit', 'attribute', 4)]
    tails = [_row('Winter Thermal Joggers Women', 'longtail', 5),
             _row('Yoga Gym Running Leggings Women', 'longtail', 6)]
    title_roots = m._roots('fleece lined high waisted leggings women')
    out = m.compose_highlight(attrs, tails, title_roots, m.parse_tags({}))
    assert len(out['groups']) == 2


def test_fact_terms_capture_observed_features():
    from app import fact_compose_v150 as fc
    product = {'name': '女士冬季加绒羊羔绒收腹提臀口袋打底保暖裤', 'original_title': ''}
    facts = fc.extract_extended_facts(product, 'UK女士保暖裤')
    tags = m.parse_tags({'category': 'leggings'})
    terms = fc.fact_english_terms(tags, facts)
    assert {'tummy control', 'butt lifting', 'side pockets'} <= terms
    roots = m.fact_roots_from_terms(terms)
    assert {'tummy', 'butt', 'pocket'} <= roots


def test_dedupe_title_keeps_first_category_and_audience_only():
    out = m.dedupe_title_phrase(
        'Halloween Printed Leggings for Women UK',
        'High Waisted Leggings Tummy Control Women')
    low = out.lower()
    assert low.count('legging') == 1
    assert low.count('women') == 1
    # Factual modifiers are never removed.
    assert 'tummy control' in low
    assert 'high waisted' in low
    # Original casing of retained words is preserved.
    assert out.startswith('Halloween Printed Leggings')


def test_dedupe_title_handles_stacked_noun_inside_one_tail():
    out = m.dedupe_title_phrase(
        'Fleece Lined Leggings Women Thermal Winter Leggings', 'Leggings')
    assert out.lower().count('legging') == 1
    assert out.endswith('Winter')


def test_dedupe_title_trims_dangling_joiner():
    out = m.dedupe_title_phrase('Warm Leggings for Women UK', 'Leggings with')
    assert not out.lower().endswith('with')


def test_fact_backed_synthetic_attr_outranks_generic_real_attr():
    tags = m.parse_tags({})
    tummy = {'phrase': 'Tummy Control', 'synthetic': True}
    lace = {'phrase': 'Lace Trim', 'synthetic': False}

    # Without a fact signal the real bank phrase keeps its existing priority.
    assert sorted([tummy, lace], key=lambda a: m._attr_rank(a, tags, None))[0] is lace

    # With observed facts, the specific (even synthetic) phrase wins over a
    # generic unsupported descriptor because relevance precedes source origin.
    fact_roots = m.fact_roots_from_terms({'tummy control'})
    ordered = sorted([lace, tummy], key=lambda a: m._attr_rank(a, tags, fact_roots))
    assert ordered[0] is tummy
    assert m._fact_hits('Tummy Control Leggings', fact_roots) >= 1
    assert m._fact_hits('Lace Trim Leggings', fact_roots) == 0


def test_fit_gate_blocks_opposing_leg_shape_only():
    slim = {'block_loose': True, 'block_slim': False, 'allow_plus': False}
    assert m._fit_conflict('Wide Leg Thermal Leggings Women', slim) is True
    assert m._fit_conflict('Flared Fleece Leggings', slim) is True
    assert m._fit_conflict('Loose Fit Warm Trousers', slim) is True
    # "wide waistband" is a waist detail, not a wide-leg fit claim.
    assert m._fit_conflict('Wide Waistband', slim) is False
    # A slim item may keep skinny/slim descriptors.
    assert m._fit_conflict('Slim Fit', slim) is False
    assert m._fit_conflict('Wide Leg', None) is False


def test_plus_size_requires_observed_evidence():
    no_plus = {'block_loose': False, 'block_slim': False, 'allow_plus': False}
    with_plus = {'block_loose': False, 'block_slim': False, 'allow_plus': True}
    assert m._fit_conflict('Plus Size Fleece Leggings', no_plus) is True
    assert m._fit_conflict('Curvy Thermal Pants', no_plus) is True
    assert m._fit_conflict('Plus Size Fleece Leggings', with_plus) is False


def test_dangling_phrase_filter_keeps_complete_size_words():
    assert m._dangling_phrase('Fleece Lined Thermal Size') is True
    assert m._dangling_phrase('Warm Leggings with') is True
    assert m._dangling_phrase('Plus Size') is False
    assert m._dangling_phrase('Fleece Leggings for Women UK') is False
    assert m._dangling_phrase('XL Size') is False


def test_exact_size_codes_kept_out_of_shared_copy():
    assert m._exact_size_phrase('xs black fleece leggings women') is True
    assert m._exact_size_phrase('XXL Thermal Leggings for Women') is True
    assert m._exact_size_phrase('Leggings Size S') is True
    # Plus-size wording and possessive women's are not exact size codes.
    assert m._exact_size_phrase('Plus Size Fleece Leggings Women') is False
    assert m._exact_size_phrase("Women's Thermal Leggings") is False
    assert m._exact_size_phrase('Cropped Length Leggings Tall') is False


def test_size_plus_detection_uses_current_row_and_name():
    from app import fact_compose_v150 as fc
    big = fc.extract_extended_facts(
        {'name': '女士加绒打底裤 黑色 XXXL', 'attributes': {'size': 'XXXL'}},
        'UK女士保暖裤')
    assert big.get('size_plus') is True
    small = fc.extract_extended_facts(
        {'name': '女士铅笔修身打底裤 天蓝色 S', 'attributes': {'size': 'S'}},
        'UK女士保暖裤')
    assert not small.get('size_plus')
    # A lone XL is regular extended sizing, not plus.
    xl = fc.extract_extended_facts({'attributes': {'size': 'M,L,XL'}},
                                   'UK女士保暖裤')
    assert not xl.get('size_plus')
    # Parent size runs (S..XXXL) do justify plus wording on the parent row.
    parent = fc.extract_extended_facts({'attributes': {'size': 'S,M,L,XL,XXL'}},
                                       'UK女士保暖裤')
    assert parent.get('size_plus') is True


def test_single_motif_fallback_forms_two_groups():
    # Fair-isle is the only intent; the title already owns it, so strict
    # cross-group motif exclusion leaves no keyword pair. The controlled
    # fallback still builds two groups from distinct longtails / attributes.
    attrs = [_row('Fleece Lined', 'attribute', 1),
             _row('High Waisted', 'attribute', 2),
             _row('Slim Fit', 'attribute', 3),
             _row('Side Pockets', 'attribute', 4)]
    tails = [_row('Fair Isle Print Leggings Women UK', 'longtail', 5),
             _row('Fair Isle Knit Yoga Leggings Women', 'longtail', 6)]
    title_roots = m._roots('fair isle print leggings for women uk yoga')
    out = m.compose_highlight(attrs, tails, title_roots, m.parse_tags({}))
    assert len(out['groups']) == 2
    kws = {g['keyword'] for g in out['groups']}
    assert len(kws) == 2
    attr_ids = [a for g in out['groups'] for a in g['attributes']]
    assert len(set(attr_ids)) == 4


def test_fit_policy_from_slim_name_and_chinese_plus():
    from app import fact_compose_v150 as fc
    slim = fc.extract_extended_facts(
        {'name': '女士修身加绒小脚铅笔打底裤', 'attributes': {'size': 'S'}},
        'UK女士保暖裤')
    pol = fc.fit_policy(slim)
    assert pol['block_loose'] is True
    assert pol['allow_plus'] is False
    plus = fc.extract_extended_facts({'name': '女士大码宽松保暖裤'},
                                     'UK女士保暖裤')
    ppol = fc.fit_policy(plus)
    assert ppol['allow_plus'] is True
    assert ppol['block_slim'] is True
    # Contradictory name does not hard-block either direction.
    both = fc.extract_extended_facts({'name': '女士修身阔腿裤'},
                                     'UK女士保暖裤')
    bpol = fc.fit_policy(both)
    assert bpol['block_loose'] is False and bpol['block_slim'] is False


def test_repetition_cost_normalises_synonym_feature_keys():
    # slim fit / skinny map to the same fit:skinny key -> repetition cost.
    same = m.repetition_cost([['Slim Fit'], ['Skinny']])
    assert same >= 2
    # Different concrete dimensions (waist vs fleece) do not repeat.
    distinct = m.repetition_cost([['High Waisted'], ['Fleece Lined']])
    assert distinct == 0


def test_verbatim_run_blocks_multiword_copy_allows_single_noun():
    seq = m._stem_seq('christmas printed leggings for women uk')
    assert m.phrase_is_verbatim_run('printed leggings', seq)
    assert not m.phrase_is_verbatim_run('leggings', seq)
    assert not m.phrase_is_verbatim_run('fleece lined', seq)


def test_keyword_cluster_detects_tail_reskin_but_not_new_intent():
    assert m.keyword_cluster_conflict(
        'christmas printed leggings women',
        'christmas printed leggings for women uk')
    assert not m.keyword_cluster_conflict(
        'christmas printed leggings women',
        'gym yoga running leggings women')


def test_holiday_gate_excludes_other_festival_and_detects_presence():
    tags = m.parse_tags({'holiday': 'christmas'})
    assert m._holiday_conflict('Halloween Leggings Women', tags)
    assert not m._holiday_conflict('Christmas Leggings Women', tags)
    assert m.holiday_present('Christmas Leggings', tags)
    assert not m.holiday_present('Plain Gym Leggings', tags)


def test_single_longtail_title_needs_no_second_tail():
    phrase = ('women buttery soft tummy control leggings plus size '
              'workout gym yoga')
    assert m.TITLE_LO <= len(phrase) <= m.TITLE_HI
    out = m.compose_title([_row(phrase, 'longtail', 1)], m.parse_tags({}))
    assert out['ok']
    assert out['composition'].startswith('single_longtail')
    assert out['t2'] == ''
    assert m.TITLE_LO <= out['chars'] <= m.TITLE_HI


def test_highlight_has_no_trailing_comma_and_uses_comma_between_rounds():
    attrs = [_row('High Waisted', 'attribute', 1),
             _row('Fleece Lined', 'attribute', 2),
             _row('Side Pockets', 'attribute', 3),
             _row('Stretch Fit', 'attribute', 4)]
    tails = [_row('Warm Thermal Lounge Trousers Women', 'longtail', 5),
             _row('Yoga Gym Running Leggings Women', 'longtail', 6)]
    out = m.compose_highlight(attrs, tails, set(), m.parse_tags({}))
    assert out['groups']
    assert not out['highlight'].endswith(',')
    if len(out['groups']) > 1:
        assert ', ' in out['highlight']




