"""v0.7.7 title policy: one main photo, variant-safe tails, visual fleece.

Source semantics are explicit: a colour/size-stripped longtail inherits its
original workbook reference; a self-authored longtail is allowed only when no
suitable bank alternative exists and must be grounded in the image/fields.
Product-class CORE nouns remain bank-only, with a narrow reviewed repeat mode.
"""
from __future__ import annotations
import re
from .keywords import normalized
from .locales import roots
from .longtitle import tidy

COLOURS = frozenset('black white red blue green pink yellow purple orange beige grey gray navy brown cream wine khaki burgundy charcoal ivory lilac mustard taupe olive'.split())
SIZES = frozenset('xs s m l xl xxl xxxl 2xl 3xl 4xl 5xl 6xl petite tall size sizes small medium large'.split())
FIBRE = frozenset('cotton polyester polyamide nylon elastane spandex wool merino cashmere linen leather suede silk acrylic viscose rayon denim microfiber microfibre modal bamboo hemp'.split())
# Generic fashion claims that require documentation if they assert performance.
FUNCTIONAL = frozenset('waterproof windproof waterresistant breathable thermal insulated compression quickdry quick-dry durable ultralight moisturewicking'.split())
FLEECE = frozenset('fleece fleeced sherpa fleecy fluffy brushed'.split())
CATEGORY_ROOTS = frozenset('sweatshirt sweater jumper pullover hoodie top shirt garment clothing wear jacket coat'.split())
AUDIENCE = frozenset('woman women womens ladies lady man men mens gentleman'.split())


def strip_variant_markers(text):
    """Remove ONLY colour/size tokens from a bank phrase; don't rewrite it.

    Typical patterns: pink womens sweater, womens hoodies size 12, 2XL,
    UK 18. Unknown numbers are never removed without size context.
    """
    tokens=tidy(text).split()
    out=[];removed=[];expect_size=False
    for j,token in enumerate(tokens):
        value=re.sub(r'[^a-z0-9]+','',token.casefold())
        next_value=re.sub(r'[^a-z0-9]+','',tokens[j+1].casefold()) if j+1<len(tokens) else ''
        regional_size=value in ('uk','us','eu') and bool(re.fullmatch(r'[0-9]{1,2}',next_value))
        is_size=(value in SIZES or regional_size or
                 bool(re.fullmatch(r'(?:uk|us|eu)?(?:[0-9]{1,2})(?:xl)?',value) and expect_size))
        is_colour=value in COLOURS
        if value in ('size','sizes'):
            expect_size=True;removed.append(token);continue
        if is_colour or is_size:
            removed.append(token);expect_size=regional_size;continue
        # 2XL/3XL, XS are sizes even without an explicit 'size' prefix.
        if re.fullmatch(r'(?:[2-6]xl|xx+l|xs|xxs)',value):
            removed.append(token);expect_size=False;continue
        out.append(token);expect_size=False
    result=' '.join(out)
    return result,removed


def variant_safe_tail_bank(original_rows, variant_count=1):
    """Return original rows plus source-traceable sanitized copies for parents.

    A normalized tail may have multiple original sources; prefer the shortest
    stripped version for SEO and never change a size to another variant.
    """
    if variant_count<=1:return list(original_rows)
    out=[];used=set()
    for row in original_rows:
        raw=tidy(row.get('phrase',''))
        if not raw:continue
        cleaned,removed=strip_variant_markers(raw)
        if not cleaned or len(cleaned.split())<2:continue
        if re.search(r'\b(?:size|sizes|[2-6]xl|xxl|xs)\b',cleaned,re.I):continue
        if any(x in COLOURS for x in normalized(cleaned).split()):continue
        key=normalized(cleaned)
        if key in used:continue
        used.add(key)
        mapped=dict(row,phrase=cleaned)
        if removed:
            mapped.update(derived_from=raw,removed_variant_tokens=removed,
                          origin_kind='variant_trimmed_bank_longtail')
        out.append(mapped)
    return out


def is_material_forbidden(term, visual_facts=None, category=None):
    """Exclude fibre composition/material claims, except clearly observed fleece.

    Photos can show a fleece surface or exposed pile; a photo of the exterior
    cannot prove the INSIDE is fleece-lined.  An explicit visible lining fact
    is required for a *lined* claim.
    """
    tokens=set(re.findall(r'[a-z]+',str(term).casefold()))
    if tokens & FIBRE:return True
    if tokens & FUNCTIONAL:
        from .policy_v079 import sweatshirt_category, WARMING_WORDS
        if not (sweatshirt_category(category) and 'thermal' in tokens and
                not (tokens & (FUNCTIONAL-{'thermal'}))):return True
    if not tokens & FLEECE and 'lined' not in tokens:return False
    evidence=' '.join(str(v).lower() for v in (visual_facts or {}).values())
    if re.search(r'\b(?:no|not|uncertain|unknown|cannot|unverified)\b.{0,25}\bfleece\b',evidence):
        return True
    fleece_visible=bool(re.search(r'\b(?:fleece|fleecy|sherpa|brushed|pile|抓绒|摇粒绒)\b',evidence,re.I))
    if not fleece_visible:return True
    if 'lined' in tokens or 'lining' in tokens or 'inner' in tokens:
        return not bool(re.search(r'\b(?:inside|inner|interior|lining|lined|内里|内层)\b',evidence,re.I))
    return False


def visual_and_field_text(evidence):
    visual=evidence.get('verified_visual_observations') or {}
    fields=evidence.get('documented_attributes') or {}
    return ' '.join(str(x) for x in list(visual.values())+list(fields.values()))


def approve_custom_longtails(proposals,evidence,category,variants=1,limit=12):
    """AI-tail last resort: require visible/field semantic roots, reject claims.

    The phrase is NOT bank-original; provenance is explicitly stored. Only
    1–2 word generic audience/product nouns may be supported by category. All
    distinctive feature words must be visible in affirmative observations.
    """
    observations=evidence.get('verified_visual_observations') or {}
    fields=evidence.get('documented_attributes') or {}
    facts=visual_and_field_text(evidence)
    source_roots=roots(facts+' '+str(category),evidence.get('locale','en_GB'))
    # Real category identities are generic context, not invented features.
    cat=str(category).casefold()
    if '卫衣' in cat or 'sweatshirt' in cat:
        source_roots.update({'woman','sweatshirt','pullover','top','jumper'})
    elif '连帽' in cat or 'hoodie' in cat:
        source_roots.update({'woman','sweatshirt','pullover','hoodie','top'})
    if '女' in cat or 'women' in cat:source_roots.add('woman')
    if '男' in cat or 'men' in cat:source_roots.add('man')
    accepted=[];seen=set()
    for proposal in proposals or []:
        if not isinstance(proposal,dict):continue
        p=tidy(proposal.get('phrase',''))
        if not p or len(p)<12 or len(p)>74 or len(p.split())<3:continue
        if re.search(r'[,;，；|\n\r]',p):continue
        cleaned,removed=strip_variant_markers(p)
        if variants>1 and (removed or cleaned!=p):
            # Custom phrases must be written in a variant-neutral form upfront.
            continue
        if is_material_forbidden(p,observations):continue
        r=roots(p,evidence.get('locale','en_GB'))
        if not r or r-source_roots:continue
        quote=tidy(proposal.get('evidence_quote',''))
        if not quote or not any(normalized(quote) in normalized(v) for v in list(observations.values())+list(fields.values())):
            continue
        if re.search(r'\b(?:no|not|maybe|uncertain|unknown|cannot|unverified)\b',quote,re.I):continue
        k=normalized(p)
        if k in seen:continue
        seen.add(k)
        accepted.append({'phrase':p,'kind':'custom_longtail','custom':True,
            'sources':['AI自拟精准长尾（基于已确认商品视觉/字段）'],
            'evidence_quote':quote,'evidence_source':'商品主图或可信属性字段',
            'custom_provenance':'approved_evidence_based_longtail'})
        if len(accepted)>=limit:break
    return accepted


def is_core_exception(root,phrase):
    """Only a generic garment word can be repeated as core, never a feature."""
    return root in CATEGORY_ROOTS and (root in roots(phrase) or
        (root=='sweatshirt' and bool(roots(phrase)&{'jumper','sweater','sweatshirts'})))
