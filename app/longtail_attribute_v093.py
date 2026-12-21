"""Evidence-checked extraction of an exact attribute fragment from a bank longtail.

Source longtail is NEVER itself treated as attribute.  Only a literal,
contiguous, distinctive word or multiword substring corroborated by affirmative real
visual/trusted fields may be added to the attribute candidate pool.  Pair/slot
re-use is prevented by the normal composer's protected-root checks and the
independent final provenance check below.
"""
from __future__ import annotations
import re
from .keywords import normalized
from .longtail_rank_v093 import FEATURES, _positive_facts, _features

# Named construction fragments are kept intact. Never split at whitespace
# into arbitrary individual adjective-like words, nor infer textile content.
FRAGMENTS=(
    r'long[- ]sleeves?',r'short[- ]sleeves?',r'ribbed[- ]cuffs?',r'ribbed[- ]hem',
    r'drop(?:ped)?[- ]shoulders?',r'front[- ]pockets?',r'patch[- ]pockets?',
    r'kangaroo[- ]pockets?',r'button[- ]down',r'button[- ]front',
    r'front[- ]zip',r'full[- ]zip',r'quarter[- ]zip',r'half[- ]zip',
    r'crew[- ]neck',r'round[- ]neck',r'v[- ]neck',r'mock[- ]neck',
    r'stand[- ]collar',r'relaxed[- ]fit',r'loose[- ]fit',
    r'floral[- ]print',r'checked[- ]pattern',r'striped[- ]pattern',
    r'christmas[- ]print',r'two[- ]piece',r'2[- ]piece',
    r'elastic(?:ated|ized)?[- ]waist(?:band)?',r'drawstring[- ]waist',r'drawstring',
    r'elastic(?:ated|ized)?[- ]cuffs?',r'straight[- ]leg',r'cuffed[- ]bottoms?',r'full[- ]length[- ]trousers?',r'bow[- ]print',r'side[- ]pockets?',
    r'hooded',r'sleeveless',r'oversized',r'cropped',r'quilted',r'checked',r'floral',r'striped',r'pockets?',
)
FRAGMENT_PATTERN=re.compile(r'(?<![a-z])(?:'+'|'.join(FRAGMENTS)+r')(?![a-z])',re.I)

def source_contains(phrase,source):
    p=normalized(phrase);s=normalized(source)
    return bool(p and s and re.search(r'(?<![a-z0-9])'+re.escape(p)+r'(?![a-z0-9])',s))

def extract_attribute_rows(tails,evidence,product=None,max_candidates=48):
    """Return provenance-rich attribute candidates, not automatically used terms."""
    from .policy_v087 import tail_issues
    from .policy_v080 import violating_brands
    from .policy_v077 import is_material_forbidden
    observed=set()
    for fact in _positive_facts(evidence):observed.update(_features(fact))
    if not observed:return []
    chosen=[];seen=set()
    for original in tails or []:
        source=str(original.get('phrase') or '')
        if not source or violating_brands(source) or re.search(r'(?i)\b(?:no|not|without|non)\b',source):continue
        for match in FRAGMENT_PATTERN.finditer(source):
            attr=' '.join(match.group().split()).strip()
            key=normalized(attr)
            if key in seen:continue
            if tail_issues(attr,evidence,product):continue
            matching=_features(attr)&observed
            if not matching or is_material_forbidden(attr,evidence.get('verified_visual_observations'),
                                 evidence.get('product_type','')):
                continue
            seen.add(key)
            refs=original.get('sources') or original.get('source') or []
            refs=[refs] if isinstance(refs,str) else list(refs)
            confirmed=[fact for fact in _positive_facts(evidence) if _features(fact)&matching]
            chosen.append({'phrase':attr,'kind':'attribute','priority':2,
               'origin_kind':'v093_longtail_attribute','derived_from':source,
               'span':[match.start(),match.end()],'source_role':original.get('role') or original.get('kind'),
               'source':refs,'sources':refs,'evidence_quote':confirmed[0],
               'provenance':'词库长尾原文片段＋已核实主图/可信字段',
               'feature_facts':sorted(matching),'connector_before':''})
            if len(chosen)>=max_candidates:return chosen
    return chosen

def validate_used_extractions(assigned):
    from .compose_v076 import phrase_roots
    source_tails=assigned.get('original_longtail_terms') or assigned.get('bank_longtail_terms') or []
    original={normalized(t.get('phrase','')):t for t in source_tails}
    used={normalized(x) for x in assigned.get('used_bank_attributes') or []}
    parts=assigned.get('composition_parts') or []
    evidence=assigned.get('evidence') or {}
    problems=[]
    for row in assigned.get('bank_attribute_terms') or []:
        if row.get('origin_kind')!='v093_longtail_attribute' or normalized(row.get('phrase','')) not in used:
            continue
        phrase=row.get('phrase','');src=row.get('derived_from','')
        if (normalized(src) not in original or not source_contains(phrase,src) or
            not row.get('source') and not row.get('sources')):
            problems.append('长尾提取属性缺少真实原始长尾来源：'+str(phrase));continue
        span=row.get('span')
        if span is not None and (not isinstance(span,list) or len(span)!=2 or not all(isinstance(v,int) for v in span) or not 0<=span[0]<span[1]<=len(src) or normalized(src[span[0]:span[1]])!=normalized(phrase)):
            problems.append('长尾提取属性原文位置错误：'+str(phrase));continue
        approved=extract_attribute_rows([original[normalized(src)]],evidence,
                {'category':evidence.get('product_type','')},max_candidates=48)
        if normalized(phrase) not in {normalized(x['phrase']) for x in approved}:
            problems.append('长尾提取属性缺少肯定商品证据：'+str(phrase));continue
        others=[p.get('phrase','') for p in parts if
                p.get('type') in ('primary_longtail','longtail','core','ending_core','hero')]
        attrs=[p.get('phrase','') for p in parts if
               p.get('type')=='attribute' and normalized(p.get('phrase',''))!=normalized(phrase)]
        occupied=set()
        for other in others+attrs:occupied.update(phrase_roots(other))
        if phrase_roots(phrase)&occupied:
            problems.append('长尾提取属性与已使用词组重复占用：'+str(phrase))
    return problems
