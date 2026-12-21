"""V0.9.4 deterministic title structure and source audit.

Two evidence-ranked bank longtails lead; then exactly two independently
verified attributes precede each distinct core. Extra attributes are only
permitted once the candidate core pool is exhausted. Never accept filler to
satisfy the global character range.
"""
from __future__ import annotations
import re
from .title_global_v093 import TITLE_MIN, TITLE_MAX, length_issues
from .keywords import normalized
from .longtail_rank_v093 import pair_quality, _features


def clean(s):
    return ' '.join(str(s or '').split()).strip(' ,;|')


def phrase_tokens(s):
    return tuple(re.findall(r'[a-z0-9]+',clean(s).casefold()))


def exact_occurs(part, whole):
    t=phrase_tokens(part);w=phrase_tokens(whole)
    return bool(t and any(tuple(w[i:i+len(t)])==t for i in range(len(w)-len(t)+1)))


def source_key(row):
    return normalized(row.get('phrase','') if isinstance(row,dict) else row)


def verified_pair(pair,evidence,bank):
    tails={source_key(x) for x in bank if x.get('role')=='longtail'}
    if len(pair)!=2 or any(normalized(p) not in tails for p in pair):
        return ['双长尾必须来自当前品类长尾词库']
    q=pair_quality(pair,evidence)
    if q['coverage']<1 or q['unsupported']:
        return ['双长尾没有真实商品辨识特征，或包含未经证实的特征']
    if len(' '.join(pair))>75:return ['两条精准长尾合计超过75字符']
    if normalized(pair[0])==normalized(pair[1]):return ['重复双长尾']
    if _features(pair[0]) & _features(pair[1]):return ['双长尾重复使用相同的辨识特征']
    return []


def compose_verified(pair,groups,bank,evidence,allow_extra=False):
    """Use only exact bank terms and explicit audited slot labels.

    Returns (title, issues). Does NOT alter order, truncate text, add fillers,
    or silently substitute a generic keyword for a distinctive source tail.
    """
    pair=[clean(x) for x in (pair or [])]
    errors=verified_pair(pair,evidence,bank)
    cores={source_key(x) for x in bank if x.get('role')=='core'}
    attrs={source_key(x) for x in bank if x.get('role')=='attribute'}
    if len(pair)!=2:return '',errors
    taken=[*pair];parts=[*pair];used_cores=set()
    if not groups:errors.append('缺少属性-核心词循环')
    for index,g in enumerate(groups or [],1):
        if not isinstance(g,dict):errors.append('循环组不是对象');continue
        attributes=g.get('attributes') or []
        core=clean(g.get('keyword'))
        if not isinstance(attributes,list):errors.append(f'第{index}组属性不是列表');continue
        # Count usable, independent core candidates still available for later
        # groups. Extra attributes cannot be chosen simply to reach 180 chars.
        remaining=cores-used_cores
        if len(attributes)!=2:
            # v0.10.6 universal rule: Only when valid independent cores
            # are exhausted AND a normal 2-attribute cycle falls short of 180
            # may extra attributes be placed before the ending core.
            strict_parts=parts+[clean(a) for a in attributes[:2]]+[core]
            strict_len=len(' '.join(strict_parts))
            if not (len(attributes)>2 and allow_extra and len(remaining)<=1
                    and strict_len<TITLE_MIN):
                errors.append(f'第{index}组必须按2属性+1核心词排列；只有独立核心词不足且标准循环不足180字符时才可追加属性')
        if normalized(core) not in cores:errors.append(f'第{index}组核心词不在当前品类词库：{core}')
        if normalized(core) in used_cores:errors.append(f'第{index}组核心词重复占用：{core}')
        used_cores.add(normalized(core))
        for a in attributes:
            a=clean(a)
            if normalized(a) not in attrs:errors.append(f'第{index}组属性词缺少可信词库来源：{a}')
            if not a:errors.append('不允许空属性')
            taken.append(a);parts.append(a)
        taken.append(core);parts.append(core)
    # Repeated multiword fragments cannot be smuggled in as new attributes.
    for idx,x in enumerate(parts):
        for prev in parts[:idx]:
            if idx>=2 and _features(x) & _features(prev):
                errors.append(f'真实商品特征重复占用：{x} / {prev}');break
            if normalized(x)==normalized(prev):
                errors.append(f'词组重复占用：{x}');break
            # Only distinctive 2+ word features get substring-level audit;
            # audience/class nouns necessarily occur in many search terms.
            x_tokens=phrase_tokens(x);p_tokens=phrase_tokens(prev)
            if len(x_tokens)>=2 and len(p_tokens)>=2 and (exact_occurs(x,prev) or exact_occurs(prev,x)):
                errors.append(f'词组局部重复占用：{x} / {prev}');break
    title=' '.join(parts)
    errors.extend(length_issues(title))
    if not groups or not title.endswith(clean(groups[-1].get('keyword'))):
        errors.append('结尾必须为完整核心词')
    return title,list(dict.fromkeys(errors))


def search_verified_slots(pair,bank,evidence,beam=80):
    """Deterministic bounded rescue: compare sourced, evidence-compatible slot
    combinations globally, rather than accepting the first length match.
    No model guesses, fabricated padding or source-free replacements.
    """
    from .longtail_rank_v093 import phrase_quality
    attrs=[x for x in bank if x.get('role')=='attribute']
    cores=[x for x in bank if x.get('role')=='core']
    attrs=sorted(attrs,key=lambda r:(-phrase_quality(r['phrase'],evidence)['score'],
                    -len(r['phrase']),normalized(r['phrase'])))[:18]
    cores=sorted(cores,key=lambda r:(-phrase_quality(r['phrase'],evidence)['score'],
                    -len(r['phrase']),normalized(r['phrase'])))[:12]
    if len(attrs)<2 or not cores:return None
    # First compute distinct, compact fixed triples: two attributes plus core.
    # Each attribute and core phrase is preserved exactly from its source.
    options=[]
    for i in range(len(attrs)):
        a=attrs[i]['phrase']
        for j in range(i+1,len(attrs)):
            b=attrs[j]['phrase']
            if _features(a)&_features(b):continue
            for k in cores:
                c=k['phrase']
                names=[a,b,c]
                if len(set(map(normalized,names)))!=3:continue
                # Don't repeat a source phrase or image feature from the front.
                if any(_features(x)&(_features(pair[0])|_features(pair[1])) for x in names):continue
                if any(exact_occurs(x,y) or exact_occurs(y,x)
                       for ix,x in enumerate(names) for y in names[:ix]):continue
                quality=sum(phrase_quality(x,evidence)['score'] for x in (a,b))
                options.append((quality,len(' '.join(names))+1,
                                {'attributes':[a,b],'keyword':c},
                                {normalized(x) for x in names},
                                _features(a)|_features(b)|_features(c)))
    # Score across options; the bank's spreadsheet row order is irrelevant.
    options.sort(key=lambda o:(-o[0],abs(o[1]-48),normalized(o[2]['keyword'])))
    options=options[:130]
    if not options:return None
    states=[(len(' '.join(pair)),0,[],set(map(normalized,pair)),
             _features(pair[0])|_features(pair[1]))]
    finalists=[]
    for depth in range(4):
        next_states=[]
        for size,score,groups,used,features in states:
            for quality,delta,g,words,feat in options:
                if used&words or features&feat:continue
                newsize=size+delta
                if newsize>195:continue
                gs=groups+[g]
                if 180<=newsize<=195:
                    title,issues=compose_verified(pair,gs,bank,evidence)
                    if not issues:
                        finalscore=score+quality*2-abs(187-newsize)*0.5
                        finalists.append((finalscore,title,gs))
                elif newsize<180:
                    next_states.append((newsize,score+quality*2,gs,used|words,features|feat))
        if finalists:
            finalists.sort(key=lambda t:(-t[0],normalized(t[1])))
            return {'title':finalists[0][1],'groups':finalists[0][2]}
        # Keep multiple length and evidence signatures, not simply the first
        # acceptable word sequence or first spreadsheet row.
        bucket={}
        for state in next_states:
            key=(state[0]//6,len(state[2]),tuple(sorted(state[4])))
            if key not in bucket or state[1]>bucket[key][1]:bucket[key]=state
        states=sorted(bucket.values(),key=lambda s:(-s[1],abs(185-s[0]),s[0]))[:beam]
        if not states:break
    return None
