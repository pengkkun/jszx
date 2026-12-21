"""Evidence-gated UK lower-body garment and use-scene compatibility.

Separated from full-bank lexical retrieval: garment type, sporting-looking
silhouette and use scenes are NOT one Boolean. Search words are never evidence.
"""
from __future__ import annotations
import re

SCENE_WORDS = re.compile(r'\b(?:yoga|gym|fitness|sport|sports|sportswear|athletic|activewear|workout|exercise|training|running|cycling|skiing|snowboarding|hiking|walking|outdoor|workwear|office|business)\b', re.I)
GENERAL_SPORT_STYLE = re.compile(r'\b(?:sport|sports|sportswear|athletic|activewear|workout|gym|fitness|exercise|training)\b', re.I)
SPECIFIC_SCENES = {
 'running': r'\brunning\b', 'cycling':r'\b(?:cycling|cycle|biking|bike)\b', 'skiing':r'\b(?:skiing|ski)\b',
 'snowboarding':r'\bsnowboard(?:ing)?\b', 'hiking':r'\bhiking\b',
 'walking':r'\bwalking\b', 'outdoor':r'\boutdoor\b',
 'office':r'\b(?:office|work|workwear|business)\b',
}


def _field(facts, *names):
    return ' '.join(str(facts.get(name, {}).get('value') or '').casefold() for name in names)


def appearance_flags(facts):
    garment=_field(facts,'garment_type','visual_type','leggings_vs_trousers','visual_signature')
    fit=_field(facts,'leg_shape','leg_fit','fit')
    waist=_field(facts,'waistband','closures')
    cuffs=_field(facts,'leg_cuffs','cuffs')
    nightwear=bool(re.search(r'\b(?:pyjamas?|pajamas?|pjs?|sleepwear|nightwear|lounge|loungewear)\b',garment))
    denim=bool(re.search(r'\b(?:jeans?|denim|denim[ -]?style)\b',garment+' '+_field(facts,'fabric_surface','surface_appearance')))
    snow=bool(re.search(r'\bsnow[ -]?(?:pants?|trousers?)\b',garment))
    tights=bool(re.search(r'\b(?:tights?|pantyhose|hosiery)\b',garment))
    flared=bool(re.search(r'\b(?:flared?|boot[ -]?cut|bell[ -]?bottom)\b',fit+' '+garment))
    # An AI comparison field may say 'not skin-tight hosiery leggings';
    # matching the final noun alone would misclassify relaxed lounge trousers.
    positive_legging=any(
        bool(re.search(r'\bleggings?\b',_field(facts,key))) and not
        bool(re.search(r'\b(?:not|no|without|rather than)\b.{0,45}\bleggings?\b',_field(facts,key)))
        for key in ('garment_type','visual_type','leggings_vs_trousers','visual_signature'))
    leggings=(positive_legging and not (nightwear or denim or snow or tights)) or (
        not (nightwear or denim or snow or tights) and
        bool(re.search(r'\b(?:tight[ -]?fitting|close[ -]?fitting|skinny|skin[ -]?tight|bodycon)\b',fit)) and
        not flared)
    # Sports-jogger silhouette must have corroboration of athletic construction,
    # rather than just elastic waist on a pair of pyjama trousers.
    jogger_named=bool(re.search(r'\b(?:joggers?|jogging[ -]?bottoms?|sweatpants?|sweat[ -]?pants|track[ -]?pants?|tracksuit[ -]?bottoms?)\b',garment))
    athletic_cut=not (nightwear or denim or snow or tights) and (
        jogger_named or (
            bool(re.search(r'\b(?:elastic|drawstring)\b',waist)) and
            bool(re.search(r'\b(?:cuffed|ribbed|gathered|tapered|elasticated[ -]?hem)\b',cuffs+' '+fit))
        ))
    return {'leggings':leggings,'jogger_named':jogger_named,'athletic_cut':athletic_cut,
            'nightwear':nightwear,'denim':denim,'snow':snow,'tights':tights,'flared':flared}


def verified_scenes(facts, trusted=None):
    """Only explicit verified visual activity, not an original title or keyword."""
    text=_field(facts,'sport_theme','activity_visible','scene_visible','occasion_visible')
    trusted=trusted or {}
    verified=str(trusted.get('verified_use_scene') or trusted.get('verified_activity') or '').casefold()
    return text+' '+verified


def scene_allowed(phrase, facts, trusted=None):
    """A yoga-pants *style name* can follow a visually identified legging silhouette.

    This does not prove stretch, compression, squat-proof performance, or actual
    sport suitability. Specific sports/office activities still need direct evidence.
    """
    p=str(phrase or '').casefold()
    flags=appearance_flags(facts)
    verified=verified_scenes(facts,trusted)
    if re.search(r'\byoga\b',p):
        if not (flags['leggings'] or re.search(r'\byoga\b',verified)):
            return False
    if GENERAL_SPORT_STYLE.search(p):
        if not (flags['leggings'] or flags['athletic_cut'] or GENERAL_SPORT_STYLE.search(verified)):
            return False
    for key,regex in SPECIFIC_SCENES.items():
        if re.search(regex,p) and not re.search(regex,verified):return False
    return True


def garment_alias_allowed(phrase,facts):
    """Do not conflate hosiery, sleepwear, denim and sport bottoms as synonyms."""
    p=str(phrase or '').casefold()
    f=appearance_flags(facts)
    if re.search(r'\b(?:tight|tights?|pantyhose|hosiery)\b',p):
        # 'Tight' is neither a safe substitute for leggings nor a standalone core.
        if re.search(r'\btight\b',p):return False
        if not f['tights']:return False
    if re.search(r'\b(?:joggers?|jogging[ -]?bottoms?|sweat[ -]?pants|sweatpants?|track[ -]?pants?|tracksuit[ -]?bottoms?)\b',p):
        if not (f['athletic_cut'] or f['jogger_named']):return False
    if re.search(r'\b(?:underlayer|base[ -]?layer)\b',p):
        if not f['leggings']:return False
    if re.search(r'\b(?:yoga|sport|sports|sportswear|gym|fitness|workout|activewear)\b',p):
        if not scene_allowed(phrase,facts):return False
    return scene_allowed(phrase,facts)
