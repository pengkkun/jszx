"""Attested search phrases, product details and independently allocated highlight groups."""
from itertools import combinations, product, islice
from .keywords import normalized
from .llm import AIError
from . import pair_contract, uk_quality

REVISION = 'v150_catalog_slots_1'


def title_heads(hit):
    if hit.get('complement'):
        return (hit['head'], hit['complement']['head'])
    if hit.get('front'):
        return (hit['front']['head'], hit['head'])
    return (hit['head'], hit['secondary']['head']) if 'secondary' in hit else (hit['head'],)


def source_kind(text, phrase, anchored):
    """Only case and whitespace may differ for a whole-group match."""
    if text.casefold().split() == phrase.casefold().split():
        return True, '亮点整组命中词库'
    if anchored:
        return False, '词库原词加商品属性'
    return False, '仅品类词有词库依据，其余按属性组合'


def claims(spec, keys, head=None):
    """Return independent evidence families. A noun can imply a feature."""
    keys = list(keys)
    implicit = spec['implicit'].get(head)
    # A confirmed elastic closure refines the implicit laces of Schnürschuhe.
    # The whole group still consumes the laces family exactly once.
    qualifier = spec.get('qualifiers', {}).get(head)
    if implicit and not (qualifier and qualifier in keys):
        keys.append(implicit)
    ids = {spec['families'].get(k, k) for k in keys}
    return ids if len(ids) == len(keys) else None


def titles(spec, expected=None):
    for hit in spec['queries']:
        phrase, head = hit['phrase'], hit['head']
        if expected is not None and not (expected.startswith(phrase + ' ') or
                                         (spec.get('tier') == 'sample' and ' ' + phrase + ' ' in ' ' + expected + ' ')):
            continue
        if not pair_contract.precise_tail(phrase) or head not in spec['nouns']:
            continue
        start = claims(spec, hit['attrs'], head)
        if start is None:
            continue
        if spec.get('locale') == 'DE':
            from .de_slots import title_forms
            yield from title_forms(spec, hit, start)
            continue
        options = [k for k, detail in spec['details'].items() if spec['families'].get(k, k) not in start
                   and (expected is None or detail in expected)]
        linked = 'descriptions' in spec
        for n in range(1, min(2 if linked else 6, len(options)) + 1):
            for keys in combinations(options, n):
                occupied = claims(spec, [*hit['attrs'], *keys], head)
                if occupied is None or not set(spec['required']) <= occupied:
                    continue
                parts = [spec['details'][k] for k in keys]
                if linked:
                    joiner = ' and ' if ' with ' in phrase else ' with '
                    title = phrase + joiner + ' and '.join(parts)
                else:
                    title = ' '.join([phrase, *parts])
                if 65 <= len(title) <= 75:
                    yield title, hit, keys, occupied.difference(spec.get('shared', []))


def variants(spec, head, first):
    """Emit (text, explicit attributes, exact source) for one group."""
    noun = spec['nouns'][head]
    if first:
        for row in spec['keywords']:
            if row['head'] == head:
                yield row['phrase'], row['attrs'], row
                if 'descriptions' in spec:
                    if len(row['attrs']) <= 1:
                        for k, detail in spec['descriptions'].items():
                            yield row['phrase'] + ' with ' + detail, [*row['attrs'], k], row
                elif len(row['phrase'].split()) == 2 and not row['attrs']:
                    if spec.get('single_group_details'):
                        from .de_slots import single_group
                        yield from single_group(spec, row)
                    for k, words in spec['modifiers'].items():
                        for word in words:
                            yield word + ' ' + row['phrase'], [k], row
    descriptions = spec.get('descriptions', {})
    if spec.get('locale') == 'DE':
        expanded = spec.get('extended_details', {})
        if spec.get('qualifiers', {}).get(head) == 'elastic_laces':
            expanded = dict(expanded, elastic_laces='elastischen Senkeln')
        for k, detail in expanded.items():
            yield f'{noun} mit {detail}', (k,), None
        for a, b in combinations(expanded, 2):
            yield f'{noun} mit {expanded[a]} und {expanded[b]}', (a, b), None
        for a, b in combinations(spec['postfix'], 2):
            left, right = spec['postfix'][a], spec['postfix'][b]
            yield f"{noun} {left} und {right.removeprefix('mit ')}", (a, b), None
    for a, b in combinations(descriptions, 2):
        yield f'{noun} with {descriptions[a]} and {descriptions[b]}', (a, b), None
    for key, suffix in spec.get('postfix', {}).items():
        for k, words in spec['modifiers'].items():
            if claims(spec, (k, key), head) is not None:
                for word in words:
                    yield f'{word} {noun} {suffix}', (k, key), None
        yield f'{noun} {suffix}', (key,), None
    for n in (2, 1):
        for keys in combinations(spec['modifiers'], n):
            if claims(spec, keys, head) is None:
                continue
            for parts in product(*(spec['modifiers'][k] for k in keys)):
                if sum(len(s.split()) for s in parts) > 7:
                    continue
                yield ' '.join([*parts, noun]), keys, None


def menu(spec):
    groups = {}
    for h in spec['nouns']:
        if h in spec.get('title_only', ()):
            continue
        for first in (True, False):
            result = []
            for text, attrs, source in variants(spec, h, first):
                keys = claims(spec, attrs, h)
                if keys is None or not set(spec.get('requires', {}).get(h, [])) <= keys:
                    continue
                result.append((text, h, keys, attrs, source))
            groups[h, first] = result
    return groups


def audit(title, text, facts, recorded=None, recorded_core=None):
    """Rebuild valid slots on edit/export, including the boundaries of the original query."""
    spec = facts.get('slots')
    if not spec:
        return ['错误：缺少插槽依据']
    if spec.get('locale') == 'UK':
        from .title_word_cap import word_cap_issues
        from .policy_v080 import violating_brands
        from .uk_heads import thermal_overlap
        if violating_brands(title + ' ' + text) or thermal_overlap(title + ' ' + text):
            return ['错误：英国文案含品牌或重复保暖词']
        issues = word_cap_issues(title) + word_cap_issues(text)
        if issues:
            return ['错误：' + issue for issue in issues]
    parts = text.split(', ')
    if not 1 <= len(parts) <= 4:
        return ['错误：亮点最多四组']
    pool = menu(spec)
    matches = [[r for h in spec['nouns'] for r in pool.get((h, i == 0), ()) if r[0] == part]
               for i, part in enumerate(parts)]
    if spec.get('joint_highlight') and len(parts) == 1:
        from .de_highlights import expanded
        matches[0].extend(group[0] for _, group in expanded(spec, (), set(), text))
    if not all(matches):
        return ['错误：亮点不符合已核实的属性和关键词插槽']
    for candidate, hit, _, taken in titles(spec, title):
        if candidate != title:
            continue
        if recorded is not None:
            primary = dict(hit)
            second = primary.pop('secondary', None)
            primary.pop('front', None)
            if primary.pop('complement', None) != recorded_core:
                continue
            if recorded != ([primary, second] if second else [primary]):
                continue
        for selected in product(*matches):
            used = set(taken)
            heads = set(title_heads(hit))
            for _, h, keys, _, _ in selected:
                if h in heads or keys & used:
                    break
                used.update(keys)
                heads.add(h)
            else:
                if spec.get('locale') == 'UK':
                    from .uk_head_grades import check_used
                    return check_used(facts, heads)
                return []
    return ['错误：请核对四词以上原长尾、商品依据及标题和亮点的重复用词']


def group_signature(spec, pairs):
    """Ignore group order and alternate spellings of the same product facts."""
    return frozenset((normalized(head), frozenset(claims(spec, attrs, head)))
                     for head, attrs in pairs)


def highlights(spec, pool, occupied_heads, used, reserved, combos):
    # A specific detail (e.g. elastic laces) may need a different noun set.
    # Prefer covering it before maximising the number of highlight nouns.
    wanted = {k for k in spec.get('selling_points', ()) if spec['families'].get(k, k) not in used}
    if wanted:
        preferred = _highlight_options(spec, pool, occupied_heads, used, reserved, combos, wanted)
        first = next(preferred, None)
        if first is not None:
            yield first
            yield from preferred
            return
    yield from _highlight_options(spec, pool, occupied_heads, used, reserved, combos, set())


def _highlight_options(spec, pool, occupied_heads, used, reserved, combos, wanted):
    remaining = [h for h in spec['nouns'] if h not in spec.get('title_only', ()) and h not in occupied_heads and not claims(spec, (), h) & used]
    for size in range(min(len(remaining), 4), 0, -1):
        found = False
        for first in remaining:
            for others in combinations([h for h in remaining if h != first], size - 1):
                heads = (first, *others)
                if not spec.get('dual_first') and frozenset(normalized(h) for h in heads) in combos:
                    continue
                implied = set().union(*(claims(spec, (), h) for h in heads))
                lists = []
                for i, h in enumerate(heads):
                    blocked = used | (implied - claims(spec, (), h))
                    opts = [g for g in pool[h, i == 0] if not blocked & g[2]]
                    if not opts:
                        break
                    opts.sort(key=lambda g: (not bool(g[4]), abs(len(g[0]) - (115 // size - 2))))
                    if wanted:
                        opts.sort(key=lambda g: -len(wanted.intersection(g[3])))
                    lists.append(opts)
                if len(lists) != size:
                    continue
                if wanted:
                    available = {spec['implicit'].get(h) for h in heads}
                    available.update(k for opts in lists for g in opts for k in g[3])
                    if not wanted <= available:
                        continue
                shortest = [min(len(g[0]) for g in opts) + 2 for opts in lists]
                longest = [max(len(g[0]) for g in opts) + 2 for opts in lists]
                budget = 3000

                def search(i, prefix, occupied, groups):
                    nonlocal budget
                    if i == size:
                        if wanted and not wanted <= {k for g in groups for k in (*g[3], spec['implicit'].get(g[1]))}:
                            return
                        if spec.get('dual_first') and group_signature(
                            spec, ((g[1], g[3]) for g in groups)
                        ) in combos:
                            return
                        if normalized(prefix) not in reserved:
                            yield prefix, groups
                        return
                    for g in lists[i]:
                        if budget <= 0:
                            return
                        budget -= 1
                        if g[2] & occupied:
                            continue
                        text = prefix + ', ' + g[0] if prefix else g[0]
                        if len(text) + sum(shortest[i+1:]) > 125 or len(text) + sum(longest[i+1:]) < 110:
                            continue
                        yield from search(i+1, text, occupied | g[2], [*groups, g])

                for option in islice(search(0, '', used, []), 8):
                    found = True
                    yield option
        if found:
            return


def compose(product, rows, obs, meta, reserved, prior_highlights, backend, facts):
    return compose_prepared(product['selected_keyword_category'], len(rows), obs, meta,
                            reserved, prior_highlights, backend, facts)


def compose_prepared(category, bank_count, obs, meta, reserved, prior_highlights, backend, facts, vote=None, reports=None):
    if facts['slots'].get('tier') != 'strict':
        return _compose(category, bank_count, obs, meta, reserved, prior_highlights, backend, facts)
    from . import de_slots
    failures = {}
    for attempt in de_slots.attempts(facts):
        spec = attempt['slots']
        tier = spec['tier']
        try:
            rep = _compose(category, bank_count, obs, meta, reserved, prior_highlights, backend, attempt, vote, reports)
        except NoCombination as exc:
            failures[tier] = de_slots.STRATEGIES[tier] + ' · ' + str(exc)
            continue
        assigned = rep['assigned']
        if failures.pop(tier, None):
            attempt['review_notes'].append('保留两条完整原词，调整有商品依据的属性后通过标题和亮点检查。')
        if comparison := assigned['fact_evidence']['slots'].get('comparison'):
            tier = 'short'
            failures['comparison'] = (f"保留主长尾，三词副长尾「{comparison['replacement']}」在同期"
                                      f"有更多正搜索量周数和已记录搜索量，替换「{comparison['previous']}」")
        assigned.update(strategy=de_slots.STRATEGIES[tier], composition_tier=tier)
        if attempt.get('closure_warning'):
            rep['result']['issues'].append(attempt['closure_warning'])
        from .de_traffic import sparse
        for lead in assigned.get('search_queries', ()):
            if sparse(lead):
                n = lead['traffic']['positive_weeks']
                assigned['needs_human_review'] = True
                rep['result']['issues'].append(f"请复核「{lead['phrase']}」的需求，近 52 周仅 {n} 周有正搜索量记录")
        if failures:
            assigned.update(fallback_reason=' / '.join(failures.values()), needs_human_review=True)
            rep['result']['issues'].append('请复核二次组合 · ' + assigned['strategy'])
        return rep
    raise NoCombination('未找到符合商品证据及长度要求的组合。' + ' / '.join(failures.values()))


class NoCombination(AIError):
    """Only an exhausted candidate set permits a retry at a lower tier."""


def _compose(category, bank_count, obs, meta, reserved, prior_highlights, backend, facts, vote=None, reports=None):
    spec = facts['slots']
    if not spec['queries']:
        raise AIError('需复核：没有符合商品依据的四词以上原长尾，请补充对应词库')
    prior_titles, _, combos = reserved
    contest = uk_quality.Selection(facts, obs, REVISION, prior_titles, prior_highlights)
    pool = menu(spec)
    options = []
    had_pair_title = False
    for title, hit, keys, used in titles(spec):
        second = hit.get('secondary')
        had_pair_title |= bool(second)
        if normalized(title) in prior_titles:
            continue
        relevance = hit['relevance']
        if spec.get('dual_first') or 'descriptions' in spec or spec.get('locale') == 'DE':
            prefix = normalized(hit['phrase']) + ' '
            repeats = sum(t.startswith(prefix) for t in prior_titles)
            if spec.get('dual_first'):
                from .de_slots import search_rank, detail_rank
                if not second and spec.get('tier') != 'sample':
                    continue
                front = hit.get('front')
                details = (front['attr'], *keys) if front else keys
                search = search_rank(spec, hit, second, repeats)
                relevance = (search, detail_rank(spec, hit, second, details))
                if spec.get('tier') == 'sample':
                    opening = normalized(front['text'] if front else hit['phrase']) + ' '
                    reuse = sum(t.startswith(opening) for t in prior_titles)
                    if spec.get('lead_first'):
                        core = hit.get('complement')
                        extra = [*core['attrs']] if core else []
                        if core and (implicit := spec['implicit'].get(core['head'])):
                            extra.append(implicit)
                        coverage = detail_rank(spec, hit, None, [*extra, *keys])
                        # Keep complete top needs ahead of a decorative suffix.
                        useful = sum(k not in ('round', 'toe_cap', 'side_panels', 'heel_loop', 'textile')
                                     for k in keys)
                        fit = (coverage[:2], useful - len(keys), bool(core),
                               bool(core and core['attrs']), bool(core and core['reference']))
                        # Compare complete benefit coverage and filler burden
                        # before splitting ties by exact opening frequency.
                        (quality, frequency), tie = search
                        protected = (quality, fit[:2], frequency)
                        relevance = ((protected, tie), fit, coverage)
                    else:
                        relevance = (search, -reuse, not front, relevance[-1])
            else:
                relevance = (*relevance, -repeats)
        if spec.get('locale') == 'DE' and not spec.get('selling_points'):
            selling = {spec['families'].get(k, k) for k in facts['selling_points']}
            relevance = (*relevance, len(used & selling), int(bool({'occasion', 'summer'} & used)))
        value = sum(spec['weights'].get(k, 0) for k in keys)
        if spec.get('verified_keywords'):
            # Rank search slots before comparing the wording of their highlights.
            if spec.get('sample_layout'):
                from .de_slots import sample_fit
                relevance = (*relevance, *sample_fit(spec, title, keys))
            relevance = (*relevance, value)
        rank = (relevance, value, -abs(len(title)-70))
        options.append((rank, title, hit, keys, used))
    memo = {}

    def matching_highlights(hit, used):
        heads = title_heads(hit)
        state = frozenset(heads), frozenset(used)
        if state not in memo:
            legacy = highlights(spec, pool, heads, used, prior_highlights, combos)
            if spec.get('joint_highlight'):
                from .de_highlights import choose
                memo[state] = choose(spec, heads, used, prior_highlights, combos, legacy)
            else:
                memo[state] = list(legacy)
        return memo[state]

    options.sort(key=lambda x: x[0], reverse=True)
    if reports and spec.get('dual_first'):
        from .de_competition import replacements
        for challenger in replacements(spec, options, matching_highlights, reports):
            try:
                return _compose(category, bank_count, obs, meta, reserved, prior_highlights,
                                backend, dict(facts, slots=challenger), vote)
            except NoCombination:
                # The replacement must fit a complete title and highlight.
                continue
    picks = {}
    if vote and spec.get('dual_first'):
        from .de_choice import shortlist
        candidates = shortlist(options, matching_highlights, spec['tier'])
        if candidates:
            picks = vote(spec['tier'], candidates)
            options.sort(key=lambda x: picks.get(x[1], 0), reverse=True)
    accepted = None
    for rank, title, hit, keys, used in options:
        decision = picks.get(title, 0), rank[0]
        if accepted is not None and decision < accepted:
            break
        first = hit['head']
        occupied_heads = title_heads(hit)
        for text, groups in matching_highlights(hit, used):
            heads = [*occupied_heads, *(g[1] for g in groups)]
            exact = int(bool(groups[0][4]))
            priority = (len(heads), exact, int(facts['head_grades'][first]['grade'] == 'A'),
                        sum(facts['head_grades'][h]['grade'] == 'A' for h in heads))
            base = dict(search=21 + exact * 2 + 2 * bool(hit.get('position')),
                        distinctive=min(20, 10 + rank[1] // 10),
                        novelty=10 - contest.history.title_penalty(title),
                        natural=15 - sum(len(g[3]) < 2 for g in groups[1:-1]))
            if spec.get('dual_first') and frozenset(normalized(g[1]) for g in groups) in combos:
                base['novelty'] -= 3
            contest.offer(priority, title, text, base, rank, (hit, keys, groups))
        if contest.choices:
            accepted = decision
        if len(contest.choices) == 3 and len(memo) >= 18:
            break
    if not contest.choices:
        if spec.get('dual_first'):
            from .de_slots import rejection_reason
            if spec.get('tier') == 'sample':
                raise NoCombination('原词与可核实属性无法同时满足标题和亮点长度及去重要求')
            if spec.get('tier') == 'short':
                raise NoCombination('没有能通过独立需求、长度、亮点及去重核验的三词副长尾组合')
            if spec.get('tier') == 'support':
                raise NoCombination('无可通过长度和去重检查的互补组合' if had_pair_title else
                                    '缺少不同鞋类词、不同需求且不重复用词的两条原词')
            raise NoCombination(rejection_reason(spec, had_pair_title))
        raise AIError('需复核：原长尾与现有属性无法同时满足标题 65–75 字符、亮点 110–125 字符和去重规则')
    best = contest.choices[0]
    hit, keys, groups = best.payload
    heads = title_heads(hit)
    hit = dict(hit)
    second = hit.pop('secondary', None)
    front = hit.pop('front', None)
    core = hit.pop('complement', None)
    leads = [hit, second] if second else [hit]
    notes = [dict(phrase=q.get('original', q['phrase']), operation='副长尾整条命中词库' if i else '标题开头整条命中词库',
                  sources=q['sources']) for i, q in enumerate(leads)]
    cycles = []
    for text, head, _, attrs, source in groups:
        row = source or facts['head_sources'][head]
        original = row.get('original', row['phrase'])
        whole, kind = source_kind(text, original, bool(source))
        notes.append(dict(phrase=original, operation=kind, sources=row.get('sources', [])))
        cycles.append(dict(keyword=head, attributes=list(attrs), text=text,
                           exact=whole, source_kind=kind))
    layout = dict(tails=[q['phrase'] for q in leads], title_attributes=[spec['details'][k] for k in keys],
                  cycle_groups=cycles)
    if spec.get('joint_highlight'):
        from .de_highlights import explain
        layout['highlight_plan'] = explain(spec, groups)
    if spec.get('selling_points'):
        from .de_slots import point_locations
        layout['point_locations'] = point_locations(spec, leads, keys, groups)
    if spec.get('locale') == 'DE':
        prefix = ''
        if front:
            layout['opening'] = front
            prefix = front['text'] + ' '
            notes[0]['operation'] = '标题内完整长尾命中词库'
            notes.insert(0, dict(phrase=front['keyword'], operation='词表鞋类词＋商品属性',
                                 sources=front['sources']))
            layout['point_locations'][front['attr']] = '开头属性'
            implied = spec['implicit'].get(front['head'])
            if implied in spec['selling_points']:
                layout['point_locations'][implied] = '开头品类词'
        opening = prefix + ' '.join(layout['tails'])
        if core:
            layout['supplementary_core'] = core
            opening += ' ' + core['phrase']
            notes.insert(1, dict(phrase=core['original'], operation='上传词表补充词，未计作长尾',
                                 sources=core['sources']))
            for k in [*core['attrs'], spec['implicit'].get(core['head'])]:
                if k in spec['selling_points']:
                    layout['point_locations'][k] = '补充词'
        layout['title_suffix'] = best.title[len(opening):].strip()
        if spec.get('verified_keywords'):
            from itertools import product as combinations_of_forms
            layout['title_attributes'] = next(list(parts) for parts in combinations_of_forms(
                *(spec['title_forms'][k] for k in keys)) if ' '.join(parts) == layout['title_suffix'])
            for key, part in zip(keys, layout['title_attributes']):
                if sources := spec.get('short_attributes', {}).get(key, {}).get(part):
                    notes.append(dict(phrase=part, operation='标题属性短写，未计作长尾', sources=sources))
            if spec.get('sample_layout'):
                preferred = spec['sample_layout']['preferred']
                layout['sample_matches'] = [part for k, part in zip(keys, layout['title_attributes'])
                                            if preferred.get(k) == part]
    assigned = dict(writer_rule_version=REVISION, selected_keyword_category=category,
                    backend=backend, vision_tags=obs, fact_evidence=facts, core_words=[*heads, *(g[1] for g in groups)],
                    source_notes=notes, bank_count=bank_count, candidate_count=len(spec['queries']),
                    selected_composition=layout, search_query=hit, strategy='原长尾＋属性插槽',
                    needs_human_review=bool(facts.get('review_notes')),
                    **contest.result(), **meta)
    if spec.get('dual_first'):
        if len(leads) != (1 if spec.get('tier') == 'sample' else 2):
            raise AIError('未出稿，德国男鞋缺少第二条已核实长尾')
        from .de_choice import allocation_review
        layout['allocation_review'] = allocation_review(options, leads, matching_highlights, contest.context)
        assigned['allow_xiyou'] = spec.get('allow_xiyou', False)
        assigned['search_queries'] = leads
        assigned['strategy'] = '双长尾'
    return dict(result=dict(title=best.title, highlight=best.highlight, mechanical_pass=True, issues=[]),
                assigned=assigned)
