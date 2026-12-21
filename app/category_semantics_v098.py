"""Directional taxonomy for apparel keywords (not a licence to invent an item type).

Pyjamas are a kind of loungewear; the reverse is not established by a
loungewear-only photo.  Only *product terms* receive this allowance.  Sleeve,
occasion, packaging, fit, fabric and garment counts retain evidence checks.
"""
from __future__ import annotations
import re

PRODUCT_TYPES={
    'pyjamas': {'pyjamas','sleepwear','nightwear','loungewear','clothing'},
    'loungewear': {'loungewear','clothing'},
    'nightwear': {'nightwear','clothing'},
    'clothing': {'clothing'},
}


def keyword_family(text):
    term=str(text or '').casefold()
    if re.search(r"\b(?:pyjamas?|pajamas?|pjs?|pijamas?)\b",term): return 'pyjamas'
    if re.search(r"\b(?:lounge\s*wear|loungewear|lounge\s+sets?)\b",term): return 'loungewear'
    if re.search(r"\b(?:sleepwear|nightwear)\b",term): return 'nightwear'
    return None


def relation(actual,keyword):
    """True for exact or broader category, never for reverse implication."""
    actual=str(actual or '').casefold().strip()
    keyword=str(keyword or '').casefold().strip()
    return keyword in PRODUCT_TYPES.get(actual,{actual})


def category_match(actual,term):
    family=keyword_family(term)
    if family is None:return True  # no named product category to compare
    return relation(actual,family)


def duplicate_product_intent(a,b):
    """Broad and narrow labels do not count as two unique product features."""
    x,y=keyword_family(a),keyword_family(b)
    return bool(x and y and (relation(x,y) or relation(y,x)))
