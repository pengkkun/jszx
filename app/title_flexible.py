"""v0.6.0 evidence-locked variable attribute cycle.

Two precise front longtails, followed by ordered cycles of (1..4 verifiable
attributes, then ONE exact bank keyword). Default preference is three attributes.
The compiler removes/adds **whole approved slots**, never characters or invented
connectors, and ends in a keyword. The semantic reviewer remains mandatory.
"""
from itertools import combinations
from .locales import roots
from .keywords import normalized
from .longtitle import tidy, merge, TITLE_MIN, TITLE_MAX, repeated_extension_roots

COPY_MODE_V060='single_long_title_v060_flexible_cycle'
MIN_ATTRS,DEFAULT_ATTRS,MAX_ATTRS=1,3,4


def canonical_flexible(groups):
    return ' '.join(
        part for group in groups
        for part in [*(tidy(a).strip(' ,;|-/') for a in group['attributes']),
                     tidy(group['keyword']).strip(' ,;|-/')]
    )


def _pool(bank):
    return {normalized(x.get('phrase','') if isinstance(x,dict) else x)
            for x in (bank or [])}


def _variants(group, locale, front_roots, attr_pool, kw_pool):
    if not isinstance(group,dict):return []
    raw=group.get('attributes')
    if not isinstance(raw,list) or not MIN_ATTRS<=len(raw)<=MAX_ATTRS:return []
    attributes=[tidy(x).strip(' ,;|-/') for x in raw]
    keyword=tidy(group.get('keyword')).strip(' ,;|-/')
    if not keyword or not roots(keyword,locale) or (kw_pool is not None and normalized(keyword) not in kw_pool):
        return []
    if any(not x or not roots(x,locale) or (attr_pool is not None and normalized(x) not in attr_pool)
           or repeated_extension_roots(x,locale) for x in attributes):return []
    kr=roots(keyword,locale)
    if kr&front_roots or repeated_extension_roots(keyword,locale):return []
    result=[]
    # Optional remove 1-2 attrs, or add the fourth supplied verified attribute.
    for count in range(1,len(attributes)+1):
        for indices in combinations(range(len(attributes)),count):
            ordered=[attributes[i] for i in indices]
            seen=set(kr);valid=True
            for attr in ordered:
                r=roots(attr,locale)
                if r&front_roots or r&seen:
                    valid=False;break
                seen.update(r)
            if valid:
                item={'attributes':ordered,'keyword':keyword}
                result.append((item,seen,abs(DEFAULT_ATTRS-count)))
    # Prefer three attributes, and preserve the order supplied by AI.
    result.sort(key=lambda x:(x[2],-len(x[0]['attributes'])))
    return result


def compile_flexible(mobile,groups,locale='en_GB',allowed_attributes=None,
                     allowed_keywords=None,min_chars=TITLE_MIN,max_chars=TITLE_MAX,
                     preferred=187,max_groups=5,beam=500):
    """Choose variable attribute count locally; source and character checks are hard.

    The groups list is a bank of options, NOT a fixed paragraph. Returns None
    when a factual, source-supported valid combination cannot be found.
    """
    mobile=tidy(mobile)
    if not mobile or len(mobile)>75 or repeated_extension_roots(mobile,locale):return None
    front_roots=roots(mobile,locale)
    attrs=_pool(allowed_attributes) if allowed_attributes is not None else None
    kws=_pool(allowed_keywords) if allowed_keywords is not None else None
    candidates=[_variants(g,locale,front_roots,attrs,kws) for g in (groups or [])[:18]]
    # State: (whole_title_length, used_roots, chosen_groups, penalty, chosen_indices)
    states=[(len(mobile),front_roots,[],0,())]
    found=[]
    for idx,options in enumerate(candidates):
        new=list(states)
        for current,used,selected,penalty,indices in states:
            if len(selected)>=max_groups:continue
            for g,rs,p in options:
                if rs&used:continue
                part=' '.join(g['attributes']+[g['keyword']])
                size=current+1+len(part)
                if size>max_chars:continue
                picks=selected+[g]
                entry=(size,used|rs,picks,penalty+p,indices+(idx,))
                if len(picks)>=2 and size>=min_chars:
                    found.append(entry)
                elif size<min_chars:
                    new.append(entry)
        # Preserve a diverse set of partial candidates. Never keep already
        # complete titles in the beam; their scores are evaluated separately.
        unique={}
        for item in new:
            length,used,picks,cost,indices=item
            key=(length,len(picks),frozenset(used))
            if key not in unique or (cost,indices)<(unique[key][3],unique[key][4]):unique[key]=item
        states=sorted(unique.values(),key=lambda s:(
            abs((min_chars-6)-s[0]),s[3],-len(s[2]),s[4]))[:beam]
    if not found:return None
    best=min(found,key=lambda s:(abs(s[0]-preferred),s[3],len(s[2]),s[4]))
    selected=best[2];extension=canonical_flexible(selected);title=merge(mobile,extension)
    if not(min_chars<=len(title)<=max_chars and title.endswith(selected[-1]['keyword'])):
        return None
    return {'title':title,'mobile_title':mobile,'extension':extension,
            'extension_groups':selected,'attribute_count':[len(g['attributes']) for g in selected]}


def validate_flexible(mobile,extension,groups,locale='en_GB',
                      allowed_attributes=None,allowed_keywords=None):
    errors=[];mobile=tidy(mobile);extension=tidy(extension)
    if len(mobile)>75:errors.append('前段不能超过 75 字符')
    if len(groups or [])<2:errors.append('大标题至少需要两轮属性＋核心词')
    attrs=_pool(allowed_attributes) if allowed_attributes is not None else None
    kws=_pool(allowed_keywords) if allowed_keywords is not None else None
    used=roots(mobile,locale)
    clean=[]
    for i,g in enumerate(groups or [],1):
        if not isinstance(g,dict) or not isinstance(g.get('attributes'),list):
            errors.append(f'第{i}轮缺少属性列表');continue
        a=g['attributes'];kw=tidy(g.get('keyword'))
        if not MIN_ATTRS<=len(a)<=MAX_ATTRS:
            errors.append(f'第{i}轮属性数量必须为1–4（默认3）');continue
        if not kw or (kws is not None and normalized(kw) not in kws):
            errors.append(f'第{i}轮核心词不在当前品类词库');continue
        valid=True;parts=[]
        for j,x in enumerate(a,1):
            phrase=tidy(x)
            if not phrase or (attrs is not None and normalized(phrase) not in attrs):
                errors.append(f'第{i}轮属性{j}缺少已验证的来源');valid=False
            parts.append(phrase)
        if not valid:continue
        group_roots=set()
        for term in parts+[kw]:
            r=roots(term,locale)
            if not r or group_roots&r or repeated_extension_roots(term,locale):
                errors.append(f'第{i}轮有重复词根或无效槽位');valid=False;break
            group_roots.update(r)
        if group_roots&used:
            errors.append(f'第{i}轮与前段或其他组复用词根：'+', '.join(sorted(group_roots&used)))
        used.update(group_roots)
        clean.append({'attributes':parts,'keyword':kw})
    if len(clean)!=len(groups or []):return errors
    if extension!=canonical_flexible(clean):
        errors.append('扩展内容没有严格按 属性×1–4＋核心关键词 的循环排列，或包含组外内容')
    if clean and not extension.endswith(clean[-1]['keyword']):
        errors.append('完整标题末尾必须是当前品类的核心关键词')
    return list(dict.fromkeys(errors))


def candidate_flexible_from_banks(mobile,attributes,keywords,locale='en_GB',limit=18):
    """Suggest source-bound combinations; no synonyms or generic filler invented."""
    ar=[tidy(x.get('phrase','') if isinstance(x,dict) else x) for x in attributes]
    kr=[tidy(x.get('phrase','') if isinstance(x,dict) else x) for x in keywords]
    front=roots(mobile,locale)
    ar=list(dict.fromkeys(s for s in ar if s and roots(s,locale) and not roots(s,locale)&front))
    kr=list(dict.fromkeys(s for s in kr if s and roots(s,locale) and not roots(s,locale)&front))
    result=[]
    # Rotate the starting attribute to avoid proposing the same group for all keywords.
    for i,kw in enumerate(kr[:limit]):
        used=roots(kw,locale);picked=[]
        if not ar:break
        for offset in range(len(ar)):
            a=ar[(i*3+offset)%len(ar)]
            r=roots(a,locale)
            if not r&used and not repeated_extension_roots(a,locale):
                used.update(r);picked.append(a)
            if len(picked)==4:break
        if picked:result.append({'attributes':picked,'keyword':kw})
    return result[:limit]
