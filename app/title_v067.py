"""v0.6.7: evidence-backed attributes + bank-only core, flexible keyword cadence.

Hard constraints: 180..195 characters, two tails first, no commas, core-word
ending, supported attributes, meaningful-root de-duplication. With too few
independent core nouns, allow a longer attribute span before the final CORE.
Only the unavoidable category noun used as the final core can overlap the
longtails, and this is recorded as a review warning (never silently waived).
"""
from __future__ import annotations
import re
from .keywords import normalized
from .locales import roots
from .longtitle import tidy, merge, TITLE_MIN, TITLE_MAX, repeated_extension_roots
from .title_rescue import CATEGORY_NOUNS

COPY_MODE_V067 = 'single_long_title_v067_evidence_flexible_core'


def phrase(obj):
    return tidy(obj.get('phrase', '') if isinstance(obj, dict) else obj).strip(' ,;')


def canonical(groups):
    pieces = []
    for group in groups:
        pieces.extend(phrase(v) for v in group.get('attributes', []))
        pieces.append(phrase(group.get('keyword', '')))
    return ' '.join(x for x in pieces if x)


def _allowed(rows):
    return {normalized(phrase(row)): row for row in (rows or []) if phrase(row)}


def _category_exception(root, keyword, locale):
    """A single final generic garment noun may be unavoidable, not a feature."""
    return root in CATEGORY_NOUNS.get(locale, CATEGORY_NOUNS['en_GB']) and root in roots(keyword, locale)


def validate_structure(front, extension, groups, attrs, cores, locale='en_GB'):
    problems=[]; warnings=[]
    if not groups:
        return ['缺少属性和词库核心商品词'], warnings
    approved_a=_allowed(attrs);approved_c=_allowed(cores)
    used=roots(front,locale)
    front_used=set(used)
    seen_core=set();seen_a=set();repeated_categories=set()
    reconstructed=[]
    for i,g in enumerate(groups,1):
        if not isinstance(g,dict):
            problems.append(f'第{i}组不是结构化对象');continue
        at=g.get('attributes',[])
        if not isinstance(at,list) or not (2<=len(at)<=18):
            problems.append(f'第{i}组属性数量需要至少2个且不超过18个');continue
        core=phrase(g.get('keyword',''))
        if normalized(core) not in approved_c:
            problems.append(f'第{i}组核心商品词不是当前品类词库原词：{core}');continue
        key=normalized(core)
        if key in seen_core:
            problems.append(f'第{i}组重复核心商品词：{core}')
        seen_core.add(key)
        local=[]
        for slot,a in enumerate(at,1):
            p=phrase(a);norm=normalized(p)
            if norm not in approved_a:
                problems.append(f'第{i}组属性{slot}无词库或核实自拟依据：{p}');continue
            if norm in seen_a:
                problems.append(f'第{i}组重复属性：{p}');continue
            seen_a.add(norm)
            r=roots(p,locale)
            if not r or r & used or repeated_extension_roots(p,locale):
                problems.append(f'第{i}组属性{slot}与前文词根重复：{p}');continue
            used.update(r);local.append(p)
        rc=roots(core,locale)
        if not rc:
            problems.append(f'第{i}组核心商品词无效：{core}')
        else:
            overlap=used & rc
            # Do not waive repetition in attributes or prior groups. Only a
            # final core noun that necessarily appears in both longtails is
            # eligible for this narrowly reviewed exception.
            is_last = i == len(groups)
            overlap_allowed=bool(overlap) and is_last and all(
                r in front_used and _category_exception(r,core,locale)
                for r in overlap)
            if overlap and not overlap_allowed:
                problems.append(f'第{i}组核心商品词复用词根：{core} ({", ".join(sorted(overlap))})')
            elif overlap_allowed:
                repeated_categories.update(overlap)
            used.update(rc)
        reconstructed.extend(local+[core])
    if tidy(extension)!=tidy(' '.join(reconstructed)):
        problems.append('标题后段与属性/核心词槽位不一致或存在多余文字')
    if any(c in (front+' '+extension) for c in ',;，；'):
        problems.append('标题不得含逗号或分号')
    if groups and not tidy(extension).casefold().endswith(phrase(groups[-1].get('keyword','')).casefold()):
        problems.append('标题必须以完整的词库核心商品词结尾')
    if repeated_categories:
        warnings.append('最终类目核心词与长尾存在不可避免的词根交叉（须人工查看）：'+', '.join(sorted(repeated_categories)))
    return list(dict.fromkeys(problems)),warnings


def as_groups(groups):
    """Accept both v067 list fields and two legacy attribute slots."""
    converted=[]
    for g in groups or []:
        if not isinstance(g,dict):continue
        at=g.get('attributes')
        if at is None:
            at=[g.get('attribute1',''),g.get('attribute2','')]
        converted.append({'attributes':[phrase(x) for x in at if phrase(x)],
                          'keyword':phrase(g.get('keyword',''))})
    return converted


def support_bank_attributes(bank, evidence, locale='en_GB'):
    """Bank attributes must be anchored in positive visual/documented facts."""
    from .title_contract import observed_attribute_inventory
    observed=observed_attribute_inventory(evidence)
    fact_phrases=[normalized(row['phrase']) for row in observed]
    fact_roots=[roots(row['phrase'],locale) for row in observed]
    out=[];seen=set()
    for row in bank:
        p=phrase(row);nr=normalized(p);r=roots(p,locale)
        if not r or nr in seen:continue
        # A single supported observation must contain the phrase. Combining
        # roots from different fields can falsely infer a 'V Neck' from an
        # unrelated V-shape and a separate Crew Neck.
        if not any((' '+nr+' ') in (' '+f+' ') for f in fact_phrases):continue
        if re.search(r'[,;|\n\r]',p):continue
        seen.add(nr)
        out.append(dict(row, provenance='词库属性＋可信商品证据', custom=False))
    return out


def plan_title(front, attrs, cores, locale='en_GB', preferred=187, groups_hint=None,
               max_attributes=18, accept_groups=None):
    """Budget-aware beam search. Prefers two-attribute/core groups but can use
    a longer non-repeating evidence-backed span before ONE final core.

    Does not create any words; every selected item is in attrs/cores. State
    pruning keeps realistic candidates efficient with large seller banks.
    """
    front=tidy(front)
    if not front or len(front)>75:return None
    f_roots=roots(front,locale)
    # A core only gets one appearance in extension, so search one final
    # core first; choose multiple groups when the input already supports them.
    unique_attrs=[];seen=set()
    for x in attrs:
        p=phrase(x);n=normalized(p);r=roots(p,locale)
        if not p or n in seen or not r or r&f_roots or repeated_extension_roots(p,locale):continue
        seen.add(n);unique_attrs.append((p,r))
    unique_attrs=unique_attrs[:50]
    if len(unique_attrs)<2:return None
    ordered=[]
    for x in (groups_hint or []):
        for a in x.get('attributes',[]):
            k=normalized(phrase(a))
            ordered.extend(item for item in unique_attrs if normalized(item[0])==k and item not in ordered)
    ordered.extend(item for item in unique_attrs if item not in ordered)
    # A source-backed final core is required; prefer a core not present in front.
    options=[]
    for c in cores:
        p=phrase(c);r=roots(p,locale)
        if not p or not r:continue
        overlap=r&f_roots
        if overlap and not all(_category_exception(q,p,locale) for q in overlap):continue
        options.append((p,r,bool(overlap)))
    options.sort(key=lambda x:(x[2],-len(x[0])))
    best=None
    for core,cr,exception in options[:12]:
        source=[(p,r) for p,r in ordered if not r&cr]
        if len(source)<2:continue
        # Beam states: (length, roots, tuple(indices)); 1+ spaces per piece.
        states=[(len(front),frozenset(f_roots),())]
        finished=[]
        for idx,(attr,ar) in enumerate(source):
            nxt=list(states)
            for n,used,picked in states:
                if len(picked)>=max_attributes or ar&used:continue
                size=n+1+len(attr)
                if size+1+len(core)>195:continue
                t=(size,frozenset(used|ar),picked+(idx,))
                nxt.append(t)
                if len(picked)>=1 and 180<=size+1+len(core)<=195:
                    finished.append(t)
            # Preserve different lengths and root combinations; closest to
            # the feasible target first, while retaining long/short states.
            seen_states=set();remaining=[]
            for state in sorted(nxt,key=lambda s:(abs(187-len(core)-1-s[0]),-len(s[2]))):
                key=(state[0],state[1])
                if key not in seen_states:
                    seen_states.add(key);remaining.append(state)
                if len(remaining)>=650:break
            states=remaining
        if finished:
            for target in sorted(finished,key=lambda s:(abs(s[0]+1+len(core)-preferred),len(s[2]))):
                selected=[source[i][0] for i in target[2]]
                groups=[{'attributes':selected,'keyword':core}]
                if accept_groups is not None and not accept_groups(groups):continue
                extension=canonical(groups)
                problems,_=validate_structure(front,extension,groups,attrs,cores,locale)
                if not problems:
                    result={'title':merge(front,extension),'mobile_title':front,
                            'extension':extension,'extension_groups':groups,
                            'exceptional_category_repeat':exception}
                    if best is None or abs(len(result['title'])-preferred)<abs(len(best['title'])-preferred):
                        best=result
                    break
    return best
