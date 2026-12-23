"""Reparse the final text against the evidence on generation, edit and export."""
from . import pair_contract
from .uk_head_grades import check_used
from .uk_facts import FIXED_HEADS_REVISION, HOLIDAYS, REVISION, compatible
from .uk_heads import TITLE_SEPARATOR, head_of, thermal_overlap, validate_heads
from .uk_grammar import title_parts, endings, parse_group, has_title_connector
from .title_word_cap import word_cap_issues
from .policy_v080 import violating_brands
from .short_pair_v150 import keyword_cluster_conflict


def audit(title, highlight, facts, revision=None):
    if not facts.get('category') or not facts.get('features'):
        return ['错误：缺少可核实的识图属性']
    if violating_brands(title+' '+highlight):
        return ['错误：含有禁用品牌']
    issues = word_cap_issues(title) + word_cap_issues(highlight)
    version = revision or facts.get('revision')
    dynamic = version == REVISION
    current_format = dynamic or version == FIXED_HEADS_REVISION
    if not current_format and 'core_heads' in facts:
        facts = {k:v for k,v in facts.items() if k != 'core_heads'}
    tails = title.split(TITLE_SEPARATOR if current_format else ', ')
    if current_format:
        if len(tails) != 2 or ',' in title:
            return ['错误：标题两段长尾须以空格、短横线、空格连接']
        if dynamic and not has_title_connector(title):
            return ['错误：标题须用 for 说明受众或用途，或用 with 引出商品细节']
        if dynamic and not all(map(pair_contract.precise_tail, tails)):
            return ['错误：标题每段长尾至少四个词']
        if thermal_overlap(title + ' ' + highlight):
            return ['错误：Thermal 与 Thermals 不能重复使用']
        if not facts.get('core_heads'):
            return ['错误：缺少大词分配依据']
        phrases = tails + highlight.split(', ')
        if not dynamic and len(phrases) != 4:
            return ['错误：旧版亮点须有两组']
        heads = [head_of(p) for p in phrases]
        problem = validate_heads(heads, facts['core_heads'])
        if problem:
            return ['错误：' + problem]
        if dynamic:
            issues.extend(check_used(facts, heads))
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
    allowed = {k.lower(): v for k, v in endings(facts).items()}
    used = set()
    keywords = set()
    groups = highlight.lower().split(', ')
    for group in groups:
        kw, attrs = parse_group(group)
        if (kw not in allowed or any(keyword_cluster_conflict(kw,k) for k in keywords) or
                len(attrs) not in ((1, 2) if dynamic else (2,)) or
                any(x not in facts['features'] for x in attrs)):
            return ['错误：亮点组须含匹配的关键词和有依据的属性，词序及组间意图不能冲突']
        keywords.add(kw)
        for key in attrs + [allowed[kw]]:
            if not key:
                continue
            if key in used or (key in seen and key not in HOLIDAYS):
                return ['错误：标题和亮点重复使用同一属性']
            used.add(key)
    if any(w in title.lower() and w in highlight.lower() for w in ('layering','everyday','winter')):
        return ['错误：标题和亮点重复使用场景词']
    if not dynamic and len(keywords) != 2:
        return ['错误：旧版亮点应为两组']
    if len(keywords) != len(groups) or not compatible(seen | used):
        return ['错误：亮点关键词或属性重复、冲突']
    return ['错误：'+s for s in issues]


def keyword_combo(highlight):
    from .keywords import normalized
    return frozenset(normalized(parse_group(g)[0]) for g in highlight.split(', '))
