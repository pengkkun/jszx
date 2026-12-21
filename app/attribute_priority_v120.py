"""Reusable generic-attribute ban and lining-specific grounded priority.

The user accepts either explicit fleece or clearly visible plush/fluffy INNER
lining as evidence for the commercial keyword Fleece Lined. This describes a
visual lining appearance, not independently certified fibre composition.
Thermal category alone and fluffy OUTER fabric are never sufficient.
"""
from __future__ import annotations
import re

OPAQUE_FILLER = re.compile(r"\bopaque\s+appearance\b",re.I)
GENERIC_VISUAL_FILLER = re.compile(r"\b(?:smooth\s+fabric\s+surface|smooth\s+textile\s+finish)\b",re.I)
FLEECE_CLAIM = re.compile(r"\bfleece[ -]?(?:lined|lining)\b",re.I)
UNQUALIFIED_FLEECE = re.compile(r"\bfleece\b",re.I)
UNCERTAIN_FLEECE = re.compile(r"(?i)\b(?:fleece[- ]?like|looks?\s+like\s+fleece|possibly\s+fleece|may\s+be\s+fleece|resembl(?:es?|ing)\s+fleece|not\s+(?:confirmed|verified)\s+(?:as\s+)?fleece)\b")
NEGATIVE_FLEECE = re.compile(r"(?i)\b(?:no|without|not|absent|none)\b.{0,28}\bfleece\b")

def fleece_lining_proof(facts=None,trusted=None):
    facts=facts or {};trusted=trusted or {}
    for field in ('verified_lining_material','verified_material'):
        val=str(trusted.get(field) or '').strip()
        if UNQUALIFIED_FLEECE.search(val) and not (UNCERTAIN_FLEECE.search(val) or NEGATIVE_FLEECE.search(val)):
            return ('可信字段:'+field,val)
    # Only actual photographed INNER garment material, not a product's outer
    # furry surface or a decorative/seller inset. Use verified model fields.
    from .winter_visual_signature_v103 import lining_on_actual_garment
    for field in ('inner_lining_visible','lining_visible'):
        item=facts.get(field) or {}
        if str(item.get('confidence') or '').lower() not in ('high','verified','documented'):
            continue
        value=str(item.get('value') or '');quote=str(item.get('evidence') or '')
        if not lining_on_actual_garment(value,quote):continue
        raw=value+' '+quote
        # A visually clear fluffy/plush inner lining is also an allowed
        # commercial "Fleece Lined" label under the user's v121 policy.
        # Still reject negative/uncertain observations and outer-only fluff.
        explicit=(UNQUALIFIED_FLEECE.search(raw) and not UNCERTAIN_FLEECE.search(raw))
        plush=re.search(r'(?i)\b(?:fluff(?:y)?|plush|fuzzy|pile|sherpa|fleecy)\b',raw)
        lining=re.search(r'(?i)\b(?:lining|lined|inside|inner|cuff|turned[ -]?out)\b',raw)
        if (explicit or plush) and lining and not NEGATIVE_FLEECE.search(raw) and not re.search(
                r'(?i)\b(?:no|not|without|absent|uncertain|unconfirmed|not visible|possibly|maybe)\b',value):
            return ('AI主图:'+field,quote or value)
    return None

def generic_title_errors(title):
    errors=[]
    if OPAQUE_FILLER.search(str(title or '')):
        errors.append('Opaque Appearance 属于禁用的泛化属性')
    if re.search(r'(?i)\b([a-z][a-z0-9]*)\s+\1\b',str(title or '')):
        errors.append('标题存在相邻重复单词，必须重新组合词槽')
    return errors
