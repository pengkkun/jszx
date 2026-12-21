"""Evidence-driven UK thermal trousers / leggings / tights title writer.

No UI changes: existing product + keyword + batch + review + XLSM flow.
Only the chosen catalogue category authorises garment identity. Photo evidence
is required for concrete features; seller titles and hot words are hints only.
"""
from __future__ import annotations
from collections import Counter
import hashlib
import itertools
import heapq
import random
import re
from .llm import chat,extract_json,_image_content,AIError
from .title_global_v093 import TITLE_MIN,TITLE_MAX,MOBILE_WINDOW,length_issues
from .policy_v080 import violating_brands
from .category_assignment_v100 import evaluate_selected_category
from .keyword_phrase_derivation_v100 import derive_keyword_phrase,IDENTITIES
from .winter_category_v101 import CATEGORIES,TARGET_KINDS,profile_for_category
from .testlog_v078 import event as test_event
from .attribute_sources_v108 import build_attribute_pool, verify_attribute_row
from .attribute_priority_v120 import (OPAQUE_FILLER, GENERIC_VISUAL_FILLER, FLEECE_CLAIM, fleece_lining_proof, generic_title_errors)
from .two_stage_format_v117 import audit as audit_title_slots, is_subphrase
from .title_word_cap import overused_words, word_cap_issues
from .winter_bottoms_semantics_v119 import appearance_flags, scene_allowed, garment_alias_allowed
from .winter_visual_signature_v103 import (observed_signature, visual_claim_errors, signature_covered, title_claims, _affirmative, _explicit_no_pattern, _lining_only_surface, lining_on_actual_garment)

VERSION='v121_uk_winter_bottoms_fleece_fluff_partial_photos'
VERSIONS={VERSION,'v120_uk_winter_bottoms_fleece_second_priority_bank_first','v119_uk_winter_bottoms_visual_style_scenes_word_cap','v118_uk_winter_bottoms_evidence_source_core_expansion','v111_uk_winter_bottoms_verified_core_cycle_and_activity','v110_uk_winter_bottoms_hero_first_core_cycle_source_roles','v109_uk_winter_bottoms_filter_audit_ai_attribute_retry','v108_uk_winter_bottoms_verified_multi_source_attributes','v107_uk_winter_bottoms_full_library_space_cycle','v106_uk_winter_bottoms_task63_motif_lining_cycle','v105_uk_winter_bottoms_task62_negative_visual_evidence','v104_uk_winter_bottoms_three_image_core_end_thermal',
          'v103_uk_winter_bottoms_visual_signature',
          'v102_uk_winter_bottoms_multi_source_umbrella',
          'v101_uk_winter_bottoms_source_audited'}
ARTICLE=re.compile(r'\b(?:for|with|and|of|the|womens?|ladies?|women|uk|wear|fashion)\b',re.I)
HARD_UNPROVEN=re.compile(r'(?i)\b(?:compression|medical|waterproof|snowproof|windproof|wind resistant|denier|\d+\s*d|anti[ -]?cellulite|thick|extra[ -]?thick|ultra[ -]?warm|squat[ -]?proof|slimming|tummy[ -]?control|maternity|seamless|organic|breathable|moisture[ -]?wicking|cashmere|silk|cotton|polyester|wool|pack\s*of|pairs?\s*pack)\b')
COLOUR=re.compile(r'(?i)\b(?:black|white|grey|gray|pink|red|blue|green|cream|navy|purple|beige|brown|yellow|gold|silver|orange|khaki|ivory|peach|lilac|teal|charcoal|taupe|camel|burgundy|tan|multi[ -]?colou?r)\b')
SIZE=re.compile(r'(?i)\b(?:size\s*\d+|plus[ -]?size|petite|\d+xl|xxl|xl|xs)\b')

# (field, regex in evidence, title phrase, independent feature key).
# Express only details clearly seen in one high-confidence field. Do not
# convert surface fabric appearance into verified material composition.
FEATURE_MAP={
 'waist_straps':[(r'\b(?:attached|side|waist)[ -]?(?:black )?straps?\b','Attached Waist Strap Detail','waist_straps')],
 'front_buttons':[(r'\b(?:two|double|2)[ -]?buttons?\b','Double Front Button Detail','button_detail'),(r'\bfront buttons?\b','Front Button Detail','button_detail')],
 'waist_drawstring':[(r'\bdrawstring\b','Drawstring Waist Detail','drawstring_detail')],
 'fabric_sheen':[(r'\b(?:subtle|slight|soft)?[ -]?(?:shine|shiny|sheen|lustre)\b','Subtle Fabric Sheen','surface_sheen')],
 'visible_seams':[(r'\b(?:visible|stitched|stitched[ -]?panel)[ -]?(?:seam|seams|panels?)\b','Visible Seamed Panel Detail','seam_detail')],
 'leg_shape':[(r'\b(?:flared?|boot[ -]?cut|bell[ -]?bottom)\b','Flared Leg Cut','leg_shape'),(r'\bwide(?:[ -]?leg)?\b','Wide Leg Cut','leg_shape'),(r'\bstraight\b','Straight Leg Cut','leg_shape')],
 'leg_fit':[(r'\b(?:slightly loose|slightly relaxed|relaxed)\b','Relaxed Leg Fit','leg_fit_relaxed'),(r'fitted through (?:upper|hip|thigh)','Fitted Through Upper Legs','fit'),(r'slim|close|tight|bodycon|skinny|fitted','Close Fitting Legs','leg_fit'),(r'\bwide\b','Wide Leg Fit','leg_fit')],
 'leg_length':[(r'full|ankle|long','Full Length Legs','leg_length'),(r'cropped|capri','Cropped Length','leg_length')],
 'ankle_length':[(r'ankle|full','Full Length Legs','leg_length')],
 'rise':[(r'high','High Waist Design','rise'),(r'mid','Mid Rise Waist','rise'),(r'low','Low Rise Waist','rise')],
 'waistband':[(r'\b(?:two|double|2) buttons?\b','Double Button Waist Detail','button_detail'),(r'\b(?:attached|side) (?:black )?straps?\b','Attached Waist Strap Detail','waist_straps'),(r'elastic.*drawstring|drawstring.*elastic','Elastic Drawstring Waist','waistband'),(r'\b(?:waist[ -]?(?:patch|badge)|stitched rectangular patch|patch at (?:the )?waistband)\b','Waist Patch Detail','waist_patch'),(r'belt[ -]?loops?','Visible Belt Loops','belt_loops'),(r'elastic','Elastic Waistband','waistband'),(r'wide','Wide Waistband','waistband'),(r'drawstring','Drawstring Waist','waistband')],
 'pockets':[(r'side','Side Pockets','pockets'),(r'zip','Zip Pockets','pockets'),(r'pocket','Practical Pockets','pockets')],
 'leg_cuffs':[(r'open|simple|uncuffed|plain|straight','Straight Open Hems','leg_cuffs'),(r'cuff|ribbed','Cuffed Ankle Hems','leg_cuffs')],
 'cuffs':[(r'uncuffed|plain','Plain Ankle Hems','leg_cuffs'),(r'cuff','Cuffed Ankle Hems','leg_cuffs')],
 'surface_texture':[(r'\b(?:slight|subtle) sheen\b','Subtle Fabric Sheen','surface_sheen'),(r'plush|fluff|fuzzy|shaggy|pillowy|cloud','Plush Fluffy-Look Texture','texture'),(r'ribb','Ribbed Surface Texture','texture'),(r'knit','Visible Knit Texture','texture'),(r'quilt','Quilted Surface Pattern','texture')],
 'fabric_surface':[(r'plush|fluff|fuzzy|shaggy|pillowy|cloud','Plush Fluffy-Look Texture','texture'),(r'ribb','Ribbed Surface Texture','texture'),(r'knit','Visible Knit Texture','texture'),(r'quilt','Quilted Surface Pattern','texture')],
 'surface_appearance':[(r'\b(?:slight|subtle|soft) (?:sheen|shine|lustre)\b','Subtle Surface Sheen','surface_sheen'),(r'whisker|fad(?:e|ed|ing)','Faded Wash with Visible Seam Detail','surface_detail')],
 'pattern':[(r'floral|flower','Floral Print Detail','pattern'),(r'strip','Contrast Stripe Detail','pattern'),(r'leopard','Leopard Print Detail','pattern'),(r'check|plaid|gingham|tartan','Plaid Check Pattern','pattern'),(r'solid|plain','Plain Colour Design','pattern')],
 'print':[(r'floral|flower','Floral Print Detail','pattern'),(r'strip','Stripe Print Detail','pattern'),(r'check|plaid|tartan|gingham','Plaid Check Pattern','pattern')],
 'fit':[(r'fitted through (?:hip|thigh)|fitted through upper','Fitted Through Hips and Thighs','fit'),(r'relaxed|loose','Relaxed Fit','fit'),(r'slim|snug','Slim Fit','fit')],
 'closure':[(r'zip','Zip Front Detail','closure'),(r'button','Button Fastening','closure')],
 'closures':[(r'\b(?:front )?button and drawstring\b','Button and Drawstring Waist','closure_detail'),(r'pull[ -]?on','Pull On Design','closure'),(r'zip','Zip Fastening Detail','closure'),(r'button','Button Fastening','closure')],
 'inner_lining_visible':[(r'fleece|plush|fluff|pile','Fluffy Inner Lining','lining'),(r'brushed','Visible Brushed Inner','lining')],
 'lining_visible':[(r'fleece|plush|fluff|pile','Fluffy Inner Lining','lining')],
 'sheerness_visible':[(r'sheer|transparent','Sheer Appearance','sheerness')],
 'foot_coverage':[(r'foot|toe','Full Foot Coverage','foot_coverage')],
}
CATEGORY_CORE={
 'UK女士保暖长裤':('Womens Trousers','Womens Winter Trousers'),
 'UK女士紧身裤':('Womens Leggings','Womens Fitted Legwear'),
 'UK女士连裤袜':('Womens Tights','Womens Hosiery'),
}
CATEGORY_NOUNS={
 'UK女士保暖长裤':re.compile(r'\b(?:trousers?|pants?|joggers?|bottoms?|sweatpants?|track[ -]?pants?)\b',re.I),
 'UK女士紧身裤':re.compile(r'\b(?:leggings?|jeggings?|legwear|bottoms?|pants?|underlayer)\b',re.I),
 'UK女士连裤袜':re.compile(r'\b(?:tights?|pantyhose|hosiery|legwear)\b',re.I),
}


def _norm(t):return ' '.join(re.findall('[a-z0-9]+',str(t).casefold()))


def _verified(raw):
    facts={}
    for key,item in (raw or {}).items():
        if not isinstance(item,dict):continue
        value=' '.join(str(item.get('value') or '').split())
        confidence=str(item.get('confidence') or '').casefold()
        quote=' '.join(str(item.get('evidence') or '').split())
        if value and quote and confidence in ('high','verified','documented') and not re.match(r'(?i)^(?:none|uncertain|unknown|not visible|unclear)$',value):
            if key in ('lining_visible','inner_lining_visible') and not lining_on_actual_garment(value,quote):
                continue
            facts[key]={'value':value,'confidence':'high','evidence':quote}
    return facts


def _vision_prompt(profile, photo_count=3):
    fields=profile.get('vision_fields') or []
    header=(f"Inspect {photo_count} available photograph(s) of ONE identical lower-body garment. "
            "Photo 1 is the first successfully loaded view; later photos may contain details. ")
    detail=("Compare only the supplied valid views; inspect silhouette, pattern, "
            "textured surface, waistband, hems and pockets. Do not infer anything from missing views. ")
    return header + detail + (
       "Only mark confidence high when at least one photo clearly supports the observation and none contradict it. "
       "If a feature is visible only on one photo, cite that photo number in evidence. "
       "Do not treat the word Thermal on the seller/category as visual evidence of fleece lining, fibres or tested insulation. "
       "Return one top-level set of merged field observations, not separate per-image top-level objects. "
       "Observe the EXACT photographed lower-body garment without trusting the product name. "
       "Reply JSON object. Each requested field should be {value,confidence,evidence}. "
       "Confidence 'high' only if the detail is clearly VISIBLE; otherwise 'uncertain'. "
       "Do not infer warmth, waterproofing, fibre composition, compression, denier, packaging, size or colour across variants from one image. "
       "Examine the MAIN signature appearance first: pattern (plaid/check/gingham/tartan versus stripes, floral or NO PRINT) and 3D surface texture (plush/fluffy/cloud-like raised pile versus flat smooth/ribbed fabric). "
       "Do NOT mistake raised fluffy/cloud-like texture for checked/plaid print; plaid requires intersecting grid/blocks visibly present. "
       "Inspect small printed or embroidered graphics precisely (plants, characters, animals, words like Ho Ho), and inspect turned-out cuffs for exposed inner pile/lining. Do not hallucinate an animal from a holiday plant illustration. If visible lining is fluffy, explicitly record its location and texture; don't infer fibre composition. Give exact positive visual evidence for signature features, or explicitly say 'none'. No invented softness of touch, fabric fibre or lining. "
       "Give concrete visible descriptions of construction, waist, length, cuffs, fit, printed theme, whether it covers feet. "
       "For tights distinguish waist-to-foot one-piece hosiery vs separate ankle-ending leggings. "
       "Observe these fields: " + ", ".join(dict.fromkeys(list(fields)+['pattern','surface_texture','surface_appearance','visual_signature'])) + ", plus visual_type, is_footed, is_footless, is_one_piece, sport_theme, flag_theme, holiday_theme. "
       "Do not suggest Opaque Appearance or generic Smooth Fabric Surface as title attributes; report concrete construction evidence instead. If fleece lining OR a clearly fluffy INNER lining is visible on the actual garment, report this with photo evidence; do not infer other fabric composition or warmth rating. "
       "If crop hides the feet, mark foot coverage uncertain. No Markdown. JSON only.")


def _evidence_summary(facts,product):
    verified=set();suggestions=[]
    for key,item in facts.items():
        value=item['value'].casefold()
        for pattern,phrase,feature in FEATURE_MAP.get(key,[]):
            if feature=='texture' and _lining_only_surface(value):continue
            if re.search(pattern,value,re.I) and _affirmative(value,re.compile(pattern,re.I)):
                # No patterned motif is authorised when a dedicated pattern
                # field explicitly says that the garment is plain/no-print.
                if feature=='pattern' and _explicit_no_pattern(facts):
                    continue
                if feature not in verified:
                    verified.add(feature)
                    suggestions.append({'phrase':phrase,'feature':feature,'source':f'AI主图:{key}',
                                       'evidence':item['evidence']})
                # Waist buttons and attached straps are independent visible
                # details, but two phrases for the same fabric sheen are not.
                if key not in ('waistband','closures'):break
    # Retain natural length alternatives for the same verified feature. Each
    # row retains its specific source field; the solver may choose only one.
    detail_rules=(
        ('waistband',r'\bwide\b.*\belastic(?:ized|ised|ated)?\b','Wide Elasticated Waistband','waistband'),
        ('waistband',r'\bwide\b.*\bflat\b.*\belastic(?:ized|ised|ated)?\b','Wide Flat Elasticated Waistband','waistband'),
        ('surface_texture',r'\bfine\s+knit\b.*\bribb','Fine Ribbed Knit Texture','texture'),
        ('leg_shape',r'\bslim\b.*\bstraight\b','Slim Straight Leg Silhouette','leg_shape'),
        ('leg_fit',r'\b(?:close[ -]?fitting|slim close fit|fitted)\b','Close Fitting Leg Silhouette','leg_fit'),
        ('leg_shape',r'\btapered\b','Tapered Leg Shape','leg_shape'),
        ('leg_length',r'\bankle[ -]?length\b','Ankle Length Design','leg_length'),
        ('foot_coverage',r'\b(?:full footed|covered to the foot|full foot coverage)\b','Enclosed Foot Design','foot_coverage'),
        ('pattern',r'\bhorizontal\b.*\bblock[ -]?stripes?\b','Horizontal Block Stripe Pattern','pattern'),
        ('pattern',r'\birregular\b.*\bblock[ -]?stripes?\b','Irregular Block Stripe Print','pattern'),
        ('closures',r'\bbelt\b.*\bbuckle\b','Belt with Buckle Detail','belt_detail'),
        ('surface_texture',r'\bfluffy\s+trim\b','Fluffy Trim Detail','trim_detail'),
        ('surface_appearance',r'\bgold scroll\b','Ornate Scroll Design','scroll_detail'),
    )
    for key,rx,phrase,feature in detail_rules:
        item=facts.get(key) or {}
        if _affirmative(item.get('value',''),re.compile(rx,re.I)):
            suggestions.append({'phrase':phrase,'feature':feature,'source':'AI主图:'+key,'evidence':item['evidence']})
            verified.add(feature)
    attrs=product.get('attributes') or {}
    trusted={k:str(v).strip() for k,v in attrs.items()
             if k.startswith('verified_') and str(v).strip()}
    seen={_norm(x['phrase']) for x in suggestions}
    # Trusted supplier fields are marked explicitly; copied Amazon titles and
    # unverified material/size columns are never promoted by this step.
    for key,phrase in [('verified_material', 'Verified Material'),('verified_thermal', 'Thermal Design')]:
        if key in trusted and _norm(phrase) not in seen:
            if key=='verified_thermal' and trusted[key].casefold() in ('true','yes','1'):
                suggestions.append({'phrase':'Thermal Design','feature':'thermal','source':f'可信字段:{key}',
                                    'evidence':trusted[key]});verified.add('thermal')
    # A flared leg may be fitted around the thigh without being a globally
    # 'Slim Fit' trouser. Preserve the photo-supported local observation.
    observed_shape=' '.join(str(facts.get(k,{}).get('value','')).casefold()
                            for k in ('leg_shape','leg_fit','fit'))
    if re.search(r'\b(?:flared?|boot[ -]?cut)\b',observed_shape) and re.search(
            r'\b(?:slim|fitted|close)[ -]?(?:through|around|at)[ -]?(?:the )?(?:upper|thigh)',observed_shape):
        for suggestion in suggestions:
            if suggestion.get('feature')=='fit' and suggestion.get('phrase')=='Slim Fit':
                suggestion['phrase']='Fitted Through Upper Legs'
    # Reject generic-map collisions with explicit negative visual evidence
    # (e.g. 'plain surface, NO checked print' must not become checked).
    suggestions=[x for x in suggestions if not visual_claim_errors(x['phrase'],facts)]
    # Signature descriptors from *verified visual fields* override generic
    # "pattern detail" and "knit texture" fillers, while retaining their source.
    signatures=observed_signature(facts)
    for sig in signatures:
        suggestions=[x for x in suggestions if x['feature']!=sig['feature'] or (x['phrase'] in ('Horizontal Block Stripe Pattern','Irregular Block Stripe Print') and sig['signature_key']=='pattern_striped')]
        suggestions.insert(0,sig)
        verified.add(sig['feature'])
        verified.add(sig['signature_key'])
    return suggestions,verified,trusted


def _label_conflicts(category,facts):
    checks=[]
    value=' '.join(f['value'].lower() for f in facts.values())
    # Only explicit, high-confidence contradictions; absence of visible feet
    # by itself is NEVER proof that tights are footless.
    if category=='UK女士连裤袜':
        footless=facts.get('is_footless',{}).get('value','').casefold()
        foot=facts.get('is_footed',{}).get('value','').casefold()
        if footless in ('yes','true') or foot in ('no','false') and re.search(r'ankle[ -]?ending|footless',value):
            checks.append('leggings')
    if category=='UK女士紧身裤' and re.search(r'\b(?:wide[ -]?leg|baggy)\b',facts.get('leg_shape',{}).get('value','').lower()):
        checks.append('trousers')
    if category=='UK女士保暖长裤' and re.search(r'\b(?:jumpsuit|dungarees|overalls)\b',facts.get('visual_type',{}).get('value','').lower()):
        checks.append('jumpsuit')
    return checks


def _feature_words(suggestions):
    aliases={'wide':'wide leg','high':'high waist','pocket':'pockets','stripe':'striped',
             'floral':'floral','fleece':'fleece lined','ribb':'ribbed','elastic':'elastic waistband',
             'ankle':'full length','straight':'straight leg','relaxed':'relaxed fit'}
    return {_norm(p) for x in suggestions for p in [x['phrase']]} | {_norm(x['feature']) for x in suggestions}


def _candidate_claims_valid(phrase,category,attributes,features,trusted,facts=None):
    low=phrase.casefold()
    if OPAQUE_FILLER.search(phrase) or GENERIC_VISUAL_FILLER.search(phrase):return False
    # Retail search contamination: these are not descriptions of one pair of leggings.
    if re.search(r'\b(?:scrubs?|sweat[ -]?bottoms?|horse[ -]?riding|equestrian|motorcycle|ballet|dancewear|medical|leather|leatherette|faux[ -]?leather|multi[ -]?packs?|multipacks?|packs?|bundles?|uniforms?|maternity|pregnancy)\b|\b[a-z]+(?:pocketswomen|leggingswomen|pantswomen|tightwomen)\b|\b(?:pocketswomen|leggingswomen|pantswomen|tightswomen)\b',low):return False
    if facts is not None and re.search(r'\bribbed\b',low):
        texture=' '.join(str(facts.get(k,{}).get('value','')) for k in ('surface_texture','fabric_appearance','surface','waistband','leg_cuffs'))
        if not _affirmative(texture,re.compile(r'\bribb(?:ed|ing)?\b',re.I)):return False
    if facts is not None and re.search(r'\b(?:fluffy|plush|fuzzy|teddy)\b',low) and not re.search(r'\b(?:trim|lining|lined)\b',low):
        surface=str(facts.get('surface',{}).get('value',''))+' '+str(facts.get('fabric_appearance',{}).get('value',''))+' '+str(facts.get('texture',{}).get('value',''))
        if re.search(r'(?i)\b(?:trim|band|border)\b',surface) and not re.search(r'(?i)\b(?:entire|overall|all[ -]over)\b.{0,30}\b(?:fluffy|plush|fuzzy)\b',surface):return False
    if facts is not None and not garment_alias_allowed(phrase,facts):return False
    if violating_brands(phrase):return False
    # Marketplace source-tail fragments may contain proprietary coined words.
    # Unsupported brand-like modifiers cannot be promoted by a length score.
    if re.search(r'\b(?:butterlift)\b',low):return False
    if re.search(r'\bwith\s+(?:large|small|big|wide|long|extra|new)\s*$',low):return False
    # Unsupported body-shaping and athletic-use claims are not generic nouns.
    if re.search(r'\b(?:scrunch(?:[ -]?butt)?|butt[ -]?lift(?:ing)?|bum[ -]?lift(?:ing)?|ruched[ -]?back|push[ -]?up)\b',low):
        if 'verified_scrunch_construction' not in features:return False
    if re.search(r'\b(?:workout|fitness|exercise|training|activewear|athletic|sports?)\b',low):
        if facts is None and 'sport_activity' not in features:return False
    if re.search(r'(?i)\b(?:pant|sweatpant)\b',low):return False
    if re.search(r'\bbase[ -]?layer\b',low) and (facts is None or not appearance_flags(facts)['leggings']):return False
    if _norm(phrase) in ('underlayer','base layer'):return False  # a role is not a stand-alone product core
    if re.search(r'\b(?:fat|fatty|obese|fat[ -]?pants|sexy|fetish)\b',low):return False
    if re.search(r'\b(?:lined|lining)\b',low) and not fleece_lining_proof(facts,trusted) and not any(re.search(r'(?i)\b(?:brushed|lining|lined)\b',f.get('value','')) and _affirmative(f.get('value',''),re.compile(r'\b(?:brushed|lining|lined)\b',re.I)) for k,f in (facts or {}).items() if k in ('inner_lining_visible','lining_visible')):return False
    if re.search(r'\b(?:softshell|denim)\b',low):
        documented=str(trusted.get('verified_material') or trusted.get('verified_outer_material') or '').casefold()
        if not re.search(r'\b(?:softshell|denim)\b',documented):return False
    # Reject dangling size fragments and grammatically stacked garment nouns.
    if re.search(r'\bplus\s*$|\b(?:pyjamas|pajamas)\s+(?:pants?|bottoms?|trousers?)\b',low):return False
    if re.search(r'\b(?:the|a|an)\s+(?:back|front)\s+for\b|\b(?:casual|stretchy|warm)\s+the\b',low):return False
    if re.search(r'\b(?:pj|pjs)\s+pants?\b',low):return False  # UK PJ Bottoms or Pyjama Bottoms, not US search-query stacking
    # These are search-query artefacts, not natural product descriptors.
    if re.search(r'\b(?:and[ -]+similar|similar[ -]+to|easy[ -]+to[ -]+wear|various[ -]+styles?|best[ -]+choice|fashion[ -]+trend|hot[ -]+sale|new[ -]+arrival|random[ -]+colou?r)\b',low):return False
    if re.search(r'\b(?:pants?|trousers?|joggers?|bottoms?|sweatpants?)\s+(?:and|or)\s+(?:similar|other|more)\b',low):return False
    if re.search(r'\b(?:pants?|trousers?|joggers?|bottoms?|sweatpants?)\s+(?:women|womens|ladies|high[ -]?waist(?:ed)?|low[ -]?waist(?:ed)?)\b',low):return False
    if re.search(r'\b(?:pants?|trousers?)\s+with\s+pockets?\s+(?:boot[ -]?cut|flared?)\b',low):return False
    if re.search(r'\b(?:pants?|trousers?|joggers?|bottoms?)\s+length\b',low):return False
    if re.search(r'\b(?:for women|for ladies)\s+(?:length|fit|style)\b',low):return False
    if re.search(r'^length\s+|\b(?:pants?|trousers?|joggers?|bottoms?)\s+(?:warm|winter|thermal)\s*$',low):return False
    if re.search(r'\b(?:women|ladies)\s*$',low) and not re.search(r'\bfor\s+(?:women|ladies)\s*$',low):return False
    if re.search(r'\b(?:womens?|ladies)\s+(?:pants?|trousers?)\s+(?:and|or)\b',low):return False

    if re.search(r'(?i)\b(?:men|mens|man|boys?|girls?|kids?|children|teens?|teenagers?|tweens?|youth|unisex|baby|babies)\b',low):return False
    # Old seller-search exports can contain unnatural or ambiguous fragments.
    if re.search(r'(?i)\b(?:pants?|trousers?|leggings?|tights?|jeggings?|joggers?|bottoms?)\s+(?:women|womens|ladies)\b',low):return False
    if re.search(r'(?i)^women\s+(?![\'’]s\b)|\bfor\s+(?:women|ladies)\s+(?:straight|wide|long|high|flared|bootcut|elastic)\b',low):return False
    if re.search(r'(?i)\bjeggings?\b',low):return False  # denim-look subtype needs separate proof
    # Source exports often contain machine-stacked category nouns or dangling
    # endings such as 'Pants Wide Leg Trousers' and 'for Women Pockets'.
    # Do not treat these as natural longtail phrases just to reach 180 chars.
    if len(re.findall(r'\b(?:pants?|trousers?|joggers?|bottoms?|leggings?|tights?)\b',low))>1:return False
    if re.search(r'\bfor[ -]+women[ -]+pockets?\b|\b(?:leggings?|tights?|pants?|bottoms?)\s+patterned\b',low):return False
    if re.search(r'\b(?:pants?|trousers?|leggings?)\s+(?:boot[ -]?cut|flared?[ -]?leg|wide[ -]?leg)\b',low):return False
    if re.search(r'\b(?:the|a|an)\s+(?:back|front)\s+for\s+(?:pants?|trousers?)\b|\bfor\s+(?:pants?|trousers?)\b',low):return False
    if re.search(r'\d',low):return False  # unverified counts/sizes such as '3x Pockets'
    # UK marker may appear once, including in a genuinely sourced holiday lead.
    if re.search(r'\b(?:tops?|shirts?)\s+and\s+(?:bottoms?|pants?|trousers?)\b|\b(?:two[ -]?piece|matching set|thermal set|pyjama set)\b',low):return False
    if HARD_UNPROVEN.search(low):return False
    if re.search(r'\bfleece\b',low) and not fleece_lining_proof(facts,trusted):return False
    # Factual high-impact claims are allowed only for the exact matching
    # pattern/appearance family, never a generic 'pattern' observation.
    for claim in title_claims(phrase):
        required=(claim if claim.startswith(('texture_','theme_','lining_')) else 'pattern_'+claim)
        if required not in features:return False
    if re.search(r'\b(?:hiking|walking|outdoor|skiing|snowboard|yoga|gym|running|cycling|training|work|workwear|office|business)\b',low):
        if facts is not None:
            if not scene_allowed(phrase,facts,trusted):return False
        elif 'sport_activity' not in features:return False
    if re.search(r'\b(?:ski[ -]?pants?|ski[ -]?trousers?|snowboard[ -]?pants?)\b',low) and 'sport_activity' not in features:return False
    if re.search(r'\b(?:snow[ -]?pants?|snow[ -]?trousers?)\b',low) and 'snow_trousers_visual' not in features:return False
    if re.search(r'\bcargo\b',low) and 'cargo_pockets' not in features:return False
    if COLOUR.search(low) or SIZE.search(low):return False # parent title variant-safe default
    if category=='UK女士连裤袜' and re.search(r'\b(?:leggings?|stockings?|trousers?|socks?)\b',low):return False
    if category=='UK女士紧身裤' and re.search(r'\b(?:tights?|pantyhose|joggers?|jogging[ -]?(?:pants?|bottoms?)|harem|parachute|palazzo|balloon|cargo|track[ -]?(?:pants?|bottoms?)|sweatpants?|flares?|flared|boot[ -]?cut|ski[ -]?pants?|trousers?|jeans?)\b',low):return False
    if category=='UK女士保暖长裤' and re.search(r'\b(?:tights?|pantyhose|leggings?|jumpsuits?|dungarees?|jeans?)\b',low):return False
    # Known factual descriptors must have a matching verified observation.
    claims={
      'wide leg':'shape_wide','flared':'shape_flared','bootcut':'shape_bootcut','boot cut':'shape_bootcut',
      'high waist':'rise','high waisted':'rise','high rise':'rise',
      'low waist':'rise','pockets':'pockets','pocket':'pockets',
      'ribbed':'texture','striped':'pattern','stripes':'pattern','floral':'pattern',
      'leopard':'pattern','fleece lined':'lining','fleece':'lining',
      'sheer':'sheerness','opaque':'opacity','footless':'foot_coverage',
      'warm':'thermal','winter':'thermal','thermal':'thermal',
      'christmas':'theme_christmas','halloween':'theme_halloween',
      'cheetah':'pattern_cheetah','tiger':'pattern_tiger',
      'zebra':'pattern_zebra','snake':'pattern_snake',
      'camouflage':'pattern_camouflage',
      'football':'sport_football','england':'flag_england','british flag':'flag_england',
    }
    for text,feature in claims.items():
        if re.search(r'(?<![a-z])'+re.escape(text)+r'(?![a-z])',low) and feature not in features:
            return False
    return True


def _conflicts_with_verified_construction(phrase, facts):
    """Reject mutually exclusive styles not safely expressible by a removal.

    A workbook may contain leggings, cropped trousers and tights together;
    source-level filtering alone cannot assert which shape an image shows.
    """
    text=phrase.casefold()
    def observed(key):return str(facts.get(key,{}).get('value') or '').casefold()
    length=observed('leg_length') or observed('ankle_length')
    shape=observed('leg_shape')+' '+observed('leg_fit')
    if re.search(r'full[ -]?length|ankle[ -]?length|to the ankles',length):
        if re.search(r'\b(?:capri|cropped|three[ -]?quarter|3/4[ -]?length|short[ -]?leg|short[ -]?length)\b',text):return True
    if re.search(r'cropped|capri|three[ -]?quarter',length):
        if re.search(r'\b(?:full[ -]?length|ankle[ -]?length|long[ -]?leg)\b',text):return True
    if re.search(r'tapered|narrowing toward|narrowed at ankle',shape) and re.search(r'\bstraight[ -]?(?:leg|cut)\b',text):return True
    if re.search(r'\brelaxed\b',shape) and not re.search(r'close[ -]?fitting|fitted through',shape):
        if re.search(r'\b(?:slim[ -]?fit|skinny|tight[ -]?fit)\b',text):return True
    if re.search(r'wide|loose|flared|bootcut',shape):
        if re.search(r'\b(?:skinny|skin[ -]?tight|super[ -]?slim|tapered[ -]?leg)\b',text):return True
    if re.search(r'flared|bootcut|boot[ -]?cut',shape):
        if re.search(r'\b(?:straight[ -]?leg|straight[ -]?cut|leggings?|joggers?|jogging[ -]?bottoms?|track[ -]?suit|track[ -]?pants?|sweat[ -]?pants?|tapered[ -]?leg)\b',text):return True
    # A relaxed STRAIGHT cut is not proof of a WIDE LEG silhouette.
    if (re.search(r'\bstraight\b',shape) and not re.search(r'\b(?:wide[ -]?leg|flared?|boot[ -]?cut)\b',shape)
        and re.search(r'\bwide[ -]?leg(?:ged)?\b',text)):
        return True
    if re.search(r'\bstraight(?:[ -]?leg)?\b',shape) and not re.search(r'wide|flared|bootcut',shape):
        if re.search(r'\b(?:flared|boot[ -]?cut|bell[ -]?bottom)\b',text):return True
    if re.search(r'\b(?:trousers?|jeans|pants?)\b',observed('visual_type')) and re.search(r'flared|bootcut|wide',shape):
        if re.search(r'\b(?:leggings?|tights?|pantyhose)\b',text):return True
    if re.search(r'close[ -]?fitting|skinny|tight[ -]?fitting',shape):
        if re.search(r'\b(?:wide[ -]?leg|baggy|loose[ -]?fit)\b',text):return True
    explicit_style=observed('garment_type')+' '+observed('visual_type')
    if (re.search(r'\b(?:sleepwear|pyjamas?|pajamas?|pjs?|nightwear)\b',text)
        and not re.search(r'\b(?:sleepwear|pyjamas?|pajamas?|pjs?|nightwear)\b',explicit_style)):
        return True
    if (re.search(r'\b(?:lounge[ -]?(?:pants?|trousers?|bottoms?)|loungewear)\b',text)
        and not re.search(r'\b(?:sleepwear|pyjamas?|pajamas?|pjs?|nightwear|lounge|loungewear)\b',explicit_style)):
        return True
    explicit_garment=observed('garment_type')+' '+observed('visual_type')
    # A fitted legging is not a tracksuit bottom/sweatpant.
    if (re.search(r'\bleggings?\b',explicit_garment)
        and re.search(r'\b(?:tracksuit[ -]?bottoms?|track[ -]?pants?|sweatpants?|joggers?)\b',text)):
        return True
    if (explicit_garment and
        re.search(r'\b(?:tracksuit[ -]?bottoms?|track[ -]?pants?)\b',text) and not
        re.search(r'\b(?:tracksuit[ -]?bottoms?|track[ -]?pants?)\b',explicit_garment)):
        return True
    # Appearance and elastic waistband alone do not make lounge/fleece/pyjama
    # trousers sweatpants. The source core must respect observed garment identity.
    if re.search(r'\b(?:joggers?|jogging[ -]?bottoms?|sweat[ -]?pants|track[ -]?pants)\b',text):
        if explicit_garment and not re.search(r'\b(?:joggers?|jogging[ -]?bottoms?|sweat[ -]?pants|track[ -]?pants)\b',explicit_garment):
            return True
    if (re.search(r'(?i)\b(?:joggers?|jogging[ -]?bottoms?|sweat[ -]?pants)\b',text)
        and re.search(r'(?i)\b(?:wide[ -]?leg|flared?|boot[ -]?cut)\b',shape)
        and not re.search(r'(?i)\b(?:joggers?|sweat[ -]?pants|jogging[ -]?bottoms)\b',explicit_garment)):
        return True
    # Recognised snow trousers with straight legs are not necessarily sweatpants,
    # joggers or pyjama trousers.  Reject unsupported garment substitutions.
    garment=observed('garment_type')+' '+observed('visual_type')
    if 'snow pants' in garment or 'snow trousers' in garment:
        if re.search(r'\b(?:joggers?|jogging[ -]?bottoms?|sweat[ -]?pants|pyjamas?|pajamas?|pjs?|sleepwear|nightwear|lounge[ -]?(?:pants?|trousers?|bottoms?)|track[ -]?suit)\b',text):return True
    cuffs=observed('leg_cuffs') or observed('cuffs')
    if re.search(r'\b(?:uncuffed|plain hem|open hem|straight hem|no cuffs?)\b',cuffs):
        if re.search(r'\b(?:cuffed|elasticated[ -]?cuffs?|ribbed[ -]?cuffs?)\b',text):return True
    if re.search(r'\b(?:cuffed|gathered[ -]?hem)\b',cuffs) and re.search(r'\b(?:open[ -]?hem|uncuffed)\b',text):return True
    return False


def _keyword_candidates(bank,category,facts,product,suggestions,features,trusted,diagnostics=None):
    kind=TARGET_KINDS[CATEGORIES[category]]
    provenance=[]
    counts=Counter()
    # Derive unsupported standalone modifiers from longtail AND hot queries.
    # Preserve every source, original form and deletion event.
    for item in bank:
        role=item.get('role')
        if role not in ('longtail','hot','traffic','core','attribute'):continue
        counts['scanned_roles']+=1
        phrase=' '.join(str(item.get('phrase') or '').split())
        if not phrase:continue
        for source in (item.get('sources') or ['当前品类词库'])[:1]:
            record=derive_keyword_phrase(phrase,source_ref=source,target_kind=kind,
                verified_features=features,variant_shared=True,variant_consensus=False)
            if not record['usable'] or not record['derived']:
                counts['derivation_rejected']+=1;continue
            derived=record['derived']
            if not _candidate_claims_valid(derived,category,suggestions,features,trusted,facts):
                counts['claim_rejected']+=1;continue
            if _conflicts_with_verified_construction(derived,facts):
                counts['construction_conflict']+=1;continue
            # A visible fluffy INNER lining is not a fluffy OUTER garment.
            # Nor may a confirmed jogger/sweatpant be relabelled a pyjama
            # simply because the only Christmas longtail mentions pyjamas.
            signatures=observed_signature(facts)
            keys={sig['signature_key'] for sig in signatures}
            if ('texture_plush' not in keys and re.search(r'(?i)\b(?:fluffy|plush|fuzzy|cloud[ -]?like)\b',derived)
                and not re.search(r'(?i)\b(?:lining|inner|inside|lined)\b',derived)):
                continue
            garment=' '.join(str(facts.get(k,{}).get('value','')).casefold()
                             for k in ('garment_type','visual_type'))
            if (not re.search(r'\b(?:pyjamas?|pajamas?|pjs?|sleepwear|nightwear)\b',garment)
                and re.search(r'\b(?:sweatpants?|joggers?|plush trousers|lounge trousers)\b',garment)
                and re.search(r'(?i)\b(?:pyjamas?|pajamas?|pjs?)\b',derived)):
                continue

            if role in ('core','longtail','hot','traffic') and not CATEGORY_NOUNS[category].search(derived):
                counts['missing_category_noun']+=1;continue
            # Hot words are candidates only, never independent proof.
            if role=='hot' or role=='traffic':role='longtail'
            provenance.append({'phrase':derived,'role':role,'source':source,
                    'original':phrase,'derivation':record,'source_role':item.get('role')})
    from .source_tail_v132 import gender_variant
    import json
    for item in list(provenance):
        if item['role']!='longtail':continue
        variant=gender_variant(item)
        if not variant or not _candidate_claims_valid(variant['phrase'],category,suggestions,features,trusted,facts):continue
        audit=dict(item['derivation']);audit['derived']=variant['phrase']
        audit['deleted']=list(audit.get('deleted') or [])+[{'fragment':item['phrase'],'dimension':'audience','reason':'仅移除重复性别词','result':variant['phrase']}]
        fields={k:audit.get(k) for k in ('original','source_ref','derived','deleted','target_kind')}
        audit['audit_sha256']=hashlib.sha256(json.dumps(fields,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        variant['derivation']=audit;provenance.append(variant)
    # stable unique phrases, core/longtail/attribute role kept
    seen=set();unique=[]
    for item in provenance:
        key=(item['role'],_norm(item['phrase']))
        if key in seen:continue
        seen.add(key);unique.append(item)
    counts['eligible']=len(unique)
    if diagnostics is not None:diagnostics.update(counts)
    return unique


def _pair_score(a,b,suggestions,original_title,signatures=()):
    title_hints=set(_norm(original_title).split())
    visual_tokens=set(_norm(' '.join(x['phrase'] for x in suggestions)).split())
    sa=set(_norm(a['phrase']).split());sb=set(_norm(b['phrase']).split())
    common={w for w in sa & sb if len(w)>3 and w not in ('women','womens','ladies','trousers','leggings','tights','pants','sets')}
    evidence_hits=len((sa|sb)&visual_tokens)
    hints=len((sa|sb)&title_hints)
    # Primary appearance beats first-in-sheet generic longtails. If neither
    # tail contains it, the attribute composer must still include it later.
    joined=a['phrase']+' '+b['phrase']
    hero_hits=sum(1 for sig in signatures if signature_covered(joined,sig))
    return 85*hero_hits+12*evidence_hits+min(5,hints)+min(5,len(sa|sb))-12*len(common)


def _format_title(parts):
    """UK shopping Title Case; does not alter wording or evidence provenance."""
    def present(text):
        words=str(text).strip(' ,').split()
        lowered={'for','with','and','of','the','to','in','a','an'}
        return ' '.join(('UK' if w.casefold()=='uk' else
                         w.lower() if i>0 and w.casefold() in lowered else
                         w[0].upper()+w[1:] if w else '') for i,w in enumerate(words))
    return ' '.join(present(x) for x in parts if str(x).strip(' ,'))



def _primary_verified_product(facts):
    """Return a photo-confirmed garment identity, never an unverified seller hint.

    Important: a visible flared outline or a verified jogger construction has
    to influence both longtail selection and CORE slots, not just title copy.
    """
    def field(name):return str(facts.get(name,{}).get('value','')).casefold()
    garment=field('garment_type')+' '+field('visual_type')+' '+field('leggings_vs_trousers')+' '+field('visual_signature')
    shape=field('leg_shape')
    if re.search(r'\b(?:snow[ -]?(?:trousers?|pants?))\b',garment):return 'snow'
    if re.search(r'\b(?:flare|flared|flaring|boot[ -]?cut|bell[ -]?bottom)\b',shape+' '+garment):return 'flared'
    # Do not infer joggers solely from a ribbed ankle cuff: garment identity
    # must explicitly confirm joggers / track pants / sweatpants.
    if re.search(r'\b(?:joggers?|track[ -]?pants?|sweat[ -]?pants?|jogging[ -]?bottoms?)\b',garment):return 'joggers'
    return ''


def _focal_phrase_matches(phrase,focus):
    phrase=str(phrase or '').casefold()
    patterns={
      'snow':r'\b(?:snow[ -]?(?:trousers?|pants?))\b',
      'flared':r'\b(?:flare|flared|flaring|boot[ -]?cut|bell[ -]?bottom)\b',
      'joggers':r'\b(?:joggers?|track[ -]?pants?|sweat[ -]?pants?|jogging[ -]?bottoms?)\b',
    }
    return bool(focus and re.search(patterns[focus],phrase))


# A core phrase need not have originally lived under an Excel "核心词" header.
# If a vetted longtail contains an EXACT contiguous independent product query,
# the original Excel source and source role remain attached.  No LLM-generated
# synonym, brand, unsupported fabric, activity or garment identity is admitted.
SOURCE_CORE_PATTERNS=(
    r"\b(?:womens?|ladies?)\s+(?:trousers?|leggings?|joggers?|tights?|bottoms?|pants?)\b",
    r"\b(?:pyjamas?|pajamas?|sleepwear|lounge)\s+(?:trousers?|pants?|bottoms?)\b",
    r"\b(?:flared?|boot[ -]?cut|bell[ -]?bottom|wide[ -]?leg|straight[ -]?leg)\s+(?:trousers?|pants?|bottoms?|leggings?)\b",
    r"\b(?:yoga|gym|fitness|sports?|workout|athletic|activewear)\s+(?:pants?|trousers?|leggings?|bottoms?|joggers?)\b",
    r"\b(?:underlayer|base[ -]?layer)\s+(?:leggings?|pants?|bottoms?)\b",
    r"\b(?:casual)\s+(?:pants?|trousers?|bottoms?|leggings?)\b",
    r"\b(?:checked|plaid|drawstring|thermal|warm|winter|high[ -]?waist(?:ed)?|full[ -]?length|footed|ribbed)\s+(?:trousers?|pants?|bottoms?|leggings?|tights?|hosiery)\b",
    r"\b(?:flared?|boot[ -]?cut|wide[ -]?leg)\s+(?:yoga|sports?|gym)\s+(?:pants?|trousers?|leggings?)\b",
)
SOURCE_CORE_RX=[re.compile(p,re.I) for p in SOURCE_CORE_PATTERNS]


def _source_derived_cores(rows,category,facts,suggestions,derived_features,trusted):
    """Evidence-screened *source substring* alternatives for scarce core banks."""
    seen=set()
    for row in rows:
        if row.get('role') not in ('longtail','core','hot','traffic'):
            continue
        whole=str(row.get('phrase') or '')
        for rx in SOURCE_CORE_RX:
            for match in rx.finditer(whole):
                phrase=_format_title([match.group(0)])
                key=_norm(phrase)
                if key in seen or key in ('bottoms','pants','pant') or not CATEGORY_NOUNS[category].search(phrase):
                    continue
                if row.get('source_role')!='core' and key==_norm(whole):continue
                seen.add(key)
                if _conflicts_with_verified_construction(phrase,facts):
                    continue
                if not _candidate_claims_valid(phrase,category,suggestions,derived_features,trusted,facts):
                    continue
                yield {'phrase':phrase,'role':'core','source':row.get('source'),
                       'origin_kind':'source_core_fragment',
                       'source_role':row.get('source_role') or row.get('role'),
                       'derived_from':whole,
                       'core_derivation':{'source_phrase':whole,
                          'matched_subspan':match.group(0),
                          'source_ref':row.get('source'),
                          'rule':'verbatim_contiguous_approved_core'}}


def _rank_core_paths(rows,category,facts,fallback_core,suggestions,derived_features,trusted,*,all_variants=False):
    """Rank EVERY admissible source core by concrete visual garment type.

    'Base Layer Bottoms' is not a safe substitute for a visibly identified
    jogger or flared trouser. Keep source-backed independently distinct nouns.
    """
    focus=_primary_verified_product(facts)
    candidate=[{'phrase':fallback_core,'source':'人工指定类目档案','role':'core'}]
    for row in rows:
        if row.get('role')!='core' or not CATEGORY_NOUNS[category].search(row.get('phrase','')):continue
        phrase=str(row['phrase'])
        # Bare 'Bottoms'/'Pants' is too broad in UK retail language to be an
        # independent, informative core intent (especially for leggings).
        if _norm(phrase) in ('bottoms','pants','pant'):continue
        if re.search(r'(?i)\b(?:base[ -]?layer|jeggings?|pantyhose|shaping|tummy|slimming)\b',phrase):continue
        if _conflicts_with_verified_construction(phrase,facts):continue
        if not _candidate_claims_valid(phrase,category,suggestions,derived_features,trusted,facts):continue
        candidate.append({**row,'phrase':_format_title([phrase])})
    candidate.extend(_source_derived_cores(rows,category,facts,suggestions,derived_features,trusted))
    seen=set();unique=[]
    for x in candidate:
        key=_norm(x['phrase'])
        if key not in seen and key:
            seen.add(key);unique.append(x)
    def score(x):
        phr=x['phrase'].casefold()
        matched=int(_focal_phrase_matches(phr,focus))
        noun=int(bool(re.search(r'\b(?:trousers?|joggers?|sweatpants?|pants?)\b',phr)))
        concrete=int(bool(re.search(r'\b(?:flared?|boot[ -]?cut|snow|joggers?|sweatpants?|yoga|gym|sports?)\b',phr)))
        malformed=int(bool(re.search(r'\b(?:for women uk|teen|similar|layer|gym)\b',phr)))
        # A single truthful core such as Joggers is preferable to another
        # inaccurate multiword source keyword.
        explicit=(x.get('origin_kind')!='source_core_fragment')
        # Source-backed core columns win a tie, but an admissible longtail
        # fragment can supply a genuinely distinct query intent.
        uk_fit=(int('trousers' in phr) if category=='UK女士保暖长裤' else
                int('leggings' in phr or 'yoga pants' in phr))
        return (matched,concrete,uk_fit,noun,-malformed,int(explicit),-abs(len(phr)-21),bool(x.get('source')))
    unique.sort(key=score,reverse=True)
    if all_variants:
        sourced=[r for r in unique if r.get("source")!="人工指定类目档案"]
        return sourced or unique,focus
    # Reserve some slots for alternate semantic families and fallback.
    result=[];family_counts={}
    for row in unique:
        family=_core_semantic_family(row['phrase'])
        if family_counts.get(family,0)>=1:continue
        result.append(row);family_counts[family]=family_counts.get(family,0)+1
        # Do not clip the complete verified core inventory before shortage audit.
    # Reserve a generic sourced core when every highly-ranked match is a
    # specific subtype. A generic-plus-specific pair is a genuine two-core
    # search cycle, not duplicate synonym spelling.
    if not any(_core_semantic_family(x['phrase'])=='generic_trousers' for x in result):
        general=next((x for x in unique if _core_semantic_family(x['phrase'])=='generic_trousers' and x.get('source')!='人工指定类目档案'),None)
        if general:result.append(general)
    # A fallback without a workbook source remains visibly marked as category-defined.
    # Never allow a missing source to be counted as a sourced Excel keyword.
    # Always keep one documented fallback when no more specific source is available.
    if not result:result=[candidate[0]]
    return result,focus

def _verified_core_shortage(tails, attributes, cores, *, all_core_count,
                             standard_search_exhausted=False, standard_candidates=0):
    """Core shortage must be independently supported, not inferred from short text."""
    if not standard_search_exhausted or standard_candidates:
        return False
    if not cores or len(attributes)<=2*len(cores):return False
    if len(cores)!=int(all_core_count or 0):return False
    families=[_core_semantic_family(c.get('phrase','')) for c in cores]
    if len(set(families))!=len(families):return False
    basic_parts,groups=_build_core_cycle(tails, attributes[:2*len(cores)], cores)
    return bool(groups and len(_format_title(basic_parts))<TITLE_MIN)


def _core_semantic_family(text):
    """A distinct *source keyword intent*, not every trouser noun collapsed.

    Same family means nearly identical search intent. Distinct *verified* groups
    (generic trousers, flared trousers, lounge trousers, joggers, sweatpants)
    may form independent attribute/keyword cycles, without repeating the same
    phrase under Women/Ladies/for Women spelling variants.
    """
    text=_norm(text)
    if re.search(r'\b(?:tights?|pantyhose|hosiery)\b',text):
        for rx,tag in ((r'\b(?:high[ -]?(?:waist(?:ed)?|rise))\b','rise'),(r'\bfooted\b','footed'),(r'\b(?:warm|winter|thermal)\b','thermal'),(r'\bribbed\b','ribbed'),(r'\b(?:fleece|lined)\b','lining'),(r'\b(?:sheer|opaque)\b','appearance')):
            if re.search(rx,text):return 'tights_'+tag
        return 'tights'
    # A verified qualifier plus a product noun is a distinct shopping query,
    # not simply an alternate spelling for bare 'leggings'.  However,
    # women's/ladies/for women variants still collapse into the same family.
    if re.search(r'\byoga\b',text):return 'yoga_pants'
    if re.search(r'\bleggings?\b',text):
        if re.search(r'\b(?:high[ -]?waist(?:ed)?|high[ -]?rise)\b',text):return 'leggings_high_waist'
        if re.search(r'\bfull[ -]?length\b',text):return 'leggings_full_length'
        if re.search(r'\b(?:warm|winter|thermal)\b',text):return 'leggings_thermal'
        return 'leggings'
    if re.search(r'\bjeggings?\b',text):return 'jeggings'
    if re.search(r'\b(?:flared?|boot[ -]?cut|bell[ -]?bottom)\b',text):return 'flared'
    if re.search(r'\b(?:ski|snowboard|snow)\b',text):return 'snow_trousers'
    if re.search(r'\b(?:gym|fitness)\b',text):return 'gym_pants'
    if re.search(r'\bcasual\b',text):return 'casual_trousers'
    if re.search(r'\b(?:sports?|workout|athletic|activewear)\b',text):return 'sports_pants'
    if re.search(r'\bunderlayer\b',text):return 'underlayer_leggings'
    if re.search(r'\b(?:pyjamas?|pajamas?|pjs?|sleepwear)\b',text):return 'pyjama_bottoms'
    if re.search(r'\b(?:lounge|loungewear)\b',text):return 'lounge_trousers'
    if re.search(r'\b(?:track[ -]?pants?)\b',text):return 'track_pants'
    if re.search(r'\b(?:sweat[ -]?pants?)\b',text):return 'sweatpants'
    if re.search(r'\b(?:joggers?|jogging[ -]?bottoms?)\b',text):return 'joggers'
    if re.search(r'\b(?:plush|fluffy|teddy)\b',text):return 'plush_trousers'
    if re.search(r'\b(?:wide[ -]?leg)\b',text):return 'wide_trousers'
    if re.search(r'\b(?:straight[ -]?leg)\b',text):return 'straight_trousers'
    if re.search(r'\b(?:check(?:ed)?|plaid)\b',text):return 'checked_trousers'
    if re.search(r'\bdrawstring\b',text):return 'drawstring_trousers'
    if re.search(r'\b(?:high[ -]?waist(?:ed)?)\b',text):return 'high_waist_trousers'
    if re.search(r'\bfull[ -]?length\b',text):return 'full_length_trousers'
    if re.search(r'\b(?:thermal|warm|winter)\b',text):return 'thermal_trousers'
    # normalise marketplace gender aliases: 'Womens Trousers' and
    # 'Trousers for Women' are the same generic search intent.
    return 'generic_trousers'


def _yoga_compatible_from_product(product):
    """Documented high-stretch/elastic compression permits yoga *use-case*.

    A drawstring/elastic WAIST alone is not fabric stretch evidence.
    A seller's historical title is only a hint, never the deciding evidence.
    """
    a=product.get('attributes') or {}
    normalized={_norm(k):str(v).strip().casefold() for k,v in a.items() if v is not None}
    def get(*keys):return ' '.join(normalized.get(_norm(k),'') for k in keys)
    explicit=get('verified_yoga_suitable','verified_yoga_use')
    if explicit in ('yes ','true ','1 ','yes','true','1'):return True
    # Amazon structured product fields imported from its fabric-stretch column,
    # plus explicitly verified supplier measurements (never keyword text).
    stretch=get('verified_high_stretch','verified_fabric_stretch','apparel_fabric_stretch','fabric_stretchability')
    compression=get('verified_compression','verified_high_compression')
    high_stretch=bool(re.search(r'\b(?:high[ -]?stretch|4[ -]?way[ -]?stretch|four[ -]?way|highly[ -]?stretchable)\b',stretch))
    high_stretch|=bool(re.search(r'\b(?:true|yes|1)\b',get('verified_high_stretch')))
    verified_compression=bool(re.search(r'\b(?:high|strong|true|yes|1|compression)\b',compression))
    return high_stretch or verified_compression


def _build_core_cycle(tails,attributes,cores,*,shortage=False):
    """2 attributes + 1 core, repeated, with no punctuation added.

    In a documented core shortage only, additional independently evidenced
    attributes may appear before the final core. The title ALWAYS ends in core.
    """
    if not cores or len(attributes)<2*len(cores):return [],[]
    parts=list(tails);groups=[];index=0
    for j,core in enumerate(cores):
        count=(len(attributes)-index if shortage and j==len(cores)-1 else 2)
        if count<2 or len(attributes)-index-count<2*(len(cores)-j-1):return [],[]
        chunk=list(attributes[index:index+count]); index+=count
        groups.append({'attributes':chunk,'core':core})
        parts.extend(x['phrase'] for x in chunk)
        parts.append(core['phrase'])
    if index!=len(attributes):return [],[]
    return parts,groups


def _rank_pairs_full_library(longs,suggestions,hint,signatures,*,keep=3500,focus=''):
    """Score every eligible source-tail pair using precomputed evidence masks.

    All source tails are examined and every pair is compared for normal UK
    catalogue sizes. Precomputation keeps the exhaustive O(n²) pass bounded;
    only the top ``keep`` pairs proceed to expensive title composition.
    """
    evidence=set(_norm(' '.join(x['phrase'] for x in suggestions)).split())
    hints=set(_norm(hint).split())
    evidence_idx={w:i for i,w in enumerate(sorted(evidence))}
    hint_idx={w:i for i,w in enumerate(sorted(hints))}
    skip={'women','womens','ladies','trousers','leggings','tights','pants','sets'}
    records=[]
    for row in longs:
        phrase=row['phrase'];words=set(_norm(phrase).split())
        evidence_mask=sum(1<<evidence_idx[w] for w in words&evidence)
        hint_mask=sum(1<<hint_idx[w] for w in words&hints)
        signature_mask=sum(1<<k for k,sig in enumerate(signatures)
                           if signature_covered(phrase,sig))
        focal=bool(_focal_phrase_matches(phrase,focus))
        from .source_tail_v132 import has_gender
        gender=has_gender(phrase)
        features=words-skip
        base=(1200*int(focal)+85*signature_mask.bit_count()+12*evidence_mask.bit_count()
              +min(5,hint_mask.bit_count())+min(5,len(words)))
        records.append((phrase,words,features,evidence_mask,hint_mask,signature_mask,
                        focal,gender,base))
    heap=[];evaluated=0;eligible=0;n=len(records)
    for i in range(n):
        a,wa,fa,ema,hma,siga,foca,gendera,basea=records[i]
        for j in range(i+1,n):
            b,wb,fb,emb,hmb,sigb,focb,genderb,baseb=records[j]
            evaluated+=1
            if not (gendera or genderb):continue
            if len(a)+len(b)+1>MOBILE_WINDOW:continue
            eligible+=1
            score=(1200*int(foca or focb)+85*(siga|sigb).bit_count()
                  +12*(ema|emb).bit_count()+min(5,(hma|hmb).bit_count())
                  +min(5,len(wa|wb))-12*len(fa&fb)-110*int(gendera and genderb))
            rank=(score,-i,-j,i,j)
            if len(heap)<keep:heapq.heappush(heap,rank)
            elif rank>heap[0]:heapq.heapreplace(heap,rank)
    ranked=sorted(heap,reverse=True)
    usage={};pairs=[];extras=[]
    for score,_,__,i,j in ranked:
        row=(score,longs[i],longs[j])
        if usage.get(i,0)<12 and usage.get(j,0)<12:
            pairs.append(row);usage[i]=usage.get(i,0)+1;usage[j]=usage.get(j,0)+1
        else:extras.append(row)
    pairs.extend(extras)
    return pairs,{'source_longtails_examined':n,
                  'global_partner_index_size':n,
                  'pair_comparisons':evaluated,
                  'length_eligible_pairs':eligible,
                  'ranked_pair_pool':len(pairs),
                  'lexicon_full_scan':True,'all_pairs_compared':True,
                  'verified_primary_product':focus}



def _strict_cycles_provably_too_short(attributes, core_rows):
    """Safe maximum-length bound for ALL standard cycles, any N and order.

    Even a perfect 75-character opening, the longest available phrase in each
    independent attribute family and core intent cannot reach 180. This is a
    mathematical proof of standard impossibility, not a heuristic timeout.
    It is deliberately an OVERestimate: proving it insufficient is safe.
    """
    longest_attr={}
    for row in attributes:
        k=row.get('feature') or _norm(row.get('phrase',''))
        longest_attr[k]=max(longest_attr.get(k,0),len(row['phrase'])+1)
    longest_cores={}
    for row in core_rows:
        k=_core_semantic_family(row['phrase'])
        longest_cores[k]=max(longest_cores.get(k,0),len(row['phrase'])+1)
    attr_lengths=sorted(longest_attr.values(),reverse=True)
    core_lengths=sorted(longest_cores.values(),reverse=True)
    if len(attr_lengths)<2 or not core_lengths:return False
    for n in range(1,min(len(core_lengths),len(attr_lengths)//2)+1):
        upper=MOBILE_WINDOW+sum(attr_lengths[:2*n])+sum(core_lengths[:n])
        if upper>=TITLE_MIN:
            return False
    return True


def _budgeted_attribute_combinations(choices,prefix,core_paths,*,maximum=None,per_size=55):
    """Bounded beam across ALL independently verified features, not first 8.

    Keep shorter and longer partial options in separate length bins so a source
    term near the end of the lexicon can still contribute to a valid 180-195
    character composition without enumerating millions of permutations.
    """
    grouped={}
    for row in choices:
        grouped.setdefault(row['feature'],[]).append(row)
    groups=[]
    for feature,alternatives in grouped.items():
        alternatives=sorted(alternatives,key=lambda row:(
            row.get('origin_kind')!='excel_attribute',
            row.get('origin_kind')!='excel_longtail_fragment',
            -len(row['phrase'])))
        groups.append(alternatives[:2])
    # Rank all source feature families before the bounded combinatorial beam.
    # The prior first-16 slice silently discarded later but better photo matches.
    groups.sort(key=lambda alternatives:(
        -max((3 if x.get('origin_kind')=='excel_attribute' else
              2 if x.get('origin_kind')=='excel_longtail_fragment' else 1)
             + int(bool(x.get('signature_key')))*2 + int(x.get('priority',0) or 0)
             for x in alternatives),
        min((x.get('feature','') for x in alternatives),default='')))
    groups=groups[:24]
    # No fixed core-count ceiling: derive the maximum number of attribute
    # slots from the actual title space, shortest available attribute and
    # shortest eligible core phrase. The 180–195-character contract itself
    # determines how many complete cycles can physically fit.
    if maximum is None:
        shortest_attribute=min((len(x['phrase'])+1 for alternatives in groups for x in alternatives),default=1)
        shortest_core=min((len(x['phrase'])+1 for x in core_paths),default=1)
        maximum=max(2,(TITLE_MAX-len(prefix)-shortest_core)//max(1,shortest_attribute))
    max_n=min(int(maximum),len(groups))
    # Standard cycles use one core for every TWO attributes. Estimate the
    # complete core budget when pruning beams; estimating just one core
    # erroneously discards 3+ core cycles as too long.
    distinct_lengths={}
    for row in core_paths:
        family=_core_semantic_family(row['phrase'])
        distinct_lengths.setdefault(family,[]).append(len(row['phrase'])+1)
    min_core_lengths=sorted(min(x) for x in distinct_lengths.values())
    max_core_lengths=sorted((max(x) for x in distinct_lengths.values()),reverse=True)
    def cycle_distance(attr_count,attr_length):
        if not min_core_lengths:return TITLE_MAX
        n=max(1,attr_count//2)
        n=min(n,len(min_core_lengths))
        start=len(prefix)+attr_length+sum(min_core_lengths[:n])
        end=len(prefix)+attr_length+sum(max_core_lengths[:n])
        return max(0,start-188,188-end)
    # (selected rows, length, source score, hero score)
    states={0:[((),0,0,0)]}
    for alternatives in groups:
        new={n:list(records) for n,records in states.items()}
        for n,records in states.items():
            if n>=max_n:continue
            for picked,length,source,hero in records:
                for row in alternatives:
                    src=(2 if row.get('origin_kind')=='excel_attribute' else
                         1 if row.get('origin_kind')=='excel_longtail_fragment' else 0)
                    new.setdefault(n+1,[]).append((picked+(row,),length+len(row['phrase'])+1,
                                  source+src,hero+int(bool(row.get('signature_key')))))
        # Preserve distinct lengths and source types, not just the first few
        # short bank attributes. This is the key to 180-195 reachability.
        states={}
        for n,records in new.items():
            if n==0:states[n]=records;continue
            bins={}
            for record in records:
                key=(record[1]//9, min(5,record[2]//3))
                bucket=bins.setdefault(key,[])
                bucket.append(record)
            diverse=[]
            for bucket in bins.values():
                bucket.sort(key=lambda r:(-r[2],-r[3],-r[1]))
                diverse.extend(bucket[:4])
            if len(diverse)>210:
                diverse.sort(key=lambda r:(cycle_distance(n,r[1]),-r[2],-r[3]))
                diverse=diverse[:210]
            states[n]=diverse
    n_order=[];ordered={}
    for n in range(2,max_n+1):
        records=states.get(n,[])
        ranked=[]
        for picked,length,source,hero in records:
            donors=[_norm(x.get('derived_from','')) for x in picked if x.get('origin_kind')=='excel_longtail_fragment']
            if len(set(donors))!=len(donors):continue
            closest=cycle_distance(n,length)
            ranked.append(((closest,-source,-hero),picked))
        ranked.sort(key=lambda x:x[0])
        ordered[n]=[r[1] for r in ranked[:per_size]]
        if ranked:n_order.append(n)
    n_order.sort(key=lambda n:(ordered[n] and min(
        cycle_distance(n,sum(len(x['phrase'])+1 for x in pick))
        for pick in ordered[n][:5]),abs(n-5)))
    return n_order,ordered


def compose_from_bank(bank,category,visual,product,rng=None,*,thermal_category=False):
    """Bounded comparative candidate search; never stop at the first generic tail.

    Prefer source longtails; if no two verified independent longtails survive,
    keep a diagnostic draft, not an invented compliant listing.
    """
    if category not in CATEGORIES:raise ValueError('必须明确选择三个新裤装品类之一')
    facts=_verified(visual)
    from .testlog_v078 import replay_snapshot
    replay_snapshot('winter_source_bank',bank,facts)
    suggestions,features,trusted=_evidence_summary(facts,product)
    # The seller-selected UK Women's Thermal Bottoms category provides the
    # broad thermal/winter/warm semantic. It does not prove thick fabric,
    # actual insulation grade, fleece lining, fabric composition, or warmth tests.
    if thermal_category:
        features.add('thermal')
        suggestions.append({'phrase':'Warm Winter Style','feature':'thermal',
            'source':'用户指定类目:UK女士保暖裤',
            'evidence':'类目约定的广义保暖/冬季定位；不代表抓绒材质或实测温度',
            'role':'attribute','thermal_category_semantic':True})
    signatures=observed_signature(facts)
    fleece_proof=fleece_lining_proof(facts,trusted) if thermal_category else None
    # Meta derived from the verified observations, not from title words.
    # A generic holiday/flag/sport observation does not verify a specific
    # Christmas, Halloween, football or England keyword.
    for key,feature,markers in [
        ('holiday_theme','holiday',{'christmas':('christmas','xmas','santa','reindeer'),
                                   'halloween':('halloween','pumpkin')}),
        ('sport_theme','sport',{'football':('football','soccer')}),
        ('flag_theme','flag',{'england':('england flag','english flag','st george')})]:
        item=facts.get(key)
        if not item:continue
        value=item['value'].casefold()
        if re.search(r'(?i)^(?:no|none|absent|not visible)',value):continue
        for label,synonyms in markers.items():
            if any(word in value for word in synonyms):
                features.add(feature+'_'+label)
    # Verify shape *subtype* rather than reusing the generic leg_shape tag:
    # visible wide-leg construction is not evidence for a bootcut or flare.
    derived_features=set(features)
    garment_description=' '.join(facts.get(k,{}).get('value','').casefold() for k in ('garment_type','visual_type','visual_signature'))
    if re.search(r'\bsnow[ -]?(?:pants?|trousers?)\b',garment_description):
        derived_features.add('snow_trousers_visual')
        derived_features.add('snow trousers')
    shape_text=' '.join(facts.get(k,{}).get('value','').casefold() for k in ('leg_shape','leg_fit'))
    if re.search(r'\bwide[ -]?leg|\bwide\b',shape_text):derived_features.add('shape_wide')
    if re.search(r'\bboot[ -]?cut\b',shape_text):derived_features.update(('shape_bootcut','flared'))
    if re.search(r'\bflar(?:e|ed|ing)\b',shape_text):derived_features.update(('shape_flared','flared'))
    # The derivation dictionary recognises canonical text labels, while the
    # visual suggestion inventory uses internal feature keys. Pass both.
    if thermal_category:
        # The modifier-derivation engine uses canonical feature names, while
        # phrase claims are independently vetted by _candidate_claims_valid.
        derived_features.update(('thermal','warm','winter'))
    for a in suggestions:
        phrase=a['phrase'].casefold()
        if 'fleece' in phrase:derived_features.add('fleece lined')
        if 'high waist' in phrase:derived_features.add('high waist')
        if 'pockets' in phrase:derived_features.add('pockets')
        if 'wide leg' in phrase:derived_features.add('wide leg')
        if 'floral' in phrase:derived_features.add('floral')
        if 'strip' in phrase:derived_features.add('striped')
        if 'check' in phrase or 'plaid' in phrase:derived_features.update(('checked','plaid'))
        if 'fluff' in phrase or 'plush' in phrase:derived_features.update(('plush','fluffy'))
        if 'cloud' in phrase:derived_features.add('cloud-like')
        if 'elastic' in phrase:derived_features.add('stretch')
        if 'floral' in phrase:derived_features.add('floral')
    for detail,term in [('theme_christmas','christmas'),('theme_halloween','halloween'),
                        ('sport_football','football'),('flag_england','england')]:
        if detail in features:derived_features.add(term)
    for sig in signatures:
        if sig['signature_key']=='theme_christmas':
            derived_features.add('christmas')
        if sig['signature_key']=='lining_fluffy':
            derived_features.add('lining visible')
    derived_features.update(x['signature_key'] for x in signatures)
    # A high-confidence verified activity can safely allow its longtail; titles
    # and keywords alone never establish sport/activity suitability.
    activity=facts.get('sport_theme')
    if activity and re.search(r'(?i)\b(?:hiking|skiing|yoga|gym|running|cycling)\b',activity['value']):
        derived_features.add('sport_activity')
    if _yoga_compatible_from_product(product):
        derived_features.update(('sport_activity','yoga_compatible'))
    # Style aliases are evidence-gated by silhouette; visual photos cannot prove
    # sports performance or named running/cycling suitability.
    appearance=appearance_flags(facts)
    if appearance['leggings']:
        derived_features.update(('yoga','gym','sport_activity','sports_style','underlayer'))
    elif appearance['athletic_cut']:
        derived_features.update(('gym','sport_activity','sports_style'))
    # Rebuild the unified attribute pool from ALL user-selected Excel banks.
    # Workbook attribute cells have priority, verified contiguous source-tail
    # fragments are second, and visual AI wording is a documented fallback.
    attr_candidates,attr_stats=build_attribute_pool(
        bank,facts,thermal=thermal_category,trusted=trusted,
        visual_attributes=suggestions)
    screening_stats={}
    rows=_keyword_candidates(bank,category,facts,product,suggestions,derived_features,trusted,diagnostics=screening_stats)
    if len(attr_candidates)<2:
        return '',{'reason':'合规且有依据的属性词不足2个','verified_attributes':suggestions,'eligible_keywords':len(rows),'attribute_sources':attr_stats}
    fallback_core=CATEGORY_CORE[category][0]
    core_paths,focus=_rank_core_paths(rows,category,facts,fallback_core,suggestions,derived_features,trusted)
    longs=[x for x in rows if x['role']=='longtail' and len(x['phrase'].split())>=2]
    # New joint standard search: all screened core formulations are retained.
    all_cores,_=_rank_core_paths(rows,category,facts,fallback_core,suggestions,derived_features,trusted,all_variants=True)
    from .winter_constraint_v134 import solve_winter
    solved,solver_diag=solve_winter(longs,attr_candidates,all_cores,facts,visual,product,
            category,suggestions,derived_features,trusted,signatures,focus,thermal_category,fleece_proof)
    replay_snapshot('winter_screened_model',longs+attr_candidates+all_cores,facts,solved,solver_diag)
    if solved:
        return solved['title'],{'selected':solved,'constraint_search':solver_diag,
            'verified_visual_signatures':signatures,'attribute_sources':attr_stats,'screening_stats':screening_stats,
            'eligible_keywords':len(rows),'core_candidate_count':len(all_cores),
            'core_candidate_phrases':[x['phrase'] for x in all_cores],
            'core_candidate_provenance':[{'phrase':x['phrase'],'source':x.get('source'),'source_role':x.get('source_role')} for x in all_cores],
            'standard_search_exhausted':False,'standard_candidate_count':1,'evaluated_compositions':solver_diag['solutions_checked']}
    # The previous bounded composer is a compatibility search, not an exhaustion proof.
    # A confirmed holiday cannot fall back to a non-holiday opening.
    from .constraint_title_v134 import holidays_from_facts
    if holidays_from_facts(facts):
        return '',{'reason':'节日首长尾约束搜索未生成合规标题：'+str(solver_diag.get('status')),
                  'constraint_search':solver_diag,'eligible_keywords':len(rows),'attribute_sources':attr_stats,
                  'standard_search_exhausted':False,'core_candidate_phrases':[x['phrase'] for x in all_cores]}
    # even when no longtail survives, report a factual issue instead of inventing source
    if len(longs)<2:return '',{'reason':'当前类目下可用、已核实长尾不足2条',
                              'eligible_keywords':len(rows),'longtails':len(longs),
                              'verified_attributes':suggestions}
    hint=' '.join(product.get('source_title_hints') or [product.get('original_title') or ''])
    if 'snow_trousers_visual' in derived_features:
        hint+=' Snow Trousers Snow Pants Winter Trousers'
    # No Excel-row or source-tail prefix truncation: every word in the selected
    # merged bank participates in scoring, and ALL eligible pairs are scored.
    rough,full_scan_diag=_rank_pairs_full_library(longs,suggestions,hint,signatures,focus=focus)
    if rng is None:rng=random.Random()
    # Only truly equally rated finalists are random; source order is irrelevant.
    grouped=[]
    for score,group in itertools.groupby(rough,key=lambda item:item[0]):
        tied=list(group)
        if len(tied)>1:rng.shuffle(tied)
        grouped.extend(tied)
    rough=sorted(grouped,key=lambda row:(-row[0],_norm(row[1]['phrase']),_norm(row[2]['phrase'])))
    focal_tail_available=any(_focal_phrase_matches(x['phrase'],focus) for x in longs)
    focal_core_available=any(_focal_phrase_matches(x['phrase'],focus) for x in core_paths)
    best=None;finalists=[];compared=0;distinct_finalist_pairs=set()
    standard_search_exhausted=False
    standard_candidate_count=0
    max_by_family={}
    for x in all_cores:
        f=_core_semantic_family(x["phrase"])
        if f not in max_by_family or len(x["phrase"])>len(max_by_family[f]["phrase"]):max_by_family[f]=x
    mathematically_impossible=_strict_cycles_provably_too_short(attr_candidates,list(max_by_family.values()))
    stage_diagnostics=[]
    for phase in ('standard','exception'):
        # An exception cannot start until every STANDARD candidate in the
        # available search universe was examined without finding one.
        if phase=='exception' and (finalists or not standard_search_exhausted):
            break
        best=None;finalists=[];distinct_finalist_pairs=set()
        stage_incomplete=(len(rough)>500 or full_scan_diag.get('length_eligible_pairs',0)>len(rough))
        stage_compared_before=compared
        # A rigorous upper bound can prove every possible normal N-cycle is
        # too short; then phase 1 is complete without an expensive enumeration.
        if phase=='standard' and mathematically_impossible:
            standard_search_exhausted=True
            stage_diagnostics.append({'phase':'standard','candidate_count':0,
                'search_exhausted':True,'proof':'every_standard_N_cycle_max_length_below_180',
                'compared_compositions':0,'longtail_pairs_ranked':len(rough)})
            continue
        for score,a,b in rough[:500]:
            # Do not exchange a specific, sourced, visually correct longtail for
            # two generic tails merely because a generic pair is easier to pad.
            if focal_tail_available and not (_focal_phrase_matches(a['phrase'],focus) or
                                             _focal_phrase_matches(b['phrase'],focus)):
                continue
            # Exact photographed garment identity always leads the two sourced
            # longtails. Only otherwise is the audience-bearing source preferred.
            if (focus and _focal_phrase_matches(b['phrase'],focus)
                and not _focal_phrase_matches(a['phrase'],focus)):
                a,b=b,a
            elif (not _focal_phrase_matches(a['phrase'],focus)
                  and not _focal_phrase_matches(b['phrase'],focus)
                  and not re.search(r'(?i)\b(?:women|womens|ladies)\b',a['phrase'])
                  and re.search(r'(?i)\b(?:women|womens|ladies)\b',b['phrase'])):
                a,b=b,a
            # First selected longtail must best express the garment's hero.
            # Rank within the pair by visual signature, then accurate product kind.
            def tail_hero(x):
                def matches_signature(sig):
                    if signature_covered(x['phrase'],sig):return True
                    # 'Fluffy Pants' is relevant even when the fully verified
                    # signature is stronger ('Cloud-Like Fluffy Appearance').
                    if sig['signature_key']=='texture_plush':
                        return bool(re.search(r'\b(?:fluffy|plush|fuzzy|teddy)\b',x['phrase'],re.I))
                    return False
                return (int(_focal_phrase_matches(x['phrase'],focus))*10+
                        sum(int(matches_signature(sig))*(6 if sig['feature'] in ('pattern','texture','theme','lining') else 3)
                            for sig in signatures))
            if tail_hero(b)>tail_hero(a):a,b=b,a
            from .source_tail_v132 import order_gender_first,has_gender
            a,b=order_gender_first(a,b)
            if not has_gender(a['phrase']):continue
            if a.get('audience_derivation_v132',{}).get('original',a['phrase']).casefold()==b.get('audience_derivation_v132',{}).get('original',b['phrase']).casefold():continue
            prefix=_format_title([a['phrase'],b['phrase']])
            if len(prefix)>MOBILE_WINDOW:continue
            used=set(_norm(prefix).split())
            meaning_roots={
                'thermal':{'thermal','warm','winter'}, 'fit':{'relaxed','slim','snug','tight'},
                'leg_shape':{'wide','flared','flare','bootcut','boot','cut','straight'},
                'leg_fit':{'slim','fitted','tight'},
                'texture':{'ribbed','knit','quilted'}, 'opacity':{'opaque','sheer'},
                'leg_length':{'full','ankle','cropped','capri'},
                'lining':{'fleece','lined','lining','brushed'},
                'waistband':{'elastic','drawstring','waistband'},
                'rise':{'rise','waist','waisted'},
                'pattern':{'floral','striped','stripe','stripes','leopard','checked','print'},
                'pockets':{'pocket','pockets'}, 'foot_coverage':{'foot','toe','footed'},
                'leg_cuffs':{'cuffs','cuffed','hem','hems'},
                'scene_yoga':{'yoga'}, 'scene_gym':{'gym','fitness'},
                'scene_sport':{'sport','sports','workout','activewear','athletic'},
                'scene_running':{'running'}, 'scene_cycling':{'cycle','cycling'},
                'scene_hiking':{'hiking'}, 'scene_walking':{'walking'},
            }
            attr_pool=[]
            for original_item in attr_candidates:
                item=original_item
                # A source tail may already say 'Fluffy' while the image signature
                # also verifies a cloud-like silhouette. Reuse the complementary
                # cloud descriptor, not the word Fluffy twice. Audited AI evidence
                # stays bound to the original visual-signature source.
                if item.get('signature_key')=='texture_plush' and 'cloud' in item['phrase'].casefold():
                    has_cloud=bool(re.search(r'\b(?:cloud[ -]?like|cloudy|pillowy)\b',prefix,re.I))
                    has_fluff=bool(re.search(r'\b(?:fluffy|plush|fuzzy|shaggy|pile|fur|teddy)\b',prefix,re.I))
                    if has_fluff and not has_cloud:
                        item={**item,'phrase':'Cloud-Like Appearance',
                              'signature_derived_from':original_item['phrase'],
                              'signature_component':'cloud_appearance_only'}
                    elif has_cloud and not has_fluff:
                        item={**item,'phrase':'Fluffy Textured Appearance',
                              'signature_derived_from':original_item['phrase'],
                              'signature_component':'fluffy_surface_only'}
                overlap=set(_norm(item['phrase']).split()) & used
                # An attribute may be sourced from a tail, but a specific seller
                # feature must not be reused after the selected dual-longtail
                # has already consumed that same feature.
                if len(overlap)>=2 or (used & meaning_roots.get(item['feature'],set())):
                    continue
                # The precise source longtail cannot be used as both a full tail
                # and the donor of a smaller attribute in the same title.
                if (item.get('origin_kind')=='excel_longtail_fragment' and
                    _norm(item.get('derived_from','')) in {_norm(a['original']),_norm(b['original']),
                                                            _norm(a['phrase']),_norm(b['phrase'])}):
                    continue
                # If the chosen longtails already express a signature, its meaning
                # is occupied; never repeat the same feature as a filler attribute.
                if item.get('signature_key') and signature_covered(prefix,item):
                    continue
                # Standalone workbook attribute 'Plaid' must not repeat the same
                # verified motif already expressed in one of two lead longtails.
                if re.search(r'\b(?:check(?:ed)?|plaid|gingham|tartan)\b',prefix,re.I) and re.search(r'\b(?:check(?:ed)?|plaid|gingham|tartan)\b',item['phrase'],re.I):
                    continue
                if not _candidate_claims_valid(item['phrase'],category,suggestions,derived_features,trusted,facts):continue
                if visual_claim_errors(item['phrase'],facts) or _conflicts_with_verified_construction(item['phrase'],facts):continue
                attr_pool.append(item)
            # Scenario words may be sourced from many hot/longtail columns.
            # Admit ONE best evidenced scene FEATURE into attribute composition;
            # other verified scene queries remain available as tails/cores.
            # This prevents short Yoga/Gym/Sports tokens multiplying the beam.
            available_scenes={x['feature'] for x in attr_pool if x['feature'].startswith('scene_')}
            if available_scenes:
                is_legging=appearance_flags(facts)['leggings']
                preferred=('scene_yoga','scene_gym','scene_sport','scene_running','scene_cycling',
                           'scene_hiking','scene_walking') if is_legging else (
                           'scene_running','scene_cycling','scene_hiking','scene_walking',
                           'scene_sport','scene_gym','scene_yoga')
                top_scene=next((f for f in preferred if f in available_scenes),None)
                attr_pool=[x for x in attr_pool if not x['feature'].startswith('scene_')
                           or x['feature']==top_scene]
            if len(attr_pool)<2:continue
            # Reserve one candidate per verified independent feature, so dozens of
            # 'Thermal/Warm/Winter' source aliases cannot crowd out pockets/pattern.
            ordered=sorted(attr_pool,key=lambda x:(-int(x.get('priority',0)),
                              -int(x.get('importance',0)), -len(x['phrase']),_norm(x['phrase'])))
            by_feature={}
            for item in ordered:by_feature.setdefault(item['feature'],[]).append(item)
            choices=[]
            for feature,options in by_feature.items():
                source_options=[x for x in options if x.get('origin_kind')!='ai_visual']
                ai_options=[x for x in options if x.get('origin_kind')=='ai_visual']
                # One real Excel phrase + one visual equivalent; AI is only
                # considered when useful and is never mislabelled an Excel term.
                chosen=(source_options[:1]+ai_options[:1])
                if not chosen:chosen=options[:1]
                choices.extend(chosen)
                if len(choices)>=24:break
            choices=choices[:24]
            pair_compared=0
            # Compute length-feasible, feature-independent options BEFORE
            # spending the expensive evidence/structure validation budget.
            n_order,candidate_combos=_budgeted_attribute_combinations(
                choices,prefix,core_paths,maximum=None,per_size=55)
            for n in n_order:
                attempts_this_n=0
                for attr_choice in candidate_combos[n]:
                    attempts_this_n+=1
                    # Source-backed distinct cores only. Try normal two-attribute
                    # groups first. If shortage exists and the strict draft is <180,
                    # allow extra attributes between core slots/before last core.
                    remaining_chars=TITLE_MAX-len(prefix)-sum(len(x['phrase'])+1 for x in attr_choice)
                    shortest_core_chars=min((len(x['phrase'])+1 for x in core_paths),default=TITLE_MAX)
                    max_cores_by_length=max(0,remaining_chars//max(1,shortest_core_chars))
                    dynamic_core_limit=min(len(set(_core_semantic_family(x['phrase']) for x in core_paths)),
                                           len(attr_choice)//2,max_cores_by_length)
                    # Lead with evidenced distinguishing details rather than
                    # leaving the strongest attributes near the final keyword.
                    attr_choice=tuple(sorted(attr_choice,key=lambda x:(
                        -int(bool(x.get('signature_key'))),
                        -int(x.get('priority',0) or 0),
                        -int(x.get('importance',0) or 0),
                        -(x.get('origin_kind')=='excel_attribute'),
                        _norm(x['phrase']))))
                    for core_count in range(dynamic_core_limit,0,-1):
                        for original_core_choice in itertools.combinations(core_paths,core_count):
                            # More specific supported product noun should be last;
                            # with multiple cores, generic terms precede the hero core.
                            core_choice=tuple(sorted(original_core_choice,key=lambda c:(_focal_phrase_matches(c['phrase'],focus),len(c['phrase']))))
                            if (focal_core_available and not any(_focal_phrase_matches(c['phrase'],focus) for c in core_choice)
                                and not any(_focal_phrase_matches(t['phrase'],focus) for t in (a,b))):continue
                            if len(attr_choice)<2*core_count:continue
                            # Strong no-synonym stuffing: two cores sharing exactly
                            # the same product family cannot be used as padding.
                            key_families=[_core_semantic_family(c['phrase']) for c in core_choice]
                            if len(set(key_families))!=len(key_families):continue
                            # Fast exact character budget check before building any
                            # strings, groups or expensive evidence validators.
                            predicted=(len(prefix)+sum(len(x['phrase'])+1 for x in attr_choice)
                                       +sum(len(x['phrase'])+1 for x in core_choice))
                            if not TITLE_MIN<=predicted<=TITLE_MAX:continue
                            strict=(len(attr_choice)==2*core_count)
                            shortage=(phase=="exception" and not strict and _verified_core_shortage(
                                [a['phrase'],b['phrase']],list(attr_choice),list(core_choice),
                                all_core_count=len(set(_core_semantic_family(c['phrase']) for c in core_paths)),
                                standard_search_exhausted=standard_search_exhausted,
                                standard_candidates=standard_candidate_count))
                            if phase=="standard" and not strict:continue
                            if phase=="exception" and not shortage:continue
                            parts,groups=_build_core_cycle([a['phrase'],b['phrase']],
                                   list(attr_choice),list(core_choice),shortage=shortage)
                            if not parts:continue
                            if any(is_subphrase(c['phrase'],t['phrase'])
                                   for c in core_choice for t in (a,b)):
                                continue
                            # Product nouns may recur naturally; a distinctive
                            # modifier cannot be consumed in a lead tail or an
                            # attribute and again in a core phrase.
                            feature_markers=(
                                (r'\b(?:checked|checkered|plaid|tartan|gingham)\b', 'check'),
                                (r'\bdrawstring\b','drawstring'),
                                (r'\b(?:flared?|boot[ -]?cut)\b','flare'),
                                (r'\b(?:straight[ -]?leg)\b','straight'),
                                (r'\b(?:high[ -]?waist(?:ed)?)\b','highwaist'),
                                (r'\b(?:full[ -]?length)\b','fulllength'),
                                (r'\bcasual\b','casual'),
                                (r'\b(?:warm|winter|thermal)\b','thermal'),
                                (r'\byoga\b','yoga'),
                            )
                            seen_claims=set();same_claim=False
                            for phrase in ([a['phrase'],b['phrase']]+[x['phrase'] for x in attr_choice]+[x['phrase'] for x in core_choice]):
                                for rx,label in feature_markers:
                                    if re.search(rx,phrase,re.I):
                                        if label in seen_claims:same_claim=True
                                        seen_claims.add(label)
                            if same_claim:continue
                            # Warm/Winter/Thermal are one broad modifier family.
                            # A core may NOT sell that same feature again when
                            # an opening tail or another slot already used it.
                            thermal_rx=r'\b(?:thermal|warm|winter)\b'
                            if any(re.search(thermal_rx,c['phrase'],re.I)
                                   for c in core_choice) and sum(bool(re.search(thermal_rx,z,re.I))
                                   for z in ([a['phrase'],b['phrase']]+[x['phrase'] for x in attr_choice]+[x['phrase'] for x in core_choice]))>1:
                                continue
                            title=_format_title(parts)
                            compared+=1;pair_compared+=1
                            if overused_words(title) or generic_title_errors(title):continue
                            if FLEECE_CLAIM.search(title) and not fleece_lining_proof(facts,trusted):continue
                            if not TITLE_MIN<=len(title)<=TITLE_MAX:continue
                            if not re.search(r'(?i)\b(?:women|womens|ladies)\b',title):continue
                            if violating_brands(title):continue
                            if any(not signature_covered(title,sig) for sig in signatures):continue
                            if visual_claim_errors(title,facts):continue
                            if _conflicts_with_verified_construction(title,facts):continue
                            if any(_norm(x['phrase'])==_norm(y['phrase']) for x,y in itertools.combinations(attr_choice,2)):continue
                            feature_count=len({x['feature'] for x in attr_choice})
                            if feature_count!=len(attr_choice):continue
                            # Duplicated subfeatures are penalised in the final quality score.
                            all_slots=[a['phrase'],b['phrase']]+[x['phrase'] for x in attr_choice]
                            dup_keys=['button','drawstring','straps','straight leg','relaxed fit']
                            semantic_repeats=sum(max(0,sum(1 for slot in all_slots if re.search(r'(?i)\b'+re.escape(t)+r'\b',slot))-1) for t in dup_keys)
                            # Full traceable bank attribute > source longtail
                            # fragment > newly worded visual fallback. Exact
                            # product accuracy and visual signatures remain hard gates.
                            bank_relevance=sum(1 for x in attr_choice if x.get('origin_kind')=='excel_attribute')
                            fragment_relevance=sum(1 for x in attr_choice if x.get('origin_kind')=='excel_longtail_fragment')
                            earliest=min((title.casefold().find(w) for sig in signatures for w in
                               ('christmas','ho ho','fluffy','lining','plaid','checked','cloud-like','floral','striped')
                               if sig['feature'] in ('theme','pattern','texture','lining')
                               if title.casefold().find(w)>=0),default=195)
                            audience_count=len(re.findall(r'\b(?:women|womens|ladies)\b',title,re.I))
                            if audience_count>2:continue
                            category_nouns=len(re.findall(r'\b(?:trousers?|pants?|leggings?|bottoms?)\b',title,re.I))
                            uk_pants=len(re.findall(r'\bpants?\b',title,re.I))
                            core_text=' '.join(c['phrase'] for c in core_choice).lower()
                            core_bonus=(900 if _focal_phrase_matches(core_text,focus) else 0)
                            core_bonus-=80 if re.search(r'\b(?:lounge|sleepwear|pyjamas?|joggers?|tracksuit)\b',core_text) else 0
                            fleece_in_title=bool(FLEECE_CLAIM.search(title))
                            # Core matching remains first; confirmed Fleece Lined
                            # is the SECOND ranking priority for thermal products.
                            fleece_bonus=750 if fleece_proof and fleece_in_title else 0
                            ai_attr_count=len(attr_choice)-bank_relevance-fragment_relevance
                            gain=(core_bonus+score*10+feature_count*10+bank_relevance*85+fragment_relevance*55-ai_attr_count*45+fleece_bonus-abs(len(title)-188)*0.5
                                  -min(150,earliest)*0.35 -180*max(0,audience_count-1) -80*semantic_repeats
                                  -12*max(0,category_nouns-2) -7*uk_pants)
                            cand={'title':title,'score':gain,'tails':[a,b],
                                  'attributes':list(attr_choice),'visual_signatures':signatures,
                                  'terminal_core':core_choice[-1]['phrase'],
                                  'verified_primary_product':focus,
                                  'focal_tail_available':focal_tail_available,
                                  'focal_core_available':focal_core_available,
                                  'core_shortage_exception':bool(shortage),
                                  'fleece_proven':bool(fleece_proof),
                                  'fleece_lined_selected':bool(fleece_in_title),
                                  'fleece_evidence_source':(fleece_proof[0] if fleece_proof else ''),
                                  'source_backed_attribute_count':bank_relevance+fragment_relevance,
                                  'search_phase':phase,
                                  'core_roster_complete':True,
                                  'candidate_core_roster':[x['phrase'] for x in core_paths],
                                  'standard_search_exhausted':standard_search_exhausted,
                                  'standard_candidate_count':standard_candidate_count,
                                  'core_shortage_reason':('已优先使用可核实核心词，标准每组2属性循环仍不足180字符；'
                                           '仅在最后一组核心词之前补充独立已审核属性' if shortage else ''),
                                  'cycle_groups':groups,'cores':list(core_choice),
                                  'available_distinct_cores':len(set(_core_semantic_family(c['phrase']) for c in core_paths)),
                                  'verified_attributes':suggestions,'candidate_count':compared,
                                  'attribute_source_counts':{'excel_attribute':bank_relevance,
                                       'excel_longtail_fragment':fragment_relevance,
                                       'ai_visual':len(attr_choice)-bank_relevance-fragment_relevance}}
                            if best is None or cand['score']>best['score']:best=cand
                            finalists.append(cand)
                            distinct_finalist_pairs.add((_norm(a['phrase']),_norm(b['phrase'])))
                            if len(finalists)>60:
                                finalists.sort(key=lambda x:(-len(x['cores']),-x['score'],x['title']))
                                finalists=finalists[:45]
                    if attempts_this_n>120 or pair_compared>450 or compared>25000:
                        stage_incomplete=True
                        break
                if pair_compared>450 or compared>25000:
                    stage_incomplete=True
                    break
            # Rank the whole lexical source first, then compare several distinct
            # viable pairs; no stop at the first merely length-valid result.
            # Continue beyond the first valid title: require a diverse set of
            # ranked pair finalists before terminating the expensive composer.
            if (len(finalists)>=32 and len(distinct_finalist_pairs)>=8
                and max(len(c['cores']) for c in finalists)>=min(3,len(core_paths))):
                stage_incomplete=True
                break
            if compared>25000:
                stage_incomplete=True
                break
        stage_diagnostics.append({'phase':phase,'compared_compositions':compared-stage_compared_before,
             'candidate_count':len(finalists),'search_exhausted':not stage_incomplete,
             'longtail_pairs_ranked':len(rough),'pairs_reviewed_limit':min(500,len(rough))})
        if phase=='standard':
            standard_candidate_count=len(finalists)
            standard_search_exhausted=False  # legacy bounded search cannot certify exhaustion
        if finalists:break
    if best:
        # Standard two-attribute/core slots win over the documented shortage
        # exception whenever they produce a verified 180-195 char title.
        clean=[c for c in finalists if not c['core_shortage_exception']]
        pool=clean if clean else finalists
        # Among standard cycles, favour the maximum number of real,
        # non-synonymous sourced core terms, not the first generic shortcut.
        largest=max(len(c['cores']) for c in pool)
        pool=[c for c in pool if len(c['cores'])==largest]
        # After maximum real core count, confirmed fleece-lining wins if any
        # feasible standard candidate includes it. Then prefer MORE audited
        # Excel source attributes over synthetic vision padding.
        best=max(pool,key=lambda c:(int(c.get('fleece_proven',False) and c.get('fleece_lined_selected',False)),
                        c.get('source_backed_attribute_count',0),c['score']))
        same_quality=[c for c in pool if (c.get('fleece_lined_selected')==best.get('fleece_lined_selected')
                         and c.get('source_backed_attribute_count')==best.get('source_backed_attribute_count')
                         and c['score']>=best['score']-3)]
        if same_quality:best=sorted(same_quality,key=lambda c:(-c['score'],c['title']))[0]
        return best['title'],{'selected':best,'verified_visual_signatures':signatures,
                              'equivalent_valid_finalists':len(same_quality),
                              'evaluated_compositions':compared,
                              'search_stages':stage_diagnostics,
                              'standard_search_exhausted':standard_search_exhausted,
                              'standard_candidate_count':standard_candidate_count,
                              'scored_longtail_pairs':len(rough),'eligible_keywords':len(rows),
                              'attribute_sources':attr_stats,'screening_stats':screening_stats,
                              'core_candidate_count':len(core_paths),'constraint_search':solver_diag,'core_candidate_phrases':[x['phrase'] for x in core_paths],
                              'core_candidate_provenance':[{'phrase':x['phrase'],'source':x.get('source'),'derived_from':x.get('derived_from'),'source_role':x.get('source_role') or x.get('role')} for x in core_paths],
                              'focal_longtail_count':sum(_focal_phrase_matches(x['phrase'],focus) for x in longs),**full_scan_diag}
    return '',{'reason':('无法生成合规标题：标准循环尚未穷尽，拒绝启动补属性例外'
                        if not standard_search_exhausted else
                        '无法生成合规标题：已尝试全部本轮合规标准候选，且核心词不足例外未成立')+'；新模型状态：'+str(solver_diag.get('status'))+'（仅针对已准入词槽）',
              'constraint_search':solver_diag,'core_candidate_phrases':[x['phrase'] for x in core_paths],
              'core_candidate_provenance':[{'phrase':x['phrase'],'source':x.get('source'),'derived_from':x.get('derived_from'),'source_role':x.get('source_role') or x.get('role')} for x in core_paths],
              'evaluated_compositions':compared,'search_stages':stage_diagnostics,
              'standard_search_exhausted':standard_search_exhausted,
              'standard_candidate_count':standard_candidate_count,
              'scored_longtail_pairs':len(rough),
              'eligible_keywords':len(rows),'verified_attributes':suggestions,
              'attribute_sources':attr_stats,'screening_stats':screening_stats,**full_scan_diag,
              'verified_visual_signatures':signatures}


def validate_winter_title(title,assigned=None):
    """Regenerate locked source-bound title; edited text needs manual evidence review."""
    assigned=assigned or {};errors=list(length_issues(title))
    errors.extend('错误：'+detail for detail in generic_title_errors(title))
    if FLEECE_CLAIM.search(title):
        ctx=_verified(assigned.get('vision_facts') or {})
        if not fleece_lining_proof(ctx,assigned.get('trusted_product_attributes') or {}):
            errors.append('错误：Fleece Lined缺少实际可见抓绒内里或可信供应商证明')
    errors.extend('错误：'+detail for detail in word_cap_issues(title))
    if not title:return ['错误：标题为空']
    if assigned.get('writer_rule_version') not in VERSIONS:
        errors.append('错误：不是当前裤装规则的可验证标题版本');return errors
    if assigned.get('writer_rule_version')!=VERSION:
        errors.append('错误：旧版标题尚未执行v0.10.21新绒里证据及图片容错审核，需重新生成复核')
    selected=assigned.get('selected_composition') or {}
    if not selected:
        errors.append('错误：缺少可回溯的双长尾和词槽记录');return errors
    tails=list(selected.get('tails') or [])
    attributes=list(selected.get('attributes') or [])
    cores=list(selected.get('cores') or [])
    shortage=bool(selected.get('core_shortage_exception'))
    parts,expected_groups=_build_core_cycle(
        [x.get('phrase','') for x in tails],attributes,cores,shortage=shortage)
    if not parts or not expected_groups:
        errors.append('错误：不符合属性1、属性2、核心词1的循环结构')
    elif _format_title(parts)!=title:
        errors.append('错误：标题与原词槽及属性-核心词循环/来源锁定的文字不一致')
    audited=audit_title_slots(title,tails,selected.get('cycle_groups') or [],
                mode='exception' if shortage else 'standard',
                family=_core_semantic_family,
                available_cores=selected.get('candidate_core_roster'),
                authoritative_roster=bool(selected.get('core_roster_complete')),
                search_exhausted=bool(selected.get('standard_search_exhausted')),
                standard_candidates=int(selected.get('standard_candidate_count') or 0))
    errors.extend('错误：'+e for e in audited.errors)
    if selected.get('cycle_groups')!=expected_groups and assigned.get('writer_rule_version')==VERSION:
        errors.append('错误：保存的核心词循环与实际属性占用记录不一致')
    if not cores or not cores[-1].get('phrase'):
        errors.append('错误：缺少末尾核心商品词')
    elif not str(title).strip().casefold().endswith(str(cores[-1]['phrase']).strip().casefold()):
        errors.append('错误：标题必须以最后一个核心商品词结尾，不能在核心词后追加属性')
    if assigned.get('writer_rule_version')==VERSION:
        primary=_primary_verified_product(_verified(assigned.get('vision_facts') or {}))
        if primary and cores and not any(_focal_phrase_matches(x.get('phrase',''),primary) for x in (cores+tails)):
            errors.append('错误：主要商品裤型未进入经核实的双长尾或核心词槽：'+primary)
        if primary and selected.get('focal_tail_available') and not any(
                _focal_phrase_matches(x.get('phrase',''),primary) for x in tails):
            errors.append('错误：存在匹配主商品类型的来源长尾，却没有优先采用')
        if any(_conflicts_with_verified_construction(x.get('phrase',''),_verified(assigned.get('vision_facts') or {})) for x in tails+cores):
            errors.append('错误：长尾或核心词与当前图片的裤型或裤长冲突')
    if shortage:
        if not _verified_core_shortage([x.get('phrase','') for x in tails],attributes,cores,
                         all_core_count=int(selected.get('available_distinct_cores',0)),
                         standard_search_exhausted=bool(selected.get('standard_search_exhausted')),
                         standard_candidates=int(selected.get('standard_candidate_count') or 0)):
            errors.append('错误：核心词充足或标准循环已经达标，不允许额外插入属性')
    elif len(attributes)!=2*len(cores):
        errors.append('错误：核心词充足时每两项属性后必须有一个核心词')
    if assigned.get('writer_rule_version')!=VERSION:
        # Older drafts need a real reapproval under the current cycle schema.
        errors.append('错误：旧版本草稿尚未按v0.10.21新版属性证据规则重新审核，请重新生成')
    if assigned.get('category_review_required'):
        errors.append('错误：商品类目与高可信视觉证据冲突，需要人工核对')
    if len(selected.get('tails') or [])!=2:
        errors.append('错误：必须记录两条不同的来源长尾')
    if any(not x.get('source') or not x.get('phrase') for x in selected.get('tails') or []):
        errors.append('错误：选中的长尾缺少词表来源')
    # Re-check the immutable source-to-derived audit for each chosen keyword.
    import json
    for row in selected.get('tails') or []:
        from .source_tail_v132 import verify_gender_variant
        if not verify_gender_variant(row):errors.append('错误：长尾性别删减记录不一致')
        audit=row.get('derivation') or {}
        fields={'original':audit.get('original'),'source_ref':audit.get('source_ref'),
                'derived':audit.get('derived'),'deleted':audit.get('deleted'),
                'target_kind':audit.get('target_kind')}
        actual=hashlib.sha256(json.dumps(fields,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if actual!=audit.get('audit_sha256') or audit.get('derived')!=row.get('phrase'):
            errors.append('错误：原词删减来源指纹与当前候选不一致')
    attrs=selected.get('attributes') or []
    if len({x.get('feature') for x in attrs})!=len(attrs):
        errors.append('错误：属性词对同一已证实卖点重复占用')
    if assigned.get('writer_rule_version')==VERSION:
        # Independently recheck every exact Excel source/subspan and its
        # matching visible fact. Stored AI output is NOT proof of an Excel term.
        ctx=_verified(assigned.get('vision_facts') or {})
        supplier={(str(k)):str(v) for k,v in (assigned.get('trusted_product_attributes') or {}).items()}
        accepted_visual,_,_=_evidence_summary(ctx,{'attributes':supplier})
        acceptable_ai={( _norm(x['phrase']),x['feature']) for x in accepted_visual}
        if assigned.get('thermal_category_bound'):
            acceptable_ai.add((_norm('Warm Winter Style'),'thermal'))
            proof=fleece_lining_proof(ctx,supplier)
            if proof:
                acceptable_ai.add((_norm('Fleece Lined'),'lining'))
        for row in attrs:
            if OPAQUE_FILLER.search(str(row.get('phrase') or '')):
                errors.append('错误：Opaque Appearance 已列入全品类禁用属性')
            if row.get('origin_kind')=='ai_visual':
                original_phrase=row.get('signature_derived_from') or row.get('phrase')
                if (_norm(original_phrase),row.get('feature')) not in acceptable_ai:
                    errors.append('错误：AI补充属性不在当前高置信识图结果中：'+str(row.get('phrase','')))
                continue
            if not verify_attribute_row(row,ctx,
                    thermal=bool(assigned.get('thermal_category_bound')),trusted=supplier):
                errors.append('错误：属性缺少可复核的词表来源或对应图片证据：'+str(row.get('phrase','')))
        # A full source tail and its sub-attribute cannot consume the same
        # selected source phrase twice, even after keyword derivation.
        used_donors=set()
        tail_origins={_norm(t.get('original') or t.get('phrase')) for t in tails}
        for row in attrs:
            if row.get('origin_kind')!='excel_longtail_fragment':continue
            donor=_norm(row.get('derived_from'))
            if donor in tail_origins or donor in used_donors:
                errors.append('错误：同一长尾来源被重复提取或与已选双长尾复用')
            used_donors.add(donor)
    if violating_brands(title):errors.append('错误：出现禁止品牌词')
    if re.search(r'(?i)\b(?:tops?|shirts?)\s+and\s+(?:bottoms?|pants?|trousers?)\b|\b(?:two[ -]?piece|matching set|thermal set|pyjama set)\b',title):errors.append('错误：单件裤装不能写为上下装套装')
    verified_facts=_verified(assigned.get('vision_facts') or {})
    if selected.get('constraint_model_v134'):
        from .winter_constraint_v134 import feature as slot_features
        occupied=set()
        for role,row in [('first',tails[0])] if len(tails)==1 else ([('first',tails[0]),('second',tails[1])] if len(tails)==2 else []):
            used=slot_features(role,row)
            if occupied&used:errors.append('错误：双长尾重复占用商品特征')
            occupied|=used
        for group in selected.get('cycle_groups') or []:
            for role,row in [('attribute',a) for a in group.get('attributes',[])]+[('core',group.get('core') or {})]:
                used=slot_features(role,row)
                if occupied&used:errors.append('错误：已选词槽重复占用商品特征：'+str(occupied&used))
                occupied|=used
                if role=='core':
                    p=str(row.get('phrase',''));origin=row.get('origin_kind');source_role=row.get('source_role') or row.get('role')
                    if not row.get('source') or row.get('source')=='人工指定类目档案':errors.append('错误：新约束核心词缺少真实词库来源')
                    from .winter_bottoms_sources_v100 import winter_source_role
                    actual_role=winter_source_role(row.get('source'))
                    if actual_role and actual_role!=source_role:errors.append('错误：核心词来源角色与原始单元格不符')
                    if origin=='source_core_fragment':
                        deriv=row.get('core_derivation') or {};whole=str(deriv.get('source_phrase',''));sub=str(deriv.get('matched_subspan',''))
                        if not sub or _norm(sub)!=_norm(p) or sub.casefold() not in whole.casefold() or deriv.get('source_ref')!=row.get('source') or (source_role!='core' and _norm(whole)==_norm(p)):
                            errors.append('错误：核心词提取记录不真实或整条长尾冒充核心词')
                    elif source_role!='core':errors.append('错误：核心词来源角色不是核心词')
    if re.search(r'(?i)\b(?:fat|fatty|obese|sexy|fetish)\b',title):errors.append('错误：不自然或不适用的裤装搜索词')
    # Recheck finished English and specific snow claims without trusting the
    # generator's stored '0 issues' label or its previous filter decision.
    if re.search(r'(?i)\b(?:and[ -]+similar|easy[ -]+to[ -]+wear|best[ -]+choice|hot[ -]+sale)\b',title):
        errors.append('错误：标题含有词库搜索残片或不自然的营销填充语')
    if re.search(r'(?i)\bpant\b',title):
        errors.append('错误：标题存在不自然的单数Pant商品名词')
    verified_snow=' '.join(str(verified_facts.get(k,{}).get('value') or '').casefold()
                           for k in ('garment_type','visual_type','visual_signature'))
    if (re.search(r'(?i)\bsnow[ -]?(?:pants?|trousers?)\b',title)
        and not _affirmative(verified_snow,re.compile(r'\bsnow[ -]?(?:pants?|trousers?)\b',re.I))):
        errors.append('错误：使用Snow Trousers但缺少雪裤款式的图片证据')
    if not scene_allowed(title,verified_facts,assigned.get('trusted_product_attributes') or {}):
        errors.append('错误：标题场景词没有照片所示裤型/运动外观或可信场景证据')
    if not garment_alias_allowed(title,verified_facts):
        errors.append('错误：裤装核心类别或运动风格与真实裤型冲突')
    if re.search(r'(?i)\b(?:waterproof|snowproof|windproof)\b',title):
        verified_supplier=assigned.get('trusted_product_attributes') or {}
        if not verified_supplier.get('verified_waterproof_rating'):
            errors.append('错误：防水/防雪/防风功能未经可信资料证实')
    errors.extend(visual_claim_errors(title,verified_facts))
    # Hard visual contradictions: image evidence remains authoritative even
    # when a saved draft was produced by an older writer version.
    image_subtype=_resolve_winter_umbrella_category(verified_facts)
    if image_subtype=='UK女士保暖长裤' and re.search(r'(?i)\b(?:leggings?|tights?|pantyhose)\b',title):
        errors.append('错误：照片已识别为长裤/牛仔裤，标题不能写成Leggings/Tights')
    # Mandatory strongest visual features must survive even manual edits.
    for sig in observed_signature(verified_facts):
        if not signature_covered(title,sig):
            errors.append('错误：标题遗漏主图重点辨识特征：'+sig['phrase'])
    if _conflicts_with_verified_construction(title,verified_facts):
        errors.append('错误：标题的裤型或裤脚描述与主图高可信信息冲突')
    from .universal_title_contract import validate_universal_title
    errors.extend(validate_universal_title(title,assigned))
    return list(dict.fromkeys(errors))


def _resolve_winter_umbrella_category(facts):
    """Determine the actual subtype, prioritising garment construction.

    A fitted upper thigh on FLARED/BOOTCUT trousers must not reclassify the
    item as leggings.  The prior implementation did precisely that for task62.
    """
    def value(key):return str(facts.get(key,{}).get('value') or '').casefold()
    foot=value('is_footed');foot_cov=value('foot_coverage')
    visual=value('visual_type');garment=value('garment_type')
    footless=value('is_footless')
    if (foot in ('yes','true','footed') or 'toe to waist' in foot_cov or
            ('tights' in visual and 'legging' not in visual and footless not in ('yes','true'))):
        return 'UK女士连裤袜'
    shape=value('leg_shape');leg_fit=value('leg_fit')
    # Explicit silhouette or trousers/jeans construction overrules "fitted
    # through upper leg"; flares and bootcuts often fit closely at the thighs.
    if (re.search(r'flar(?:e|ed)|boot[ -]?cut|wide[ -]?leg|bell[ -]?bottom',shape) or
            re.search(r'flar(?:e|ed)|boot[ -]?cut|jeans|trousers|pants',visual+' '+garment)):
        return 'UK女士保暖长裤'
    if ('legging' in visual or 'legging' in garment or
            re.search(r'\b(?:tight[ -]?fitting|skinny|bodycon|close[ -]?fitting|skin[ -]?tight)\b',leg_fit)):
        return 'UK女士紧身裤'
    return 'UK女士保暖长裤'


def _umbrella_vision_profile():
    from .winter_category_v101 import profile_for_category
    profiles=[profile_for_category(cat,ready=True)
              for cat in ('UK女士保暖长裤','UK女士紧身裤','UK女士连裤袜')]
    merged=dict(profiles[0])
    merged['vision_fields']=list(dict.fromkeys(
        field for prof in profiles for field in prof.get('vision_fields',[])))
    return merged


# A second visual inspection is permitted only after a fully screened first
# generation failed. This is an extra evidence acquisition step, not permission
# to freely invent attributes or add functional/material claims for length.
SECOND_LOOK_FIELDS=frozenset(('waist_straps','front_buttons','waist_drawstring',
    'fabric_sheen','visible_seams','pockets','leg_cuffs','leg_shape','waistband'))

def _merge_second_look(base,extra):
    """Conservatively merge only image-cited high confidence observed details."""
    updated=dict(base or {});accepted=[]
    if not isinstance(extra,dict):return updated,accepted
    for field,entry in extra.items():
        if field not in SECOND_LOOK_FIELDS or field in updated or not isinstance(entry,dict):continue
        val=str(entry.get('value') or '').strip()
        ev=str(entry.get('evidence') or '').strip()
        conf=str(entry.get('confidence') or '').casefold()
        if conf not in ('high','verified') or len(val)<5 or len(ev)<14:continue
        if not re.search(r'(?i)\b(?:photo|image|view)\s*[123]\b',ev):continue
        if re.search(r'(?i)\b(?:no|none|not visible|uncertain|maybe|possibly|unknown)\b',val):continue
        if HARD_UNPROVEN.search(val):continue
        # Only carry additional details the deterministic evidence-to-phrase
        # mapping already supports; free-form LLM marketing text is ignored.
        if not FEATURE_MAP.get(field):continue
        if not any(re.search(pattern,val,re.I) for pattern,_,_ in FEATURE_MAP[field]):continue
        updated[field]={'value':val,'confidence':'high','evidence':ev}
        accepted.append(field)
    return updated,accepted


def _image_fact_retry(config,photos,known):
    """Retry only the surviving 1-3 verified photos on a failed first title search."""
    if not config or not photos:return {},'no_live_images'
    photo_parts=[]
    for index,part in enumerate(photos,1):
        # Reuse already-downloaded verified image bytes: no second network fetch.
        if not isinstance(part,dict) or part.get('type')!='image_url':return {},'invalid_photo'
        part=dict(part);part['image_url']={**part['image_url'],'detail':'high'}
        photo_parts.extend([{'type':'text','text':f'Image {index} (same SKU)'},part])
    known_fields={k:dict(value=v.get('value',''),confidence=v.get('confidence',''))
                  for k,v in (known or {}).items() if isinstance(v,dict)}
    prompt=("The first title search could not meet 180-195 characters without unsupported claims. "
      "Reinspect the available successful product images for ADDITIONAL INDEPENDENT, CLEARLY VISIBLE garment details. "
      "Do NOT aim to make a longer title by fabricating a feature. "
      "Only return genuinely new details, among fields waist_straps, front_buttons, "
      "waist_drawstring, fabric_sheen, visible_seams, pockets, leg_cuffs, leg_shape, waistband. "
      "Do not repeat, overwrite or contradict existing observations. "
      "Do not infer insulation, waterproofing, windproofing, fibre, thickness, weather rating or comfort. "
      "Return JSON {\"extra_fields\":{field:{\"value\":\"...\",\"confidence\":\"high/uncertain\","
      "\"evidence\":\"Photo N shows ...\"}}}. "
      "Use confidence high ONLY for unambiguous visibility, otherwise omit. "
      "Already known observations: "+str(known_fields))
    out=extract_json(chat(config,[{'role':'system','content':'Return conservative image-evidence JSON only.'},
        {'role':'user','content':[{'type':'text','text':prompt}]+photo_parts}],
        model=config.vision_model or config.model,max_tokens=1500,json_mode=True))
    return (out.get('extra_fields') or {}),'completed'


def generate_winter_listing(config,product,bank,category,*,vision_facts=None,rng=None):
    from .keyword_library_v102 import WINTER_CATEGORY
    umbrella=category==WINTER_CATEGORY
    profile=_umbrella_vision_profile() if umbrella else profile_for_category(category,ready=True)
    if not bank:raise ValueError('当前英国裤装类目词库为空，请从原关键词库导入英国裤装词表')
    required_photos=3 if umbrella else 1
    candidates=product.get('image_candidates') or product.get('images') or []
    photo_links=list(dict.fromkeys(str(s).strip() for s in candidates if str(s).strip()))[:required_photos]
    image=photo_links[0] if photo_links else None
    model_inspection=vision_facts is None
    image_parts=[];image_failures=[]
    if model_inspection:
        from .image_transport_v121 import prepare_images_for_vision
        image_parts,photo_links,image_failures=prepare_images_for_vision(candidates,target=required_photos)
        if not image_parts:
            raise AIError(f'{category}图片下载/送检准备均失败；已尝试{len(image_failures)}条同SKU链接，请检查图片地址或权限')
        image=photo_links[0]
        for index,part in enumerate(image_parts):
            part['image_url']['detail']='low' if index==0 else 'high'
        from .title_policy_v133 import prompt_for
        content=[{'type':'text','text':_vision_prompt(profile,len(image_parts))+prompt_for("bottoms")}]
        for index,part in enumerate(image_parts,1):
            content.extend([{'type':'text','text':f'Photo {index} of {len(image_parts)}: inspect only visible details in this successful view.'},part])
        message=[{'role':'system','content':'Return only evidence-grounded fashion visual JSON.'},
                 {'role':'user','content':content}]
        test_event('winter_three_images_sent',images_sent=len(image_parts),target=required_photos,
                   urls=photo_links,failed_links=image_failures,partial_success=len(image_parts)<required_photos)
        vision_facts=extract_json(chat(config,message,model=config.vision_model or config.model,
                                       max_tokens=2500,json_mode=True))
    facts=_verified(vision_facts)
    effective_category=_resolve_winter_umbrella_category(facts) if umbrella else category
    conflict=_label_conflicts(effective_category,facts)
    assessment=evaluate_selected_category(CATEGORIES[effective_category],user_selected=True,
                    visual_labels=(),high_confidence_conflicts=conflict)
    test_event('winter_bottoms_vision_evidence',category=category,
        confirmed_visual_fields={k:v['value'] for k,v in facts.items()},
        not_confirmed_fields={k:str(v.get('value','')) for k,v in vision_facts.items()
                              if isinstance(v,dict) and k not in facts},
        category_conflicts=conflict)
    seed=random.SystemRandom().randrange(2**48)
    rng=rng or random.Random(seed)
    title,diag=compose_from_bank(bank,effective_category,vision_facts,product,rng=rng,
                                 thermal_category=umbrella)
    # The v0.10.8 path stopped after a failed initial search. One additional
    # vision-backed attribute pass is now attempted on real API jobs only.
    retry_report={'attempted':False,'accepted_fields':[]}
    if not title and model_inspection and config is not None:
        retry_report['attempted']=True
        try:
            extra,reason=_image_fact_retry(config,image_parts,vision_facts)
            augmented,accepted=_merge_second_look(vision_facts,extra)
            retry_report.update(status=reason,accepted_fields=accepted)
            if accepted:
                vision_facts=augmented
                title,diag=compose_from_bank(bank,effective_category,vision_facts,product,rng=rng,
                                             thermal_category=umbrella)
        except (AIError,ValueError,TypeError,KeyError) as e:
            retry_report['status']='unavailable';retry_report['error']=str(e)[:160]
        test_event('winter_attribute_retry',**retry_report)
    selected=diag.get('selected') or {}
    test_event('winter_title_two_stage_decision',
        selected_mode=selected.get('search_phase') or 'failed',
        standard_search_exhausted=bool(diag.get('standard_search_exhausted')),
        standard_candidate_count=int(diag.get('standard_candidate_count') or 0),
        usable_core_phrases=diag.get('core_candidate_phrases') or [],
        tested_stages=diag.get('search_stages') or [],
        final_core_count=len(selected.get('cores') or []),
        selected_title=title,
        ordered_cycle_slots=[{'attributes':[a.get('phrase') for a in g.get('attributes',[])],
                              'core':g.get('core',{}).get('phrase')}
                             for g in selected.get('cycle_groups') or []],
        usable_core_provenance=diag.get('core_candidate_provenance') or [],
        decision_reason=diag.get('reason') or selected.get('core_shortage_reason') or 'standard_cycle_selected')
    assigned={'writer_rule_version':VERSION,'selected_keyword_category':category,
        'selected_site_locale':'en_GB','copy_mode':'long_title',
        'vision_facts':vision_facts,'category_review_required':assessment['manual_review'],
        'visual_subtype_used':effective_category,'source_bank_selection':'multi_uploaded_workbooks',
        'category_assessment':assessment,'selected_composition':selected,
        'composition_diagnostics':{k:v for k,v in diag.items() if k!='selected'},
        'ai_attribute_retry':retry_report,
        'verified_visual_signatures':observed_signature(facts),
        'source_title_hints':product.get('source_title_hints') or [],
        'image_url':image or '', 'inspection_image_urls':photo_links,
        'inspection_failed_links':image_failures,
        'inspection_image_count':len(photo_links) if model_inspection else 0,
        'inspection_target_count':required_photos,
        'vision_injected_for_offline_testing':not model_inspection,
        'three_image_policy':('try up to 3 same-SKU images; continue with 1 or 2 valid' if umbrella
                              else 'one successful same-SKU photo with URL fallback'),
        'thermal_category_bound':umbrella,
        'trusted_product_attributes':{k:str(v) for k,v in (product.get('attributes') or {}).items()
                 if (k.startswith('verified_') or k in ('apparel_fabric_stretch','fabric_stretchability')) and str(v).strip()},
        'image_selection':product.get('image_selection') or {},
        'global_title_min':TITLE_MIN,'global_title_max':TITLE_MAX,
        'selection_seed':seed}
    if title:
        issues=validate_winter_title(title,assigned)
        return title,assigned,issues
    # Fail closed: no fabricated or plausible-looking incomplete title.
    candidate='' 
    issues=['错误：'+diag.get('reason','未能构成经来源核验的双长尾标题')]
    issues.extend(length_issues(candidate))
    if assessment['manual_review']:issues.append('错误：商品类目与照片有明确冲突，需要人工核查')
    return candidate,assigned,issues
