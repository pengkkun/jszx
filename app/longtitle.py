"""Single 180–195-character title: prominent mobile-first 75-character window.

The first phrase (normally 65–75 chars) holds two precise longtails; the rest
incorporates the former attribute/keyword rhythm in one natural title. This is a
seller writing specification, NOT a claim about universal Amazon title limits.
"""
import re
from collections import Counter
from difflib import SequenceMatcher
from .keywords import normalized
from .locales import roots, english_root, EN_STOP, DE_STOP

from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW
FRONT_MIN, FRONT_MAX = 65, 75


def tidy(text):
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def merge(mobile, extension):
    return tidy(' '.join([tidy(mobile), tidy(extension)]))


def _meaningful_roots(phrase, locale):
    """Return seller-relevant roots; link words do not consume word slots."""
    return roots(phrase, locale)


def split_mobile_extension(full_title, mobile_part=None, extension=None):
    """Use saved section boundaries if valid; otherwise respect the 75-char edge.

    A word cut in half at character 75 is not considered an extra new word
    on the extension side. The whole word belongs to mobile text only when
    it finishes <= 75; else treat it as extension for repetition checks.
    """
    text=tidy(full_title)
    if mobile_part is not None and extension is not None and merge(mobile_part,extension)==text:
        return tidy(mobile_part), tidy(extension)
    mobile=text[:MOBILE_WINDOW]
    extension=text[MOBILE_WINDOW:]
    # Remove a token straddling the cut from both *root comparison* zones.
    if (len(text)>MOBILE_WINDOW and mobile and extension and
        mobile[-1].isalnum() and extension[0].isalnum()):
        mobile=re.sub(r'[\wäöüß]+$', '', mobile).rstrip()
        extension=re.sub(r'^[\wäöüß]+', '', extension).lstrip()
    return mobile,extension


def locked_front_roots(title, locale='en_GB', mobile_part=None, extension=None):
    front,_=split_mobile_extension(title,mobile_part,extension)
    return _meaningful_roots(front,locale)


def repeated_roots(title,locale='en_GB',mobile_part=None,extension=None):
    """Find *all* duplicated mobile roots, not just chosen keyword slots."""
    mobile,ext=split_mobile_extension(title,mobile_part,extension)
    return _meaningful_roots(mobile,locale)&_meaningful_roots(ext,locale)


def repeated_mobile_roots(mobile_title,locale='en_GB'):
    """Prevent two longtails from echoing the same garment / audience tokens."""
    return repeated_extension_roots(mobile_title,locale)


def repeated_extension_roots(extension,locale='en_GB'):
    """Flag repeated SEO words inside extension (not grammar link words)."""
    words=re.findall(r'[a-zäöüß0-9]+', tidy(extension).casefold())
    if locale=='de_DE':
        out=[]
        for w in words:
            if w not in DE_STOP:
                out.extend(roots(w,locale))
    else:
        out=[english_root(w) for w in words if len(w)>2 and w not in EN_STOP]
    return {k for k,v in Counter(out).items() if v>1 and len(k)>2}


def validate_long_title(product, title, assigned, existing=None, mobile_part=None, extension=None):
    """Deterministic checks; semantic support remains an AI + human decision.

    A human-edited full title need not retain the generated section split;
    the first 75 characters are still checked as the mobile visibility window.
    """
    title=tidy(title);issues=[]
    def err(x):issues.append('错误：'+x)
    def tip(x):issues.append('提醒：'+x)
    locale=(product.get('attributes') or {}).get('site_locale','en_GB')
    if not TITLE_MIN<=len(title)<=TITLE_MAX:
        err(f'大标题 {len(title)} 字符，必须 {TITLE_MIN}–{TITLE_MAX}（含空格）')
    window=title[:MOBILE_WINDOW]
    v063_cycle=assigned.get('copy_mode') in ('single_long_title_v063_two_attrs_core_only','single_long_title_v065_ai_bank_slots')
    v068_cycle=assigned.get('copy_mode') in ('single_long_title_v068_bank_only_natural','single_long_title_v070_bank_only_low_thinking')
    v071_cycle=assigned.get('copy_mode')=='single_long_title_v071_ai_direct_bank_wording'
    v073_cycle=assigned.get('copy_mode')=='single_long_title_v073_ai_match_local_compose'
    v067_cycle=assigned.get('copy_mode')=='single_long_title_v067_evidence_flexible_core'
    rescue_cycle=assigned.get('copy_mode')=='single_long_title_v062_natural_recovery'
    new_cycle=v073_cycle or v071_cycle or v068_cycle or v067_cycle or v063_cycle or assigned.get('copy_mode') in ('single_long_title_v062_natural_recovery','single_long_title_v058_cycle','single_long_title_v059_evidence_slots','single_long_title_v060_flexible_cycle')
    evidence_cycle=v073_cycle or v071_cycle or v068_cycle or v067_cycle or v063_cycle or assigned.get('copy_mode') in ('single_long_title_v059_evidence_slots','single_long_title_v060_flexible_cycle')
    flexible_cycle=assigned.get('copy_mode')=='single_long_title_v060_flexible_cycle'
    if mobile_part is not None:
        locale_front_min=70 if locale=='de_DE' else FRONT_MIN
        if new_cycle:
            if len(tidy(mobile_part))>MOBILE_WINDOW:
                err('移动端信息区不能超过 75 字符')
        elif not locale_front_min<=len(tidy(mobile_part))<=FRONT_MAX:
            err(f'前段 {len(tidy(mobile_part))} 字符，必须 {locale_front_min}–{FRONT_MAX}')
        if merge(mobile_part,extension)!=title:
            err('完整标题与前段/扩展内容不一致')
    tails=assigned.get('title_longtails') or []
    if len(tails)!=2:
        err('必须匹配两个互补的精准长尾词')
    else:
        a,b=[tidy(x.get('phrase','')) for x in tails]
        for i,p in enumerate((a,b),1):
            if not p or normalized(p) not in normalized(window):
                err(f'精准长尾 {i} 未完整出现在标题前 75 字符内')
        if normalized(a)==normalized(b):err('两条精准长尾重复')
        if v073_cycle:
            from .longtail_selection import longtail_pair_errors
            for issue in longtail_pair_errors(a,b):err(issue)
        else:
            if evidence_cycle and roots(a,locale)&roots(b,locale):
                from .title_rescue import CATEGORY_NOUNS
                shared=roots(a,locale)&roots(b,locale)
                if not (v071_cycle or v067_cycle or v068_cycle) or not shared<=CATEGORY_NOUNS.get(locale,set()):
                    err('两条精准长尾包含共同辨识属性词根，需重新选择互补的长尾')
            ra,rb=roots(a,locale),roots(b,locale)
            generic={'woman','women','lady','ladie','mens','womens','man','men','uk','damen','herren','for'}
            if not ra-rb-generic or not rb-ra-generic:err('双长尾缺乏独立信息增量')
    # Reject conspicuous gender-word duplication even when it is outside the
    # exact selected longtail slots.  Typical bad model output: "Women Womens".
    if not v073_cycle and re.search(r"\b(?:women|womens|woman|ladies|lady|men|mens)\s+(?:women|womens|woman|ladies|lady|men|mens)\b", window, re.I):
        err('移动端开头出现重复的人群词（如 Women Womens），需重新组织双长尾')
    gender_count=len(re.findall(r"\b(?:women|womens|woman|ladies|lady|men|mens)\b", title, re.I))
    if gender_count>=4:
        err('完整标题人群词重复过多，疑似关键词堆砌')
    # A shared parent listing must not claim the colour of a single child SKU.
    if (evidence_cycle or rescue_cycle) and product.get('variant_count',0)>1:
        colours={'pink','black','brown','white','red','blue','green','yellow',
                 'purple','orange','beige','grey','gray','navy','schwarz',
                 'weiß','weiss','braun','rosa','rot','blau','grün'}
        specific=set(re.findall(r'[a-zäöüß]+',window.casefold())) & colours
        if specific:err('主体共用标题不得包含某个子体的颜色：'+', '.join(sorted(specific)))
    hero=tidy(assigned.get('hero_feature',''))
    if hero and not roots(hero,locale)&roots(window,locale):
        if v067_cycle:
            tip('Hero Feature 未进入前75字符；保留真实属性优先，不为此强制截断长尾')
        elif v073_cycle:tip('Hero 属性未进入前75字符；优先保留完整双长尾，不截断属性短语')
        elif v063_cycle:tip('前75字符未完整展示独立Hero特征；已优先保证双精准长尾和商品相关性')
        else:err('前 75 字符未突出 Hero Feature（有辨识度的商品特征）')
    mobile_zone,extension_zone=split_mobile_extension(title,mobile_part,extension)
    repeated_front=repeated_mobile_roots(mobile_zone,locale)
    if repeated_front:
        from .title_rescue import CATEGORY_NOUNS
        critical=repeated_front-CATEGORY_NOUNS.get(locale,set()) if (v073_cycle or v071_cycle or v067_cycle or v068_cycle) else repeated_front
        if v073_cycle:critical-= {'woman','man','lady','ladies','ladie'}
        if critical:err('移动端前段内部出现重复的核心词根：'+', '.join(sorted(critical)))
    repeated=repeated_roots(title,locale,mobile_part,extension)
    if repeated and not rescue_cycle and not v067_cycle and not v068_cycle and not v071_cycle and not v073_cycle:
        err('前 75 字符的关键词或属性在后段再次出现（禁止复用词根）：'+', '.join(sorted(repeated)))
    within_extension=repeated_extension_roots(extension_zone,locale)
    if within_extension and not rescue_cycle and not v067_cycle and not v068_cycle and not v071_cycle and not v073_cycle:
        err('后段内部出现重复的关键词或属性词根：'+', '.join(sorted(within_extension)))
    groups=assigned.get('extension_groups') or []
    if rescue_cycle:
        from .title_rescue import audit_rescue
        issues.extend(audit_rescue(title,mobile_zone,extension_zone,assigned,locale))
    if v073_cycle:
        from .title_v073 import validate_v073_title
        assigned_locale=assigned.get('selected_site_locale') or locale
        problems,warnings=validate_v073_title(title,assigned,assigned_locale,
            [x.get('title','') for x in (existing or []) if isinstance(x,dict)])
        for problem in problems:err(problem)
        for warning in warnings:tip(warning)
    if v071_cycle:
        from .title_v071 import validate_written_title
        problems,warnings=validate_written_title(title,assigned.get('title_longtails') or [],
            assigned.get('used_bank_attributes') or [],assigned.get('ending_core',''),
            assigned.get('bank_attribute_terms') or [],assigned.get('allowed_keywords') or [],
            locale,other_titles=[])
        for problem in problems:err(problem)
        for warning in warnings:tip(warning)
    if v068_cycle:
        from .title_v070 import validate_bank_title
        problems,warnings=validate_bank_title(mobile_zone,extension_zone,groups,
            assigned.get('allowed_attributes'),assigned.get('allowed_keywords'),
            assigned.get('bank_attribute_terms'),locale)
        for problem in problems:err(problem)
        for warning in warnings:tip(warning)
    if v067_cycle:
        from .title_v067 import validate_structure
        problems, warnings=validate_structure(mobile_zone,extension_zone,groups,
            assigned.get('allowed_attributes'),assigned.get('allowed_keywords'),locale)
        for problem in problems:err(problem)
        for warning in warnings:tip(warning)
    if v063_cycle:
        from .title_v063 import validate_title as validate_v063
        for problem in validate_v063(mobile_zone,extension_zone,groups,
                assigned.get('allowed_attributes'),assigned.get('allowed_keywords'),locale):err(problem)
        if ',' in title or ';' in title:err('新规则标题只能用空格分隔，不允许逗号或分号')
    if new_cycle and not rescue_cycle and not v063_cycle and not v067_cycle and not v068_cycle and not v071_cycle and not v073_cycle:
        if evidence_cycle and (not assigned.get('allowed_attributes') or not assigned.get('allowed_keywords')):
            err('缺少商品证据属性池或当前品类关键词库')
        if flexible_cycle:
            from .title_flexible import validate_flexible
            for problem in validate_flexible(mobile_zone,extension_zone,groups,locale,
                allowed_attributes=assigned.get('allowed_attributes'),
                allowed_keywords=assigned.get('allowed_keywords')):err(problem)
        else:
            from .title_cycle import validate_cycle
            for problem in validate_cycle(mobile_zone,extension_zone,groups,locale,
                allowed_attributes=assigned.get('allowed_attributes') if evidence_cycle else None,
                allowed_keywords=assigned.get('allowed_keywords') if evidence_cycle else None):err(problem)
    if not flexible_cycle and not rescue_cycle and not v063_cycle and not v067_cycle and not v068_cycle and not v071_cycle and not v073_cycle:
        if len(groups)<2:
            err('扩展段至少应有两组“2 个属性＋1 个关键词”结构')
        else:
            # Check group order within the actual expanded text (separators and natural
            # linking language are allowed; not every word needs to be a rigid token).
            segment=tidy(extension) if extension is not None else title
            normalized_segment=normalized(segment);cursor=0;slot_roots=[]
            for i,g in enumerate(groups,1):
                if not isinstance(g,dict):err(f'扩展组 {i} 非对象');continue
                fields=[tidy(g.get(k,'')) for k in ('attribute1','attribute2','keyword')]
                if any(not x for x in fields):err(f'扩展组 {i} 缺少两个属性及关键词');continue
                for j,term in enumerate(fields,1):
                    idx=normalized_segment.find(normalized(term),cursor)
                    if idx<0:err(f'扩展组 {i} 槽位 {j} 未按顺序出现');break
                    cursor=idx+len(normalized(term))
                # Across attribute and keyword slots, a used root cannot recur.
                slot_roots.append(roots(' '.join(fields),locale))
            for i,r in enumerate(slot_roots):
                for j,prior in enumerate(slot_roots[:i]):
                    if r&prior:err(f'扩展组 {j+1}/{i+1} 的属性或关键词词根重复')
            # Duplicate keyword roots from the front are disallowed, but grammatical
            # linking words and inevitable category language may reappear elsewhere.
            front_roots=roots(mobile_zone,locale)
            for i,r in enumerate(slot_roots,1):
                clash=front_roots & r
                if clash:err(f'扩展组 {i} 的属性或关键词与前 75 字符词根重复：'+', '.join(sorted(clash)))
    if not (product.get('images') or product.get('attributes')):
        tip('缺乏可靠实物证据，请人工核实')
    evidence=assigned.get('evidence') or {}
    if evidence.get('requires_visual_conflict_review'):
        err('图片与原始属性存在冲突，需人工核实')
    for x in (assigned.get('uncertainties') or [])[:4]:
        x=str(x).strip()
        # Cosmetic uncertainty messages do not belong in the reviewer-facing
        # factual exceptions panel. Length is checked by code, not the model.
        if not x or any(t in x.casefold() for t in ('length not programmatically',
             'title length', 'character count', 'fabric composition and texture unverified',
             'exact neckline depth unverified', 'fibre content', 'fiber content',
             'fabric composition', 'fabric weight', 'material cannot', 'composition cannot')):continue
        tip('需确认：'+x[:120])
    for other in existing or []:
        t=other.get('title','')
        if t and t!=title and SequenceMatcher(None,normalized(t),normalized(title)).ratio()>.90:
            err('与其他主体商品大标题高度相似，疑似模板化');break
    return list(dict.fromkeys(issues))


# Only meaning-preserving edits.  Search is limited to UNPROTECTED language
# between keyword/attribute slots, never within a protected phrase.
REPLACEMENTS={
    'en_GB':[(' featuring ',' with '),(' and ',' & '),(' - ',' '),(' – ',' '),
             (' designed for ',' for '),(' suitable for ',' for ')],
    'en_US':[(' featuring ',' with '),(' and ',' & '),(' - ',' '),(' – ',' '),
             (' designed for ',' for '),(' suitable for ',' for ')],
    'de_DE':[(' sowie ',' und '),(' und ',' & '),(' - ',' '),(' – ',' ')],
}


def _protected_spans(extension,assigned):
    protected=[]
    for g in assigned.get('extension_groups',[]):
        if not isinstance(g,dict):continue
        for key in ('attribute1','attribute2','keyword'):
            phrase=tidy(g.get(key))
            if phrase:
                protected.extend(m.span() for m in re.finditer(re.escape(phrase),extension,re.I))
    return protected


def balance_long_title(title,product,assigned,existing=None,mobile_part=None,extension=None):
    """Locally balance short character gaps by a bounded multi-edit search.

    Both original keyword slots and mobile text are immutable. We only accept
    changes that satisfy ALL hard rules without introducing new nonlength errors.
    A semantic AI review is still mandatory after the repair.
    """
    title=tidy(title)
    if TITLE_MIN<=len(title)<=TITLE_MAX:return title,extension,[]
    if not extension or not mobile_part:return title,extension,[]
    if not 170<=len(title)<=210:return title,extension,[]
    locale=(product.get('attributes') or {}).get('site_locale','en_GB')
    original_errors={x for x in validate_long_title(product,title,assigned,existing,mobile_part,extension)
                     if x.startswith('错误：') and '字符' not in x}
    variants={extension:[]}
    seen={extension}
    # At most 3 changes, <= 120 intermediate candidates per round.
    for _ in range(3):
        nxt={}
        for ext,changes in list(variants.items())[:120]:
            spans=_protected_spans(ext,assigned)
            for old,new in REPLACEMENTS.get(locale,REPLACEMENTS['en_GB']):
                if (len(title)>TITLE_MAX and len(new)>=len(old)) or (len(title)<TITLE_MIN and len(new)<=len(old)):
                    continue
                for match in re.finditer(re.escape(old),ext,re.I):
                    a,b=match.span()
                    if any(not (b<=x or a>=y) for x,y in spans):continue
                    candidate=tidy(ext[:a]+new+ext[b:])
                    if candidate in seen:continue
                    seen.add(candidate)
                    combined=merge(mobile_part,candidate)
                    if not 170<=len(combined)<=210:continue
                    errs={x for x in validate_long_title(product,combined,assigned,existing,mobile_part,candidate)
                          if x.startswith('错误：') and '字符' not in x}
                    if errs-original_errors:continue
                    new_changes=changes+[f'{old.strip()} → {new.strip()}']
                    if TITLE_MIN<=len(combined)<=TITLE_MAX:
                        return combined,candidate,['本地安全字符微调：'+'；'.join(new_changes)]
                    nxt[candidate]=new_changes
        if not nxt:break
        variants=dict(sorted(nxt.items(),key=lambda kv:abs(len(merge(mobile_part,kv[0]))-188))[:120])
    return title,extension,[]
