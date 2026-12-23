"""Joint local ranking for UK bottoms. No model, network, or free-text writer."""
from collections import Counter, defaultdict
from itertools import combinations
from typing import NamedTuple
import re
from functools import lru_cache

from . import pair_contract, uk_head_grades, uk_quality
from .keywords import normalized
from .llm import AIError
from .uk_facts import REVISION, HERO, HOLIDAYS, LEXICON, compatible, facts_for, nouns
from .uk_heads import TITLE_SEPARATOR, family, head_of, select_heads, thermal_overlap, validate_heads
from .uk_grammar import endings, group_forms, title_parts, display_title, has_title_connector
from .short_pair_v150 import keyword_cluster_conflict

STRATEGIES = {'A': '双长尾原词', 'B': '属性增强', 'C': '双核心组合', 'D': '款式或用途优先'}


def _index(rows, facts, parts, *, seen=None):
    """Match complete safe phrases only. Never salvage a substring of a rejected row."""
    heads = nouns(facts)
    allowed = set(heads)
    for group in parts:
        for text, _, _ in group:
            # Accept the exact unsuffixed core even when the audience is explicit.
            allowed.add(text.lower())
            allowed.add(text.lower().removesuffix(' for women'))
    allowed.update(normalized(k) for k in endings(facts))
    allowed.update(head+' for women' for head in heads)
    allowed.update(head_of(head) for head in heads)
    allowed.update(normalized(k) + ' for women' for k in endings(facts) if ' for ' not in k)
    # Common query order in the UK spreadsheets. Still require the whole phrase
    # to describe an approved combination. Never strip arbitrary modifiers.
    allowed.update(k.removesuffix(' for women') + ' women'
                   for k in list(allowed) if k.endswith(' for women'))
    for key in facts['features']:
        allowed.update(v.lower().replace('-', ' ') for v in LEXICON[key])
    pool = defaultdict(set)
    signals = defaultdict(int)
    for row in rows:
        raw = str(row.get('matched_alias') or row.get('phrase') or '').strip().casefold()
        if seen is not None and row.get('kind') != 'attribute' and (root := head_of(raw)):
            seen.add(family(root))
        if not re.fullmatch(r'[a-z -]+', raw):
            continue
        term = ' '.join(raw.replace('-', ' ').split()).removesuffix(' uk')
        if term in allowed:
            subtype = row.get('xiyou_subcategory')
            if subtype and subtype not in ('general', facts['category']):
                continue
            pool[term].update(row.get('sources') or ['上传词库'])
            # KV order follows ABA sorting within each role. It is not search volume.
            position = row.get('xiyou_position')
            if not isinstance(position, int):
                position = 0
            try:
                volume = float(row.get('volume') or 0)
            except (ValueError, TypeError):
                volume = 0
            interest = 2 if volume >= 1000 or 0 < position <= 10 else int(volume > 0 or 0 < position <= 30)
            signals[term] = max(signals[term], interest)
    return dict(pool), signals


def _anchor(text, pool):
    words = normalized(text).split()
    if words[:2] == ['women','s']:
        words = words[2:] + ['for','women']
    matches = [' '.join(words[i:j]) for j in range(len(words), 0, -1) for i in range(j)
               if ' '.join(words[i:j]) in pool and
               head_of(' '.join(words[i:j]))]
    if words[-2:] == ['for', 'women']:
        query = ' '.join(words[:-2] + ['women'])
        if query in pool and head_of(query):
            matches.append(query)
    if not matches and 'thermal' in words:
        alternate = ' '.join('warm' if w == 'thermal' else w for w in words).removesuffix(' for women')
        if alternate in pool:
            return alternate
    return max(matches, key=lambda k: (len(k.split()), 'xiyou_system' in pool[k]), default='')


def _head_sources(pool, signals):
    best = {}
    for phrase in pool:
        head = head_of(phrase)
        if not head:
            continue
        rank = (phrase == head, 'xiyou_system' in pool[phrase], signals[phrase],
                -len(phrase.split()), phrase)
        if head not in best or rank > best[head]:
            best[head] = rank
    return {k: v[-1] for k,v in best.items()}


def _intent(text):
    # Ignore generic contexts, punctuation, modifier order and warm/thermal synonyms.
    words = set(normalized(text).removeprefix('women s ').split())
    if words & {'warm','winter','thermal','cold'}:
        words.difference_update({'warm','winter','thermal','cold'})
        words.add('thermal')
    return frozenset(words - {'for','women','a','an','with','everyday','wear','weather','layering'})


def _history(reserved):
    starts, ends, intents = Counter(), Counter(), Counter()
    for title in reserved:
        raw = normalized(title)
        start, split, end = raw.partition(' for women ')
        if raw.startswith('women s '):
            match = re.match(r"women s (.*?\b(?:leggings|tights|trousers|joggers)) (.+)", raw)
            if match:
                start, split, end = match[1], True, match[2]
        if split:
            starts[start] += 1
            ends[end] += 1
        intents[_intent(title)] += 1
    return starts, ends, intents


def _market_value(anchor, pool, signals):
    if not anchor:
        return 0
    return (4 + min(3, len(anchor.split())-1)
            + 2 * ('xiyou_system' in pool[anchor]) + signals[anchor])


def _selling_points(keys, left, facts):
    available = set(facts['features'])
    priorities = available & (HERO | {'high_waist', 'plus_size', 'thick', 'pockets'})
    score = 20
    for k in priorities - keys:
        if k == 'thick' and 'thermal' in keys:
            continue
        score -= 8 if k in {'plus_size','yoga','faux_sheer','fleece','plush'} else 5
    if priorities and not priorities & left:
        score -= 3
    return max(0, score)


def _title_beam(parts, facts, pool, signals, reserved, *, exhaustive=False):
    starts, ends, intents = _history(reserved)
    best = defaultdict(dict)
    heroes = HERO.intersection(facts['features'])
    emphasis = heroes - {'fleece','plush','knit'}
    holiday = HOLIDAYS.intersection(heroes)
    first, second = [[(t, k, h, _anchor(t, pool)) for t,k,h in side if pair_contract.precise_tail(t)] for side in parts]
    for a, left, head, source_a in first:
        for b, right, other, source_b in second:
            if not (source_a or source_b) or left & right or not 65 <= len(a)+len(b)+len(TITLE_SEPARATOR) <= 75:
                continue
            keys = left | right
            if not compatible(keys) or not holiday <= keys or (heroes and not keys & heroes):
                continue
            if ('Winter' in a and 'Winter' in b) or ('thermal' in left and b.endswith(('for Winter','for Cold Weather'))):
                continue
            title = a + TITLE_SEPARATOR + b
            if not has_title_connector(title) or thermal_overlap(title) or normalized(title) in reserved:
                continue
            sources = (source_a, source_b)
            exact = sum(t.lower() in pool for t in (a,b))
            if exact == 2:
                strategy = 'A'
            elif keys & emphasis:
                strategy = 'D'
            elif exact or any(' ' in x for x in sources):
                strategy = 'B'
            else:
                strategy = 'C'
            search = sum(_market_value(s, pool, signals)
                         for s in sources if s)
            distinct = _selling_points(keys, left, facts)
            natural = 15 - int(' for ' in b)
            if other == 'thermals':
                natural -= 3
            if other == 'pantyhose':
                natural -= 2
            if other == 'pants' and not right & {'thermal','fleece','yoga','plush'}:
                natural -= 3
            if keys & {'plain','pull_on','smooth','tapered','wide_band'}:
                natural -= 2
            if left & {'plain','pull_on','smooth'}:
                natural -= 4
            # Favour the compact possessive over extra prepositions on the same title.
            if a.endswith(' for Women') and (' for ' in b or ' with ' in b):
                natural -= 2
            if 'thick' in left and len(left) > 1:
                natural -= 2
            if 'footless' in left and head == 'leggings' and 'faux_sheer' not in keys:
                natural -= 2
            if 'footless' in left and left & {'ankle','full'}:
                natural -= 3
            if 'fleece' in keys and 'thermal' in keys and 'Winter' in title:
                natural -= 2
            if 'yoga' in keys and other != 'yoga pants':
                natural -= 3
            reuse = starts[normalized(a).removeprefix('women s ').removesuffix(' for women')] * 5 + ends[normalized(b)] * 4
            novelty = max(0, 8 - reuse - 6 * intents[_intent(title)])
            length = 3 if 67 <= len(title) <= 73 else 2
            score = dict(search=search, distinctive=distinct, natural=min(natural, 15),
                         novelty=novelty, length=length)
            rank = (sum(score.values()), exact, -abs(len(title)-70), title)
            # Retain all constraints which affect the remaining clauses.
            slot = (head_of(other), keys, tuple(w for w in ('Layering','Everyday','Winter','Thermal') if w in title))
            old = best[strategy].get(slot)
            if not old or rank > old[0]:
                best[strategy][slot] = (rank, title, keys, sources, score, strategy)
    # Keep candidates that leave evidence for at least one highlight clause.
    feasible = {}
    for strategy in STRATEGIES:
        counts = Counter()
        for candidate in sorted(best[strategy].values(), reverse=True):
            keys = candidate[2]
            if keys not in feasible:
                free = set(facts['features']) - keys - HOLIDAYS - {'thermal','yoga'}
                feasible[keys] = any(compatible(keys | {k}) for k in free)
            second = head_of(candidate[1].split(TITLE_SEPARATOR)[1])
            if feasible[keys] and (exhaustive or counts[second] < 16):
                yield candidate
                counts[second] += 1


@lru_cache(maxsize=2048)
def _same_intent(a, b):
    return keyword_cluster_conflict(a, b)


@lru_cache(maxsize=8192)
def _forms(keyword, attrs):
    return tuple(group_forms(keyword, *attrs))


class Group(NamedTuple):
    keyword: str
    attrs: tuple
    text: str
    claims: frozenset
    hits: int
    reuse: int
    penalty: int


def _options(facts, pool, keywords, combos, head_sources):
    used = Counter(term for combo in combos for term in combo)
    for keyword, claim in endings(facts).items():
        if any(_same_intent(keyword, old) for old in keywords):
            continue
        term = normalized(keyword)
        hits = 2 if term in pool else int(head_of(term) in head_sources)
        yield keyword, claim, hits, used[term]


def _choices(facts, title, title_keys, options):
    """Build only evidence-backed clauses. Each noun can be visited at most once."""
    occupied = {head_of(t) for t in title.split(TITLE_SEPARATOR)}
    forbidden = [w for w in ('Layering','Everyday','Winter') if w in title]
    remaining = sorted(set(facts['features']) - title_keys - HOLIDAYS - {'thermal','yoga'})
    by_head = defaultdict(list)
    attrs = [pair for n in (1, 2) for pair in combinations(remaining, n)
             if compatible(title_keys.union(pair))]
    for keyword, claim, hits, reuse in options:
        head = head_of(keyword)
        if head in occupied or (claim in title_keys and claim not in HOLIDAYS):
            continue
        if 'Cold Weather' in title and keyword.startswith('Winter '):
            continue
        if any(w in keyword for w in forbidden) or thermal_overlap(title + ' ' + keyword):
            continue
        for pair in attrs:
            claims = frozenset(pair) | ({claim} if claim else set())
            if claim in pair or not compatible(title_keys | claims):
                continue
            penalty = int('plain' in pair) + int(head == 'legwear')
            # General wearing contexts should not displace a concrete feature.
            penalty += 2 * ('Everyday' in keyword) + (' for Layering' in keyword)
            # Covered toes describe hosiery, not a general layering category.
            if 'footed' in pair and head in {'thermals', 'base layers'}:
                continue
            if 'footless' in pair and head in {'pants','trousers'}:
                penalty += 3
            for text in _forms(keyword, pair):
                cost = penalty + 2 * ('footless' in pair and head not in {'tights','leggings'})
                by_head[head].append(Group(keyword, pair, text, claims, hits, reuse, cost))
    return by_head


def _cycles(facts, pool, title, title_keys, options, combos, highlights, *, exhaustive=False, history=None):
    """Extend or skip each remaining head within the character budget.

    Keep competing partial phrases of different lengths and group counts.
    The beam limits alternatives per bucket, never the number of groups.
    """
    by_head = _choices(facts, title, title_keys, options)
    required = HOLIDAYS & title_keys
    sourced = {k for k in facts['features'] if any(normalized(w) in pool for w in LEXICON[k])}
    # Preserve varied options before the final whole-pair comparison.
    repeated = {}
    if history and history.starts:
        repeated = {g.text: history.highlight_penalty(g.text) for values in by_head.values() for g in values}
    bare = {g.text for values in by_head.values() for g in values if uk_quality.bare_group(g.text.lower())}
    # Each state holds its accumulated text, claims, slots and search quality.
    states = [('', frozenset(), (), 0)]
    title_heads = [head_of(t) for t in title.split(TITLE_SEPARATOR)]
    grades = facts.get('head_grades', {})
    # Start with a different same-grade noun when the previous parent
    # already opened its highlight with that noun. Do not remove options.
    previous_starts = {head_of(' '.join(words)) for words in history.starts} if history else set()
    heads = sorted(by_head, key=lambda h: (grades.get(h, {}).get('grade') != 'A', h in previous_starts, h))
    for index, head in enumerate(heads):
        later = heads[index+1:]
        room = sum(2 + max(len(g.text) for g in by_head[h]) for h in later)
        shortest = min((len(g.text) + 2 for h in later for g in by_head[h]), default=126)
        buckets = defaultdict(list)
        for prefix, used, slots, quality in states:
            if prefix and len(prefix) + room >= 110:
                buckets[len(slots), len(prefix)//6, bool(used & required)].append((prefix, used, slots, quality))
            for g in by_head[head]:
                size = len(prefix) + len(g.text) + (2 if prefix else 0)
                if size > 125 or size + room < 110 or g.claims & used or not compatible(used | g.claims):
                    continue
                if any(_same_intent(g.keyword, old.keyword) for old in slots):
                    continue
                text = prefix + ', ' + g.text if prefix else g.text.capitalize()
                if (text.count(' a ') > 3 or text.count(' with ') > 3
                        or text.lower().count('everyday') > 1 or text.count(' for layering') > 1
                        or thermal_overlap(text)):
                    continue
                claims = used | g.claims
                groups = slots + (g,)
                value = quality + 2*len(g.claims) + g.hits - g.penalty - min(2, g.reuse)
                value -= repeated.get(g.text, 0)
                if slots and slots[-1].text in bare and g.text in bare:
                    value -= 3
                if size + shortest <= 125:
                    buckets[len(groups), size//6, bool(claims & required)].append((text, claims, groups, value))
                if size < 110 or not required <= claims:
                    continue
                if validate_heads(title_heads + [head_of(s.keyword) for s in groups], facts['core_heads']):
                    continue
                if frozenset(normalized(s.keyword) for s in groups) in combos:
                    continue
                if required:
                    text = text.replace('christmas','Christmas').replace('halloween','Halloween')
                if highlights and normalized(text) in highlights:
                    continue
                hits = sum(s.hits for s in groups) + bool(claims & sourced)
                penalty = sum(s.penalty for s in groups)
                extra = dict(search=min(3, hits), natural=-penalty,
                             novelty=max(0, 2-sum(s.reuse for s in groups)),
                             length=2 if size <= 120 else 0)
                yield text, groups, extra, len(claims)
        states = []
        for bucket in buckets.values():
            if exhaustive or len(heads) <= 2:
                states.extend(bucket)
            else:
                states.extend(sorted(bucket, key=lambda s: s[3], reverse=True)[:6])


def _note(text, anchor, pool, head_sources):
    head = head_of(text)
    if not anchor and head in head_sources:
        source = head_sources[head]
        return dict(phrase=text, core_word=head, operation='仅取适用品类词，来自 '+source,
                    sources=sorted(pool[source], key=lambda s:(s!='xiyou_system',s))[:4])
    return dict(phrase=text, core_word=head, operation=('词库匹配' if normalized(text) == anchor else
                '依据商品属性扩展 '+anchor if anchor else '本地属性和品类组合'),
                sources=sorted(pool.get(anchor, []), key=lambda s:(s!='xiyou_system',s))[:4])


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = facts_for(product, obs)
    # A bounded ranking pass can miss a valid arrangement. Before using any
    # singular exhaust the distinct-head choices, without dropping partial fits.
    facts['core_heads'] = select_heads(facts, rows)
    for mode in ('rank', 'verify', 'inflect'):
        if mode == 'inflect':
            heads = select_heads(facts, rows, fallback=True)
            if heads == facts['core_heads']:
                break
            facts['core_heads'] = heads
        result, matched = _compose(product, rows, obs, meta, reserved, highlights, backend, facts,
                                   exhaustive=mode != 'rank')
        if result:
            return result
    if len({family(head_of(h)) for h in facts['core_heads']}) <= 3:
        raise AIError('适用大词不足，无法在规定长度内组装亮点，请核对商品和词库')
    raise AIError(f'需人工复核，{matched} 个匹配词、{len(facts["features"])} 个属性未找到同时通过事实、长度和去重检查的组合')


def _compose(product, rows, obs, meta, reserved, highlights, backend, facts, *, exhaustive):
    parts = [list(title_parts(facts, first)) for first in (True,False)]
    seen = set()
    pool, signals = _index(rows, facts, parts, seen=seen)
    titles, keywords, combos = reserved
    head_sources = _head_sources(pool, signals)
    grades = facts['head_grades'] = uk_head_grades.bottoms(facts, seen, head_sources)
    selection = uk_quality.Selection(facts, obs, REVISION, titles, highlights)
    strong = {h for h, info in grades.items() if info['grade'] == 'A'}
    available = {h for h, info in grades.items() if info['grade'] != 'C'}
    options = list(_options(facts, pool, keywords, combos, head_sources))
    beam = sorted(_title_beam(parts, facts, pool, signals, titles, exhaustive=exhaustive), reverse=True)
    for _, title, keys, sources, base, strategy in beam:
        # Bound each title independently. A lower copy score can still
        # win on distinct families or which names are in the title.
        second = head_of(title.split(TITLE_SEPARATOR)[1])
        free = facts['features'].keys() - keys - HOLIDAYS - {'thermal','yoga'}
        capacity = min(len(available), 2 + len(free))
        title = display_title(title)
        base = dict(base, novelty=max(4, base['novelty'] - selection.history.title_penalty(title)))
        # No highlight can add more than 3 search, 2 novelty and 2 length points.
        ceiling = sum(base.values()) + selection.confidence + 10 + 7 + max(0, -base['natural'])
        bound = (capacity, 0, second in strong, len(strong), ceiling)
        if not selection.competitive(bound):
            continue
        for text, slots, extra, coverage in _cycles(facts, pool, title, keys, options, combos, highlights, exhaustive=exhaustive, history=selection.history):
            breakdown = dict(base)
            for k, v in extra.items():
                breakdown[k] += v
            used = {facts['category'], second} | {family(head_of(s.keyword)) for s in slots}
            priority = (len(used), 0, second in strong, len(used & strong))
            selection.offer(priority, title, text, breakdown,
                            (coverage, len(slots), -abs(len(text)-115)), (slots, strategy, sources))
    if not selection.choices:
        return None, len(pool)
    best = selection.choices[0]
    slots, strategy, sources = best.payload
    groups = [dict(attributes=[LEXICON[k][1] for k in slot.attrs], keyword=slot.keyword, text=fragment)
              for slot, fragment in zip(slots, best.highlight.split(', '))]
    tails = best.title.split(TITLE_SEPARATOR)
    notes = [_note(t, s, pool, head_sources) for t,s in zip(tails, sources)]
    for group in groups:
        k = group['keyword']
        notes.append(_note(k, _anchor(k, pool), pool, head_sources))
    used_heads = [n['core_word'] for n in notes]
    for note in notes:
        note['grade'] = grades[family(note['core_word'])]['grade']
    inflected = len(set(map(family, used_heads))) < len(used_heads)
    if inflected:
        facts['review_notes'].append('独立大词无法组成合规文案，已使用词库中已有的单复数各一次')
    assigned = dict(core_words=used_heads, writer_rule_version=REVISION, selected_keyword_category=product['selected_keyword_category'],
                    backend=backend, vision_tags=obs, fact_evidence=facts, source_notes=notes,
                    vision_facts={'可见细节':dict(value=obs.get('evidence'),confidence=obs['confidence'])},
                    selected_composition=dict(tails=tails,cycle_groups=groups),
                    strategy=strategy+' · '+STRATEGIES[strategy],
                    candidate_count=len(pool), bank_count=len(rows),
                    needs_human_review=inflected, **selection.result(), **meta)
    return dict(result=dict(title=best.title, highlight=best.highlight, issues=[],
                            mechanical_pass=True), assigned=assigned), len(pool)
