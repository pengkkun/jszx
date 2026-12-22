"""Joint local ranking for UK bottoms. No model, network, or free-text writer."""
from collections import defaultdict
from itertools import combinations
import re
from functools import lru_cache

from . import pair_contract
from .keywords import normalized
from .llm import AIError
from .uk_facts import REVISION, HERO, HOLIDAYS, LEXICON, compatible, facts_for, nouns
from .uk_grammar import endings, render, title_parts, display_title
from .short_pair_v150 import keyword_cluster_conflict

STRATEGIES = {'A': '双长尾原词', 'B': '属性增强', 'C': '双核心组合', 'D': '款式或用途优先'}


def _index(rows, facts, parts):
    """Match complete safe phrases only. Never salvage a substring of a rejected row."""
    allowed = set(nouns(facts))
    for group in parts:
        allowed.update(text.lower() for text, _, _ in group)
    allowed.update(normalized(k) for k in endings(facts))
    allowed.update(head+' for women' for head in nouns(facts))
    for key in facts['features']:
        allowed.update(v.lower().replace('-', ' ') for v in LEXICON[key])
    pool = defaultdict(set)
    for row in rows:
        raw = str(row.get('phrase') or '').strip().casefold()
        if not re.fullmatch(r'[a-z -]+', raw):
            continue
        term = ' '.join(raw.replace('-', ' ').split()).removesuffix(' uk')
        if term in allowed:
            pool[term].update(row.get('sources') or ['上传词库'])
    return dict(pool)


def _anchor(text, pool):
    words = normalized(text).split()
    matches = [' '.join(words[i:j]) for j in range(len(words), 0, -1) for i in range(j)
               if ' '.join(words[i:j]) in pool and
               set(words[i:j]) & {'leggings','trousers','joggers','tights','bottoms','pants'}]
    if not matches and 'thermal' in words:
        alternate = ' '.join(words).replace('thermal','warm').removesuffix(' for women')
        if alternate in pool:
            return alternate
    return max(matches, key=lambda k: (len(k.split()), 'xiyou_system' in pool[k]), default='')


def _title_beam(parts, facts, pool, reserved):
    best = defaultdict(dict)
    heroes = HERO.intersection(facts['features'])
    emphasis = heroes - {'fleece','plush','knit'}
    holiday = HOLIDAYS.intersection(heroes)
    first, second = [[(t, k, h, _anchor(t, pool)) for t,k,h in side] for side in parts]
    for a, left, head, source_a in first:
        for b, right, other, source_b in second:
            if not (source_a or source_b) or left & right or not 65 <= len(a)+len(b)+2 <= 75:
                continue
            keys = left | right
            if not compatible(keys) or not holiday <= keys or (heroes and not keys & heroes):
                continue
            if ('Winter' in a and 'Winter' in b) or ('thermal' in left and b.endswith(('for Winter','for Cold Weather'))):
                continue
            title = a+', '+b
            if normalized(title) in reserved:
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
            search = sum((4 + min(3, len(s.split())-1) + 2*('xiyou_system' in pool[s]))
                         for s in sources if s)
            distinct = min(15, 5*bool(keys & heroes) + 5*bool(keys & emphasis)
                           + 3*bool(keys & {'fleece','plush','knit'}) + 2*bool(left & heroes))
            natural = 10 - 3*(head == other) - 2*(len(keys) > 4) - int(' for ' in b)
            if 'yoga' in keys and 'high_waist' in facts['features'] and 'high_waist' not in keys:
                distinct -= 3
            if keys & {'plain','pull_on','smooth','tapered'}:
                natural -= 2
            length = 3 if 67 <= len(title) <= 73 else 2
            score = dict(search=search, distinctive=distinct, natural=natural, length=length)
            rank = (sum(score.values()), exact, -abs(len(title)-70), title)
            old = best[strategy].get(keys)
            if not old or rank > old[0]:
                best[strategy][keys] = (rank, title, keys, sources, score, strategy)
    for strategy in STRATEGIES:
        yield from sorted(best[strategy].values(), reverse=True)[:16]


@lru_cache(maxsize=2048)
def _same_intent(a, b):
    return keyword_cluster_conflict(a, b)


def _pairs(facts, pool, title_keys, keywords, combos, highlights):
    remaining = sorted(set(facts['features']) - title_keys - HOLIDAYS - {'thermal','yoga'})
    holiday = HOLIDAYS.intersection(title_keys)
    options = []
    for (a,x),(b,y) in combinations(endings(facts).items(), 2):
        claims = {x,y} - {None}
        if (claims & title_keys) - holiday or not holiday <= claims or (x and x == y):
            continue
        if _same_intent(a,b) or any(_same_intent(k, used) for k in (a,b) for used in keywords):
            continue
        if 'Everyday' in a and 'Everyday' in b:
            continue
        if frozenset((normalized(a), normalized(b))) in combos:
            continue
        score = sum(1 for kw in (a,b) if normalized(kw) in pool)
        novelty = 5 - sum(any(normalized(kw) in old for old in combos) for kw in (a,b))
        options.append((a,b,claims,score,novelty))
    for four in combinations(remaining, 4):
        if not compatible(title_keys.union(four)):
            continue
        attrs = [LEXICON[k][1] for k in four]
        attr_hits = sum(any(w.lower().replace('-', ' ') in pool for w in LEXICON[k]) for k in four)
        for a,b,claims,search,novelty in options:
            if claims.intersection(four) or not compatible(title_keys.union(four,claims)):
                continue
            size = sum(map(len,attrs))+len(a)+len(b)+2*len(' and  on ')+len(', ')
            if not 110 <= size <= 125:
                continue
            groups = [{'attributes':attrs[:2], 'keyword':a}, {'attributes':attrs[2:], 'keyword':b}]
            text = ', '.join(map(render,groups))
            if normalized(text) in highlights:
                continue
            coverage = min(10, 4 + len(title_keys) + len(claims-holiday) + min(2,attr_hits))
            yield text, groups, dict(search=search, coverage=coverage, novelty=novelty,
                                    length=2 if size <= 120 else 0)


def _note(text, anchor, pool):
    return dict(phrase=text, operation=('词库匹配' if normalized(text) == anchor else
                '依据商品属性扩展 '+anchor if anchor else '本地属性和品类组合'),
                sources=sorted(pool.get(anchor, []), key=lambda s:(s!='xiyou_system',s))[:4])


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = facts_for(product, obs)
    parts = [list(title_parts(facts, first)) for first in (True,False)]
    pool = _index(rows, facts, parts)
    titles, keywords, combos = reserved
    finalists = []
    count = 0
    for _, title, keys, sources, base, strategy in _title_beam(parts, facts, pool, titles):
        best = None
        for text, groups, extra in _pairs(facts, pool, keys, keywords, combos, highlights):
            if any(word in text and word in title for word in ('Layering','Everyday','Winter')):
                continue
            count += 1
            breakdown = dict(base, facts=35 if obs['confidence']=='high' else 28)
            for k,v in extra.items():
                breakdown[k] = breakdown.get(k,0)+v
            rank = (sum(breakdown.values()), -abs(len(text)-115),
                    -abs(len(render(groups[0]))-len(render(groups[1]))), title, text)
            if not best or rank > best[0]:
                best = rank, breakdown, groups, strategy, sources
        if best:
            finalists.append(best)
    for rank, breakdown, groups, strategy, sources in sorted(finalists, key=lambda x:x[0], reverse=True):
        title, text = rank[-2:]
        title = display_title(title)
        tails = title.split(', ')
        notes = [_note(t,s,pool) for t,s in zip(tails,sources)]
        for group in groups:
            k = group['keyword']
            notes.append(_note(k,_anchor(k,pool),pool))
        assigned = dict(writer_rule_version=REVISION, selected_keyword_category=product['selected_keyword_category'],
                        backend=backend, vision_tags=obs, fact_evidence=facts, source_notes=notes,
                        vision_facts={'可见细节':dict(value=obs.get('evidence'),confidence=obs['confidence'])},
                        selected_composition=dict(tails=tails,cycle_groups=groups), score=rank[0],
                        strategy=strategy+' · '+STRATEGIES[strategy], score_breakdown=breakdown,
                        candidate_count=len(pool), bank_count=len(rows), pair_count=count,
                        needs_human_review=False, **meta)
        if not pair_contract.errors(title,[text],assigned):
            return dict(result=dict(title=title,highlight=text,issues=[],mechanical_pass=True),assigned=assigned)
    raise AIError(f'需人工复核，{len(pool)} 个匹配词、{len(facts["features"])} 个属性未找到同时通过事实、长度和去重检查的组合')
