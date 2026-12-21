"""UK womens outerwear: subtype-specific fact gates, kept separate from universal title rules.

Visual JSON is an observation, NOT truth merely because a word appears in an
ERP title or keyword. Only high-confidence observations with a photo quote enter
feature matching. Fibre, down filling, waterproofing and windproofing need a
trusted documented field. No product is silently changed into another class.
"""
from __future__ import annotations
import re

CATEGORY='UK女士外套'
VERSION='v123_uk_womens_outerwear_evidence_bank_first'
SUBTYPES=('cardigan','gilet','fleece_jacket','puffer','quilted_jacket','trench',
          'parka','coat','blazer','bomber','denim_jacket','jacket')
BAD_GENDER=re.compile(r"(?i)\b(?:girls?|boys?|men(?:['’]s|s)?|man(?:['’]s|s)?|male|kids?|children|baby|pet)\b")
BAD_COLOUR=re.compile(r'(?i)\b(?:black|white|grey|gray|red|blue|green|pink|beige|cream|khaki|navy|brown|purple|yellow|silver|gold|camel|tan|burgundy|maroon|orange|charcoal|multicolou?r)\b')
BAD_SIZE=re.compile(r'(?i)\b(?:plus[ -]?size|petite|size\s*\d+|[2-9]xl|xxl|xxxl|xxs|xs|xsmall|xxsmall|maternity)\b')
EXTRA_UNVERIFIED=re.compile(r'(?i)\b(?:reflective|adjustable|detachable|removable|reversible|anti[- ]?static|stretchy|compression|heated|electric|packable|foldable|pack[- ]?away|convertible)\b')
BAD_SPELLING=re.compile(r'(?i)\b(?:qulited|causal[ -]?jacket|outwear|callar)\b')
DANGEROUS=re.compile(r'(?i)\b(?:showerproof|shower[- ]?resistant|rainproof|water[- ]?repellent|weatherproof|waterproof|windproof|wind[- ]?resistant|water[- ]?resistant|fireproof|breathable|moisture[- ]?wicking|insulated|cashmere|silk|wool|cotton|leather|linen|denim|jean|flannel|tweed|corduroy|nylon|polyester|acrylic|spandex|satin|suede|genuine[- ]?down|feather[- ]?filled|down[- ]?filled|goose[- ]?down|duck[- ]?down)\b')
TYPE_PATTERNS={
 'cardigan':r'\b(?:cardigans?|knitwear|knitted[ -]?sweaters?)\b',
 'gilet':r'\b(?:gilets?|waistcoats?|body[ -]?warmers?|sleeveless[ -]?vests?|vests?)\b',
 'fleece_jacket':r'\b(?:jackets?|coats?|outerwear|teddy[ -]?coats?|fleece[ -]?jackets?)\b',
 'puffer':r'\b(?:puffer|padded|jackets?|coats?|outerwear)\b',
 'quilted_jacket':r'\b(?:quilted|padded|jackets?|coats?|outerwear)\b',
 'trench':r'\b(?:trench|coats?|outerwear)\b',
 'parka':r'\b(?:parka|coats?|jackets?|outerwear)\b',
 'coat':r'\b(?:coats?|overcoats?|outerwear)\b',
 'blazer':r'\b(?:blazers?|jackets?|outerwear)\b',
 'bomber':r'\b(?:bombers?|jackets?|outerwear)\b',
 'denim_jacket':r'\b(?:denim|jean|jackets?|outerwear)\b',
 'jacket':r'\b(?:jackets?|coats?|outerwear)\b',
}
NOUN=r'\b(?:jackets?|coats?|outerwear|gilets?|waistcoats?|body[ -]?warmers?|vests?|cardigans?|knitwear|sweaters?|blazers?|parkas?|bombers?)\b'
MARKERS={
 'hood':r'\b(?:hoods?|hooded|with[ -]?hoods?)\b',
 'closure_zip':r'\b(?:zip|zipped|zipper|full[ -]?zip)\b',
 'closure_button':r'\b(?:buttons?|buttoned|button[ -]?front)\b',
 'closure_open':r'\bopen[ -]?front\b',
 'pockets':r'\b(?:pockets?|chest[ -]?flap[ -]?pockets?)\b',
 'sleeve':r'\b(?:sleeveless|long[ -]?sleeve|short[ -]?sleeve)\b',
 'length_cropped':r'\b(?:cropped|short[ -]?length|crop)\b',
 'length_long':r'\b(?:longline|long[ -]?length|long[ -]?coat)\b',
 'collar':r'\b(?:collar|lapel)\b',
 'fit_oversized':r'\b(?:oversized|loose[ -]?fit|relaxed[ -]?fit)\b',
 'fit_slim':r'\b(?:slim[ -]?fit|fitted)\b',
 'quilted':r'\b(?:quilted|quilting)\b',
 'padded':r'\b(?:padded|puffer|padding)\b',
 'fleece_surface':r'\b(?:fleece|teddy|sherpa|fluffy|plush)\b',
 'knit_texture':r'\b(?:knit|knitted|knitwear|ribbed|chunky[ -]?knit)\b',
 'lining':r'\b(?:fleece[ -]?lined|fluffy[ -]?lining|fleece[ -]?lining)\b',
 'pattern_christmas':r'\b(?:christmas|xmas|festive|reindeer|snowflake)\b',
 'pattern_checked':r'\b(?:checked|checkered|plaid|tartan|gingham)\b',
 'pattern_floral':r'\b(?:floral|flowered|flower[ -]?print)\b',
 'pattern_plain':r'\b(?:plain|solid[ -]?colou?r)\b',
 'season_winter':r'\b(?:winter|cold[ -]?weather|thermal|warm)\b',
 'hem_band':r'\b(?:elastic(?:ated|ized)?[ -]?hem|ribbed[ -]?hem|hem[ -]?band)\b',
 'cuff_detail':r'\b(?:elastic(?:ated|ized)?[ -]?cuffs?|ribbed[ -]?cuffs?)\b',
 'length_hip':r'\bhip[ -]?length\b',
 'length_thigh':r'\b(?:mid[ -]?length|mid[ -]?thigh|upper[ -]?thigh)\b',
 'curly_pile':r'\b(?:curly[ -]?pile|looped[ -]?pile)\b',
 'raised_pile':r'\b(?:raised[ -]?(?:textured[ -]?)?pile(?:[ -]?like)?|textured[ -]?pile(?:[ -]?like)?|pile[ -]?like[ -]?surface)\b',
 'hoodless':r'\b(?:no[ -]?hood|hoodless|without[ -]?hood)\b',
 'double_breasted':r'\bdouble[ -]?breasted\b',
 'buttoned_cuffs':r'\b(?:buttoned[ -]?cuffs?|button[ -]?cuffs?)\b',
 'contrast_trim':r'\b(?:contrast[ -]?trim|contrasting[ -]?trim|shearling[ -]?trim|fleece[ -]?trim)\b',
 'visible_stitching':r'\b(?:visible[ -]?stitching|stitched[ -]?seams?)\b',
 'denim_twill':r'\b(?:denim(?:[ -]?twill)?|twill[ -]?texture)\b',
 'scene_outdoor':r'\b(?:outdoor|walking|hiking|cycling|running|casual|everyday|travel|gym|workout)\b',
}


def _text(x):return ' '.join(str(x or '').strip().split())


def verified_facts(raw):
    out={}
    for field,item in (raw or {}).items():
        if not isinstance(item,dict):continue
        val=_text(item.get('value'));quote=_text(item.get('evidence'))
        if not val or not quote or str(item.get('confidence') or '').casefold() not in ('high','verified','documented'):continue
        if re.search(r'(?i)\b(?:unknown|unclear|uncertain|not visible|cannot tell|possibly|maybe)\b',val):continue
        out[field]={'value':val,'evidence':quote,'confidence':'high'}
    return out


def joined(facts,*fields):
    return ' '.join(str(facts.get(k,{}).get('value') or '') for k in fields).lower()


def subtype_from_facts(facts):
    val=joined(facts,'garment_type','outerwear_style','construction')
    if not val:return None
    if re.search(r'\b(?:gilet|waistcoat|bodywarmer|sleeveless[ -]?vest)\b',val):sub='gilet'
    elif re.search(r'\b(?:cardigan|open[ -]?front[ -]?knit)\b',val):sub='cardigan'
    elif re.search(r'\b(?:puffer|padded[ -]?jacket|padded[ -]?coat)\b',val):sub='puffer'
    elif re.search(r'\bquilted[ -]?jacket\b',val):sub='quilted_jacket'
    elif (re.search(r'(?i)\b(?:denim[ -]?jacket|jean[ -]?jacket)\b',joined(facts,'garment_type','outerwear_style'))
          and re.search(r'(?i)\bdenim\b',joined(facts,'surface','fabric_appearance'))):sub='denim_jacket'
    elif re.search(r'\b(?:fleece[ -]?jacket|teddy[ -]?jacket|sherpa[ -]?jacket)\b',val) or (
        re.search(r'(?i)(?:teddy|sherpa|fleece)[/ -]?(?:style|coat|jacket)?',joined(facts,'outerwear_style'))
        and re.search(r'(?i)curly|fleece|shaggy|teddy|pile|plush',joined(facts,'surface','fabric_appearance'))):sub='fleece_jacket'
    elif re.search(r'\btrench\b',val):sub='trench'
    elif re.search(r'\bparka\b',val):sub='parka'
    elif re.search(r'\bblazer\b',val):sub='blazer'
    elif re.search(r'\bbomber\b',val):sub='bomber'
    elif re.search(r'\b(?:denim[ -]?jacket|jean[ -]?jacket)\b',val):sub='denim_jacket'
    elif re.search(r'\b(?:long[ -]?coat|overcoat|winter[ -]?coat|coat)\b',val):sub='coat'
    elif re.search(r'\bjacket\b',val):sub='jacket'
    else:return None
    # A sleeveless garment is not a jacket or coat merely because the ERP says so.
    sleeves=joined(facts,'sleeves')
    if sub!='gilet' and re.search(r'\bsleeveless\b',sleeves):return None
    if sub=='gilet' and re.search(r'\blong[ -]?sleeve\b',sleeves):return None
    return sub


def everyday_style_compatible(facts,subtype):
    from .title_policy_v133 import positive_text
    garment=positive_text((facts.get('garment_type') or {}).get('value',''))
    style=joined(facts,'outerwear_style','construction')
    return bool(garment and subtype in ('cardigan','gilet','fleece_jacket','puffer','quilted_jacket','parka','bomber','denim_jacket','jacket') and not re.search(r'\b(?:formal|evening|uniform|protective)\b',style))


def supported_features(facts,subtype,trusted=None):
    trusted=trusted or {};flags=set()
    fields={k:str(v.get('value') or '').lower() for k,v in facts.items()}
    checks=(('hood','hood',r'hood|hooded'),('closure_zip','closure',r'zip'),
      ('closure_button','closure',r'button'),('closure_open','closure',r'open[ -]?front'),
      ('pockets','pockets',r'pocket'),('sleeve','sleeves',r'(sleeve|sleeveless)'),
      ('length_cropped','length',r'cropped|crop'),('length_long','length',r'long|knee|calf'),
      ('collar','collar',r'collar|lapel'),
      ('fit_oversized','fit',r'oversize|relaxed|loose'),('fit_slim','fit',r'slim|fitted'),
      ('quilted','quilting',r'quilt'),('padded','padding',r'padded|puffer|puffy|filled'),
      ('pattern_christmas','pattern',r'christmas|reindeer|xmas|snowflake|santa|festive'),
      ('pattern_checked','pattern',r'check|plaid|tartan|gingham'),
      ('pattern_floral','pattern',r'floral|flower'),('pattern_plain','pattern',r'plain|solid'),
      ('lining','inner_lining',r'fluffy|plush|fleece|pile|sherpa'))
    for feature,field,pattern in checks:
        if re.search(pattern,fields.get(field,''),re.I) and not re.search(r'\b(?:no|not|without|absent|none|unlined)\b',fields.get(field,''),re.I):
            flags.add(feature)
    # Visual providers sometimes put explicit pocket observations in
    # `construction` and leave the optional `pockets` field empty. Do not
    # treat an empty field as evidence that photographed pockets are absent.
    construction_pockets=joined(facts,'construction')
    if (re.search(r'\b(?:pockets?|pocket\s*openings?)\b',construction_pockets)
            and not re.search(r'\b(?:no|without|absent|none)\b(?:\W+\w+){0,2}\W+pockets?\b|\bpockets?\s+(?:are\s+)?(?:not\s+visible|absent)\b',construction_pockets)):
        flags.add('pockets')
    construction=joined(facts,'construction','closure','sleeves')
    if re.search(r'(?i)double[ -]?breasted',construction):flags.add('double_breasted')
    # Do not discard high-confidence pictured details merely because they
    # are not among the original fixed six generic outerwear features.
    if re.search(r'(?i)\b(?:mid|upper)[ -]?thigh\b',joined(facts,'length')):flags.add('length_thigh')
    pile_visible=joined(facts,'surface','fabric_appearance')
    if (re.search(r'(?i)\b(?:curly|looped|coiled)[ -]?pile\b',pile_visible)
            and not re.search(r'(?i)\b(?:no|not|without|absent)\s+(?:visible\s+)?(?:curly|looped|coiled)[ -]?pile\b',pile_visible)):
        flags.add('curly_pile')
    # Raised/visible pile is an independently photographed surface texture,
    # not a claim that the garment has a fleece inner lining or wool fibres.
    # Negated observations must never create this feature.
    if (re.search(r'(?i)\b(?:raised|textured|nubby|visible)\s+(?:textured\s+)?pile(?:[- ]?like)?\b|\bpile[- ]?like\s+(?:surface|texture)\b',pile_visible)
            and not re.search(r'(?i)\b(?:no|not|without|absent|lacks?)\s+(?:visible\s+)?(?:raised\s+|textured\s+)?pile\b',pile_visible)
            and 'curly_pile' not in flags):
        flags.add('raised_pile')
    if re.search(r'(?i)\b(?:no[ -]?hood|without[ -]?hood|hoodless|unhooded|none|absent)\b',joined(facts,'hood')):flags.add('hoodless')
    if re.search(r'(?i)button',construction):flags.add('closure_button')
    # Separate *observed* construction details, not filler or synonyms for
    # generic pockets/length/outerwear. Keep provenance for every slot.
    cuff_text=joined(facts,'sleeves','construction')
    if re.search(r'(?i)\b(?:buttoned|button[ -]?fastened)\s+cuffs?\b',cuff_text):
        flags.add('buttoned_cuffs')
    if subtype=='denim_jacket':
        appearance=joined(facts,'surface','fabric_appearance','construction','collar')
        if ('denim' in appearance and 'twill' in appearance):flags.add('denim_twill')
        if re.search(r'(?i)\b(?:visible[ -]?stitching|visible[ -]?seams?)\b',appearance):
            flags.add('visible_stitching')
        if (re.search(r'(?i)\b(?:contrast|contrasting|shearling[ -]?trimmed)\b',appearance)
                and re.search(r'(?i)\b(?:fleece|shearling|trim)\b',appearance)):
            flags.add('contrast_trim')
    if re.search(r'(?i)hem[ -]?band|elastic(?:ated|ized)?[ -]?hem|ribbed[ -]?hem',construction):flags.add('hem_band')
    if re.search(r'(?i)(?:elastic(?:ated|ized)?|rib(?:bed|[- ]?knit))[- ]?cuffs?',cuff_text):flags.add('cuff_detail')
    if re.search(r'(?i)hip[ -]?(?:length|to|level)|hip\s+length',joined(facts,'length')):flags.add('length_hip')
    surface=joined(facts,'surface','fabric_appearance','texture')
    # A fleece/shearling *trim or inner lining* must not turn a visibly
    # denim-bodied jacket into an all-over teddy/fleece jacket.
    surface_outer=joined(facts,'surface')
    appearance_outer=joined(facts,'fabric_appearance')
    has_outer_fleece=bool(re.search(r'fleece|teddy|sherpa|fluffy|plush',surface_outer))
    if not has_outer_fleece and not re.search(r'(?i)\b(?:trim|collar|cuffs?|lining)\b',appearance_outer):
        has_outer_fleece=bool(re.search(r'fleece|teddy|sherpa|fluffy|plush',appearance_outer))
    if has_outer_fleece:flags.add('fleece_surface')
    if re.search(r'knit|ribbed|chunky',surface):flags.add('knit_texture')
    # A shared parent title must not copy the representative SKU's pattern
    # to other variants without a verified cross-variant pattern fact.
    if int(trusted.get('variant_count') or 1)>1 and not trusted.get('pattern_shared_across_variants'):
        flags.difference_update({'pattern_christmas','pattern_checked','pattern_floral','pattern_plain'})
    if subtype in ('puffer','quilted_jacket') and 'quilted' in flags:flags.add('quilted')
    if subtype=='puffer':flags.add('padded')
    if subtype=='gilet':flags.add('sleeve')
    if subtype in ('coat','parka','puffer','fleece_jacket'):flags.add('season_winter')
    # A studio photo alone does not prove an outdoor/sport scene. Casual
    # styling is a legitimate weak signal for ordinary everyday wording.
    if re.search(r'(?i)casual|outdoor|everyday|walking|travel|sport|hiking',
                 joined(facts,'outerwear_style','scene','construction')):
        flags.add('scene_outdoor')
    # Ordinary everyday/casual style is a compatibility judgement, not a
    # claim that the photo was taken outdoors. Only for a confirmed garment.
    if everyday_style_compatible(facts,subtype):flags.add('scene_outdoor')
    # Need image visibility, not a verbal label in old listing text.
    return flags


def claim_features(phrase):
    text=_text(phrase)
    found={key for key,pattern in MARKERS.items() if re.search(pattern,text,re.I)}
    # 'No Hood' is an absence claim and must not also claim a present hood.
    if 'hoodless' in found:found.discard('hood')
    return found


def _trusted_claims(phrase,trusted,subtype=None,facts=None):
    """A performance or fibre word must have explicit documented confirmation."""
    claim=str(phrase)
    for found in DANGEROUS.finditer(claim):
        token=found.group().casefold().replace('-',' ')
        evidence=' '.join(str(trusted.get(k) or '').casefold() for k in (
            'verified_material','verified_filling','verified_waterproof','verified_windproof',
            'verified_performance','verified_fabric','verified_composition'))
        if token in ('denim','jean') and subtype=='denim_jacket' and facts:
            # A visually confirmed denim-style jacket is identifiable by its
            # weave and construction, even when cotton composition is unknown.
            # Other fibre/performance terms still require documented metadata.
            garment=joined(facts,'garment_type','outerwear_style')
            appearance=joined(facts,'surface','fabric_appearance')
            if re.search(r'(?i)\bdenim[ -]?jacket\b',garment) and re.search(
                    r'(?i)\bdenim\b',appearance) and re.search(r'(?i)\btwill\b',appearance):
                continue
        if not evidence or not re.search(r'\b'+re.escape(token)+r'\b',evidence):return False
    return True


def term_compatible(phrase,subtype,facts,trusted=None,*,require_noun=True):
    """Can this original Excel phrase describe the photographed garment?"""
    trusted=trusted or {};term=_text(phrase)
    if not term or BAD_GENDER.search(term) or BAD_COLOUR.search(term) or BAD_SIZE.search(term) or BAD_SPELLING.search(term):return False
    if re.search(r'[&/\\,;|:.!?]',term) or re.search(r'(?i)\b(?:plus|packable|rain[ -]?coat|raincoat|vest[ -]?tops?|hoodie|hoodies|outfit[ -]?set|fancy[ -]?dress)\b',term):return False
    # A 'coats and jackets' blend is a keyword-list category bundle, not a
    # focused longtail for one garment; do not use it as a title fragment.
    if re.search(r'(?i)\b(?:coats?|jackets?)\s+and\s+(?:coats?|jackets?)\b',term):return False
    if re.search(r'(?i)\b(?:opaque[ -]?appearance|smooth[ -]?fabric[ -]?surface)\b',term):return False
    if re.search(r'(?i)\bfleeces\s+jackets?\b',term):return False
    if not _trusted_claims(term,trusted,subtype,facts):return False
    if re.search(r'(?i)\b(?:patterned|printed|print[- ]?design)\b',term):
        if int(trusted.get('variant_count') or 1)>1 and not trusted.get('pattern_shared_across_variants'):return False
        if not re.search(r'(?i)\b(?:patterned|print|plaid|checked|colour[ -]?block|stripe|floral)\b',joined(facts,'pattern')):return False
    if EXTRA_UNVERIFIED.search(term) and not any(EXTRA_UNVERIFIED.search(str(v or '')) for v in trusted.values()):return False
    # Explicit *absence* of a hood is a separate verified detail, not
    # evidence that the garment is hooded.
    is_hoodless=bool(re.search(r'(?i)\b(?:no[ -]?hood|without[ -]?hood|hoodless|unhooded)\b',term))
    if re.search(r'(?i)\bhoods?\b',term) and not (is_hoodless or re.search(r'(?i)\bwith[ -]?hoods?\b|\bhooded\b',term)):return False
    if re.search(r'(?i)\b(?:hoods?|hooded)\b',term) and not is_hoodless and 'hood' not in supported_features(facts,subtype,trusted):return False
    # Generic 'lined' is also a factual claim, not a free synonym for thick.
    if re.search(r'(?i)\b(?:lined|lining)\b',term) and 'lining' not in supported_features(facts,subtype,trusted):return False
    # A cuff with elastic is not automatically rib-knitted; preserve this
    # distinction even when ribbed occurs inside a core or a longtail.
    cuff_description=joined(facts,'sleeves','construction')
    if re.search(r'(?i)\brib(?:bed|[- ]?knit)\s+cuffs?\b',term) and not re.search(
            r'(?i)\brib(?:bed|[- ]?knit)(?:[- ]?cuffs?|\s+.*?cuffs?)',cuff_description):return False
    if re.search(r'(?i)\belastic(?:ated|ized)?\s+cuffs?\b',term) and not re.search(
            r'(?i)\belastic(?:ated|ized)?(?:[- ]?cuffs?|\s+.*?cuffs?)',cuff_description):return False
    if re.search(r'(?i)\b(?:zip|zipped|zipper)[ -]?pockets?\b',term):
        if not re.search(r'(?i)zip',joined(facts,'pockets')):return False
    if re.search(r'(?i)\b(?:insulated|light[ -]?weight|extra[ -]?warm|pack(?:s|ed|age)?|multi[ -]?pack|rainwear|rain[ -]?coats?|rain[ -]?jackets?|windbreakers?|business[ -]?dress|dress[ -]?jackets?|bed[ -]?jackets?|work[ -]?jackets?|vest[ -]?tops?|dungarees|overalls?)\b',term) and not trusted.get('verified_performance'):return False
    if re.search(r'(?i)\b(?:boucle|boucl[eé])\b',term) and not re.search(
        r'(?i)boucl[eé]|loop(?:ed|y)?[ -]?(?:yarn|texture|pile)',
        joined(facts,'surface','fabric_appearance','construction')):return False
    if re.search(r'(?i)\b(?:outdoor|walking|travel)\b',term) and not re.search(r'(?i)\b(?:casual|outdoor|walking|travel|everyday)\b',joined(facts,'outerwear_style','scene','construction')):return False
    # Concrete sports purposes and period aesthetics require a visible
    # category-specific signal; generic casual/outdoor styling remains usable.
    if re.search(r'(?i)\b(?:running|cycling|hiking|gym|work[ -]?out|training|sports?|athletic|ski(?:ing)?|snowboard(?:ing)?|motorcycle|hunting|y2k|gothic|steampunk|boho)\b',term):
        visual_style=joined(facts,'scene','outerwear_style','construction')
        claimed={x.lower().replace(' ','').replace('-','') for x in re.findall(r'(?i)\b(?:running|cycling|hiking|gym|work[ -]?out|training|sports?|athletic|ski(?:ing)?|snowboard(?:ing)?|motorcycle|hunting|y2k|gothic|steampunk|boho)\b',term)}
        if any(x not in visual_style for x in claimed):return False
    if re.search(r'(?i)\bwoman[ -]+(?:jacket|coat|cardigan|gilet)\b',term):return False
    # Keyword-sheet words are not garment facts: reject style/details that
    # cannot be visually confirmed from the required evidence whitelist.
    if re.search(r'(?i)\b(?:fringed?|fringe|tassels?)\b',term):
        if not re.search(r'(?i)fringe|tassel',joined(facts,'construction','surface','outerwear_style')):return False
    if re.search(r'(?i)\b(?:cape|poncho)\b',term):
        if not re.search(r'(?i)cape|poncho',joined(facts,'garment_type','construction','outerwear_style')):return False
    if re.search(r'(?i)\b(?:work[ -]?wear|utility|industrial|safety)\b',term):
        if not re.search(r'(?i)work[ -]?wear|utility|industrial|safety',joined(facts,'construction','outerwear_style','scene')):return False
    if re.search(r'(?i)\b(?:light[ -]?jackets?|light[ -]?coats?)\b',term):
        if not re.search(r'(?i)lightweight|thin[ -]?fabric',joined(facts,'fabric_appearance','surface','construction')):return False
    if re.search(r'(?i)\b(?:womans|womans[ -]?style)\b',term):return False
    # Size/SEO residue is not product evidence and should not win ranked tails.
    if re.search(r'(?i)\b(?:[2-9]x|xxs|xs|xl|xxl|xxxl|xsmall|xlarge|xxsmall|\d{2,}|parker)\b',term):return False
    # 'coat women' and 'jacket women' are broken source grammar, not
    # acceptable just because the spreadsheet marks them as core.
    if re.search(r'(?i)^\s*(?:coats?|jackets?|vests?)\s+women\s*$',term):return False
    # Keyword tables may contain keyword-search scraps instead of an
    # idiomatic garment phrase. Preserve sources, but never turn these
    # grammatically broken or undocumented modifiers into finished titles.
    if re.search(r'(?i)\b(?:coats?|jackets?)\s+women\b',term):return False
    if re.search(r'(?i)\b(?:thermal|spring|summer)\b',term) and not re.search(
        r'(?i)\b(?:thermal|spring|summer)\b',str(trusted.get('verified_performance') or '')+' '+str(trusted.get('verified_season') or '')):return False
    if re.search(r'(?i)\b(?:smart|elegant|formal|evening)\b',term) and not re.search(
        r'(?i)\b(?:smart|elegant|formal|evening)\b',joined(facts,'outerwear_style','scene')):return False

    if re.search(r'(?i)\b(?:cowgirl|cowboy|shorts|pyjamas?|nightwear|blouses?)\b',term):return False
    # Avoid subjective fashion labels as filler and unverified coat silhouettes.
    if re.search(r'(?i)\b(?:trendy|fashionable|fashion[ -]?forward|duster)\b',term):
        if not re.search(r'(?i)trendy|fashionable|fashion[ -]?forward|duster',
                         joined(facts,'outerwear_style','garment_type','construction')):return False
    # A keyword cannot assert an unobserved uniform, military styling or
    # transitional season just to gain another core intent.
    if re.search(r'(?i)\b(?:military|army|combat|tactical|transition(?:al)?)\b',term):
        if not re.search(r'(?i)military|army|combat|tactical|transition(?:al)?',
                joined(facts,'outerwear_style','construction','scene')):return False
    if re.search(r'(?i)\b(?:dressy|formal|elegant|smart[ -]?wear|evening[ -]?wear|dress[ -]?coat)\b',term):
        if not re.search(r'(?i)dressy|formal|evening',joined(facts,'outerwear_style','scene')):return False
    if re.search(r'(?i)\bdown\b',term) and not re.search(r'(?i)\bdown\b',str(trusted.get('verified_filling') or '')):return False
    if re.search(r'(?i)\binside[ -]?pockets?\b',term):
        if not re.search(r'(?i)inside|inner|internal',joined(facts,'pockets')):return False
    if require_noun and not re.search(NOUN,term,re.I):return False
    if require_noun and not re.search(TYPE_PATTERNS.get(subtype,''),term,re.I):return False
    lowered=term.casefold()
    if subtype=='gilet' and re.search(r'\b(?:jackets?|coats?|cardigans?|sweaters?|jumpers?)\b',term,re.I):return False
    if subtype=='cardigan' and re.search(r'\b(?:jackets?|coats?|gilets?|puffers?|vests?|parkas?)\b',term,re.I):return False
    if subtype!='cardigan' and re.search(r'\bcardigans?\b',term,re.I):return False
    # A denim jacket is not a coat: suppress broad multi-category SEO leads
    # even when they happen to contain the word 'jacket'.
    # A verified hip-length/cropped fleece jacket cannot be sold as a coat.
    if subtype=='fleece_jacket' and re.search(r'(?i)\bcoats?\b',term) and re.search(
            r'(?i)\b(?:hip|cropped|waist|short)\b',joined(facts,'length')):return False
    if re.search(r'(?i)\b(?:longer[ -]?length|longline|long[ -]?length)\b',term):
        length=joined(facts,'length')
        if not re.search(r'(?i)\b(?:long|longline|knee|calf|ankle)\b',length):return False
    if subtype in ('fleece_jacket','jacket','bomber') and re.search(r'(?i)\b(?:long[ -]?coats?|overcoats?)\b',term):
        if re.search(r'(?i)\b(?:hip|cropped|waist|short)\b',joined(facts,'length')):return False
    if subtype=='denim_jacket' and re.search(r'(?i)\bcoats?\b',term):return False
    if subtype=='denim_jacket' and re.search(
        r'(?i)\b(?:teddy(?:[ -]?bear)?|sherpa)\b',term
    ) and not re.search(r'(?i)\b(?:denim|trim|collar|lined|lining)\b',term):return False
    # A denim shell with a fleece collar/trim is not itself a Teddy or
    # Sherpa jacket. Keep `fleece lined jacket` possible when lining is
    # observed, but reject false *whole-garment* classifications.
    if subtype=='denim_jacket' and re.search(
        r'(?i)\b(?:teddy(?:[ -]?bear)?(?:[ -]?fleece)?|sherpa|fleece)[ -]?jackets?\b',term
    ) and not re.search(r'(?i)\bdenim\b',term):return False
    # Reversed audience word order is search debris, not UK English.
    if re.search(r'(?i)\b(?:jackets?|coats?)\s+(?:ladies|womens)\b',term):return False
    if subtype!='gilet' and re.search(r'\b(?:gilets?|bodywarmers?|waistcoats?|sleeveless[ -]?vests?|vests?)\b',term,re.I):return False
    if subtype not in ('puffer','quilted_jacket') and re.search(r'\bpuffers?\b|\bpadded\b',term,re.I):return False
    if subtype not in ('quilted_jacket','puffer') and re.search(r'\bquilted\b',term,re.I):return False
    if subtype!='trench' and re.search(r'\btrench\b',term,re.I):return False
    if subtype!='parka' and re.search(r'\bparka\b',term,re.I):return False
    if subtype!='blazer' and re.search(r'\bblazer\b',term,re.I):return False
    if subtype!='bomber' and re.search(r'\bbomber\b',term,re.I):return False
    if subtype!='denim_jacket' and re.search(r'\b(?:denim|jean[ -]?jacket)\b',term,re.I):return False
    if subtype!='fleece_jacket' and re.search(r'\b(?:sherpa|teddy)\b',term,re.I) and 'fleece_surface' not in supported_features(facts,subtype,trusted):return False
    if subtype=='fleece_jacket' and re.search(r'\bcardigan\b',term,re.I):return False
    if re.search(r'(?i)\b(?:pea[ -]?coats?|over[ -]?coats?)\b',term) and (subtype not in ('coat','trench') or 'length_long' not in supported_features(facts,subtype,trusted)):return False
    if subtype!='gilet' and re.search(r'(?i)\b(?:cardigan[ -]?jacket|waistcoat[ -]?jacket)\b',term):return False
    # A fleece-lined coat is not interchangeable with a fleece-surface coat.
    features=claim_features(term)
    if 'lining' in features:features.discard('fleece_surface')
    # Distinct visual alternatives are not synonyms: lapel != stand collar,
    # long sleeves != sleeveless, cropped != long. Reject misleading variants.
    sleeves=joined(facts,'sleeves')
    if re.search(r'(?i)\blong[ -]?sleeve',term) and 'long' not in sleeves:return False
    if re.search(r'(?i)\bshort[ -]?sleeve',term) and 'short' not in sleeves:return False
    if re.search(r'(?i)\bsleeveless\b',term) and 'sleeveless' not in sleeves and subtype!='gilet':return False
    collar=joined(facts,'collar')
    if re.search(r'(?i)\blapel\b',term) and 'lapel' not in collar:return False
    if re.search(r'(?i)\bstand[ -]?collar\b',term) and 'stand' not in collar:return False
    length=joined(facts,'length')
    length_term=re.sub(r'(?i)\b(?:long|short)[ -]?sleeves?\b','',term)
    if re.search(r'(?i)\b(?:long|longline|long[ -]?length)\b',length_term) and not re.search(r'\b(?:long|knee|calf)\b',length):return False
    if re.search(r'(?i)\b(?:cropped|crop)\b',term) and not re.search(r'\bcrop\b',length):return False
    if re.search(r'(?i)\boversized\b',term) and 'oversize' not in joined(facts,'fit'):return False
    if re.search(r'(?i)\bshort\b',length_term) and not re.search(r'(?i)\b(?:short|crop)\b',joined(facts,'length')):return False
    if re.search(r'(?i)\bdouble[ -]?breasted\b',term) and not re.search(r'(?i)\bdouble[ -]?breasted\b',joined(facts,'closure','construction')):return False
    if re.search(r'(?i)\b(?:duffle|duffel)\b',term) and 'duffle' not in joined(facts,'garment_type','construction'):return False
    if subtype in ('puffer','fleece_jacket','quilted_jacket') and re.search(r'(?i)\bcoats?\b',term):
        if re.search(r'(?i)\bcrop|\bshort\b',joined(facts,'length')):return False
    if re.search(r'(?i)\b(?:floral|christmas|snowflake|reindeer|checked|plaid|tartan)\b',term):
        if trusted.get('variant_count',1)>1 and not trusted.get('pattern_shared_across_variants'):return False
    available=supported_features(facts,subtype,trusted)
    if not features.issubset(available):return False
    if 'closure_zip' in features and re.search(r'\b(?:no|without)[ -]?zip\b',joined(facts,'closure')):return False
    if 'hood' in features and re.search(r'\b(?:no|without|unhooded|absent|none|hoodless)\b',joined(facts,'hood')):return False
    return True


def subtype_label(name):
    return {'cardigan':'针织开衫','gilet':'无袖马甲','fleece_jacket':'抓绒/泰迪夹克',
            'puffer':'蓬松填充外套','quilted_jacket':'绗缝夹克','trench':'风衣','parka':'派克外套',
            'coat':'大衣','blazer':'西装外套','bomber':'飞行员夹克','denim_jacket':'牛仔夹克',
            'jacket':'休闲夹克'}.get(name,'未确认')


def core_intent(phrase):
    """Different audience spelling isn't an independent keyword intent."""
    text=re.sub(r"(?i)\b(?:women['’]?s|womens|women|woman|ladies|lady|for|uk|the|a|an|outerwear|cozy|cosy|everyday|soft|casual)\b",' ',str(phrase or ''))
    synonym={'cozy':'cosy','waistcoat':'gilet','bodywarmer':'gilet','bodywarmers':'gilet','vest':'gilet',
             'gilets':'gilet','jackets':'jacket','coats':'coat','cardigans':'cardigan'}
    tokens=[synonym.get(t,t[:-1] if len(t)>5 and t.endswith('s') else t) for t in re.findall(r'[a-z]+',text.casefold())]
    return ' '.join(sorted(set(tokens)))
