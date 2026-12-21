"""v0.7.1: direct AI writing from a verified bank whitelist, not local slot concatenation.

The model creates the full title. Python checks its actual words, provenance,
repetition, length, distinctiveness and last core term before human approval.
"""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from .keywords import normalized
from .locales import roots
from .longtitle import tidy, TITLE_MIN, TITLE_MAX
from .title_v067 import phrase
from .title_v070 import title_case_en, OBSERVATION_PHRASES
from .title_rescue import CATEGORY_NOUNS

COPY_MODE_V071 = 'single_long_title_v071_ai_direct_bank_wording'
VERSION = 'v072_full_catalog_semantic_evidence'
GLUE = frozenset('with and for in on of the a an to as by from featuring plus or mit und für fur in auf im am an der die das den dem des zu zum zur aus von als bei oder sowie'.split())
BAD_NOTES = OBSERVATION_PHRASES + ('visible', 'unconfirmed', 'uncertain', 'unknown', 'suspected', 'photograph', 'picture', 'image', 'may be', 'likely')


def same_title(a, b):
    return normalized(a) == normalized(b)


def too_similar(a,b,threshold=0.965):
    """Treat exact and near-identical titles as the same parent copy."""
    return bool(a and b and SequenceMatcher(None,normalized(a),normalized(b)).ratio()>=threshold)


def _bank_set(items):
    return {normalized(phrase(x)) for x in (items or []) if phrase(x)}


def validate_written_title(title, tails, used_attrs, ending_core, attrs, cores,
                           locale='en_GB', other_titles=None):
    """Inspect *actual* AI text; list metadata alone never validates a title.

    Non-keyword glue is limited to neutral grammar, not fabricated selling
    claims. Bank phrases must be present whole, unchanged and in declared order.
    """
    title=tidy(title)
    errors=[]; notices=[]
    if not TITLE_MIN<=len(title)<=TITLE_MAX:
        errors.append(f'完整标题实际 {len(title)} 字符；必须 {TITLE_MIN}–{TITLE_MAX}')
    if not title or re.search(r'[,;，；|\n\r.!?]',title):
        errors.append('标题只能以空格连接完整词组，不能有逗号或句子标点')
    if locale.startswith('en') and title!=title_case_en(title):
        errors.append('标题大小写未按一致的 Title Case')
    if any(b in title.casefold() for b in BAD_NOTES):
        errors.append('混入图片观察记录，而非词库商品标题语言')
    if not isinstance(tails,list) or len(tails)!=2 or any(not phrase(t) for t in tails):
        errors.append('没有两条完整的词库精准长尾')
        return errors,notices
    a,b=[phrase(t) for t in tails]
    opening=a+' '+b
    if not title.casefold().startswith(opening.casefold()+' '):
        errors.append('必须以两条已锁定词库长尾原词开头，中间一个空格')
        return errors,notices
    if len(opening)>75:
        errors.append('两条长尾未完整进入前75字符')
    if not used_attrs or not isinstance(used_attrs,list):
        errors.append('没有列明实际使用的原词库属性')
        return errors,notices
    if len(used_attrs)>18:
        errors.append('属性过多，疑似关键词清单')
    allowed_a=_bank_set(attrs); allowed_c=_bank_set(cores)
    core=phrase(ending_core)
    if normalized(core) not in allowed_c:
        errors.append('结尾核心商品词不在当前品类词根属性A列')
    if not core or not title.casefold().endswith(' '+core.casefold()):
        errors.append('完整标题末尾必须是指定词库核心商品词原词')
        return errors,notices
    front_roots=roots(opening,locale)
    used=set(front_roots); already=set(); masked=[False]*len(title)
    def mark(start,end):
        for j in range(start,end):masked[j]=True
    mark(0,len(opening))
    # A core keyword is allowed to overlap a generic category root in a
    # *longtail*, but never any bank attribute or a second core group.
    core_start=len(title)-len(core)
    mark(core_start,len(title))
    cursor=len(opening)
    root_category=CATEGORY_NOUNS.get(locale,CATEGORY_NOUNS['en_GB'])
    for n,item in enumerate(used_attrs,1):
        p=phrase(item);key=normalized(p)
        if key not in allowed_a:
            errors.append(f'属性{n}不是当前品类词库原词：{p}');continue
        if key in already:
            errors.append(f'属性{n}重复：{p}');continue
        already.add(key)
        if not p:
            errors.append(f'属性{n}为空');continue
        # Mask exact whole phrases in order: unsupported words cannot be hidden
        # inside an unverified JSON used_attributes list.
        match=re.search(r'(?<![A-Za-z])'+re.escape(p)+r'(?![A-Za-z])', title[cursor:core_start],re.I)
        if not match:
            errors.append(f'属性{n}没有完整按顺序出现在实际标题：{p}');continue
        start=cursor+match.start();end=cursor+match.end()
        mark(start,end);cursor=end
        rp=roots(p,locale)
        if not rp:
            errors.append(f'属性{n}缺少有效词根：{p}')
        if rp & used:
            errors.append(f'属性{n}重复前文有效词根：{p}')
        used.update(rp)
    core_roots=roots(core,locale)
    bad_core=(core_roots & used)-root_category
    if bad_core or (core_roots & used & (used-front_roots)):
        errors.append('结尾核心词与已用属性或独特长尾词根冲突：'+core)
    elif core_roots & front_roots:
        notices.append('最终品类核心词与长尾的通用类目名词重叠；未重复商品特色')
    # Any text not covered by actual bank phrases must be harmless connecting
    # grammar; arbitrary product claims are not justified by a source-bank ID.
    leftover=''.join(' ' if flag else ch for ch,flag in zip(title,masked))
    unknown=[x for x in re.findall(r"[A-Za-zÄÖÜäöüß]+(?:['’][A-Za-z]+)?",leftover)
             if x.casefold() not in GLUE]
    if unknown:
        errors.append('存在未由词库原词支持的描述：'+', '.join(unknown[:8]))
    # Neutral connectors must never be used as artificial padding to 180.
    grammar=[x.casefold() for x in re.findall(r'[A-Za-zÄÖÜäöüß]+',leftover)]
    if len(grammar)>12:
        errors.append('中性连接词过多，疑似为了凑字符而重复使用语法词')
    word_spans=list(re.finditer(r'[A-Za-zÄÖÜäöüß]+',leftover))
    if any(not any(masked[j] for j in range(a.end(),b.start()))
           for a,b in zip(word_spans,word_spans[1:])):
        errors.append('连续语法连接词导致英语不自然')
    if any(same_title(title,x) for x in (other_titles or []) if x):
        errors.append('与其他主体商品标题完全相同；不同主体必须有真实区别')
    elif any(too_similar(title,x) for x in (other_titles or []) if x):
        errors.append('与其他主体商品标题过度相似；缺乏独立商品特点')
    return list(dict.fromkeys(errors)),notices
