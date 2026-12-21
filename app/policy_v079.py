"""v0.7.9 policies: audience inflection, bank-core category replacement,
source-traceable longtail variants and category-appropriate warmth words.

The transformation NEVER invents a keyword: the source tail and the substituted
product noun must each exist in the appropriate imported seller bank.
"""
from __future__ import annotations
import re
from .keywords import normalized
from .longtitle import tidy
from .policy_v077 import (strip_variant_markers, FIBRE, FLEECE,
                          is_material_forbidden)

AUDIENCE_REUSABLE = frozenset(('woman','man'))
# Warming style / seasonal words; fibre and electric heat claims are different.
WARMING_WORDS = frozenset(('warm','warmth','warming','winter','thermal','cosy',
                            'cozy','cold','weather','brushed','fleece','fleecy',
                            'sherpa','lining','lined','plush','pile'))
SAFETY_SPECIFIC = frozenset(('heated','electric','battery','waterproof',
                              'windproof','compression','quickdry'))
GENERIC_REPLACE = frozenset(('sweatshirt','sweatshirts','sweater','sweaters',
                             'jumper','jumpers','pullover','pullovers','top','tops',
                             'hoodie','hoodies'))

def sweatshirt_category(category):
    return any(x in str(category or '').casefold() for x in
               ('卫衣','sweatshirt','hooded sweatshirt','hoodie','hoodies'))

def warmth_allowed(term, category, visual=None):
    """Source-bank warming word can be used for sweatshirt styles.

    Do not turn warmth into claims about electric heating, fibre composition or
    an unseen fleece lining; the user's previous photo-evidence guard remains.
    """
    if not sweatshirt_category(category):return False
    words=set(re.findall(r'[a-z]+',str(term or '').casefold()))
    if not (words & WARMING_WORDS) or (words & (FIBRE | SAFETY_SPECIFIC)):
        return False
    if words & FLEECE or words & {'lining','lined'}:
        return not is_material_forbidden(term,visual)
    if 'thermal' in words:
        # Under the explicit sweatshirt warmth rule this is a generic winter
        # description, not a claim about fibre composition or a certification.
        return True
    return True

def category_replacements(original, core_rows, category, limit=4):
    """Generate replacement tails from exact bank core words and existing tail.

    Example: 'Loose Long Sleeve Casual Sweatshirt' -> '... Top'.  Preserve
    origin source and exact from/to metadata. No jacket/vest/raincoat swaps.
    """
    if not sweatshirt_category(category):return []
    valid={'sweatshirt','top','jumper','sweaters','hoodies'}
    cores=[]
    for row in core_rows or []:
        p=tidy(row.get('phrase',''))
        if normalized(p) in valid and p and p not in cores:cores.append(p)
    src=tidy(original.get('phrase',''))
    if not src or original.get('custom'):return []
    source_original=tidy(original.get('derived_from') or src)
    cleaned,_=strip_variant_markers(source_original)
    if normalized(cleaned)!=normalized(src):return []  # no unauditable chain
    options=[]
    tokens=re.findall(r'\b(?:sweatshirts?|sweaters?|jumpers?|pullovers?|tops?|hoodies?)\b',src,re.I)
    for token in tokens[:2]:
        if token.casefold() not in GENERIC_REPLACE:continue
        for dest in cores:
            if normalized(dest)==normalized(token):continue
            updated,n=re.subn(r'(?<![A-Za-z])'+re.escape(token)+r'(?![A-Za-z])',
                              dest,src,count=1,flags=re.I)
            if n!=1 or normalized(updated)==normalized(src):continue
            if len(updated)>74:continue
            candidate=dict(original,phrase=updated,
                derived_from=source_original,
                origin_kind='category_core_replaced_bank_longtail',
                category_source_phrase=src,
                category_replacement={'from':token,'to':dest},
                replacement_bank_core=dest,
                custom=False)
            options.append(candidate)
            if len(options)>=limit:return options
    return options

def audit_replaced_tail(row,original_bank,core_bank,category):
    """Independently reconstruct derived phrases to prevent forged synonyms."""
    if not isinstance(row,dict) or not row.get('category_replacement'):
        return False
    original=tidy(row.get('derived_from',''))
    refs={normalized(x.get('phrase','')):x for x in original_bank or []}
    source=refs.get(normalized(original))
    if not source or not (source.get('sources') or source.get('source')):
        return False
    # Source refs can't be substituted with a different workbook cell.
    def refs(o):
        val=o.get('sources') or o.get('source') or []
        return {val} if isinstance(val,str) else set(val)
    if refs(row) != refs(source):
        return False
    if not sweatshirt_category(category):return False
    cleaned,_=strip_variant_markers(original)
    if normalized(cleaned)!=normalized(row.get('category_source_phrase','')):
        return False
    replacement=row['category_replacement']
    if not isinstance(replacement,dict):return False
    old=tidy(replacement.get('from',''));new=tidy(replacement.get('to',''))
    if old.casefold() not in GENERIC_REPLACE or not new:return False
    core_map={normalized(x.get('phrase','')) for x in (core_bank or [])}
    if normalized(new) not in core_map:return False
    allowed={'sweatshirt','top','jumper','sweaters','hoodies'}
    if normalized(new) not in allowed:return False
    result,n=re.subn(r'(?<![A-Za-z])'+re.escape(old)+r'(?![A-Za-z])',new,
                     cleaned,count=1,flags=re.I)
    return n==1 and normalized(result)==normalized(row.get('phrase',''))
