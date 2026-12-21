"""Fail-closed, category-neutral audit of the two-tail/title-slot contract.

The writer's `exception` flag is never by itself sufficient to waive the
2-attribute/1-core cadence. Callers supply their *full, evidence-admissible*
core pool, not just the cores selected in the draft. This module performs
no AI calls and invents no words.
"""
from __future__ import annotations
from dataclasses import dataclass
import re
from .title_word_cap import word_cap_issues

from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW


def clean(value):
    if isinstance(value,dict):
        value=value.get('phrase') or value.get('keyword') or ''
    return ' '.join(str(value or '').split())


def norm(value):
    return ' '.join(re.findall(r'[a-z0-9]+',clean(value).casefold()))


def distinct_core_pool(rows, family):
    """All verified, usable core *intents*, deduplicated under one policy."""
    seen=set(); out=[]
    for row in rows:
        phrase=clean(row)
        if not phrase:continue
        key=family(phrase)
        if not key or key in seen:continue
        seen.add(key)
        out.append(row)
    return out


def is_subphrase(part, whole):
    short=norm(part).split(); long=norm(whole).split()
    return bool(len(short)>=2 and len(short)<=len(long) and any(
        long[i:i+len(short)]==short for i in range(len(long)-len(short)+1)))


def reconstruct(tails, groups):
    pieces=[clean(t) for t in tails]
    for group in groups:
        pieces.extend(clean(x) for x in group.get('attributes',[]))
        pieces.append(clean(group.get('core') or group.get('keyword')))
    return ' '.join(pieces)


def reused_core_modifiers(tails, groups):
    """Independent semantic-slot check; commodity nouns may repeat, claims may not."""
    patterns=(
        (r'\b(?:warm|winter|thermal)\b','冬季/保暖'),
        (r'\b(?:checked|checkered|plaid|tartan|gingham)\b','格纹'),
        (r'\bdrawstring\b','抽绳'),
        (r'\b(?:flared?|boot[ -]?cut)\b','喇叭裤型'),
        (r'\bstraight[ -]?leg\b','直筒裤型'),
        (r'\bhigh[ -]?waist(?:ed)?\b','高腰'),
        (r'\bfull[ -]?length\b','全长'),
        (r'\bcasual\b','休闲场景'),
        (r'\byoga\b','瑜伽风格'),
    )
    pieces=[clean(x) for x in tails]
    cores=[]
    for g in groups:
        pieces.extend(clean(x) for x in g.get('attributes') or [])
        core=clean(g.get('core') or g.get('keyword'))
        pieces.append(core);cores.append(core)
    return [label for regex,label in patterns
            if any(re.search(regex,c,re.I) for c in cores)
            and sum(bool(re.search(regex,x,re.I)) for x in pieces)>1]




@dataclass(frozen=True)
class Audit:
    errors:tuple[str,...]
    core_count:int
    mode:str
    title:str

    @property
    def ok(self):return not self.errors


def audit(title, tails, groups, *, mode='standard', available_cores=None,
          family=None, search_exhausted=False, standard_candidates=0,
          authoritative_roster=False):
    """Reconstruct actual slots, not an AI claim about a draft's structure.

    In exception mode the reviewer requires provenance for the complete usable
    core pool, the absence of *any* compliant standard title across the same
    universe, and proof that every distinct usable core was consumed. A mere
    short draft is NOT evidence of keyword shortage.
    """
    errors=[]
    title=clean(title)
    errors.extend(word_cap_issues(title))
    if len(tails)!=2 or any(not clean(t) for t in tails):
        errors.append('必须有两条完整长尾')
    from .source_tail_v132 import first_tail_issues
    errors.extend(first_tail_issues(tails))
    if len(" ".join(clean(t) for t in tails))>MOBILE_WINDOW:errors.append(f"双长尾超过前{MOBILE_WINDOW}字符")
    if not groups:errors.append('缺少属性-核心词循环')
    if mode not in ('standard','exception'):
        errors.append('未知标题生成模式')
    slots=[]; core_rows=[]
    for i,g in enumerate(groups):
        attrs=g.get('attributes') or []
        core=g.get('core') or g.get('keyword')
        if not isinstance(attrs,(list,tuple)) or any(not clean(a) for a in attrs):
            errors.append(f'第{i+1}组属性词槽为空或格式错误');continue
        if not clean(core):errors.append(f'第{i+1}组核心词为空');continue
        if len(attrs)!=2:
            if not(mode=='exception' and i==len(groups)-1 and len(attrs)>2):
                errors.append(f'第{i+1}组必须恰好两属性一核心词')
        core_rows.append(core)
        slots.extend([*attrs,core])
    expected=reconstruct(tails,groups)
    if title.casefold()!=expected.casefold():errors.append('标题文本与实际词槽重建结果不一致')
    if len(title)<TITLE_MIN or len(title)>TITLE_MAX:
        errors.append(f'标题必须为{TITLE_MIN}–{TITLE_MAX}字符')
    if title and core_rows and not title.endswith(clean(core_rows[-1])):
        errors.append('标题必须以最后一个核心词结束')
    if re.search(r'[,;，；|.!?：:、/]',title):
        errors.append('词槽仅允许用普通空格连接')
    # Source category nouns are unavoidable, but a complete multiword core
    # cannot be copied a second time out of a selected opening longtail.
    for core in core_rows:
        if any(is_subphrase(core,tail) for tail in tails):
            errors.append('核心词与已选长尾重复占用完整词组')
    roots=[norm(x) for x in core_rows]
    if len(set(roots))!=len(roots):errors.append('核心词词组重复使用')
    for label in reused_core_modifiers(tails,groups):
        errors.append('核心词与长尾/属性重复使用独立特征：'+label)
    if family is not None:
        core_families=[family(clean(x)) for x in core_rows]
        if len(core_families)!=len(set(core_families)):
            errors.append('核心词同义词意图重复使用')
    if mode=='exception':
        # The last slot must actually be exceptional; a bogus flag must fail.
        if not groups or len(groups[-1].get('attributes') or [])<=2:
            errors.append('例外模式必须仅在最后一个核心词前增加属性')
        if not authoritative_roster or available_cores is None or family is None:
            errors.append('无法独立证明完整可用核心词清单，禁止补属性')
        else:
            pool=distinct_core_pool(available_cores,family)
            selected={family(clean(x)) for x in core_rows}
            eligible={family(clean(x)) for x in pool}
            if not eligible or selected!=eligible:
                errors.append('存在尚未使用的独立核心词，禁止补属性')
        if not search_exhausted or standard_candidates:
            errors.append('标准循环未全部穷尽或已经找到标准候选，禁止补属性')
    return Audit(tuple(dict.fromkeys(errors)),len(core_rows),mode,expected)
