"""v0.8.6: audited phrase quality and explicit zip/hood structure.

Never substitutes manual screenshot observations for one-SKU image recognition.
This supplements v085 only for newly generated v086 titles.
"""
from __future__ import annotations
import re
from .keywords import normalized
from .policy_v085 import tail_issues as prior_tail_issues, attribute_issues as prior_attribute_issues, rank_bank_tails as prior_rank_bank_tails
from .policy_v081 import verified_text

# Old gender/source edits could create '‘S Long Sleeve Top' (task #41).
# An apostrophe followed by S without a preceding word is never a complete tail.
_DANGLING=re.compile(r"^\s*[\u2018\u2019'`\u02bc]?\s*s\s+(?:long|short|crew|mock|zip|hood|sweatshirt|jumper|sweater|top)\b",re.I)
_BROKEN=re.compile(r"(?<![A-Za-z0-9])[\u2018\u2019'`\u02bc]\s*s\s+(?:long|short|crew|mock|zip|hood)\b",re.I)
_RETAIL=re.compile(r"\b(?:high\s+street|best\s+seller|hot\s+sale|wholesale)\b",re.I)

def tail_issues(phrase,evidence,product=None):
    issues=list(prior_tail_issues(phrase,evidence,product))
    p=str(phrase or '')
    if _DANGLING.search(p) or _BROKEN.search(p):issues.append('dangling_possessive_or_broken_source_edit')
    if _RETAIL.search(p):issues.append('retail_channel_not_product_feature')
    facts=normalized(verified_text(evidence or {}))
    phrase_norm=normalized(p)
    no_open=bool(re.search(r'\b(?:no\s+opening|no\s+zip|without\s+(?:a\s+)?zip|pull.on\s+style)\b',facts))
    zipper=bool(re.search(r'\b(?:front\s+zip|full\s+zip|zip\s+front|zip\s+up|zipper|zip\s+through)\b',facts))
    if no_open and re.search(r'\b(?:zip\s*up|full\s*zip|zip\s*through|zipper|zipped)\b',phrase_norm):
        issues.append('zip_conflicts_with_pull_on_photo')
    if zipper and re.search(r'\b(?:pullover\s+hoodie|hoodies\s+pullover|pull\s*over\s+hoodie)\b',phrase_norm):
        issues.append('pullover_conflicts_with_full_zip_photo')
    return list(dict.fromkeys(issues))

def attribute_issues(phrase,evidence):
    issues=list(prior_attribute_issues(phrase,evidence))
    if _RETAIL.search(str(phrase or '')):
        issues.append('retail_channel_not_product_attribute')
    if _DANGLING.search(str(phrase or '')):
        issues.append('broken_attribute_fragment')
    return list(dict.fromkeys(issues))

def phrase_is_rejected(phrase,rejected):
    """Reviewer rejection persists across source-derived variants.

For a rejected phrase, exclude exact matches or word-bounded occurrences
inside larger reconstructed longtails. Do not ban unrelated partial words.
"""
    p=normalized(phrase)
    if not p:return False
    for bad in rejected or []:
        b=normalized(bad)
        if b and (p==b or re.search(r'(?<![a-z0-9])'+re.escape(b)+r'(?![a-z0-9])',p)):
            return True
    return False


def rank_bank_tails(rows,evidence,product=None,limit=40):
    """Apply v086 truth gates to the WHOLE bank before relevance ranking."""
    good=[];rejected={}
    for row in rows or []:
        causes=tail_issues(row.get('phrase',''),evidence,product)
        if causes:
            for cause in causes:rejected[cause]=rejected.get(cause,0)+1
        else:good.append(row)
    ranked,stats=prior_rank_bank_tails(good,evidence,product,limit)
    return ranked,{**stats,'v086_early_rejected':rejected,
                   'v086_admitted_source_rows':len(good),
                   'v086_total_source_rows':len(rows or [])}


def audit_visual_terms(proposals,evidence,product,role='attribute',limit=24):
    """Conservative V086 vision synonym audit, preserving rejected-term evidence.

    Only the specific 'pattern vs check ground' and 'graphic vs motif'
    vocabulary differences from task #41 may be approved. ALL other legacy
    brand/negation/format/material checks are still required.
    """
    from .policy_v081 import audit_visual_terms as base_audit, visual_evidence_strings, _roots
    from .longtitle import tidy
    approved,decisions=base_audit(proposals,evidence,product,role,limit)
    if role!='attribute':return approved,decisions
    if len(approved)>=limit:return approved,decisions
    seen={normalized(x['phrase']) for x in approved}
    for decision in decisions:
        if decision.get('status')!='rejected' or decision.get('reason')!='词根无法由图片原句支持':
            continue
        p=tidy(decision.get('phrase',''))
        quote=tidy(decision.get('evidence_quote',''))
        if not p or not quote or normalized(p) in seen:continue
        matches=[(src,field,fact) for src,field,fact in visual_evidence_strings(evidence)
                 if field.casefold()=='pattern' and normalized(quote) in normalized(fact)]
        if not matches:continue
        r=_roots(p,evidence.get('locale','en_GB'))
        fact_roots=_roots(' '.join(x[2] for x in matches),evidence.get('locale','en_GB'))
        missing=r-fact_roots-{'woman','man','sweatshirt','top','jumper'}
        # No broad fiction: synonym must be corroborated by the quoted photo
        # pattern description; unmatched feature roots remain rejected.
        supported=bool(missing) and missing<={'graphic','pattern'}
        if 'graphic' in missing and 'motif' not in fact_roots:supported=False
        if 'pattern' in missing and not (fact_roots & {'ground','print','motif'}):supported=False
        if not supported:continue
        src,field,fact=matches[0]
        row={'phrase':p,'kind':role,'priority':3,'custom':True,
             'custom_provenance':'v081_main_image_evidence_term',
             'evidence_quote':quote,'evidence_source':src,'evidence_field':field,
             'source':f'AI主图证据/{src}/{field}',
             'sources':[f'AI主图证据/{src}/{field}'],
             'provenance':'单主图观察的严格图案近义词核验（非Excel原词）'}
        approved.append(row);seen.add(normalized(p))
        decision.update(status='approved',reason='v086: 图案字段词义等价核验通过（pattern/ground 或 graphic/motif）',
                        evidence_source=src,evidence_field=field)
        if len(approved)>=limit:break
    return approved,decisions


def approve_visual_terms(proposals,evidence,product,role='attribute',limit=24):
    return audit_visual_terms(proposals,evidence,product,role,limit)[0]
