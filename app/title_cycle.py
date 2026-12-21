"""Strict seller-defined 2 attributes -> 1 keyword title compiler.

The model supplies factual *slots*. This deterministic compiler, not the LLM,
chooses complete groups that fit a character budget and end at a keyword.
No filler, truncation, partial keywords or repeated content roots are allowed.
"""
from itertools import combinations
from .locales import roots
from .keywords import normalized
from .longtitle import tidy, merge, TITLE_MIN, TITLE_MAX, repeated_extension_roots

COPY_MODE='single_long_title_v058_cycle'  # legacy drafts only
COPY_MODE_V059='single_long_title_v059_evidence_slots'
SLOT_KEYS=('attribute1','attribute2','keyword')


def canonical_extension(groups):
    """Every word is part of an explicitly reviewed attribute or keyword slot."""
    return ' '.join(tidy(g[k]).strip(' ,;|-/') for g in groups for k in SLOT_KEYS)


def category_locale(category, fallback='en_GB'):
    import re
    name=str(category or '').strip().casefold()
    if re.match(r'^(?:de\b|de(?=[\u4e00-\u9fff])|德国|德站|amazon\.de)',name):return 'de_DE'
    if re.match(r'^(?:uk\b|uk(?=[\u4e00-\u9fff])|英国|英站|amazon\.co\.uk)',name):return 'en_GB'
    if re.match(r'^(?:us\b|us(?=[\u4e00-\u9fff])|美国|美站|amazon\.com)',name):return 'en_US'
    if re.match(r'^(?:fr(?![a-z])|法国)',name):return 'fr_FR'
    if re.match(r'^(?:it(?![a-z])|意大利)',name):return 'it_IT'
    return fallback


def category_rows(rows, category):
    """Explicit category means strict bank scope: never silently fall back."""
    return [x for x in rows if any(p.get('category')==category
                                   for p in x.get('placements',[]))]


def group_roots(group, locale):
    if not isinstance(group,dict):return None
    seen=set()
    for key in SLOT_KEYS:
        item=tidy(group.get(key))
        if not item:return None
        rs=roots(item,locale)
        if not rs or rs&seen or repeated_extension_roots(item,locale):return None
        seen.update(rs)
    return seen


def compile_cycle(mobile, candidates, locale='en_GB', min_chars=TITLE_MIN,
                  max_chars=TITLE_MAX, preferred=187, max_groups=8,
                  allowed_attributes=None, allowed_keywords=None):
    """Search truthful, disjoint, ordered groups to meet 180–195 exactly.

    Return None when no composition is possible. Never invent/pad attributes.
    The final lexical phrase always equals the last group's keyword.
    """
    mobile=tidy(mobile)
    if not mobile or len(mobile)>75:return None
    front=roots(mobile,locale)
    choices=[]
    for g in (candidates or [])[:15]:
        if not allowed_group(g,allowed_attributes,allowed_keywords):continue
        rs=group_roots(g,locale)
        if rs and not rs&front:
            clean={k:tidy(g[k]).strip(' ,;|-/') for k in SLOT_KEYS}
            choices.append((clean,rs))
    best=None
    for count in range(2,min(max_groups,len(choices))+1):
        for indices in combinations(range(len(choices)),count):
            used=set(front);valid=True;selected=[]
            for idx in indices:
                g,rs=choices[idx]
                if rs&used:
                    valid=False;break
                used.update(rs);selected.append(g)
            if not valid:continue
            ext=canonical_extension(selected)
            title=merge(mobile,ext)
            if min_chars<=len(title)<=max_chars:
                # Prefer near 187, then fewer groups, then original candidate order.
                score=(abs(len(title)-preferred),count,indices)
                if best is None or score<best[0]:
                    best=(score,{'mobile_title':mobile,'extension':ext,
                                 'extension_groups':selected,'title':title})
        if best and best[0][0]==0:break
    return best[1] if best else None


def validate_cycle(mobile, extension, groups, locale='en_GB',
                   allowed_attributes=None, allowed_keywords=None):
    """Validation is deliberately separate from compilation for manual edits."""
    errors=[]
    mobile=tidy(mobile);extension=tidy(extension)
    if len(mobile)>75:errors.append('移动端前段超过 75 字符')
    if len(groups or [])<2:errors.append('至少需要两组“属性1＋属性2＋关键词”')
    good=[];used=roots(mobile,locale)
    for idx,g in enumerate(groups or [],1):
        if not allowed_group(g,allowed_attributes,allowed_keywords):
            errors.append(f'第 {idx} 组的属性/关键词不在对应证据池或词库中');continue
        r=group_roots(g,locale)
        if r is None:errors.append(f'第 {idx} 组缺少完整槽位或组内词根重复');continue
        if r&used:errors.append(f'第 {idx} 组与前段/前组复用词根：'+', '.join(sorted(r&used)))
        used.update(r);good.append(g)
    if len(good)!=len(groups or []):return errors
    canonical=canonical_extension(good)
    if extension != canonical:
        errors.append('扩展内容未严格按“属性1 属性2 关键词”循环，或存在未分配文字')
    if good and not extension.endswith(tidy(good[-1]['keyword']).strip(' ,;|-/')):
        errors.append('大标题必须以最后一组完整关键词结束')
    return errors


def allowed_group(group,allowed_attributes=None,allowed_keywords=None):
    """Exact slot provenance, not a model's subjective group labels.

    No keyword or attribute may contain extra connectors or arbitrary phrases
    unless the complete phrase exists in its separate approved source bank.
    """
    if not isinstance(group,dict):return False
    if allowed_attributes is None and allowed_keywords is None:return True
    from .keywords import normalized
    attr_set={normalized(x.get('phrase','') if isinstance(x,dict) else x)
              for x in (allowed_attributes or [])}
    kw_set={normalized(x.get('phrase','') if isinstance(x,dict) else x)
            for x in (allowed_keywords or [])}
    return (normalized(group.get('attribute1','')) in attr_set and
            normalized(group.get('attribute2','')) in attr_set and
            normalized(group.get('keyword','')) in kw_set)


def candidate_groups_from_banks(mobile, attributes, keywords, locale='en_GB', limit=15):
    """Local first-click fallback, using ONLY exactly verified phrases.

    Not a source of invented SEO text. A later semantic quality gate is still
    mandatory; if the vocabulary is too small the generator must stop.
    """
    from itertools import combinations
    ar=[tidy(x.get('phrase','') if isinstance(x,dict) else x) for x in attributes]
    kr=[tidy(x.get('phrase','') if isinstance(x,dict) else x) for x in keywords]
    front_roots=roots(mobile,locale)
    ar=[s for s in ar if s and roots(s,locale) and not roots(s,locale)&front_roots]
    kr=[s for s in kr if s and roots(s,locale) and not roots(s,locale)&front_roots]
    candidates=[]
    for kw in kr[:12]:
        triples=[]
        for a,b in combinations(ar[:20],2):
            group={'attribute1':a,'attribute2':b,'keyword':kw}
            rs=group_roots(group,locale)
            if rs and not rs&front_roots:
                # More concrete attribute detail tends to be more informative,
                # but preference is subordinate to all hard constraints.
                triples.append((min(len(a),22)+min(len(b),22),group))
        if triples:
            triples.sort(key=lambda x:-x[0])
            candidates.append([g for _,g in triples[:4]])
    # Rotate across different real keywords so compiler can pick distinct roots.
    out=[]
    for depth in range(4):
        for layer in candidates:
            if depth<len(layer):out.append(layer[depth])
            if len(out)>=limit:return out
    return out
