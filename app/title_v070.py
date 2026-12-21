"""v0.7.0 bank-only customer-language title contract.

Images judge whether a *bank phrase* applies. They never author title
attributes/hero phrases. Local hard gate applies at generation, review, export.
"""
from __future__ import annotations
import re
from .title_v067 import validate_structure, canonical, as_groups, phrase
from .longtitle import tidy, merge, TITLE_MIN, TITLE_MAX
from .keywords import normalized
from .locales import roots

COPY_MODE_V070='single_long_title_v070_bank_only_low_thinking'
VERSION='v070_bank_only_low_thinking_quality_gate'

# Not merely unwanted English: these are image *observation notes*, not
# customer-facing attribute keywords, and must never be promoted to title.
OBSERVATION_PHRASES=(
    'visible extent','short visible','observable','unverified','cannot confirm',
    'not determinable','seems to','appears to','topstitching along',
    'jersey face','knit jersey face','some form of','observed on the image',
    'partially visible','picture shows','contrast with',
    'no visible', 'visible buttons', 'corduroy-like', 'photo shows',
    'placket edge', 'raglan seams', 'seems to', 'fabric weight',
)
DANGLING=('with','and','for','of','in','on','contrast','featuring','including')


def title_case_en(text):
    """Consistent UK headline case; do not turn Women's into Women'S."""
    text=tidy(text)
    def norm_word(match):
        value=match.group(0)
        return value[:1].upper()+value[1:].lower()
    return re.sub(r"[A-Za-z]+(?:['’][A-Za-z]+)?",norm_word,text)


def first_window(front, attributes, locale='en_GB'):
    """Select a COMPLETE supported bank hero term, never clip a visual note."""
    front=tidy(front)
    if len(front)>75:return ''
    seen=roots(front,locale)
    # More discriminating styles first, but only if actually supported by image.
    priority=('half zip','quarter zip','button down','high neck','v neck',
              'collar','zip pockets','pockets','ribbed','hooded','solid')
    candidates=sorted(attributes,key=lambda x:(next((i for i,k in enumerate(priority)
                        if normalized(phrase(x))==k),len(priority)),len(phrase(x))))
    for row in candidates:
        p=phrase(row)
        nr=normalized(p)
        hero_terms=('half zip','quarter zip','button down','stand collar',
                    'high neck','v neck','collared','zip pockets','kangaroo pocket',
                    'front pockets','hooded')
        if not any(x in nr for x in hero_terms):continue
        if any(x in nr for x in OBSERVATION_PHRASES):continue
        if p.split()[-1].casefold() in DANGLING:continue
        if (not p or roots(p,locale)&seen or not roots(p,locale)
            or len(front)+1+len(p)>75):continue
        # A single adjective (e.g. Solid) does not serve as a strong standalone
        # opening hero, unless the bank contains no useful two-word phrase.
        if len(p.split())<2:continue
        return front+' '+p
    return front


def normalize_groups(groups, locale='en_GB'):
    out=[]
    for g in as_groups(groups):
        out.append({'attributes':[title_case_en(x) if locale.startswith('en') else tidy(x)
                                   for x in g['attributes']],
                    'keyword':title_case_en(g['keyword']) if locale.startswith('en') else tidy(g['keyword'])})
    return out


def style_problems(front, groups, title, locale='en_GB'):
    issues=[]
    if any(p in title.casefold() for p in OBSERVATION_PHRASES):
        issues.append('存在图片观察笔记式措辞，不是商品标题用语')
    if front and tidy(front).split()[-1].casefold() in DANGLING:
        issues.append('前75字符卖点在连词或不完整描述处结束')
    if locale.startswith('en') and title!=title_case_en(title):
        issues.append('英式英语标题大小写不统一，请统一 Title Case')
    # A single-core title may have a longer attribute span, but it cannot be
    # an indiscriminate series of isolated adjectives just to fill characters.
    for i,g in enumerate(groups,1):
        at=g.get('attributes',[])
        if len(at)>6:
            issues.append(f'第{i}组连续堆叠超过6个属性，属于关键词罗列')
        consecutive=0
        for a in at:
            if len(tidy(a).split())==1:
                consecutive+=1
                if consecutive>=4:
                    issues.append(f'第{i}组连续堆叠单词属性，英文标题不自然')
                    break
            else:consecutive=0
        if sum(len(tidy(a).split())==1 for a in at)>4:
            issues.append(f'第{i}组孤立形容词过多，不是自然标题短语')
    return list(dict.fromkeys(issues))


def validate_bank_title(front, extension, groups, attrs, cores,
                        source_bank_attrs, locale='en_GB'):
    problems,warnings=validate_structure(front,extension,groups,attrs,cores,locale)
    bank={normalized(phrase(x)) for x in (source_bank_attrs or [])}
    for i,g in enumerate(groups,1):
        for j,a in enumerate(g.get('attributes',[]),1):
            if normalized(phrase(a)) not in bank:
                problems.append(f'第{i}组属性{j}不在当前品类词库原始属性列：{phrase(a)}')
    title=merge(front,extension)
    if not TITLE_MIN<=len(title)<=TITLE_MAX:
        problems.append(f'完整标题 {len(title)} 字符，必须为 {TITLE_MIN}–{TITLE_MAX} 字符（含空格）')
    problems.extend(style_problems(front,groups,title,locale))
    if re.search(r'[,;，；\n]',title):problems.append('只能用空格分隔，不允许逗号和分号')
    return list(dict.fromkeys(problems)),warnings


def bounded_groups(groups, front, locale='en_GB'):
    """Never emit an over-limit draft: remove FULL slots, not cut text.

    Does not claim this produces a compliant title. All callers must validate.
    """
    groups=normalize_groups(groups,locale)
    while groups and len(merge(front,canonical(groups)))>TITLE_MAX:
        last=groups[-1]
        if len(last['attributes'])>2:
            last['attributes'].pop()
        elif len(groups)>1:
            groups.pop()
        else:
            return []
    return groups
