"""v0.8.5: shared pre-planning truth gate and deterministic whole-bank tail recall.

Only evidence-based source phrases are candidates. All rules are reapplied by
the final independent title validator. No model/API call is required.
"""
from __future__ import annotations
import re
from .longtitle import tidy
from .keywords import normalized
from .policy_v081 import evidence_conflict, verified_text, WRONG_SWEATSHIRT_NOUNS
from .policy_v080 import violating_brands
from .policy_v077 import is_material_forbidden

_CATEGORY_TOKENS=re.compile(r"\b(?:sweatshirts?|sweaters?|jumpers?|pullovers?|tops?|shirts?|hoodies?|clothing)\b",re.I)
_CONSTRUCTION=re.compile(r"\b(?:half\s*zip|quarter\s*zip|1/2\s*zip|zip\s*neck|funnel\s*neck|mock\s*neck|stand\s*collar|kangaroo\s*pocket|front\s*pocket|ribbed|long\s*sleeve|loose\s*fit|oversized)\b",re.I)
_SPORT=re.compile(r"\b(?:gym|workout|fitness|running|training|sports?)\b",re.I)
_OTHER_GARMENTS=re.compile(r'\b(?:blazers?|gilets?|parkas?|anoraks?|bodysuits?|shackets?|waistcoats?|nightgowns?|tank\s*tops?|camisoles?|rompers?|playsuits?|bathrobes?|nightwear|costumes?)\b',re.I)
_WRONG_SHIRT=re.compile(r'\b(?:t\s*-?\s*shirts?|tee\s*-?\s*shirts?|shirts?)\b',re.I)
_MIXED=re.compile(r"\b(?:shirts?\s+(?:fall|autumn|spring|winter)\s+tops?|shirts?\s+(?:casual\s+)?(?:sweaters?|jumpers?)|(?:sweaters?|jumpers?)\s+shirts?)\b",re.I)

def tail_issues(phrase, evidence, product=None):
    """One authoritative truth check for primary and supporting tails."""
    p=tidy(phrase)
    if not p:return ['empty_tail']
    e=dict(evidence or {})
    if not e.get('product_type') and product:
        e['product_type']=product.get('selected_keyword_category') or product.get('category','')
    problems=[]
    if violating_brands(p):problems.append('blocked_brand')
    if WRONG_SWEATSHIRT_NOUNS.search(p) or _WRONG_SHIRT.search(p) or _OTHER_GARMENTS.search(p):problems.append('wrong_garment_class')
    if evidence_conflict(p,e,'longtail'):problems.append('photo_or_category_conflict')
    if is_material_forbidden(p,e.get('verified_visual_observations'),e.get('product_type','')):
        problems.append('unsupported_material_or_lining')
    if _MIXED.search(p):problems.append('mixed_category_keyword_stuffing')
    if len(_CATEGORY_TOKENS.findall(p))>=3:problems.append('excessive_garment_nouns')
    facts=normalized(verified_text(e))
    if re.search(r'\b(?:crew|round)\s*-?\s*neck\b',p,re.I) and re.search(
            r'\b(?:stand\s*-?\s*up|stand\s+collar|funnel\s+collar|funnel\s+neck|high\s+collar|mock\s+neck|half\s*-?\s*zip)\b',facts):
        problems.append('crew_neck_contradicts_stand_zip_collar')
    # Ordinary half-zip stand-collar sweatshirts are NOT hoodies. A keyword
    # bank's hoodie phrase needs positive main-photo evidence of a hood, not
    # merely absence of the words 'no hood'.
    has_hood=bool(re.search(r'\b(?:attached hood|hooded|with a hood|hoodie)\b',facts))
    no_hood=bool(re.search(r'\b(?:no|without|non)\s+(?:a\s+)?hood\b',facts))
    if re.search(r'\b(?:hoodies?|hoody|hooded)\b',p,re.I) and (not has_hood or no_hood):
        problems.append('hood_not_observed')
    # A roll-neck/turtleneck has a different construction from a short-zip
    # upright collar; do not borrow this term just because the neckline is high.
    if re.search(r'\bturtle\s*-?\s*neck\b',p,re.I) and not re.search(
            r'\b(?:turtle\s*-?\s*neck|roll\s*-?\s*neck|folded over neck)\b',facts):
        problems.append('turtleneck_not_observed')
    if re.search(r'\blayered\b',p,re.I) and not re.search(r'\blayered\b',facts):
        problems.append('layering_not_observed')
    half_zip=bool(re.search(r'\b(?:half|quarter|short)\s*(?:-\s*)?zip\b',facts))
    if half_zip and re.search(r'\b(?:full\s*(?:-\s*)?zip|zip\s*through)\b',p,re.I):
        problems.append('full_zip_contradicts_half_zip')
    if _SPORT.search(p) and not _SPORT.search(facts):problems.append('unsupported_sports_scenario')
    if re.search(r'\b(?:for\s+uk|uk\s+(?:casual|women))\b',p,re.I):
        problems.append('unnatural_uk_phrase')
    return list(dict.fromkeys(problems))

def rank_bank_tails(rows,evidence,product=None,limit=40):
    """Search EVERY source row once, rank by actual observed construction."""
    facts=normalized(verified_text(evidence or {}))
    detected=set()
    for pattern,word in [
       (r'(?:half|quarter|1/2)\s*zip|short\s*zip','zip'),
       (r'collar|funnel|stand\s*neck|mock\s*neck','neck'),
       (r'kangaroo\s*pocket|front\s*pocket','pocket'),
       (r'ribbed\s*cuff','cuff'),
       (r'long\s*sleeve','sleeve'),
       (r'oversized|loose|relaxed','loose')
    ]:
        if re.search(pattern,facts):detected.add(word)
    scored=[];seen=set();rejected={}
    for row in rows or []:
        p=tidy(row.get('phrase',''))
        key=normalized(p)
        if not p or key in seen or len(p)>65:continue
        seen.add(key)
        problems=tail_issues(p,evidence,product)
        if problems:
            for reason in problems:rejected[reason]=rejected.get(reason,0)+1
            continue
        phrase=key
        score=0
        for word in detected:
            regex={'zip':r'\b(?:zip|zipper|zipped)\b',
                   'neck':r'\b(?:neck|collar)\b',
                   'pocket':r'\bpocket\b',
                   'cuff':r'\bcuff\b',
                   'sleeve':r'\bsleeve',
                   'loose':r'\b(?:loose|oversized|relaxed)\b'}[word]
            if re.search(regex,phrase):score+=5
        if _CONSTRUCTION.search(p):score+=2
        if len(p.split())>=3:score+=1
        score-=max(0,len(p.split())-8)*2
        if len(_CATEGORY_TOKENS.findall(p))>=2:score-=4
        if len(p)<12:score-=2
        scored.append((score,-len(p),p.casefold(),row))
    scored.sort(key=lambda x:(-x[0],-x[1],x[2]))
    return [x[3] for x in scored[:limit]],{'scanned':len(seen),
            'compatible':len(scored),'rejections':rejected,
            'shortlisted':min(limit,len(scored))}

# These broad words do not describe a photographed construction when standing
# alone. They were responsible for task 38's keyword list-like sentences.
_BARE_CATEGORY={'pullover','top','sweatshirt','sweater','sweaters','jumper','jumpers','clothing','shirt'}
_BARE_FRAGMENTS={'long','ribbed','knitted','collar','pockets','zipper','short','regular fit'}
_UNSUPPORTED_SCENES={'work','travel','outdoor','gym','running','office','school','holiday','beach'}


def attribute_issues(phrase,evidence):
    """Stable admission policy used for planning and final export on v085."""
    p=normalized(phrase)
    issues=[]
    if p in _BARE_CATEGORY:issues.append('category_noun_not_a_feature')
    if p in _BARE_FRAGMENTS:issues.append('isolated_keyword_fragment')
    if p in _UNSUPPORTED_SCENES:
        # A main photograph or trusted field must positively establish a
        # specific scenario; a historic ERP title is not trusted evidence.
        observed=normalized(verified_text(evidence or {}))
        if not re.search(r'\b'+re.escape(p)+r'\b',observed):
            issues.append('scene_not_observed')
    if p in {'regular fit','slim fit'} and re.search(r'\b(?:loose|oversized|relaxed)\b',
            normalized(verified_text(evidence or {}))):
        issues.append('fit_contradicts_observed_loose_shape')
    if evidence_conflict(phrase,evidence,'attribute'):
        issues.append('photo_or_category_conflict')
    if violating_brands(phrase):issues.append('blocked_brand')
    return issues


def image_attribute_expansions(evidence):
    """Source-quotable longer features, never invented keywords or new claims.

    The returned phrases are *proposals*. The regular vision evidence gate
    independently checks every proposal before it enters the title pool.
    """
    observations=(evidence or {}).get('verified_visual_observations') or {}
    patterns=[
        (r'(?:half\s*-?\s*zip|quarter\s*-?\s*zip).*(?:collar|neck)',
         'Half Zip Stand Collar'),
        (r'(?:funnel|stand).*(?:collar|neck).*(?:half\s*-?\s*zip)',
         'Half Zip Funnel Collar'),
        (r'(?:front\s+)?kangaroo\s+pocket.*side\s+openings',
         'Front Kangaroo Pocket With Side Openings'),
        (r'raglan\s+sleeves?.*ribbed\s+cuffs',
         'Raglan Sleeves With Ribbed Cuffs'),
        (r'long\s+raglan\s+sleeves?',
         'Long Raglan Sleeves'),
        (r'ribbed\s+(?:straight\s+)?hem\s+band',
         'Ribbed Straight Hem Band'),
        (r'large\s+front\s+kangaroo\s+pocket',
         'Large Front Kangaroo Pocket'),
        (r'loose\s+relaxed\s+fit',
         'Loose Relaxed Fit'),
        (r'solid\s+plain\s+surface',
         'Solid Plain Surface'),
        (r'oversized\s+relaxed\s+pullover\s+silhouette',
         'Oversized Relaxed Silhouette'),
        (r'long\s+sleeve\s+with\s+ribbed\s+cuffs',
         'Long Sleeve With Ribbed Cuffs'),
        (r'high\s+stand\s+collar.*metal\s+half\s*-?\s*zip',
         'Metal Half Zip Stand Collar'),
    ]
    # Linked visible sleeve and hem observations can safely describe two
    # different real features in one natural property phrase.
    sleeves=' '.join(str(value) for key,value in observations.items() if 'sleeve' in str(key).casefold())
    hem=' '.join(str(value) for key,value in observations.items() if 'hem' in str(key).casefold())
    combined=[]
    if re.search(r'long.*sleeves?.*ribbed\s+cuffs',sleeves,re.I) and re.search(r'ribbed.*hem',hem,re.I):
        m=re.search(r'long.*sleeves?.*ribbed\s+cuffs',sleeves,re.I)
        combined.append({'phrase':'Long Sleeves With Ribbed Cuffs And Hem',
                         'evidence_quote':tidy(m.group(0)),'priority':2,
                         'origin_kind':'v085_cross_field_photo_description'})
    out=[];seen=set()
    for field,value in observations.items():
        if not isinstance(value,str):continue
        # If a field contains a negative observation, only its exact
        # positive fragment may support a new phrase; never cite the negative.
        negative=bool(re.search(r'\b(?:no|not|unclear|uncertain|unverified|unknown|cannot)\b',value,re.I))
        for pattern,phrase in patterns:
            m=re.search(pattern,value,re.I)
            if not m:continue
            if negative and re.search(r'\b(?:no|not|without|uncertain|unknown)\b',m.group(0),re.I):continue
            key=normalized(phrase)
            if key not in seen:
                # A field such as 'solid plain surface with no print' has
                # useful positive evidence followed by a negative observation.
                # Quote only the precise positive substring; never a fake line.
                quote=tidy(m.group(0)) if re.search(r'\b(?:no|not|without)\b',value,re.I) else tidy(value)
                out.append({'phrase':phrase,'evidence_quote':quote,
                            'priority':2,'origin_kind':'v085_local_vision_phrase'})
                seen.add(key)
    for entry in combined:
        if normalized(entry['phrase']) not in seen:
            out.append(entry);seen.add(normalized(entry['phrase']))
    return out
