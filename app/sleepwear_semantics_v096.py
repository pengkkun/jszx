"""v0.9.6: accountable semantic budgets, source-preserving duplicate removal.

Do not treat different spellings of women / pyjamas / loungewear as fresh
product facts.  Deletion-only aliases retain original phrase + sources.
"""
from __future__ import annotations
import re
from collections import Counter

_AUDIENCE=re.compile(r"\b(?:womens|women's|women|woman|ladies|lady)\b",re.I)
_PYJAMA=re.compile(r"\b(?:pyjamas?|pajamas?|pijamas?|pjs?|pj's)\b",re.I)
_LOUNGE=re.compile(r"\b(?:loungewear|lounge\s*wear|lounge\s+sets?)\b",re.I)
_NIGHT=re.compile(r"\b(?:nightwear|sleepwear)\b",re.I)
_SET=re.compile(r"\b(?:set|sets)\b",re.I)
_TWO=re.compile(r"\b(?:two|2)[- ]?piece\b",re.I)


def counts(text):
    text=str(text or '')
    return {'audience':len(_AUDIENCE.findall(text)),
            'pyjamas':len(_PYJAMA.findall(text)),
            'loungewear':len(_LOUNGE.findall(text)),
            'nightwear':len(_NIGHT.findall(text)),
            'set':len(_SET.findall(text)),
            'two_piece':len(_TWO.findall(text))}


def category_family(text):
    """Collapse near-synonym core keywords into ONE title slot intent."""
    text=str(text or '')
    if _PYJAMA.search(text):return 'pyjamas'
    if _LOUNGE.search(text):return 'loungewear'
    if _NIGHT.search(text):return 'nightwear'
    return 'other:'+re.sub(r'\W+','',text.casefold())



def core_intent(text):
    """Preserve genuinely different, independently occupied product-search intents.

    The caller must already have admitted the term on product evidence. Do not
    count audience, spelling, generic warmth or 'set' alone as a new intent.
    """
    from .longtail_rank_v093 import _features
    base=category_family(text)
    features=_features(text)-{'print','trousers','two piece'}
    return base+(':'+','.join(sorted(features)) if features else '')

def audience_reduced(phrase):
    """Delete redundant gender words, retaining original word order and evidence."""
    text=str(phrase or '').strip()
    text=re.sub(r"\bfor\s+(?:womens|women's|women|woman|ladies|lady)\b",'',text,flags=re.I)
    text=_AUDIENCE.sub('',text)
    text=re.sub(r'\s+',' ',text).strip(' ,;-')
    return text


def distinctive_tail_reduced(phrase):
    """Delete redundant product/gender words only when a meaningful fragment survives."""
    t=audience_reduced(phrase)
    t=_PYJAMA.sub('',t)
    t=re.sub(r'\bfor\s+(?=\b(?:with|2|two|long|short|button|floral|cuffed|striped))','',t,flags=re.I)
    t=re.sub(r'\s+',' ',t).strip(' ,;-')
    terms=re.findall(r'[a-z]+',t.casefold())
    meaningful=[x for x in terms if x not in ('for','and','with','the','a','an','set','sets','uk')]
    return t if len(meaningful)>=2 else ''


def title_repetition_issues(title):
    c=counts(title); problems=[]
    if c['audience']>1:problems.append(f'受众词 Women/Womens/Ladies 同义重复 {c["audience"]} 次（最多1次）')
    if c['pyjamas']>2:problems.append(f'睡衣商品词 Pyjamas/Pajamas/Pjs 同义重复 {c["pyjamas"]} 次（最多2次）')
    if c['loungewear']>1:problems.append('Loungewear/Lounge Wear 同义重复')
    if c['nightwear']>1:problems.append('Sleepwear/Nightwear 同义重复')
    if c['set']>2:problems.append('Set/Sets 反复堆砌')
    if c['two_piece']>1:problems.append('Two Piece/2 Piece 同义重复')
    return problems


def sourced_aliases(bank):
    """Generate deletion-only aliases. Never invent a new feature or a source."""
    from .keywords import normalized
    result=list(bank);known={(r.get('role'),normalized(r.get('phrase',''))) for r in result}
    for row in list(bank):
        role=row.get('role');source=str(row.get('phrase',''))
        if role not in ('core','longtail') or not source or row.get('audience_derivation_v132'):continue
        variants=[audience_reduced(source)]
        if role=='longtail':variants.append(distinctive_tail_reduced(source))
        for candidate in variants:
            if not candidate or normalized(candidate)==normalized(source):continue
            key=(role,normalized(candidate))
            if key in known:continue
            # Do not produce incomplete category-only fragments like 'For UK'.
            if not re.search('[a-z]{3,}',candidate,re.I):continue
            known.add(key)
            result.append({**row,'phrase':candidate,'derived_from':source,
                           'origin_kind':'v096_audience_or_category_dedup',
                           'alias_operations':'delete redundant audience/category only',
                           'sources':row.get('sources') or row.get('source') or []})
    return result


def two_piece_verified(vision):
    """Only high-confidence, photo-derived fields; never use old title as proof."""
    v=(vision or {}).get('piece_count') or {}
    if not isinstance(v,dict):return False
    from .title_policy_v133 import positive_text
    value=positive_text(v.get('value',''))
    if re.search(r'\b(?:two|2)\s*(?:pieces?|garments?|items?)\b',value):return True
    if ('top' in value and any(w in value for w in ('bottom','trousers','pants','shorts'))):return True
    v=(vision or {}).get('visible_garments') or {}
    value=positive_text(v.get('value','')) if isinstance(v,dict) else ''
    return 'top' in value and any(w in value for w in ('bottom','trousers','pants','shorts'))


def is_two_piece_term(phrase):
    return bool(_TWO.search(phrase))


def full_set_core(phrase):
    """Do not use an isolated trouser/top label as a full-set product core."""
    f=category_family(phrase)
    if f.startswith('other:'):return False
    text=str(phrase or '').casefold()
    components=re.search(r'\b(?:tops?|bottoms?|pants?|trousers?|shorts?)\b',text)
    return not components or bool(re.search(r'\b(?:sets?|2[- ]?pieces?|two[- ]?pieces?)\b',text))
