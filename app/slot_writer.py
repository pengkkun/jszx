"""One attested search phrase, product details and independently allocated highlight groups."""
from itertools import combinations, product, islice
from .keywords import normalized
from .llm import AIError
from . import pair_contract, uk_quality

REVISION = 'v150_catalog_slots_1'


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
    if implicit:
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


def audit(title, text, facts):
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
        for selected in product(*matches):
            used = set(taken)
            heads = {hit['head']}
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


def highlights(spec, pool, first_head, used, reserved, combos):
    remaining = [h for h in spec['nouns'] if h not in spec.get('title_only', ()) and h != first_head and not claims(spec, (), h) & used]
    for size in range(min(len(remaining), 4), 0, -1):
        found = False
        for first in remaining:
            for others in combinations([h for h in remaining if h != first], size - 1):
                heads = (first, *others)
                if frozenset(normalized(h) for h in heads) in combos:
                    continue
                implied = set().union(*(claims(spec, (), h) for h in heads))
                lists = []
                for i, h in enumerate(heads):
                    blocked = used | (implied - claims(spec, (), h))
                    opts = [g for g in pool[h, i == 0] if not blocked & g[2]]
                    if not opts:
                        break
                    opts.sort(key=lambda g: (not bool(g[4]), abs(len(g[0]) - (115 // size - 2))))
                    lists.append(opts)
                if len(lists) != size:
                    continue
                shortest = [min(len(g[0]) for g in opts) + 2 for opts in lists]
                longest = [max(len(g[0]) for g in opts) + 2 for opts in lists]
                budget = 3000

                def search(i, prefix, occupied, groups):
                    nonlocal budget
                    if i == size:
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
    for title, hit, keys, used in titles(spec):
        if normalized(title) in prior_titles:
            continue
        relevance = hit['relevance']
        if 'descriptions' in spec or spec.get('locale') == 'DE':
            prefix = normalized(hit['phrase']) + ' '
            repeats = sum(t.startswith(prefix) for t in prior_titles)
            relevance = (*relevance, -repeats)
        if spec.get('locale') == 'DE':
            selling = {spec['families'].get(k, k) for k in facts['selling_points']}
            relevance = (*relevance, len(used & selling), int(bool({'occasion', 'summer'} & used)))
        value = sum(spec['weights'].get(k, 0) for k in keys)
        if spec.get('verified_keywords'):
            # Rank search slots before comparing the wording of their highlights.
            relevance = (*relevance, value)
        rank = (relevance, value, -abs(len(title)-70))
        options.append((rank, title, hit, keys, used))
    memo = {}
    accepted = None
    for rank, title, hit, keys, used in sorted(options, key=lambda x: x[0], reverse=True):
        if accepted is not None and rank[0] < accepted:
            break
        first = hit['head']
        state = first, frozenset(used)
        if state not in memo:
            memo[state] = list(highlights(spec, pool, first, used, prior_highlights, combos))
        for text, groups in memo[state]:
            heads = [first, *(g[1] for g in groups)]
            exact = int(bool(groups[0][4]))
            priority = (len(heads), exact, int(facts['head_grades'][first]['grade'] == 'A'),
                        sum(facts['head_grades'][h]['grade'] == 'A' for h in heads))
            base = dict(search=21 + exact * 2 + 2 * bool(hit.get('position')),
                        distinctive=min(20, 10 + rank[1] // 10),
                        novelty=10 - contest.history.title_penalty(title),
                        natural=15 - sum(len(g[3]) < 2 for g in groups[1:-1]))
            contest.offer(priority, title, text, base, rank, (hit, keys, groups))
        if contest.choices:
            accepted = rank[0]
        if len(contest.choices) == 3 and len(memo) >= 18:
            break
    if not contest.choices:
        raise AIError('需复核：原长尾与现有属性无法同时满足标题 65–75 字符、亮点 110–125 字符和去重规则')
    best = contest.choices[0]
    hit, keys, groups = best.payload
    notes = [dict(phrase=hit.get('original', hit['phrase']), operation='标题开头整条命中词库', sources=hit['sources'])]
    cycles = []
    for text, head, _, attrs, source in groups:
        row = source or facts['head_sources'][head]
        original = row.get('original', row['phrase'])
        whole, kind = source_kind(text, original, bool(source))
        notes.append(dict(phrase=original, operation=kind, sources=row.get('sources', [])))
        cycles.append(dict(keyword=head, attributes=list(attrs), text=text,
                           exact=whole, source_kind=kind))
    layout = dict(tails=[hit['phrase']], title_attributes=[spec['details'][k] for k in keys],
                  cycle_groups=cycles)
    if spec.get('locale') == 'DE':
        layout['title_suffix'] = best.title[len(hit['phrase']):].strip()
        if spec.get('verified_keywords'):
            from itertools import product as combinations_of_forms
            layout['title_attributes'] = next(list(parts) for parts in combinations_of_forms(
                *(spec['title_forms'][k] for k in keys)) if ' '.join(parts) == layout['title_suffix'])
    assigned = dict(writer_rule_version=REVISION, selected_keyword_category=product['selected_keyword_category'],
                    backend=backend, vision_tags=obs, fact_evidence=facts, core_words=[hit['head'], *(g[1] for g in groups)],
                    source_notes=notes, bank_count=len(rows), candidate_count=len(spec['queries']),
                    selected_composition=layout, search_query=hit, strategy='原长尾＋属性插槽',
                    needs_human_review=bool(facts.get('review_notes')),
                    **contest.result(), **meta)
    return dict(result=dict(title=best.title, highlight=best.highlight, mechanical_pass=True, issues=[]),
                assigned=assigned)
