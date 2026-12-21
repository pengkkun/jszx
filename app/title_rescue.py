"""Practical rescue path for constrained Amazon titles.

Unlike the slot assembler, this mode does not demand N independent product nouns.
Every proposed title is still measured and audited before approval/export.
An unavoidable repeated category noun is reported as a review exception; unique
product features may NEVER be duplicated to manufacture length.
"""
import re
from .longtitle import tidy, merge, TITLE_MIN, TITLE_MAX, MOBILE_WINDOW
from .keywords import normalized
from .locales import roots
from .longtitle import repeated_extension_roots

CATEGORY_NOUNS = {
    'en_GB': {'sweatshirt','pullover','top','hoodie','sweater','jumper','shirt','dress','coat','jacket','trouser','pant','legging','wear','pyjama','nightdress','knitwear'},
    'en_US': {'sweatshirt','pullover','top','hoodie','sweater','jumper','shirt','dress','coat','jacket','pant','legging','wear','pajama','nightgown','knitwear'},
    'de_DE': {'pullover','strickpullover','oberteil','sweatshirt','strickjacke','kleid','hose','leggings','shirt','jacke'},
}


def source_keywords(phrases):
    return [tidy(x.get('phrase') if isinstance(x,dict) else x)
            for x in phrases or [] if tidy(x.get('phrase') if isinstance(x,dict) else x)]


def audit_rescue(title, mobile, extension, assigned, locale='en_GB'):
    errors=[];tips=[]
    title=tidy(title);mobile=tidy(mobile);extension=tidy(extension)
    if title != merge(mobile,extension): errors.append('完整标题与前段/后段不一致')
    if not TITLE_MIN<=len(title)<=TITLE_MAX:
        errors.append(f'大标题 {len(title)} 字符，必须 {TITLE_MIN}–{TITLE_MAX}（含空格）')
    if len(mobile)>MOBILE_WINDOW:errors.append('前段超过 75 字符')
    window=title[:MOBILE_WINDOW]
    tails=assigned.get('title_longtails') or []
    if len(tails)!=2:errors.append('缺少双精准长尾')
    for idx,kw in enumerate(tails[:2],1):
        p=tidy(kw.get('phrase') if isinstance(kw,dict) else kw)
        if not p or normalized(p) not in normalized(window):
            errors.append(f'精准长尾 {idx} 未完整处于前 75 字符')
    hero=tidy(assigned.get('hero_feature'))
    if hero and not (roots(hero,locale)&roots(window,locale)):
        errors.append('移动端前 75 字符没有体现主要商品卖点')
    if re.search(r'\b(?:women|womens|woman|ladies|lady|men|mens)\s+(?:women|womens|woman|ladies|lady|men|mens)\b',title,re.I):
        errors.append('相邻人群词重复')
    ending=tidy(assigned.get('ending_keyword'))
    valid=source_keywords(assigned.get('source_keywords'))
    if not ending or normalized(ending) not in {normalized(x) for x in valid}:
        errors.append('结尾核心词没有真实词库来源')
    elif not title.casefold().endswith(ending.casefold()):
        errors.append('标题必须以所选词库核心词结尾')
    front_roots=roots(mobile,locale)
    back_roots=roots(extension,locale)
    repeated=front_roots&back_roots
    protected=CATEGORY_NOUNS.get(locale,CATEGORY_NOUNS['en_GB'])
    serious=repeated-protected
    if serious:
        errors.append('前后复用重要属性/长尾词根：'+', '.join(sorted(serious)))
    in_extension=repeated_extension_roots(extension,locale)
    if in_extension:
        errors.append('后段内部重复有效词根：'+', '.join(sorted(in_extension)))
    tolerated=repeated&protected
    if tolerated:
        # Never hide this exception; a model may not keep a garment noun unique
        # when both chosen longtails already exhaust that product class.
        tips.append('商品类目词根无法完全避免复用，建议人工确认：'+', '.join(sorted(tolerated)))
    # Do not allow the core phrase to be duplicated verbatim; a core root
    # recurrence is the only narrowly tolerated exception above.
    if ending and normalized(mobile).endswith(normalized(ending)):
        errors.append('结尾核心词不得与前段完整关键词原样重复')
    return ['错误：'+x for x in dict.fromkeys(errors)]+['提醒：'+x for x in dict.fromkeys(tips)]
