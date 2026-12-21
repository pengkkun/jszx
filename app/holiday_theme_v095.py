"""Holiday-title hints corroborated by high-confidence image observations.

The original seller title guides *what to look for* but is never evidence by
itself.  Do not attach holiday names to ordinary colours/heart/animal patterns
without explicit observed motifs or a verified holiday-theme classification.
"""
from __future__ import annotations
import re

HOLIDAYS={
 'christmas':(r'\b(?:christmas|xmas|x-mas)\b',r'\b(?:christmas|xmas|santa(?: claus)?|reindeer|christmas tree|snowman|elf|elves)\b'),
 'halloween':(r'\bhalloween\b',r'\b(?:halloween|jack[- ]?o[- ]?lantern|pumpkin|witch|spooky ghost)\b'),
 'easter':(r'\beaster\b',r'\b(?:easter|easter egg|easter bunny)\b'),
 'valentines':(r'\b(?:valentine(?:s|\x27s)?(?: day)?|valentines)\b',r'\b(?:valentine(?:s|\x27s)?(?: day)?|valentines)\b'),
 'thanksgiving':(r'\bthanksgiving\b',r'\b(?:thanksgiving|thanksgiving turkey)\b'),
 'new_year':(r'\b(?:new year|new years|new year\x27s)\b',r'\b(?:new year|new years|happy new year)\b'),
 'st_patricks':(r'\b(?:st\.? patrick\x27?s(?: day)?|saint patrick)\b',r'\b(?:st\.? patrick\x27?s(?: day)?|saint patrick|shamrock)\b'),
}
NEGATED=re.compile(r'\b(?:no|not|without|uncertain|unknown|unclear|possibly|maybe|non[- ]?christmas)\b',re.I)


def holidays_in(text):
    s=str(text or '')
    return {key for key,(pattern,_) in HOLIDAYS.items() if re.search(pattern,s,re.I)}


def observed_holidays(vision):
    """vision must already be _evidence()-filtered to high confidence entries."""
    out=set(); details={}
    for field in ('theme','holiday','festival','pattern','print','motif'):
        v=(vision or {}).get(field) or {}
        if not isinstance(v,dict):continue
        observation=str(v.get('value') or '').strip()
        if not observation or NEGATED.search(observation):continue
        for key,(title_pattern,visual_pattern) in HOLIDAYS.items():
            # holiday word in a high-confidence theme observation is sufficient;
            # a specific motif in a confirmed pattern is useful corroboration.
            explicit=bool(re.search(title_pattern,observation,re.I))
            motif=bool(re.search(visual_pattern,observation,re.I))
            if explicit or (field in ('pattern','print','motif') and motif):
                out.add(key);details.setdefault(key,[]).append({'field':field,'visual':observation,'explicit':explicit})
    return out,details


def holiday_signal(vision,original_titles=()):
    originals=[str(x or '') for x in (original_titles or ()) if str(x or '').strip()]
    seller_hints=set().union(*(holidays_in(x) for x in originals)) if originals else set()
    visual,details=observed_holidays(vision)
    # A holiday supported by both sources is an especially strong SEO match.
    # A high-confidence explicit visual holiday motif can also independently
    # support it when a seller used a vague original title.
    prioritised=sorted(visual, key=lambda s:(s not in seller_hints,s))
    return {'verified':prioritised,'seller_hints':sorted(seller_hints),
            'corroborated':sorted(visual&seller_hints),'image_details':details,
            'original_title_is_evidence':False}


def holiday_of_phrase(phrase):
    return holidays_in(phrase)
