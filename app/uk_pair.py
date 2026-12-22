"""Joint local ranking for UK bottoms. No model, network, or free-text writer."""
from collections import Counter, defaultdict
from itertools import combinations, product as cartesian
import re
from functools import lru_cache

from . import pair_contract
from .keywords import normalized
from .llm import AIError
from .uk_facts import REVISION, HERO, HOLIDAYS, LEXICON, compatible, facts_for, nouns
from .uk_heads import (TITLE_SEPARATOR, family, head_of, select_heads,
                       thermal_overlap, validate_heads)
from .uk_grammar import endings, group_forms, title_parts, display_title
from .short_pair_v150 import keyword_cluster_conflict

STRATEGIES = {'A': '双长尾原词', 'B': '属性增强', 'C': '双核心组合', 'D': '款式或用途优先'}


def _index(rows, facts, parts):
    """Match complete safe phrases only. Never salvage a substring of a rejected row."""
    heads = nouns(facts)
    allowed = set(heads)
    for group in parts:
        for text, _, _ in group:
            # Title one requires the audience suffix. Its unsuffixed core
            # remains valid even though title two cannot reuse that noun.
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
        raw = str(row.get('phrase') or '').strip().casefold()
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
    words = set(normalized(text).split())
    if words & {'warm','winter','thermal','cold'}:
        words.difference_update({'warm','winter','thermal','cold'})
        words.add('thermal')
    return frozenset(words - {'for','women','a','an','with','everyday','wear','weather','layering'})


def _history(reserved):
    starts, ends, intents = Counter(), Counter(), Counter()
    for title in reserved:
        start, split, end = normalized(title).partition(' for women ')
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


def _title_beam(parts, facts, pool, signals, reserved):
    starts, ends, intents = _history(reserved)
    best = defaultdict(dict)
    heroes = HERO.intersection(facts['features'])
    emphasis = heroes - {'fleece','plush','knit'}
    holiday = HOLIDAYS.intersection(heroes)
    first, second = [[(t, k, h, _anchor(t, pool)) for t,k,h in side] for side in parts]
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
            if thermal_overlap(title) or normalized(title) in reserved:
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
            if other == 'pants' and not right & {'thermal','fleece','yoga','plush'}:
                natural -= 3
            if keys & {'plain','pull_on','smooth','tapered','wide_band'}:
                natural -= 2
            if left & {'plain','pull_on','smooth'}:
                natural -= 4
            if ' with ' in b:
                natural += 1
            if 'thick' in left and len(left) > 1:
                natural -= 2
            if 'footless' in left and left & {'ankle','full'}:
                natural -= 3
            if 'fleece' in keys and 'thermal' in keys and 'Winter' in title:
                natural -= 2
            if 'yoga' in keys and other != 'yoga pants':
                natural -= 3
            reuse = starts[normalized(a).removesuffix(' for women')] * 5 + ends[normalized(b)] * 4
            novelty = max(0, 8 - reuse - 6 * intents[_intent(title)])
            length = 3 if 67 <= len(title) <= 73 else 2
            score = dict(search=search, distinctive=distinct, natural=min(natural, 15),
                         novelty=novelty, length=length)
            rank = (sum(score.values()), exact, -abs(len(title)-70), title)
            slot = (head_of(other), keys, tuple(w for w in ('Layering','Everyday','Winter') if w in title))
            old = best[strategy].get(slot)
            if not old or rank > old[0]:
                best[strategy][slot] = (rank, title, keys, sources, score, strategy)
    # Reserve four compatible attributes before pruning the title candidates.
    # Otherwise richly modified titles can occupy every slot and starve the highlight.
    feasible = {}
    for strategy in STRATEGIES:
        counts = Counter()
        for candidate in sorted(best[strategy].values(), reverse=True):
            keys = candidate[2]
            if keys not in feasible:
                free = set(facts['features']) - keys - HOLIDAYS - {'thermal','yoga'}
                feasible[keys] = any(compatible(keys.union(extra)) for extra in combinations(free, 4))
            second = head_of(candidate[1].split(TITLE_SEPARATOR)[1])
            if feasible[keys] and counts[second] < 16:
                yield candidate
                counts[second] += 1


@lru_cache(maxsize=2048)
def _same_intent(a, b):
    return keyword_cluster_conflict(a, b)


@lru_cache(maxsize=8192)
def _forms(keyword, pair):
    return tuple(group_forms(keyword, *pair))


def _options(facts, pool, keywords, combos, head_sources):
    used = Counter(term for pair in combos for term in pair)
    for (a,x),(b,y) in combinations(endings(facts).items(), 2):
        if family(head_of(a)) == family(head_of(b)):
            continue
        if (x and x == y) or _same_intent(a,b):
            continue
        if any(_same_intent(k, old) for k in (a,b) for old in keywords):
            continue
        if 'Everyday' in a and 'Everyday' in b:
            continue
        pair = frozenset((normalized(a), normalized(b)))
        if pair in combos:
            continue
        hits = sum(2 if term in pool else int(head_of(term) in head_sources) for term in pair)
        yield a, b, {x,y} - {None}, hits, sum(used[k] for k in pair)


def _pairs(facts, pool, title, title_keys, options, highlights):
    remaining = sorted(set(facts['features']) - title_keys - HOLIDAYS - {'thermal','yoga'})
    holiday = HOLIDAYS.intersection(title_keys)
    forbidden = [w for w in ('Layering','Everyday','Winter') if w in title]
    available = [(a,b,claims,hits,used) for a,b,claims,hits,used in options
                 if not (claims & title_keys) - holiday and holiday <= claims
                 and not any(w in a or w in b for w in forbidden)
                 and not thermal_overlap(' '.join((title, a, b)))]
    for four in combinations(remaining, 4):
        if not compatible(title_keys.union(four)):
            continue
        attr_hit = any(normalized(w) in pool for k in four for w in LEXICON[k])
        for a,b,claims,hits,used in available:
            if claims.intersection(four) or not compatible(title_keys.union(four,claims)):
                continue
            for x,y in ((four[:2],four[2:]), (four[::2],four[1::2]), (four[2:],four[:2])):
                # Prefer foot details with hosiery over generic layers or trousers.
                awkward = sum(3 for kw, pair in ((a,x),(b,y))
                              if ('footed' in pair and head_of(kw) in {'thermals','base layers'})
                              or ('footless' in pair and head_of(kw) in {'pants','trousers'}))
                for left, right in cartesian(_forms(a,x), _forms(b,y)):
                    size = len(left) + len(right) + 2
                    if not 110 <= size <= 125:
                        continue
                    text = left.capitalize() + ', ' + right
                    if holiday:
                        text = text.replace('christmas', 'Christmas').replace('halloween', 'Halloween')
                    if text.count(' a ') > 3 or (highlights and normalized(text) in highlights):
                        continue
                    # Prefer varied phrasing over two identical conjunctions.
                    penalty = awkward + int((' and ' in left) == (' and ' in right))
                    penalty += 2 * (' featuring ' in left and ' featuring ' in right)
                    penalty += int('plain' in four) + int('pull_on' in four)
                    penalty += 2 * ('legwear' in text.lower())
                    extra = dict(search=min(3, hits + int(attr_hit)), natural=-penalty,
                                 novelty=max(0, 2-used), length=2 if size <= 120 else 0)
                    yield text, (a,x,b,y), extra, abs(len(left)-len(right))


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
    facts['core_heads'] = select_heads(facts, rows)
    available = facts['core_heads']
    heads = {head_of(h) for h in available}
    if len({family(h) for h in heads}) < 4:
        facts['review_notes'].append('独立大词不足四个，使用词库中已有的单复数各一次')
    if len(heads) < 4:
        raise AIError('适用大词不足四个，词库也没有可补位的单复数，请核对商品和词库')
    parts = [list(title_parts(facts, first)) for first in (True,False)]
    pool, signals = _index(rows, facts, parts)
    titles, keywords, combos = reserved
    winner = None
    count = 0
    head_sources = _head_sources(pool, signals)
    options = defaultdict(list)
    primary = facts['category']
    for option in _options(facts, pool, keywords, combos, head_sources):
        pair = (head_of(option[0]), head_of(option[1]))
        for second in heads:
            if not validate_heads((primary, second, *pair), available):
                options[second].append(option)
    beam = sorted(_title_beam(parts, facts, pool, signals, titles), reverse=True)
    confidence = 25 if obs['confidence']=='high' else 20
    for priority, title, keys, sources, base, strategy in beam:
        # No remaining highlight can add more than 3 search + 2 novelty + 2 length.
        if winner and priority[0] + confidence + 7 < winner[0][0]:
            break
        best = None
        second = head_of(title.split(TITLE_SEPARATOR)[1])
        for text, slots, extra, imbalance in _pairs(facts, pool, title, keys, options[second], highlights):
            count += 1
            breakdown = dict(base, facts=confidence)
            for k,v in extra.items():
                breakdown[k] = max(0, breakdown[k] + v)
            rank = (sum(breakdown.values()), -abs(len(text)-115), -imbalance, title, text)
            if not best or rank > best[0]:
                best = rank, breakdown, slots, strategy, sources
        if not best or (winner and best[0] <= winner[0]):
            continue
        rank, breakdown, slots, strategy, sources = best
        a,x,b,y = slots
        groups = [dict(attributes=[LEXICON[k][1] for k in pair], keyword=keyword)
                  for keyword, pair in ((a,x),(b,y))]
        title, text = rank[-2:]
        title = display_title(title)
        tails = title.split(TITLE_SEPARATOR)
        notes = [_note(t,s,pool,head_sources) for t,s in zip(tails,sources)]
        for group in groups:
            k = group['keyword']
            notes.append(_note(k,_anchor(k,pool),pool,head_sources))
        used_heads = [head_of(k) for k in (*tails, a, b)]
        assigned = dict(core_words=used_heads, writer_rule_version=REVISION, selected_keyword_category=product['selected_keyword_category'],
                        backend=backend, vision_tags=obs, fact_evidence=facts, source_notes=notes,
                        vision_facts={'可见细节':dict(value=obs.get('evidence'),confidence=obs['confidence'])},
                        selected_composition=dict(tails=tails,cycle_groups=groups), score=rank[0],
                        strategy=strategy+' · '+STRATEGIES[strategy], score_breakdown=breakdown,
                        candidate_count=len(pool), bank_count=len(rows), pair_count=count,
                        needs_human_review=False, **meta)
        if not pair_contract.errors(title,[text],assigned):
            winner = rank, assigned
    if winner:
        rank, assigned = winner
        assigned['pair_count'] = count
        return dict(result=dict(title=display_title(rank[-2]), highlight=rank[-1], issues=[],
                                mechanical_pass=True), assigned=assigned)
    raise AIError(f'需人工复核，{len(pool)} 个匹配词、{len(facts["features"])} 个属性未找到同时通过事实、长度和去重检查的组合')
