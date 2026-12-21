"""Unified provenance-bearing attribute extraction, plus UK outerwear observation rules.

A verified feature can be voiced using a literal fragment of any uploaded
attribute/longtail/hot/traffic term. The whole title still has exclusive use
of each feature, and the same cell fragment may not be counted twice.
"""
from __future__ import annotations
import re
from collections import Counter
from .outerwear_policy_v123 import supported_features,claim_features,term_compatible

PATTERNS=(
 ('hood',r'\b(?:with[ -]?hood|hooded)\b'),
 ('closure_zip',r'\b(?:full[ -]?zip|zip[ -]?up|front[ -]?zip)\b'),
 ('closure_button',r'\b(?:button[ -]?front|button[ -]?fastening|buttoned)\b'),
 ('closure_open',r'\bopen[ -]?front\b'),
 ('pockets',r'\b(?:with[ -]?pockets?|side[ -]?pockets?|zip[ -]?pockets?|pockets?)\b'),
 ('sleeve',r'\b(?:long[ -]?sleeve|sleeveless)\b'),
 ('length_cropped',r'\b(?:cropped|short[ -]?length)\b'),
 ('length_long',r'\b(?:longline|long[ -]?length)\b'),
 ('collar',r'\b(?:stand[ -]?collar|lapel[ -]?collar|turn[ -]?down[ -]?collar|notched[ -]?lapel|shirt[ -]?collar|folded[ -]?collar)\b'),
 ('fit_oversized',r'\b(?:oversized[ -]?fit|oversized|relaxed[ -]?fit|loose[ -]?fit)\b'),
 ('fit_slim',r'\b(?:slim[ -]?fit|slim[ -]?fitting|regular[ -]?fit|fitted)\b'),
 ('quilted',r'\bquilted\b'),
 ('padded',r'\b(?:padded|puffer)\b'),
 ('fleece_surface',r'\b(?:teddy[ -]?fleece|fluffy|sherpa|plush|fleece)\b'),
 ('knit_texture',r'\b(?:ribbed[ -]?knit|chunky[ -]?knit|knitted|knitwear|knit[ -]?texture|knit)\b'),
 ('lining',r'\b(?:fleece[ -]?lined|fleece[ -]?lining|fluffy[ -]?lining)\b'),
 ('pattern_christmas',r'\b(?:christmas|xmas|festive|reindeer|snowflake)\b'),
 ('pattern_checked',r'\b(?:checked|plaid|tartan|gingham)\b'),
 ('pattern_floral',r'\b(?:floral[ -]?print|floral)\b'),
 ('pattern_plain',r'\b(?:plain[ -]?colou?r|solid[ -]?colou?r)\b'),
 ('season_winter',r'\b(?:winter|autumn[ -]?winter)\b'),
 ('hem_band',r'\b(?:elastic(?:ated|ized)?[ -]?hem|ribbed[ -]?hem|hem[ -]?band)\b'),
 ('cuff_detail',r'\b(?:elastic(?:ated|ized)?[ -]?cuffs?|ribbed[ -]?cuffs?)\b'),
 ('length_hip',r'\bhip[ -]?length\b'),
 ('length_thigh',r'\b(?:mid[ -]?length|mid[ -]?thigh|upper[ -]?thigh)\b'),
 ('curly_pile',r'\b(?:curly[ -]?pile|looped[ -]?pile)\b'),
 ('raised_pile',r'\b(?:raised[ -]?(?:textured[ -]?)?pile|textured[ -]?pile|pile[ -]?like[ -]?surface)\b'),
 ('hoodless',r'\b(?:no[ -]?hood|hoodless|without[ -]?hood)\b'),
 ('double_breasted',r'\bdouble[ -]?breasted\b'),
 ('buttoned_cuffs',r'\b(?:buttoned[ -]?cuffs?|button[ -]?cuffs?)\b'),
 ('contrast_trim',r'\b(?:contrast[ -]?trim|contrasting[ -]?trim|shearling[ -]?trim)\b'),
 ('visible_stitching',r'\b(?:visible[ -]?stitching|stitched[ -]?seams?)\b'),
 ('denim_twill',r'\b(?:denim[ -]?twill|twill[ -]?texture)\b'),
 ('scene_outdoor',r'\b(?:casual|outdoor|walking|hiking|cycling|running|everyday|travel|workout)\b'),
)
COMPILED=[(feat,re.compile(pattern,re.I)) for feat,pattern in PATTERNS]
VISUAL_ALIASES={
 'hood':'Hooded','closure_zip':'Full Zip','closure_button':'Button Front',
 'closure_open':'Open Front','pockets':'With Pockets','sleeve':'Long Sleeve',
 'length_cropped':'Cropped','length_long':'Longline','collar':'Stand Collar',
 'fit_oversized':'Relaxed Fit','fit_slim':'Slim Fit','quilted':'Quilted',
 'padded':'Padded','fleece_surface':'Fluffy','knit_texture':'Visible Knit Texture','lining':'Fleece Lined',
 'pattern_christmas':'Christmas Graphic','pattern_checked':'Checked',
 'pattern_floral':'Floral Print','pattern_plain':'Solid Colour',
 'season_winter':'Winter','scene_outdoor':'Casual',
 'hem_band':'Elastic Hem','cuff_detail':'Elastic Cuffs',
 'length_hip':'Hip Length','length_thigh':'Mid Thigh Length',
 'curly_pile':'Curly Pile Texture','raised_pile':'Raised Pile Texture','hoodless':'No Hood',
 'double_breasted':'Double Breasted',
 'buttoned_cuffs':'Buttoned Cuffs','contrast_trim':'Contrast Trim',
 'visible_stitching':'Visible Stitching','denim_twill':'Denim Twill Texture'}

# Longer lexical alternatives are deterministic rewrites of a *verified*
# feature, not new claims. Lowest priority, selected only when the original
# Excel attributes cannot fill a standard cycle at the required length.
VISUAL_EXPANDED_ALIASES={
 'closure_zip':('Full Front Zip Fastening',),
 'pockets':('Visible Side Pockets',),
 'sleeve':('Sleeveless Design',),
 'collar':('Stand Up Collar',),
 'fleece_surface':('Soft Fleece Outer Texture',),
 'hem_band':('Elasticated Hem Band',),
 'length_hip':('Hip Length Cut',),
 'length_thigh':('Mid Thigh Coat Length',),
 'curly_pile':('Textured Curly Pile Surface',),
 'raised_pile':('Visible Raised Pile Surface',),
 'scene_outdoor':('Casual Everyday Style',),
}



def _norm(text):return ' '.join(re.findall(r'[a-z0-9]+',str(text).casefold()))


def _evidence_for(feature,facts,subtype):
    if feature=='scene_outdoor':
        from .outerwear_policy_v123 import everyday_style_compatible
        if everyday_style_compatible(facts,subtype) and not re.search(r'(?i)casual|outdoor|everyday|walking|travel',str(facts.get('outerwear_style',{}).get('value',''))+' '+str(facts.get('scene',{}).get('value',''))):
            return '款式适配:garment_type', '普通日常休闲款式适配；非实拍场景或运动性能证明：'+str(facts.get('garment_type',{}).get('value',''))
    mapping={
     'hood':('hood',),'closure_zip':('closure',),'closure_button':('closure',),
     'closure_open':('closure',),'pockets':('pockets','construction'),'sleeve':('sleeves',),
     'length_cropped':('length',),'length_long':('length',),'collar':('collar',),
     'fit_oversized':('fit',),'fit_slim':('fit',),'quilted':('quilting',),
     'padded':('padding',),'fleece_surface':('surface','fabric_appearance','texture'),
     'knit_texture':('surface','fabric_appearance','texture'),
     'lining':('inner_lining',),'pattern_christmas':('pattern',),
     'pattern_checked':('pattern',),'pattern_floral':('pattern',),
     'pattern_plain':('pattern',),'season_winter':('garment_type',),
     'scene_outdoor':('outerwear_style','scene'),
     'hem_band':('construction',),'cuff_detail':('construction','sleeves'),
     'length_hip':('length',),'length_thigh':('length',),
     'curly_pile':('surface','fabric_appearance'), 'raised_pile':('surface','fabric_appearance'), 'hoodless':('hood',),
     'double_breasted':('construction','closure'),
     'buttoned_cuffs':('sleeves','construction'),
     'contrast_trim':('surface','fabric_appearance','collar'),
     'visible_stitching':('surface','construction'),
     'denim_twill':('surface','fabric_appearance')}
    for field in mapping.get(feature,()):
        fact=facts.get(field)
        if fact:return 'AI视觉:'+field, fact.get('evidence','')
    return 'AI视觉:garment_type',str(facts.get('garment_type',{}).get('evidence') or subtype)


def _fragment_verified(feature,phrase,facts,subtype):
    term=str(phrase).lower()
    if feature=='pockets':
        value=' '.join(str(facts.get(k,{}).get('value') or '') for k in ('pockets','construction')).lower()
        term=str(phrase).lower()
        if re.search(r'zip|zipper',term):return 'zip' in value
        if 'side' in term:return 'side' in value
        if 'flap' in term:return 'flap' in value
        return 'pocket' in value
    if feature=='fit_oversized':
        value=str(facts.get('fit',{}).get('value') or '').lower()
        if 'oversized' in str(phrase).lower():return 'oversize' in value
        if 'loose' in str(phrase).lower():return 'loose' in value or 'relaxed' in value
        return bool(re.search(r'loose|relaxed|oversize',value))
    if feature=='sleeve':
        value=str(facts.get('sleeves',{}).get('value') or '').lower()
        return ('sleeveless' in term and 'sleeveless' in value) or ('long' in term and 'long' in value)
    if feature=='collar':
        value=str(facts.get('collar',{}).get('value') or '').lower()
        if re.search(r'(?i)fleece|shearling',term):return bool(re.search(r'(?i)fleece|shearling',value))
        if 'lapel' in term:return 'lapel' in value
        if 'stand' in term:return 'stand' in value
        if 'shirt' in term:return 'shirt' in value
        if 'turn down' in term or 'turn-down' in term:
            return 'folded' in value or 'shirt' in value or 'turn down' in value
        if 'folded' in term:return 'folded' in value
        return bool(value)
    if feature=='length_long':return bool(re.search(r'long|knee|calf',str(facts.get('length',{}).get('value') or ''),re.I))
    if feature=='length_cropped':return bool(re.search(r'crop',str(facts.get('length',{}).get('value') or ''),re.I))
    if feature=='length_thigh':
        return bool(re.search(r'(?i)\b(?:mid|upper)[ -]?thigh\b',str(facts.get('length',{}).get('value') or '')))
    if feature=='curly_pile':
        surface=str(facts.get('surface',{}).get('value') or '')+' '+str(facts.get('fabric_appearance',{}).get('value') or '')
        return bool(re.search(r'(?i)\b(?:curly|looped|coiled)[ -]?pile\b',surface) and not re.search(
                r'(?i)\b(?:no|not|without|absent)\s+(?:visible\s+)?(?:curly|looped|coiled)[ -]?pile\b',surface))
    if feature=='raised_pile':
        appearance=' '.join(str(facts.get(k,{}).get('value') or '') for k in ('surface','fabric_appearance'))
        return bool(re.search(r'(?i)(?:raised|textured|nubby|visible)\s+(?:textured\s+)?pile(?:[- ]?like)?|pile[- ]?like\s+(?:surface|texture)',appearance)
                    and not re.search(r'(?i)\b(?:no|not|without|absent|lacks?)\s+(?:visible\s+)?(?:raised\s+|textured\s+)?pile',appearance))
    if feature=='hoodless':
        return bool(re.search(r'(?i)\b(?:no[ -]?hood|without[ -]?hood|hoodless|unhooded|none|absent)\b',
                str(facts.get('hood',{}).get('value') or '')))
    if feature=='buttoned_cuffs':
        return bool(re.search(r'(?i)\b(?:buttoned|button[ -]?fastened)\s+cuffs?\b',
                    str(facts.get('sleeves',{}).get('value') or '')+' '+
                    str(facts.get('construction',{}).get('value') or '')))
    if feature=='contrast_trim':
        if subtype!='denim_jacket':return False
        appearance=' '.join(str(facts.get(k,{}).get('value') or '') for k in
                            ('surface','fabric_appearance','collar','construction'))
        return bool(re.search(r'(?i)\b(?:contrast|contrasting|shearling[ -]?trimmed)\b',appearance)
                    and re.search(r'(?i)\b(?:fleece|shearling|trim)\b',appearance))
    if feature=='visible_stitching':
        return subtype=='denim_jacket' and bool(re.search(r'(?i)\bvisible[ -]?stitching\b',
                   str(facts.get('surface',{}).get('value') or '')+' '+
                   str(facts.get('construction',{}).get('value') or '')))
    if feature=='denim_twill':
        appearance=' '.join(str(facts.get(k,{}).get('value') or '') for k in ('surface','fabric_appearance'))
        return subtype=='denim_jacket' and 'denim' in appearance.casefold() and 'twill' in appearance.casefold()
    if feature=='length_hip':
        return 'hip' in str(facts.get('length',{}).get('value') or '').lower()
    if feature=='hem_band':
        return bool(re.search(r'hem[ -]?band|elastic(?:ated|ized)?[ -]?hem|ribbed[ -]?hem',
                              str(facts.get('construction',{}).get('value') or ''),re.I))
    if feature=='cuff_detail':
        visual=(str(facts.get('construction',{}).get('value') or '')+' '+
                str(facts.get('sleeves',{}).get('value') or ''))
        if re.search(r'(?i)\brib(?:bed|[- ]?knit)',term):
            return bool(re.search(r'(?i)\brib(?:bed|[- ]?knit)(?:[- ]?cuffs?|\s+.*?cuffs?)',visual))
        if re.search(r'(?i)\belastic(?:ated|ized)?',term):
            return bool(re.search(r'(?i)\belastic(?:ated|ized)?(?:[- ]?cuffs?|\s+.*?cuffs?)',visual))
        return False
    if feature=='double_breasted':
        return bool(re.search(r'double[ -]?breasted',
                              str(facts.get('construction',{}).get('value') or ''),re.I))
    if feature=='scene_outdoor':
        term=str(phrase).lower()
        from .outerwear_policy_v123 import everyday_style_compatible
        if re.fullmatch(r'(?:casual|everyday)(?: everyday)?(?: style)?',term) and everyday_style_compatible(facts,subtype):return True
        if re.search(r'running|cycling|workout|gym|hiking',term):
            explicit=str(facts.get('scene',{}).get('value') or '').lower()
            return bool(explicit and re.search(re.escape(term.strip()),explicit))
        return bool(re.search(r'casual|outdoor|everyday|walking|travel',
                str(facts.get('outerwear_style',{}).get('value') or '')+' '+
                str(facts.get('scene',{}).get('value') or ''),re.I))
    if feature=='knit_texture':return bool(re.search(r'knit|ribbed',str(facts.get('surface',{}).get('value') or '')+' '+str(facts.get('fabric_appearance',{}).get('value') or ''),re.I))
    if feature=='lining':
        return bool(re.search(r'fluff|fleece|pile|plush|sherpa',str(facts.get('inner_lining',{}).get('value') or ''),re.I))
    return True


def extract_attributes(bank,facts,subtype,trusted=None):
    """Scan the whole user library, not just an 8-row core/attribute shortlist.

    Return candidates and raw-source diagnostics. AI expressions stay in a
    separate, lower-priority tier even when they happen to be shorter.
    """
    trusted=trusted or {}
    supported=supported_features(facts,subtype,trusted)
    seen={};stats=Counter()
    for row in bank:
        role=row.get('role')
        if role not in ('attribute','longtail','hot','traffic'):continue
        stats['scanned']+=1
        raw=' '.join(str(row.get('phrase') or '').split())
        if not raw:continue
        matches=[]
        for feature,compiled in COMPILED:
            if feature not in supported:continue
            for match in compiled.finditer(raw):
                part=match.group()
                # Substring must be contiguous in the original source phrase.
                if len(part)<3 or (feature!='hoodless' and re.search(r'\b(?:unknown|without|no)\b',raw,re.I)):continue
                # Do not promote a source phrase that claims a contradicting
                # garment class, waterproof/down/material or wrong variant.
                if not term_compatible(part,subtype,facts,trusted,require_noun=False):continue
                # The fragment itself may be an adjective without a garment noun.
                if feature not in claim_features(part):continue
                matches.append((feature,match.start(),match.end(),part))
        matches=[m for m in matches if _fragment_verified(m[0],m[3],facts,subtype)]
        # Longest source fragment at each position, without repeated spans.
        matches.sort(key=lambda x: (x[1],-(x[2]-x[1])))
        used=[]
        for feature,start,end,phrase in matches:
            if any(start<b and end>a for a,b in used):continue
            used.append((start,end))
            refs=row.get('sources') or []
            if not refs:continue
            origin='excel_attribute' if role=='attribute' else 'excel_longtail_fragment'
            source=str(refs[0]);proof_source,proof=_evidence_for(feature,facts,subtype)
            rec={'phrase':phrase,'feature':feature,'source':source,'sources':list(refs),
                 'origin_kind':origin,'source_role':role,'derived_from':raw,
                 'span':[start,end],'evidence_source':proof_source,'evidence':proof,
                 'priority':120 if origin=='excel_attribute' else 100}
            key=(_norm(phrase),feature)
            if key in seen:
                saved=seen[key];saved['sources']=sorted(set(saved['sources']+list(refs)))
                if origin=='excel_attribute' and saved['origin_kind']!='excel_attribute':
                    saved.update({k:v for k,v in rec.items() if k!='sources'})
                continue
            seen[key]=rec;stats[origin]+=1
    # Only supplement independent observed features, never free-form AI filler.
    for feature in supported:
        phrase=VISUAL_ALIASES.get(feature)
        if not phrase:continue
        if feature=='sleeve' and 'sleeveless' in str(facts.get('sleeves',{}).get('value','')).lower():phrase='Sleeveless'
        if feature=='collar' and 'lapel' in str(facts.get('collar',{}).get('value','')).lower():phrase='Lapel Collar'
        if feature=='collar':
            visual_collar=str(facts.get('collar',{}).get('value') or '').lower()
            if 'shirt' in visual_collar:phrase='Shirt Collar'
            elif 'folded' in visual_collar:phrase='Folded Collar'
        if feature=='pockets' and re.search(r'(?i)\bflap[ -]?pockets?\b',
                         str(facts.get('pockets',{}).get('value') or '')):
            phrase='Chest Flap Pockets'
        if feature=='collar' and re.search(r'(?i)\b(?:shearling|fleece)\b',
                          str(facts.get('collar',{}).get('value') or '')):
            phrase='Fleece Trim Collar'
        if feature=='cuff_detail' and re.search(r'(?i)rib(?:bed|[- ]?knit)',
                    str(facts.get('sleeves',{}).get('value') or '')+' '+str(facts.get('construction',{}).get('value') or '')):
            phrase='Ribbed Cuffs'
        if feature=='padded' and subtype=='puffer':phrase='Puffer Style'
        if feature=='fleece_surface':
            visible=' '.join(str(facts.get(k,{}).get('value','')) for k in ('surface','texture','fabric_appearance')).lower()
            if 'teddy' in visible:phrase='Teddy Texture'
        if not _fragment_verified(feature,phrase,facts,subtype):continue
        proof_source,proof=_evidence_for(feature,facts,subtype)
        key=(_norm(phrase),feature)
        if key in seen:continue
        rec={'phrase':phrase,'feature':feature,'source':proof_source,'sources':[proof_source],
             'origin_kind':'ai_visual','source_role':'vision','derived_from':phrase,'span':[],
             'evidence_source':proof_source,'evidence':proof,'priority':50}
        seen[key]=rec;stats['ai_visual']+=1
    # Length balancing using only already-established visual features.
    # Do not invent a new attribute or another feature occupancy slot.
    for feature in supported:
        for phrase in VISUAL_EXPANDED_ALIASES.get(feature,()):
            if feature=='sleeve' and 'sleeveless' not in str(facts.get('sleeves',{}).get('value','')).lower():continue
            if feature=='pockets' and 'side' not in str(facts.get('pockets',{}).get('value','')).lower():continue
            if feature=='collar' and 'stand' not in str(facts.get('collar',{}).get('value','')).lower():continue
            if not _fragment_verified(feature,phrase,facts,subtype):continue
            source,evidence=_evidence_for(feature,facts,subtype)
            key=(_norm(phrase),feature)
            if key in seen:continue
            seen[key]={'phrase':phrase,'feature':feature,'source':source,
                       'sources':[source],'origin_kind':'ai_visual','source_role':'vision',
                       'derived_from':phrase,'span':[],'evidence_source':source,
                       'evidence':evidence,'priority':30}
            stats['ai_visual_length_variant']+=1
    output=list(seen.values())
    output.sort(key=lambda a:(-a['priority'],-len(a['phrase']),a['phrase'].casefold()))
    return output,dict(stats)


def verify_attribute(row,facts,subtype,trusted=None):
    """Independent attr source/proof check, including exact original span."""
    if row.get('feature') not in supported_features(facts,subtype,trusted):return False
    if not row.get('source') or not row.get('evidence'):return False
    origin=row.get('origin_kind')
    if origin=='ai_visual':
        if row.get('source_role')!='vision':return False
        return (_fragment_verified(row['feature'],row.get('phrase'),facts,subtype)
                and (row.get('phrase')==VISUAL_ALIASES.get(row['feature'])
                or row.get('phrase') in ('Sleeveless','Lapel Collar','Shirt Collar','Folded Collar','Puffer Style','Teddy Texture','Chest Flap Pockets','Fleece Trim Collar','Ribbed Cuffs')
                or row.get('phrase') in VISUAL_EXPANDED_ALIASES.get(row['feature'],())))
    if origin not in ('excel_attribute','excel_longtail_fragment'):return False
    if row.get('source') not in (row.get('sources') or []):return False
    if not re.search(r'(?i)\.(?:xlsx|xlsm|xls)![^!]+![A-Z]{1,3}[1-9][0-9]*$',str(row.get('source'))):return False
    raw=row.get('derived_from') or '';span=row.get('span')
    if not isinstance(span,list) or len(span)!=2:return False
    if not 0<=span[0]<span[1]<=len(raw) or raw[span[0]:span[1]]!=row.get('phrase'):return False
    if origin=='excel_attribute' and row.get('source_role')!='attribute':return False
    if origin=='excel_longtail_fragment' and row.get('source_role') not in ('longtail','hot','traffic'):return False
    return (term_compatible(row['phrase'],subtype,facts,trusted,require_noun=False) and _fragment_verified(row['feature'],row['phrase'],facts,subtype) and any(feature==row.get('feature') and regex.fullmatch(row['phrase']) for feature,regex in COMPILED))
