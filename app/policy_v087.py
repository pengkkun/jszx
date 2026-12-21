"""v0.8.7 visual evidence cross-language reconciliation.

This module does NOT translate arbitrary claims. It only accepts enumerated,
observable apparel constructions when the original AI field contains a genuine
verbatim affirmative photo quote (including Chinese), retaining the full quote
and field as provenance. Unknown suggestions remain rejected.
"""
from __future__ import annotations
import re
import unicodedata
from .keywords import normalized
from .longtitle import tidy
from .policy_v081 import visual_evidence_strings, evidence_conflict, NEGATION, FIBRE_PATTERN
from .policy_v080 import violating_brands
from .policy_v077 import is_material_forbidden, strip_variant_markers

# Observations: feature phrases are usable only when both concepts are present
# in one positively quoted field. These regex patterns are NOT default facts.
FEATURES=(
  ('Ribbed Cuffs',r'罗纹.{0,6}袖口|袖口.{0,6}罗纹|ribbed.{0,12}cuffs?'),
  ('Ribbed Hem',r'罗纹.{0,6}下摆|下摆.{0,6}罗纹|ribbed.{0,12}hem'),
  ('Drop Shoulder',r'落肩|drop(?:ped)?\s+shoulder'),
  ('Thumb Holes',r'拇指孔|thumb\s*holes?'),
  ('Front Pockets',r'前侧.{0,6}(?:贴袋|口袋)|前部.{0,6}口袋|front.{0,12}pockets?'),
  ('Long Sleeves',r'长袖|long\s+sleeves?'),
  ('Hood Drawstrings',r'兜帽.{0,12}(?:抽绳|拉绳)|hood.{0,12}(?:drawstring|drawcord)'),
  ('Front Zip Fastening',r'(?:前中|前部).{0,12}(?:拉链|zip)|front.{0,12}zip'),
  ('Relaxed Fit',r'宽松.{0,8}版型|relaxed\s+fit'),
  ('Two Front Patch Pockets',r'前侧两个贴袋|two\s+front\s+patch\s+pockets?'),
  ('Silver Zip',r'银色.{0,8}拉链|银色.{0,8}zip|silver.{0,8}zip'),
)

def match_quote(quote, fact):
    # English-only normalized() discards every Chinese ideograph, making
    # Chinese photo quotes appear empty. Compare NFC/NFKC original Unicode.
    q=' '.join(unicodedata.normalize('NFKC',str(quote)).casefold().split())
    f=' '.join(unicodedata.normalize('NFKC',str(fact)).casefold().split())
    return bool(q and q in f)

def _affirmative(quote):
    # Chinese negation must not be treated as affirmative image evidence.
    # Reject ambiguous/uncertain fields rather than guessing which clause a
    # claimed feature applies to.
    return not bool(NEGATION.search(str(quote)) or re.search(
        r'无法|不能|未见|未露|不确定|疑似|可能|难以确认|未确认|不带|没有|无帽|无拉链|无口袋|没有看到|看不见',
        str(quote)))

def photo_supported(phrase, quote):
    key=normalized(phrase)
    rules={normalized(name):pattern for name,pattern in FEATURES}
    pattern=rules.get(key)
    return bool(pattern and re.search(pattern,str(quote),re.I))

def audit_visual_terms(proposals,evidence,product,role='attribute',limit=24):
    from .policy_v086 import audit_visual_terms as previous
    approved,decisions=previous(proposals,evidence,product,role,limit)
    if role!='attribute' or len(approved)>=limit:return approved,decisions
    seen={normalized(x['phrase']) for x in approved}
    obs=visual_evidence_strings(evidence)
    for item,decision in zip(proposals or [], decisions):
        if not isinstance(item,dict) or decision.get('status')!='rejected':continue
        phrase=tidy(item.get('phrase',''));quote=tidy(item.get('evidence_quote',''))
        if (normalized(phrase) in seen or not phrase or len(phrase)>65 or
            not _affirmative(quote) or not photo_supported(phrase,quote)):
            continue
        if (violating_brands(phrase) or FIBRE_PATTERN.search(phrase) or
            is_material_forbidden(phrase,evidence.get('verified_visual_observations'),evidence.get('product_type','')) or
            evidence_conflict(phrase,evidence,role)):
            continue
        if product.get('variant_count',1)>1 and phrase.casefold()=='silver zip':
            continue # Hardware colour can differ across variants.
        matches=[(src,key,fact) for src,key,fact in obs
                 if src=='主图识别' and match_quote(quote,fact) and _affirmative(fact)]
        if not matches:continue
        src,field,fact=matches[0]
        row={'phrase':phrase,'kind':role,'priority':int(item.get('priority',2) or 2),
             'custom':True,'custom_provenance':'v081_main_image_evidence_term',
             'evidence_quote':quote,'evidence_source':src,'evidence_field':field,
             'source':f'AI主图证据/{src}/{field}',
             'sources':[f'AI主图证据/{src}/{field}'],
             'provenance':'v087 中英文主图事实逐字段核验（非Excel词库）'}
        approved.append(row);seen.add(normalized(phrase))
        decision.update(status='approved',reason='v087: 同字段中文原句及独立可见结构双重核验通过',
                        evidence_field=field,evidence_source=src)
        if len(approved)>=limit:break
    return approved,decisions

def approve_visual_terms(proposals,evidence,product,role='attribute',limit=24):
    return audit_visual_terms(proposals,evidence,product,role,limit)[0]

def visual_photo_expansions(evidence):
    """Local evidence-based source supplements; NOT AI-invented keywords."""
    obs=visual_evidence_strings(evidence)
    suggestions=[];seen=set()
    for phrase,_ in FEATURES:
        for src,field,fact in obs:
            if src!='主图识别' or not _affirmative(fact):continue
            # Use a quoted short part of the original observation; full text
            # is also valid but must contain the exact confirmed construction.
            if not photo_supported(phrase,fact):continue
            key=normalized(phrase)
            if key in seen:break
            seen.add(key)
            suggestions.append({'phrase':phrase,'evidence_quote':fact,'priority':2})
            break
    return suggestions


def with_photo_fact_aliases(evidence):
    """Translate ONLY observed Chinese construction facts into searchable tags.

    English tags are deterministic aliases of explicitly stated image facts;
    original observations and the field-specific proof are kept unmodified.
    """
    e=dict(evidence or {})
    visual=dict(e.get('verified_visual_observations') or {})
    # Only affirmative image fields may generate alias terms. In particular
    # '没有兜帽' and '无拉链' must never yield hooded/full-zip keywords.
    joined=' '.join(str(x) for x in visual.values() if _affirmative(x))
    alias=[]
    check=[
      (r'兜帽|连帽', 'Attached hood'),
      (r'兜帽.{0,16}(?:抽绳|拉绳)|帽.{0,7}抽绳', 'Hood with drawstrings'),
      (r'前中.{0,16}全拉链|前中.{0,16}拉链|全开.{0,8}拉链', 'Full zip front fastening'),
      (r'罗纹.{0,6}袖口|袖口.{0,6}罗纹', 'Ribbed cuffs'),
      (r'罗纹.{0,6}下摆|下摆.{0,6}罗纹', 'Ribbed hem'),
      (r'落肩', 'Drop shoulder'),
      (r'拇指孔', 'Thumb holes'),
      (r'前侧.{0,8}贴袋|前.{0,8}口袋', 'Front pockets'),
      (r'长袖', 'Long sleeves'),
      (r'宽松.{0,10}版型', 'Loose relaxed fit'),
    ]
    for pattern,english in check:
        if re.search(pattern,joined):alias.append(english)
    if alias:
        visual['v087_evidence_search_aliases']='; '.join(alias)
        e['verified_visual_observations']=visual
    return e,alias


def tail_issues(phrase,evidence,product=None):
    from .policy_v086 import tail_issues as previous
    e,aliases=with_photo_fact_aliases(evidence)
    issues=previous(phrase,e,product)
    p=normalized(phrase)
    has_full_zip='Full zip front fastening' in aliases or bool(re.search(r'\bfull zip front\b',normalized(str(evidence))))
    has_hood='Attached hood' in aliases
    if has_full_zip and re.search(r'\b(?:quarter zip|half zip|mock neck|funnel neck|turtle neck|roll neck|short zip)\b',p):
        issues.append('neck_or_half_zip_conflicts_with_full_front_zip')
    if has_hood and re.search(r'\b(?:mock neck|funnel neck|stand collar|turtle neck)\b',p):
        issues.append('hooded_photo_does_not_support_stand_collar')
    return list(dict.fromkeys(issues))


def rank_bank_tails(rows,evidence,product=None,limit=40):
    from .policy_v086 import rank_bank_tails as previous
    e,aliases=with_photo_fact_aliases(evidence)
    good=[row for row in rows or [] if not tail_issues(row.get('phrase',''),e,product)]
    result,diag=previous(good,e,product,limit)
    return result,{**diag,'v087_positive_photo_aliases':aliases,
                   'v087_retained_real_source_tails':len(good),
                   'v087_original_source_tails':len(rows or [])}
