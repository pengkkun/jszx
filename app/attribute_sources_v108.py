"""v0.10.8 -- one evidence-bound attribute pool across selected Excel libraries.

Order of consideration: uploaded workbook attribute cells, verified fragments of
unused longtail/hot searches, and documented image-derived descriptors. Original
Excel files remain distinct; each used phrase retains an immutable source audit.
Never treat keyword popularity or an old title as evidence of a visual fact.
"""
from __future__ import annotations
import hashlib
import json
import re
from .attribute_priority_v120 import (OPAQUE_FILLER, GENERIC_VISUAL_FILLER, fleece_lining_proof)
from dataclasses import dataclass


def normalize(text):
    return ' '.join(re.findall(r'[a-z0-9]+',str(text or '').casefold()))


@dataclass(frozen=True)
class Rule:
    key: str
    pattern: str
    feature: str
    evidence_fields: tuple[str,...]
    positive: str
    negative: str = ''
    require_thermal: bool = False
    require_trusted: str = ''
    require_scene: str = ''


# Requiring a *specific* fact protects against "no checks" -> "Checked" and
# against substituting leopard print merely because fluff was confirmed.
RULES = (
    # Use-scene words are candidates only when the observed cut or an explicit
    # verified activity supports them. One source word/phrase keeps Excel origin.
    Rule('yoga_scene',r'\byoga\b','scene_yoga',(),'',require_scene='Yoga'),
    Rule('gym_scene',r'\b(?:gym|fitness)\b','scene_gym',(),'',require_scene='Gym'),
    Rule('sports_style',r'\b(?:sports?|workout|activewear|athletic)\b','scene_sport',(),'',require_scene='Sports'),
    Rule('running_scene',r'\brunning\b','scene_running',(),'',require_scene='Running'),
    Rule('cycling_scene',r'\b(?:cycling|cycle)\b','scene_cycling',(),'',require_scene='Cycling'),
    Rule('hiking_scene',r'\bhiking\b','scene_hiking',(),'',require_scene='Hiking'),
    Rule('walking_scene',r'\bwalking\b','scene_walking',(),'',require_scene='Walking'),
    Rule('high_waist',r'\bhigh[ -]?(?:waist(?:ed)?|rise)\b','rise',('rise','waistband'),r'\bhigh\b',r'\b(?:low|mid)\b'),
    Rule('low_waist',r'\blow[ -]?(?:waist(?:ed)?|rise)\b','rise',('rise',),r'\blow\b',r'\bhigh\b'),
    Rule('elastic_waist',r'\belastic(?:ated)?[ -]?waist(?:band)?\b','waistband',('waistband',),r'\belastic\b'),
    Rule('drawstring',r'\b(?:adjustable[ -]?)?drawstring(?:[ -]?waist)?\b','waistband',('waistband',),r'\bdrawstring\b'),
    Rule('wide_leg',r'\bwide[ -]?leg(?:ged)?\b','leg_shape',('leg_shape',),r'\bwide\b',r'\b(?:skinny|slim|flared|bootcut)\b'),
    Rule('flared',r'\b(?:flared?|boot[ -]?cut)\b','leg_shape',('leg_shape',),r'\b(?:flar(?:e|ed)|boot[ -]?cut)\b'),
    Rule('straight_leg',r'\bstraight[ -]?leg\b','leg_shape',('leg_shape',),r'\bstraight\b',r'\b(?:flar(?:e|ed)|boot[ -]?cut)\b'),
    Rule('relaxed_fit',r'\b(?:relaxed|loose)[ -]?fit\b','fit',('fit',),r'\b(?:relaxed|loose)\b'),
    Rule('full_length',r'\b(?:full[ -]?length|ankle[ -]?length)\b','leg_length',('leg_length','ankle_length'),r'\b(?:full|ankle|long)\b',r'\b(?:cropped|capri)\b'),
    Rule('waist_patch',r'\b(?:waist[ -]?patch|waistband[ -]?patch|patch[ -]?(?:waist|waistband)|stitched[ -]?waist(?:band)?[ -]?patch)\b','waist_patch',('waistband','visual_signature'),r'\bpatch\b'),
    Rule('fitted_legs',r'\b(?:close[ -]?fitting[ -]?legs?|fitted[ -]?legs?)\b','leg_fit',('leg_fit','fit'),r'\b(?:skinny|fitted|close|slim)\b'),
    Rule('side_pockets',r'\bside[ -]?pockets?\b','pockets',('pockets',),r'\bside\b'),
    Rule('pockets',r'\bpockets?\b','pockets',('pockets',),r'\bpockets?\b'),
    Rule('open_hem',r'\b(?:open[ -]?hem(?:s)?|straight[ -]?hem(?:s)?|uncuffed)\b','leg_cuffs',('leg_cuffs','cuffs'),r'\b(?:open|straight|uncuffed|plain|no cuffs?)\b'),
    Rule('double_button',r'\b(?:double[ -]?button|two[ -]?button)(?:[ -]?(?:waist|fastening|detail))?\b','button_detail',('waistband','closures'),r'\b(?:two|double|2) buttons?\b'),
    Rule('waist_straps',r'\b(?:attached|adjustable)[ -]?(?:waist|side)[ -]?straps?\b','waist_straps',('waistband','visual_signature'),r'\b(?:attached|side|waist)\b.*\bstraps?\b'),
    Rule('subtle_sheen',r'\b(?:subtle|slight)[ -]?(?:fabric|surface)?[ -]?(?:sheen|shine)\b','surface_sheen',('surface_appearance','fabric_surface','surface_texture'),r'\b(?:sheen|shine|shiny)\b'),
    Rule('button_fastening',r'\b(?:button[ -]?fastening|button[ -]?front|front[ -]?buttons?)\b','closure',('closures','waistband'),r'\bbuttons?\b'),
    Rule('drawstring_waist',r'\b(?:drawstring[ -]?waist|drawstring[ -]?detail)\b','waistband',('closures','waistband'),r'\bdrawstring\b'),
    Rule('cuffed',r'\b(?:cuffed|ribbed[ -]?cuffs?|elastic[ -]?cuffs?)\b','leg_cuffs',('leg_cuffs','cuffs'),r'\b(?:cuffed|cuffs|ribbed|gathered)\b',r'\b(?:no cuffs?|uncuffed|plain|open)\b'),
    Rule('ribbed',r'\bribbed(?:[ -]?(?:fabric|texture|surface|knit))?\b','texture',('surface_texture','fabric_surface'),r'\bribb'),
    Rule('plush',r'\b(?:fluffy|plush|fuzzy|shaggy|cloud[ -]?like|pillowy)\b','texture',('surface_texture','fabric_surface'),r'\b(?:fluff(?:y)?|plush|fuzzy|shaggy|cloud|pillowy)\b'),
    Rule('fluffy_lining',r'\b(?:visible[ -]?)?(?:fluffy|plush)[ -]?(?:inner[ -]?)?lining\b','lining',('inner_lining_visible','lining_visible'),r'\b(?:fluff(?:y)?|plush|pile|fleece)\b'),
    Rule('checked',r'\b(?:checked|plaid|checkered|tartan|gingham)(?:[ -]?(?:print|pattern))?\b','pattern',('pattern','print','visual_signature'),r'\b(?:checked|checkered|plaid|tartan|gingham)\b'),
    Rule('floral',r'\b(?:floral|flower)(?:[ -]?(?:print|pattern))?\b','pattern',('pattern','print','motif','visual_signature'),r'\b(?:floral|flower)\b'),
    Rule('striped',r'\b(?:striped|stripe(?:s)?)(?:[ -]?(?:print|pattern))?\b','pattern',('pattern','print','visual_signature'),r'\b(?:stripe|striped)\b'),
    Rule('christmas',r'\b(?:christmas|xmas)(?:[ -]?(?:print|graphic|pattern))?\b','theme',('holiday_theme','theme','print','motif','visual_signature'),r'\b(?:christmas|xmas|santa|ho[ -]?ho|reindeer)\b'),
    Rule('warm',r'\bwarm\b','thermal',(),'',require_thermal=True),
    Rule('winter',r'\bwinter\b','thermal',(),'',require_thermal=True),
    Rule('thermal',r'\bthermal\b','thermal',(),'',require_thermal=True),
    # Verified supplier OR clear fluffy/fleece actual INNER lining, never outer-only fluff.
    Rule('fleece_lined',r'\bfleece[ -]?(?:lined|lining)\b','lining',('inner_lining_visible','lining_visible'),r'\bfleece\b'),
)
PATTERNS=tuple((rule,re.compile(rule.pattern,re.I)) for rule in RULES)
NEGATION=re.compile(r'\b(?:no|not|without|absent|none|never|non[ -])\b',re.I)
REJECT_CLAIMS=re.compile(r'\b(?:cotton|polyester|wool|silk|cashmere|nylon|waterproof|compression|compressionwear|insulated|breathable|thick|padded|seamless|soft|skinny|slimming|size|pack|pairs?)\b',re.I)


def _positive_fact(rule, facts, thermal, trusted):
    if rule.key=='fleece_lined':
        return fleece_lining_proof(facts,trusted)
    if rule.require_scene:
        from .winter_bottoms_semantics_v119 import scene_allowed, verified_scenes, appearance_flags
        if not scene_allowed(rule.require_scene, facts, trusted):return None
        flags=appearance_flags(facts)
        proof=(verified_scenes(facts,trusted) or
               ('照片识别为贴身Leggings裤型' if flags['leggings'] else
                '照片识别为运动休闲裤型' if flags['athletic_cut'] else ''))
        return ('AI裤型/可信运动场景',proof) if proof else None
    if rule.require_thermal:
        return ('类目:UK女士保暖裤','保暖裤类目绑定的广义保暖/冬季语义') if thermal else None
    if rule.require_trusted:
        documented=str(trusted.get(rule.require_trusted) or '')
        if not documented or not re.search(r'\bfleece\b',documented,re.I):return None
    for field in rule.evidence_fields:
        item=facts.get(field) or {}
        val=str(item.get('value') or '')
        if not val or NEGATION.search(val) and not re.search(r'\bno cuffs?\b',val,re.I):
            continue
        if rule.negative and re.search(rule.negative,val,re.I):continue
        if rule.positive and not re.search(rule.positive,val,re.I):continue
        # Do not mistake a turned-out fluffy *lining* for a fluffy outer surface.
        if rule.key=='plush' and re.search(r'\b(?:lining|inside|inner|turned[ -]?out)\b',val,re.I):continue
        # No checked pattern is not a positive plaid claim.
        if rule.feature=='pattern' and 'pattern' in facts:
            p=str(facts['pattern'].get('value') or '')
            if re.search(r'(?i)\b(?:no|not|without|none|plain|solid)\b',p):continue
        return (f'AI主图:{field}',str(item.get('evidence') or val))
    return None


def audit_payload(row):
    return {k:row.get(k,'') for k in ('phrase','origin_kind','source','source_role','derived_from','rule_id','span','evidence_source','sources')}


def audit_hash(row):
    return hashlib.sha256(json.dumps(audit_payload(row),sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def verify_attribute_row(row,facts,thermal=False,trusted=None):
    """Independent audit of a proposed bank/longtail attribute after AI writing."""
    if OPAQUE_FILLER.search(str(row.get('phrase') or '')):
        return False
    if row.get('origin_kind') not in ('excel_attribute','excel_longtail_fragment'):
        return bool(row.get('source'))
    if not row.get('source') or row.get('source') not in (row.get('sources') or []):return False
    if row.get('provenance_sha256')!=audit_hash(row):return False
    if row.get('origin_kind')=='excel_attribute' and row.get('source_role')!='attribute':return False
    if row.get('origin_kind')=='excel_longtail_fragment':
        if row.get('source_role') not in ('longtail','hot','traffic'):return False
        raw=str(row.get('derived_from') or '')
        span=row.get('span')
        if not isinstance(span,list) or len(span)!=2 or not all(isinstance(i,int) for i in span):return False
        if not (0<=span[0]<span[1]<=len(raw)) or raw[span[0]:span[1]]!=row.get('phrase'):return False
    rule=next((r for r in RULES if r.key==row.get('rule_id')),None)
    if not rule or not re.fullmatch(rule.pattern,str(row.get('phrase','')),re.I):return False
    return bool(_positive_fact(rule,facts,thermal,trusted or {}))


def build_attribute_pool(bank,facts,*,thermal=False,trusted=None,visual_attributes=(),max_rows=5000):
    """Read every selected source bank. Return candidates plus transparent counters.

    All candidates remain provisional until source/evidence/overlap review. We
    never use the original Excel title or hot-search frequency as visual proof.
    """
    trusted=trusted or {}
    selected=[];seen={};stats={'excel_attribute':0,'excel_longtail_fragment':0,'ai_visual':0,
                                   'rejected_unsupported':0,'source_terms_scanned':0}
    for entry in bank or []:
        stats['source_terms_scanned']+=1
        role=str(entry.get('role') or entry.get('kind') or '').casefold()
        if role not in ('attribute','longtail','hot','traffic'):continue
        original=' '.join(str(entry.get('phrase') or '').split())
        if not original or NEGATION.search(original) or OPAQUE_FILLER.search(original):continue
        refs=entry.get('sources') or entry.get('source') or []
        if isinstance(refs,str):refs=[refs]
        if not refs:continue
        if role=='attribute':
            matches=[]
            for rule,pattern in PATTERNS:
                if re.fullmatch(pattern,original):matches.append((rule,0,len(original)))
        else:
            matches=[]
            for rule,pattern in PATTERNS:
                for found in pattern.finditer(original):matches.append((rule,found.start(),found.end()))
            # Prefer the longest non-overlapping phrase: 'Side Pockets' instead
            # of 'Side Pockets' AND 'Pockets' from the same source position.
            matches.sort(key=lambda x:(x[1],-(x[2]-x[1])))
            used_spans=[];full=[]
            for hit in matches:
                if any(hit[1]<b and hit[2]>a for a,b in used_spans):continue
                used_spans.append((hit[1],hit[2]));full.append(hit)
            matches=full
        for rule,a,b in matches:
            phrase=original[a:b]
            if OPAQUE_FILLER.search(phrase) or GENERIC_VISUAL_FILLER.search(phrase):continue
            if REJECT_CLAIMS.search(phrase) and not rule.require_trusted:continue
            grounded=_positive_fact(rule,facts,thermal,trusted)
            if not grounded:
                stats['rejected_unsupported']+=1;continue
            origin='excel_attribute' if role=='attribute' else 'excel_longtail_fragment'
            for ref in refs:
                record={'phrase':phrase,'feature':rule.feature,'rule_id':rule.key,
                        'origin_kind':origin,'source':str(ref),'sources':[str(r) for r in refs],
                        'source_role':role,
                        'derived_from':original,'span':([a,b] if origin=='excel_longtail_fragment' else []),
                        'evidence_source':grounded[0],'evidence':grounded[1],
                        'priority':120 if origin=='excel_attribute' else 100,
                        'importance':45 if origin=='excel_attribute' else 35}
                if rule.key=='fleece_lined' and thermal:
                    record['importance']=175
                    record['thermal_second_priority']=True
                key=(normalize(phrase),rule.feature)
                if key in seen:
                    prior=seen[key]
                    prior['sources']=sorted(set(prior['sources'])|set(record['sources']))
                    # A real Excel attribute cell wins over a later source-tail
                    # extraction for the same phrase. Keep every file reference.
                    if origin=='excel_attribute' and prior['origin_kind']!='excel_attribute':
                        prior.update({k:v for k,v in record.items() if k!='sources'})
                    prior['provenance_sha256']=audit_hash(prior)
                    continue
                record['sources']=sorted(set(record['sources']))
                record['provenance_sha256']=audit_hash(record)
                seen[key]=record;selected.append(record);stats[origin]+=1
                break
    # AI is never allowed to invent a source-backed term; it fills only slots
    # for which no source term of the same independent visual feature exists.
    covered={a['feature'] for a in selected}
    # A backed fleece-lining phrase can also be offered as controlled wording
    # when Excel contains only generic pile descriptions. It is not invented
    # from the word 'thermal' or from an unspecified fluffy surface.
    fleece_proof=fleece_lining_proof(facts,trusted) if thermal else None
    all_visuals=list(visual_attributes or [])
    if fleece_proof and not any(normalize(a.get('phrase'))=='fleece lined' for a in selected):
        all_visuals.insert(0,{'phrase':'Fleece Lined','feature':'lining',
             'source':fleece_proof[0],'evidence':fleece_proof[1],
             'thermal_second_priority':True,'importance':175})
    for visual in all_visuals:
        name=normalize(visual.get('phrase'))
        if OPAQUE_FILLER.search(str(visual.get('phrase') or '')) or GENERIC_VISUAL_FILLER.search(str(visual.get('phrase') or '')):
            continue
        feature=visual.get('feature')
        if not name or not feature or (name,feature) in seen:continue
        # Keep AI visual wording as a fallback alternative when a source term
        # is too short to meet the global length without fabricated words.
        selected.append({**visual,'origin_kind':'ai_visual','priority':(135 if visual.get('thermal_second_priority') else 60),
                        'evidence_source':visual.get('source','AI主图'),
                        'source_role':'vision','importance':int(visual.get('importance',0)) or 25})
        seen[(name,feature)]=selected[-1];stats['ai_visual']+=1
    return selected,stats
