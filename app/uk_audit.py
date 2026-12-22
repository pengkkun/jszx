"""Reparse the final text against the evidence on generation, edit and export."""
from .uk_facts import LEXICON, HOLIDAYS, compatible
from .uk_grammar import title_parts, endings
from .title_word_cap import word_cap_issues
from .policy_v080 import violating_brands
from .short_pair_v150 import keyword_cluster_conflict


def audit(title, highlight, facts):
    if not facts.get('category') or not facts.get('features'):
        return ['错误：缺少可核实的识图属性']
    if violating_brands(title+' '+highlight):
        return ['错误：含有禁用品牌']
    issues = word_cap_issues(title) + word_cap_issues(highlight)
    tails = title.split(', ')
    if len(tails) != 2:
        return ['错误：标题须有两个完整长尾']
    seen = set()
    for i, tail in enumerate(tails):
        lookup = {text.lower(): keys for text, keys, _ in title_parts(facts, i == 0)}
        current = lookup.get(tail.lower().replace('-', ' '))
        if not current or current & seen:
            return ['错误：标题长尾重复、缺乏商品证据或不符合受众和词序要求']
        seen.update(current)
    if not compatible(seen):
        return ['错误：标题属性冲突']
    attributes = {LEXICON[k][1].lower(): k for k in facts['features'] if k in LEXICON}
    allowed = {k.lower(): v for k, v in endings(facts).items()}
    used = set()
    keywords = set()
    for group in highlight.lower().split(', '):
        desc, _, kw = group.rpartition(' on ')
        attrs = desc.split(' and ')
        if (kw not in allowed or any(keyword_cluster_conflict(kw,k) for k in keywords) or len(attrs) != 2 or
                any(x not in attributes for x in attrs)):
            return ['错误：亮点每组须为两个有依据的属性和一个匹配的关键词']
        keywords.add(kw)
        for key in [attributes[a] for a in attrs] + [allowed[kw]]:
            if not key:
                continue
            if key in used or (key in seen and key not in HOLIDAYS):
                return ['错误：标题和亮点重复使用同一属性']
            used.add(key)
    if any(w in title.lower() and w in highlight.lower() for w in ('layering','everyday','winter')):
        return ['错误：标题和亮点重复使用场景词']
    if len(keywords) != 2 or not compatible(seen | used):
        return ['错误：亮点应为两组或属性重复、冲突']
    return ['错误：'+s for s in issues]


def keyword_combo(highlight):
    from .keywords import normalized
    return frozenset(normalized(g.lower().rpartition(' on ')[2]) for g in highlight.split(', '))
