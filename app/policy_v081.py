"""v0.8.1 fact-grounded model vocabulary and category/contradiction gates.

AI phrases are *not* trusted because AI wrote them. Only phrases with an
affirmative image/structured-field quotation and independently reproducible
roots, category semantics and brand/material checks can become source terms.
The provenance string refers to AI vision evidence, never to an XLSX cell.
"""
from __future__ import annotations
import re
from .keywords import normalized
from .locales import roots
from .longtitle import tidy
from .policy_v077 import is_material_forbidden, strip_variant_markers
from .policy_v079 import sweatshirt_category
from .policy_v080 import violating_brands, _noun_conflict

# These nouns are NOT near-synonyms of sweatshirt, even when the catalog
# happened to classify the seller's entire bank as 'womens sweatshirt'.
WRONG_SWEATSHIRT_NOUNS=re.compile(
    r'\b(?:boleros?|shrugs?|cover\s*ups?|outwear|outerwear|robes?|'
    r'ponchos?|capes?|kimonos?|dresses?|skirts?|blouses?|tunics?|'
    r'raincoats?|coats?|jackets?|vests?|waistcoats?|cardigans?|'
    r'trousers?|pants?|leggings?|swimsuits?|bikinis?|shoes?|boots?|'
    r'corsets?|bathing\s*suits?|pajamas?|pyjamas?|suits?)\b',re.I)
SWEATSHIRT_NOUNS=re.compile(
    r'\b(?:sweatshirts?|sweaters?|jumpers?|pullovers?|tops?|'
    r'hoodies?|hoody|hooded|sweat\s*top|clothing|fashionwear|'
    r'activewear|sportswear|gymwear)\b',re.I)
NEGATION=re.compile(r'\b(?:no|not|without|never|lacks?|absent|unclear|'
                    r'cannot|unverified|uncertain|unknown|possibly|maybe)\b',re.I)
FIBRE_PATTERN=re.compile(r'\b(?:cotton|polyester|polyamide|nylon|wool|'
                         r'cashmere|linen|acrylic|leather|silk|elastane|'
                         r'spandex|viscose|rayon|suede|denim|bamboo|modal)\b',re.I)
GENERIC_CONTEXT={'woman','man','sweatshirt','top','pullover','sweater','jumper',
                 'clothing','fashionwear','wear','style','casual','lady','uk'}
# No arbitrary semantic equivalence: model synonyms must be close to source
# (unlike transforming a crew neck into a high neck).
SYNONYMS={'relax':'loose','relaxed':'loose','oversized':'oversiz','zipper':'zip',
          'zipped':'zip','ribbed':'rib','collared':'neck','collar':'neck','fleecey':'fleece',
          'mockneck':'neck','slouchy':'loose','fastener':'zip','fastening':'zip'}


def sweatshirt_core_ok(phrase, product, evidence):
    """Positive product-class gate shared by bank and model-derived cores."""
    p=tidy(phrase)
    if not p or violating_brands(p) or WRONG_SWEATSHIRT_NOUNS.search(p):return False
    cat=(str(product.get('selected_keyword_category') or product.get('category') or
             evidence.get('product_type') or ''))
    if not sweatshirt_category(cat):return not _noun_conflict(p,cat,verified_text(evidence))
    if not SWEATSHIRT_NOUNS.search(p):return False
    if _noun_conflict(p,cat,verified_text(evidence)):return False
    visual=verified_text(evidence).casefold()
    nohood=bool(re.search(r'\b(?:no|without|non)\s+(?:a\s+)?hood\b',visual))
    hooded=bool(re.search(r'\b(?:attached\s+hood|has\s+a\s+hood|hooded|hoodie)\b',visual)) and not nohood
    if re.search(r'\b(?:hoodies?|hoody|hooded)\b',p,re.I) and not hooded:return False
    if re.search(r'\b(?:activewear|sportswear|gymwear)\b',p,re.I) and not re.search(
        r'\b(?:gym|sport|athletic|workout|training|fitness|running)\b',visual):return False
    if is_material_forbidden(p,evidence.get('verified_visual_observations'),cat):return False
    return True


def verified_text(evidence):
    v=evidence.get('verified_visual_observations') or {}
    d=evidence.get('documented_attributes') or {}
    parts=[]
    for values in (v,d):
        for val in values.values():
            if isinstance(val,str):parts.append(val)
            elif isinstance(val,(list,tuple)):parts.extend(x for x in val if isinstance(x,str))
    return ' '.join(parts)


def visual_evidence_strings(evidence):
    obs=evidence.get('verified_visual_observations') or {}
    fields=evidence.get('documented_attributes') or {}
    out=[]
    for kind,items in [('主图识别',obs),('可信商品字段',fields)]:
        for field,val in items.items():
            for v in val if isinstance(val,(list,tuple)) else [val]:
                if isinstance(v,str) and v.strip():out.append((kind,str(field),tidy(v)))
    return out


def _roots(text,locale='en_GB'):
    return {SYNONYMS.get(x,x) for x in roots(text,locale)}


def evidence_conflict(phrase,evidence,role='attribute'):
    """Handle contradictory garment and feature statements before length search.

    A visible 'short zip' does not prove a short-length garment. 'Crew Neck'
    contradicts a clearly identified half-zip stand collar. A statement
    'no fleece lining' forbids lined/sherpa even if fleece texture is present.
    """
    p=normalized(phrase);fact=normalized(verified_text(evidence))
    if not p:return True
    category=evidence.get('product_type','')
    if role=='core' and not sweatshirt_core_ok(phrase,{'category':category},evidence):return True
    if _noun_conflict(phrase,category,fact):return True
    if sweatshirt_category(category) and WRONG_SWEATSHIRT_NOUNS.search(phrase):return True
    if re.search(r'\b(?:crew\s*neck|round\s*neck)\b',p) and re.search(
            r'\b(?:stand\s*collar|high\s*collar|mock\s*neck|half\s*zip\s*(?:stand|collar))\b',fact):
        return True
    if re.search(r'\b(?:stand\s*collar|mock\s*neck|high\s*neck)\b',p) and re.search(
            r'\b(?:crew\s*neck|round\s*neck)\b',fact) and not re.search('stand collar|mock neck',fact):
        return True
    if re.search(r'\b(?:sherpa|fleecy|fleece|lined|lining|plush)\b',p) and re.search(
            r'\b(?:no|not|without|unverified|unknown)\b.{0,40}\b(?:fleece|lining|lined|sherpa|pile)\b',fact):
        return True
    if p in ('short','cropped','short length','short fit'):
        # Otherwise a 'short zip' or 'short front placket' is misread as
        # a short sweatshirt, exactly what task #35 exposed.
        observed=verified_text(evidence).casefold()
        if not re.search(r'\b(?:cropped\s+hem|cropped\s+body|short\s+(?:length|hem|body|top)|crop\s+top)\b',observed):return True
    if re.search(r'\b(?:pockets?|kangaroo\s+pocket)\b',p) and re.search(r'\b(?:no|without)\s+(?:visible\s+)?pockets?\b',fact):return True
    if re.search(r'\b(?:hooded|hoodies?)\b',p) and re.search(r'\b(?:no|without|non)\s+(?:a\s+)?hood\b',fact):return True
    return False


def semantic_group(phrase):
    p=normalized(phrase)
    if re.search(r'\b(?:fleece|sherpa|lined|lining|thermal|plush|pile)\b',p):return 'insulation'
    if re.search(r'\b(?:winter|autumn|fall|summer|spring)\b',p):return 'season'
    if re.search(r'\b(?:warm|cosy|cozy|heat)\b',p):return 'warmth'
    if re.search(r'\b(?:oversized|loose|relaxed|slouchy|slim\s*fit|regular\s*fit)\b',p):return 'fit'
    if re.search(r'\b(?:crew\s*neck|collar|neckline|mock\s*neck|v\s*neck)\b',p):return 'neckline'
    return ''


def combination_conflict(phrases,evidence):
    problems=[];seen={}
    for raw in phrases:
        p=tidy(raw)
        if evidence_conflict(p,evidence):problems.append('图片或可信字段与属性矛盾：'+p)
        group=semantic_group(p)
        if group and group in seen and normalized(seen[group])!=normalized(p):
            problems.append('同类近义特征堆叠：'+seen[group]+' / '+p)
        elif group:seen[group]=p
    return list(dict.fromkeys(problems))


def audit_visual_terms(proposals,evidence,product,role='attribute',limit=24):
    """Return (approved_rows, item_decisions) for the shareable test log.

    Audits record *model claims* and deterministic acceptance reasons; they do
    not assert that the original vision model's observation was infallible.
    """
    locale=evidence.get('locale','en_GB');observations=visual_evidence_strings(evidence)
    category=product.get('selected_keyword_category') or product.get('category') or evidence.get('product_type','')
    results=[];decisions=[];seen=set()
    for item in proposals or []:
        if not isinstance(item,dict):
            decisions.append({'phrase':str(item)[:100],'status':'rejected','reason':'建议不是结构化对象'})
            continue
        p=tidy(item.get('phrase',''));quote=tidy(item.get('evidence_quote',''))
        reason=''
        if not p or len(p)>65 or len(p)<3 or not quote or re.search(r'[,;|\n\r.?!]',p):
            reason='短语格式错误或没有证据引述'
        elif violating_brands(p):reason='禁用品牌词'
        elif FIBRE_PATTERN.search(p):reason='禁止材料成分词'
        elif is_material_forbidden(p,evidence.get('verified_visual_observations'),category):reason='材质/内里证据不足'
        elif product.get('variant_count',1)>1 and (
                lambda v:v[1] or v[0]!=p)(strip_variant_markers(p)):
            reason='主体标题不可混入变体颜色或尺码'
        evidence_matches=[]
        if not reason:
            evidence_matches=[(src,key,text) for src,key,text in observations
                 if normalized(quote) and normalized(quote) in normalized(text) and not NEGATION.search(quote)]
            if not evidence_matches:reason='证据原句不在识图观察或可信字段中，或引用包含否定/不确定词'
        if not reason and role=='core' and not sweatshirt_core_ok(p,product,evidence):
            reason='商品核心词与主图类别不符'
        if not reason and evidence_conflict(p,evidence,role):reason='与图片/可信字段的否定特征冲突'
        if not reason:
            r=_roots(p,locale)
            quote_roots=_roots(' '.join(text for _,_,text in evidence_matches),locale)
            # Equivalent construction can be described across different
            # affirmative visual fields. Still require the original quote
            # to be an exact observed substring (verified above).
            affirmative=' '.join(text for _,_,text in observations
                if not NEGATION.search(text))
            quote_roots |= _roots(affirmative,locale)
            generic=(GENERIC_CONTEXT | {'woman','women','womens','ladies','man','mens','hoodie'})
            if not r or (r-quote_roots-generic):reason='词根无法由图片原句支持'
        key=normalized(p)
        if not reason and key in seen:reason='与已通过建议重复'
        if not reason and len(results)>=limit:reason='本次视觉建议已达到上限'
        if reason:
            decisions.append({'phrase':p,'evidence_quote':quote,'status':'rejected','reason':reason})
            continue
        seen.add(key)
        src,field,fact=evidence_matches[0]
        try:priority=max(1,min(5,int(item.get('priority',2) or 2)))
        except (TypeError,ValueError):priority=3
        row={'phrase':p,'kind':role,'priority':priority,
            'custom':True,'custom_provenance':'v081_main_image_evidence_term',
            'evidence_quote':quote,'evidence_source':src,'evidence_field':field,
            'source':f'AI主图证据/{src}/{field}',
            'sources':[f'AI主图证据/{src}/{field}'],
            'provenance':'单主图观察/可信字段核实的AI建议词（非Excel原词）'}
        results.append(row)
        decisions.append({'phrase':p,'evidence_quote':quote,'status':'approved',
                          'reason':'引用原句与词根核验通过','evidence_field':field,
                          'evidence_source':src})
    return results,decisions


def approve_visual_terms(proposals,evidence,product,role='attribute',limit=24):
    """Backward-compatible production gate; decisions also exposed for logs."""
    return audit_visual_terms(proposals,evidence,product,role,limit)[0]
