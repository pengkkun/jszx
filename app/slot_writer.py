"""Attested search phrases, product details and independently allocated highlight groups."""
from itertools import combinations, product, islice
from .keywords import normalized
from .llm import AIError
from . import pair_contract, uk_quality

REVISION = 'v150_catalog_slots_1'


def title_heads(hit):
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
        if expected is not None and not expected.startswith(phrase + ' '):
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


def audit(title, text, facts, recorded=None):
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
    if not all(matches):
        return ['错误：亮点不符合已核实的属性和关键词插槽']
    for candidate, hit, _, taken in titles(spec, title):
        if candidate != title:
            continue
        if recorded is not None:
            primary = dict(hit)
            second = primary.pop('secondary', None)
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
        if spec.get('dual_first'):
            from .de_aba import priority as board_priority
            if spec.get('selling_points'):
                from .de_slots import point_locations
                from .de_traffic import pair_priority
                points = point_locations(spec, [hit, second] if second else [hit], keys)
                # Keep the head-first and specific-noun preferences, then reward
                # exact selling points ahead of softer query tie-breakers.
                relevance = (*relevance[:3], int(spec['selling_points'][0] in points),
                             len(points), pair_priority(hit, second), *relevance[3:])
            relevance = (int(bool(second)), board_priority(hit, second), *relevance,
                         *(second['relevance'] if second else ()))
        if 'descriptions' in spec or spec.get('locale') == 'DE':
            prefix = normalized(hit['phrase']) + ' '
            repeats = sum(t.startswith(prefix) for t in prior_titles)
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
    accepted = None
    for rank, title, hit, keys, used in sorted(options, key=lambda x: x[0], reverse=True):
        if accepted is not None and rank[0] < accepted:
            break
        first = hit['head']
        occupied_heads = title_heads(hit)
        state = frozenset(occupied_heads), frozenset(used)
        if state not in memo:
            memo[state] = list(highlights(spec, pool, occupied_heads, used, prior_highlights, combos))
        for text, groups in memo[state]:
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
            accepted = rank[0]
        if len(contest.choices) == 3 and len(memo) >= 18:
            break
    if not contest.choices:
        if spec.get('dual_first'):
            from .de_slots import rejection_reason
            raise AIError('未出稿，德国男鞋必须有两条独立长尾。' + rejection_reason(spec, had_pair_title))
        raise AIError('需复核：原长尾与现有属性无法同时满足标题 65–75 字符、亮点 110–125 字符和去重规则')
    best = contest.choices[0]
    hit, keys, groups = best.payload
    heads = title_heads(hit)
    hit = dict(hit)
    second = hit.pop('secondary', None)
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
    if spec.get('selling_points'):
        from .de_slots import point_locations
        layout['point_locations'] = point_locations(spec, leads, keys, groups)
    if spec.get('locale') == 'DE':
        layout['title_suffix'] = best.title[len(' '.join(layout['tails'])):].strip()
        if spec.get('verified_keywords'):
            from itertools import product as combinations_of_forms
            layout['title_attributes'] = next(list(parts) for parts in combinations_of_forms(
                *(spec['title_forms'][k] for k in keys)) if ' '.join(parts) == layout['title_suffix'])
            if spec.get('sample_layout'):
                preferred = spec['sample_layout']['preferred']
                layout['sample_matches'] = [part for k, part in zip(keys, layout['title_attributes'])
                                            if preferred.get(k) == part]
    assigned = dict(writer_rule_version=REVISION, selected_keyword_category=product['selected_keyword_category'],
                    backend=backend, vision_tags=obs, fact_evidence=facts, core_words=[*heads, *(g[1] for g in groups)],
                    source_notes=notes, bank_count=len(rows), candidate_count=len(spec['queries']),
                    selected_composition=layout, search_query=hit, strategy='原长尾＋属性插槽',
                    needs_human_review=bool(facts.get('review_notes')),
                    **contest.result(), **meta)
    if spec.get('dual_first'):
        if len(leads) != 2:
            raise AIError('未出稿，德国男鞋缺少第二条已核实长尾')
        assigned['search_queries'] = leads
        assigned['strategy'] = '双长尾'
    return dict(result=dict(title=best.title, highlight=best.highlight, mechanical_pass=True, issues=[]),
                assigned=assigned)
