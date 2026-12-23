"""Joint allocation and review for UK tops and outerwear. No SKU-specific copy."""

from bisect import bisect_right
from collections import defaultdict
from itertools import combinations, product

from . import pair_contract, uk_head_grades, uk_quality
from .keywords import normalized
from .llm import AIError
from .policy_v080 import violating_brands
from .title_word_cap import word_cap_issues
from .uk_grammar import has_title_connector
from .uk_heads import TITLE_SEPARATOR
from .uk_upper import BROAD, FEATURES, REVISION, facts_for, head_of, match_heads

ORDER = [
    'oversized',
    'relaxed',
    'fitted',
    'boxy',
    'cropped',
    'mid_length',
    'longline',
    'structured',
    'sleeveless',
    'long_sleeve',
    'short_sleeve',
    'balloon',
    'drop',
    'hood',
    'v_neck',
    'crew_neck',
    'high_neck',
    'point_collar',
    'stand_collar',
    'button_front',
    'open_front',
    'zip',
    'full_zip',
    'belted',
    'scallop',
    'plain',
    'checked',
    'floral',
    'camo',
    'striped',
    'printed',
    'ribbed',
    'knit',
    'diamond',
    'quilted',
    'padded',
    'winter',
    'denim',
]
DISTINCTIVE = {
    'crew_neck',
    'stand_collar',
    'v_neck',
    'full_zip',
    'hood',
    'drawstring',
    'plush_hood',
    'camo',
    'checked',
    'striped',
    'floral',
    'high_neck',
    'ribbed',
    'knit',
    'diamond',
    'quilted',
    'scallop',
    'gold_buttons',
    'lapels',
    'denim',
    'padded',
}


def noun(head):
    return {'t-shirt': 'T-Shirt', 'cover-up': 'Cover-Up'}.get(head, head.capitalize())


# Alternative descriptions specify the location of a visible detail.
# Both short and expanded forms consume the same evidence exactly once.
DETAIL_FORMS = {
    'front_buttons': 'a row of buttons down the front',
    'relaxed': 'a relaxed fit through the body',
    'rib_hem': 'ribbing along the hem',
    'rib_cuff': 'ribbing at the cuffs',
    'knit': 'a textured knit surface',
}


def title_detail(detail):
    words = detail.split()
    return ' '.join(
        w
        if w in ('a', 'an', 'the', 'and', 'at', 'of', 'on', 'down', 'inside', 'around', 'through', 'along')
        else '-'.join(part.capitalize() for part in w.split('-'))
        for w in words
    )


def title_parts(facts, head, first, plural=False):
    keys = facts['features']
    mods = [k for k in ORDER if k in keys and FEATURES[k][0]]
    if head == 'hoodie':
        mods = [k for k in mods if k != 'hood']
    for n in range(3):
        for prefix in combinations(mods, n):
            if 'denim' in prefix and head != 'jacket':
                continue
            if head == 'jacket' and facts['category'] == 'gilet' and 'sleeveless' not in prefix:
                continue
            name = noun(head) + ('s' if plural else '')
            base = ' '.join([*(FEATURES[k][0] for k in prefix), name])
            if n and not first:
                yield base, frozenset(prefix)
            if n and first:
                yield base + ' for Women', frozenset(prefix)
            if n < 2:
                for k in keys:
                    if (
                        k in prefix
                        or k in ('winter', 'denim', 'plain')
                        or (head == 'hoodie' and k == 'hood')
                    ):
                        continue
                    for detail in dict.fromkeys((FEATURES[k][1], DETAIL_FORMS.get(k))):
                        if detail:
                            part = base + ' with ' + title_detail(detail)
                            if first:
                                part = "Women's " + part
                            yield part, frozenset((*prefix, k))


def allocations(facts):
    heads = facts['core_heads']
    # The primary name always leads when supplied. Reserve the remaining
    # relevant nouns for highlights, regardless of the number of source rows.
    if len(heads) < 2 or heads[0] in BROAD - {'top'}:
        return
    for second in heads[1:]:
        if second in {'streetwear', 'casualwear'} or (
            second == 'jumper' and facts['category'] == 'sweatshirt'
        ):
            continue  # Style categories are supplemental, never a title anchor.
        rest = [h for h in heads[1:] if h != second]
        if rest:
            yield heads[0], second, rest, False
        elif heads[0] in facts['plural_fallback']:
            yield heads[0], second, [heads[0]], True


def titles(facts, reserved):
    prior_endings = {' '.join(t.split()[-5:]) for t in reserved}
    for first, second, rest, plural in allocations(facts):
        left = [p for p in title_parts(facts, first, True, plural) if pair_contract.precise_tail(p[0])]
        right = [p for p in title_parts(facts, second, False) if pair_contract.precise_tail(p[0])]
        # Different wording with the same facts leaves the same choices for
        # the highlight. Keep the strongest title for each such state.
        best = {}
        for a, ka in left:
            for b, kb in right:
                if not 62 <= len(a) + len(b) <= 72 or ka & kb:
                    continue
                keys = ka | kb
                if 'jacket' in rest and facts['category'] == 'gilet' and 'sleeveless' in keys:
                    continue
                if 'denim' in facts['features'] and 'denim' not in ka:
                    continue
                title = a + TITLE_SEPARATOR + b
                norm = normalized(title)
                if norm in reserved:
                    continue
                source = facts['head_sources'][second]
                rank = (
                    4 * (second not in BROAD)
                    + min(4, source['weight'])
                    + 3 * len(keys & DISTINCTIVE)
                    + 2 * (' for Women' in a)
                    - abs(len(title) - 70) / 4
                    - 6 * (' '.join(norm.split()[-5:]) in prior_endings)
                    - 2 * (len(keys) > 3)
                    - 2 * (a.startswith("Women's") and ' with ' in b)
                )
                if keys not in best or rank > best[keys][0]:
                    best[keys] = (rank, title, keys, rest, plural)
        yield from sorted(best.values(), key=lambda x: -x[0])


def fit_clauses(head, available):
    # Connect upper-body details to the cut and hem in a single keyword group.
    if 'relaxed' not in available or head in BROAD - {'top'}:
        return
    hems = available & {'curved_hem', 'straight_hem', 'rib_hem', 'band_hem'}
    sleeves = available & {'long_sleeve', 'short_sleeve', 'balloon'}
    upper = available & {
        'point_collar',
        'v_neck',
        'crew_neck',
        'stand_collar',
        'plain',
        'drop',
        'front_buttons',
        'lapels',
    }
    for hem in sorted(hems):
        if 'front_buttons' in upper:
            cut = 'This ' + noun(head).lower() + ' is cut for a relaxed fit through the body.'
            placket = (
                ' A row of buttons runs down the front towards the '
                + FEATURES[hem][1].removeprefix('a ')
                + '.'
            )
            yield cut + placket, frozenset(('front_buttons', 'relaxed', hem))
            for neckline in sorted(upper & {'point_collar', 'v_neck', 'stand_collar', 'lapels'}):
                start = (
                    'This '
                    + noun(head).lower()
                    + ' has '
                    + FEATURES[neckline][1]
                    + ' and '
                    + DETAIL_FORMS['front_buttons']
                )
                end = '. The body has a relaxed fit and ' + FEATURES[hem][1] + '.'
                yield start + end, frozenset((neckline, 'front_buttons', 'relaxed', hem))
        for sleeve in sorted(sleeves):
            for key in sorted(upper):
                keys = frozenset((key, sleeve, hem, 'relaxed'))
                start = (
                    'This '
                    + noun(head).lower()
                    + ' has '
                    + FEATURES[key][1]
                    + ' and '
                    + FEATURES[sleeve][1]
                )
                end = ' and ends in ' + FEATURES[hem][1] + '.'
                yield start + '. It is cut for a relaxed fit through the body' + end, keys
                if hem == 'rib_hem' and 'rib_cuff' in available:
                    fit = 'This ' + noun(head).lower() + ' has a relaxed fit with '
                    trim = '. Ribbing runs around the cuffs and along the hem.'
                    yield fit + FEATURES[key][1] + ' and ' + FEATURES[sleeve][1] + trim, keys | {'rib_cuff'}
                for cuff in sorted(available & {'rib_cuff', 'button_cuff', 'elastic_cuff'}):
                    yield (
                        start + ' with ' + FEATURES[cuff][1] + '. It is cut for a relaxed fit' + end,
                        keys | {cuff},
                    )


def clauses(head, available):
    """A group expresses one garment name with one or more observed details."""
    name = noun(head)
    yield from fit_clauses(head, available)
    keys = sorted(available - {'denim', 'winter'})
    if head == 'jacket' and 'sleeveless' in available:
        # A gilet is only a jacket when explicitly qualified as sleeveless.
        keys = ['sleeveless']
    for size in range(1, min(len(keys), 5) + 1):
        for group in combinations(keys, size):
            details = [FEATURES[k][1] for k in group]
            attrs = frozenset(group)
            if head == 'hoodie' and 'hood' in attrs:
                continue
            if size == 1:
                if head == 'jacket' and 'sleeveless' in attrs:
                    yield 'Sleeveless Jacket', attrs
                    continue
                yield name + ' with ' + details[0], attrs
                if group[0] in DETAIL_FORMS:
                    yield name + ' with ' + DETAIL_FORMS[group[0]], attrs
                if FEATURES[group[0]][0]:
                    yield FEATURES[group[0]][0] + ' ' + name, attrs
            elif size == 2:
                if 'long_sleeve' in attrs:
                    for cuff in attrs & {'rib_cuff', 'elastic_cuff', 'button_cuff'}:
                        yield name + ' with long sleeves finished with ' + FEATURES[cuff][1], attrs
                        yield name + ' featuring long sleeves with ' + FEATURES[cuff][1], attrs
                # Alternative descriptions consume the same attributes and leave
                # room for another garment name without repeating a detail.
                variants = [
                    (FEATURES[k][1], DETAIL_FORMS[k]) if k in DETAIL_FORMS else (FEATURES[k][1],)
                    for k in group
                ]
                for pair in product(*variants):
                    for link in (' with ', ' featuring '):
                        yield name + link + ' and '.join(pair), attrs
                for i, k in enumerate(group):
                    if FEATURES[k][0]:
                        yield FEATURES[k][0] + ' ' + name + ' featuring ' + details[1 - i], attrs
            else:
                # Two coordinated pairs avoid both long comma lists and
                # invented connective filler in a one-group highlight.
                if size == 3 and 'contrast_cuff' in attrs:
                    main = ' and '.join(FEATURES[k][1] for k in group if k != 'contrast_cuff')
                    yield (
                        f'This {name.lower()} features {main}. '
                        'The cuffs are finished with contrast trim on the inside.',
                        attrs,
                    )
                if size == 3:
                    yield name + ' pairing ' + details[0] + ' with ' + ' and '.join(details[1:]), attrs
                if size == 4:
                    if {'point_collar', 'button_front'} <= attrs:
                        main = ' and '.join(
                            FEATURES[k][1] for k in group if k not in {'point_collar', 'button_front'}
                        )
                        yield (
                            f'This {name.lower()} features {main}. '
                            'It has a pointed collar and buttons down the front.',
                            attrs,
                        )
                    yield (
                        name
                        + ' combining '
                        + ' and '.join(details[:2])
                        + ' with '
                        + ' and '.join(details[2:]),
                        attrs,
                    )
                    yield (
                        'This '
                        + name.lower()
                        + ' features '
                        + ' and '.join(details[:2])
                        + ' along with '
                        + ' and '.join(details[2:]),
                        attrs,
                    )
                for i, k in enumerate(group):
                    if FEATURES[k][0]:
                        rest = details[:i] + details[i + 1 :]
                        start = FEATURES[k][0] + ' ' + name
                        if size == 3:
                            yield start + ' with ' + ' and '.join(rest), attrs
                        else:
                            yield (
                                start
                                + ' pairing '
                                + ' and '.join(rest[:-2])
                                + ' with '
                                + ' and '.join(rest[-2:]),
                                attrs,
                            )


def groups_for(heads, available, previous):
    # Enumerate subsets from largest to smallest. The character budget and
    # remaining facts bound group count, never a pre-set number of slots.
    choices = {h: sorted((len(t), t, k) for t, k in clauses(h, available) if len(t) <= 125) for h in heads}
    sizes = {h: [n for n, _, _ in options] for h, options in choices.items()}

    def search(chosen, limit):
        # Prefix lengths alone cannot tell us which evidence is still free.
        # Keep a small sample for ranking, then retry without pruning before
        # giving up a head. The fallback only needs one valid witness.
        if any(not sizes[h] for h in chosen):
            return
        seen = defaultdict(int)

        def visit(i, text, used, slots):
            head = chosen[i]
            later = chosen[i + 1 :]
            prefix = len(text) + 2 * bool(text)
            shortest = sum(sizes[h][0] + 2 for h in later)
            longest = sum(sizes[h][-1] + 2 for h in later)
            start = bisect_right(sizes[head], 109 - prefix - longest)
            stop = bisect_right(sizes[head], 125 - prefix - shortest)
            for index in range(start, stop):
                _, part, keys = choices[head][index]
                if keys & used or len(available) - len(used) - len(keys) < len(later):
                    continue
                full = text + ', ' + part if text else part
                slot = (head, part, keys)
                if not later:
                    if normalized(full) not in previous and not word_cap_issues(full):
                        yield full, slots + [slot]
                    continue
                if limit:
                    bucket = (i, len(full) // 5)
                    if seen[bucket] >= limit:
                        continue
                    seen[bucket] += 1
                yield from visit(i + 1, full, used | keys, slots + [slot])

        yield from visit(0, '', frozenset(), [])

    for count in range(min(len(heads), len(available)), 0, -1):
        found = False
        for chosen in combinations(heads, count):
            for result in search(chosen, 8 if count > 2 else None):
                found = True
                yield result
        if found:
            return
        if count > 2:
            for chosen in combinations(heads, count):
                witness = next(search(chosen, None), None)
                if witness:
                    yield witness
                    return


def audit(title, text, facts):
    if not facts.get('features') or not facts.get('core_heads'):
        return ['错误：缺少上装商品属性或大词分配依据']
    tails = title.split(TITLE_SEPARATOR)
    if len(tails) != 2 or not has_title_connector(title):
        return ['错误：标题须有两段长尾，以 - 分隔且包含 for 或 with']
    if not all(map(pair_contract.precise_tail, tails)):
        return ['错误：标题每段长尾至少四个词']
    parts = tails + text.split(', ')
    heads = [head_of(part) for part in parts]
    plan = next(
        (
            plan
            for plan in allocations(facts)
            if heads[:2] == list(plan[:2]) and set(heads[2:]) <= set(plan[2])
        ),
        None,
    )
    if not plan or len(set(heads[2:])) != len(heads[2:]) or not all(heads):
        return ['错误：上装大词不匹配、重复或缺少词库来源']
    if issues := uk_head_grades.check_used(facts, heads):
        return issues
    used = set()
    for i, (part, head) in enumerate(zip(parts, heads)):
        options = (
            title_parts(facts, head, i == 0, i == 0 and plan[3])
            if i < 2
            else clauses(head, facts['features'].keys() - used)
        )
        keys = next((keys for candidate, keys in options if candidate.casefold() == part.casefold()), None)
        if (
            i >= 2
            and head == 'jacket'
            and facts['category'] == 'gilet'
            and not part.lower().startswith('sleeveless ')
        ):
            return ['错误：马甲不能使用没有无袖限定的 Jacket']
        if not keys or keys & used or (i == 0 and 'denim' in facts['features'] and 'denim' not in keys):
            return ['错误：上装属性缺乏依据、重复或词序不符']
        used.update(keys)
    if violating_brands(title + ' ' + text):
        return ['错误：含有禁用品牌']
    return ['错误：' + s for s in word_cap_issues(title) + word_cap_issues(text)]


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = facts_for(product, obs)
    matched = match_heads(rows, facts)
    prior_titles, prior_keywords, prior_combos = reserved
    selection = uk_quality.Selection(facts, obs, REVISION, prior_titles, highlights)
    expanded = {h for h, source in facts['head_sources'].items() if source.get('derivation')}
    strong = {h for h, info in facts['head_grades'].items() if info['grade'] == 'A'}
    options = sorted(titles(facts, prior_titles), key=lambda t: -t[0])
    for value, title, used, rest, plural in options:
        available = facts['features'].keys() - used - {'winter', 'denim'}
        capacity = min(len(rest), len(available))
        direct = len(set(rest) - expanded)
        first, second = map(head_of, title.split(TITLE_SEPARATOR))
        title_search = 12 + sum(min(5, facts['head_sources'][h]['weight']) for h in (first, second))
        distinctive = min(20, 8 + 6 * len(used & DISTINCTIVE))
        novelty = 10 - selection.history.title_penalty(title)
        natural = 15 - 2 * (title.count(' with ') > 1) - 2 * (len(used) > 3)
        # A possible third option must survive pruning, even after a winner exists.
        best_score = selection.confidence + 10 + title_search + 3 + distinctive + novelty + natural + 5
        bound = (
            capacity + 2 - int(plural),
            min(0, direct - capacity),
            second in strong,
            min(capacity, len(strong.intersection(rest))),
            best_score,
        )
        if not selection.competitive(bound):
            continue
        for text, slots in groups_for(rest, available, highlights):
            heads = [s[0] for s in slots]
            terms = [s[1] for s in slots]
            priority = (
                len(set([first, second, *heads])),
                -sum(h in expanded for h in heads),
                second in strong,
                sum(h in strong for h in heads),
            )
            repeat = int(frozenset(map(normalized, terms)) in prior_combos) + int(
                bool(prior_keywords.intersection(terms))
            )
            redundant = sum(max(0, text.casefold().count(w) - 1) for w in ('button', 'ribbed', 'ribbing'))
            scores = {
                'search': title_search + min(3, sum(h not in expanded for h in heads)),
                'distinctive': distinctive,
                'natural': natural - 2 * redundant,
                'novelty': novelty - 2 * repeat,
            }
            selection.offer(priority, title, text, scores,
                            (value, text.startswith('This '), -abs(len(text) - 115)), (slots, plural))
    if not selection.choices:
        raise AIError(
            f'需复核，已匹配大词 {" / ".join(facts["core_heads"])}，{len(facts["features"])} 项属性不足以组成合规且不重复的标题和亮点'
        )
    best = selection.choices[0]
    title, text = best.title, best.highlight
    slots, plural = best.payload
    tails = title.split(TITLE_SEPARATOR)
    notes = []
    for i, part in enumerate(tails + [s[1] for s in slots]):
        h = head_of(part)
        source = facts['head_sources'][h]
        word = h
        if plural and h == facts['core_heads'][0]:
            source = facts['plural_fallback'][h][int(i == 0)]
            word = h + 's' if i == 0 else h
        notes.append(
            {
                'phrase': part,
                'core_word': word,
                'grade': facts['head_grades'][h]['grade'],
                'sources': source['sources'],
                'operation': source.get('derivation', '仅提取大词') + '，来自 ' + source['phrase'],
            }
        )
    if facts['category'] == 'sweatshirt' and any(n['core_word'] == 'jumper' for n in notes):
        facts['review_notes'].append('Jumper 用于描述无帽套头版型，请复核英国站用词，未据此推断针织材质')
    if plural:
        facts['review_notes'].append('只有两个独立大词，已使用词库单独收录的单复数各一次，请复核')
    groups = [{'keyword': part, 'text': part, 'attributes': sorted(keys)} for h, part, keys in slots]
    assigned = dict(
        core_words=[n['core_word'] for n in notes],
        writer_rule_version=REVISION,
        selected_keyword_category=product['selected_keyword_category'],
        backend=backend,
        vision_tags=obs,
        fact_evidence=facts,
        source_notes=notes,
        vision_facts={'可见细节': {'value': obs['evidence'], 'confidence': obs['confidence']}},
        selected_composition={'tails': tails, 'cycle_groups': groups},
        strategy='上装 · 优先覆盖不同大词',
        **selection.result(),
        candidate_count=matched,
        bank_count=len(rows),
        needs_human_review=bool(facts['review_notes']),
        **meta,
    )
    issues = pair_contract.errors(title, [text], assigned)
    if issues:
        raise AIError(issues[0])
    return {
        'result': {
            'title': title,
            'highlight': text,
            'issues': facts['review_notes'],
            'mechanical_pass': True,
        },
        'assigned': assigned,
    }
