"""v0.8.0. Verified longtail edits, category-semantic core selection, brand gate.

Derived longtails can remove a redundant audience marker or replace ONE
category noun with an exact seller-bank core. They are NOT invented SEO terms.
"""
from __future__ import annotations
import re
from pathlib import Path
from .keywords import normalized
from .longtitle import tidy
from .policy_v077 import strip_variant_markers
from .policy_v079 import sweatshirt_category, GENERIC_REPLACE

from .source_tail_v132 import GENDER as AUDIENCE
# Curated *starter* list, not a representation of every registered trademark.
DEFAULT_BLOCKED=(
    'Nike','Adidas','Puma','Under Armour','The North Face','Columbia','Champion',
    'Reebok','New Balance','Lululemon','Gymshark','Calvin Klein','Tommy Hilfiger',
    'Ralph Lauren','Hugo Boss','Gucci','Prada','Louis Vuitton','Burberry',
    'Disney','Marvel','Star Wars','Harry Potter','Barbie','Hello Kitty',
    'Pokemon','Sanrio','Minecraft','Roblox','TikTok','Shein','Zara',
    'H&M','Uniqlo','Primark','Levis','Levi Strauss','Carhartt','Patagonia',
    'Arc Teryx','Canada Goose','Ugg','Crocs','Jordan','Converse',
)

def blocked_brands(config_file=None):
    terms=list(DEFAULT_BLOCKED)
    if config_file is None:
        # Persist as a plain configuration file distributed with the project.
        config_file=Path(__file__).parent.parent/'config'/'禁止品牌词.txt'
    p=Path(config_file)
    if p.is_file():
        terms.extend(x.strip() for x in p.read_text(encoding='utf-8-sig').splitlines()
                     if x.strip() and not x.lstrip().startswith('#'))
    return list(dict.fromkeys(x.casefold() for x in terms if x))

def _brand_pattern(term):
    words=re.findall(r'[a-z0-9]+',term.casefold())
    if not words:return None
    # Ignore punctuations or spacing between brand words but not letters of
    # adjacent ordinary words, e.g. 'Puma' should not block 'Pumace'.
    return re.compile(r'(?<![a-z0-9])'+r'[\s\W_]*'.join(map(re.escape,words))+r'(?![a-z0-9])',re.I)

def violating_brands(text,config_file=None):
    return [x for x in blocked_brands(config_file) if (p:=_brand_pattern(x)) and p.search(str(text or ''))]


def normalize_audience(phrase, keep=False):
    """Remove redundant gender from SECOND and later phrase, never invent filler.

    A standalone dangling preposition (for) is removed. This retains all
    original distinguishing features and writes a list of deleted tokens.
    """
    text=tidy(phrase)
    if keep:return text,[]
    removed=AUDIENCE.findall(text)
    if not removed:return text,[]
    from .source_tail_v132 import remove_gender
    text=remove_gender(text) or AUDIENCE.sub(' ',text)
    text=re.sub(r'\b(?:for|of|by)\s*(?=$)', '',text,flags=re.I)
    text=re.sub(r'\s+',' ',text).strip(' -')
    return text,removed


def _sources(row):
    v=row.get('sources') or row.get('source') or []
    if isinstance(v,str):return [v]
    return list(v) if isinstance(v,(list,tuple,set)) else []


def _original_bank_row(source,original_bank):
    norm=normalized(source)
    for row in original_bank or []:
        if normalized(row.get('phrase',''))==norm:return row
    return None


def _noun_conflict(phrase,category,positive_facts=''):
    """Block category contradictions, including negated hood claims."""
    p=normalized(phrase)
    facts=normalized(positive_facts)
    no_hood=bool(re.search(r'\b(?:no|without|non)\s+(?:a\s+)?hood\b',p+' '+facts))
    no_pockets=bool(re.search(r'\b(?:no|without|non)\s+(?:any\s+)?pockets?\b',p+' '+facts))
    if no_hood and re.search(r'\b(?:hoodies?|hooded|hoody)\b',p):return True
    if no_pockets and re.search(r'\b(?:pockets?|kangaroo)\b',p):return True
    if sweatshirt_category(category):
        if re.search(r'\b(?:raincoats?|waistcoats?|vests?|cardigans?|jackets?|coats?)\b',p):return True
    return False


def compatible_core_bank(core_rows, product, evidence):
    """Select actual bank nouns semantically relevant to this real product.

    Unlike v079 there is no hardcoded allowlist of five terms. A garment term
    cannot become suitable merely because an unrelated attribute mentions it.
    Positively recognised construction and category decide compatibility.
    """
    category=str(product.get('selected_keyword_category') or product.get('category') or evidence.get('product_type') or '')
    observations=' '.join(str(x) for x in (evidence.get('verified_visual_observations') or {}).values())
    documents=' '.join(str(x) for x in (evidence.get('documented_attributes') or {}).values())
    facts=normalized(observations+' '+documents)
    no_hood=bool(re.search(r'\b(?:no|without|non)\s+(?:a\s+)?hood\b',facts))
    is_hooded=bool(re.search(r'\b(?:hooded|hoodie|attached hood|drawstring hood)\b',facts)) and not no_hood
    sport=bool(re.search(r'\b(?:gym|sport|athletic|active|workout|running|fitness|training)\b',facts))
    confirmed_sweatshirt=sweatshirt_category(category)
    selected=[]
    for row in core_rows or []:
        term=tidy(row.get('phrase',''))
        p=normalized(term)
        if not p or violating_brands(term):continue
        # v0.8.1: a catalogue membership is NOT garment compatibility. The
        # task #35 false nouns (Bolero / Robe / Shrugs / Cover ups / Outwear)
        # must be rejected before the composer, not left for paid AI review.
        from .policy_v081 import sweatshirt_core_ok
        if confirmed_sweatshirt and not sweatshirt_core_ok(term,product,evidence):continue
        if _noun_conflict(term,category,facts):continue
        if confirmed_sweatshirt:
            if re.search(r'\b(?:raincoat|vest|waistcoat|cardigan|jacket|coat|windbreaker|dress|blouse)\b',p):continue
            if re.search(r'\b(?:hoodies|hoodie|hooded|hoody)\b',p) and not is_hooded:continue
            if re.search(r'\b(?:activewear|sportswear|sportwear|gymwear)\b',p) and not sport:continue
            # Dynamic: start from EVERY currently imported A-column core, then
            # subtract demonstrably unrelated garment types and unsupported
            # specialised function nouns. Do NOT keep a fixed 5-name allowlist.
            if re.search(r'\b(?:dress|skirt|blouse|trousers?|pants?|leggings?|shoes?|rainwear|tshirts?|t shirts?)\b',p):continue
            if re.search(r'\b(?:activewear|sportswear|gymwear)\b',p) and not sport:continue
            # Safety: a standalone arbitrary category word is not automatically
            # a sweater synonym; ask whether observations genuinely support it.
            if len(p.split())>3 and not any(p in normalized(v) for v in
                    (evidence.get('documented_attributes') or {}).values()):continue
        selected.append(row)
    return selected


def derived_tail(base,original_bank,core_rows,category, remove_gender=False,
                 replace_with='',facts=''):
    """Make an auditable derivative. All non-audience words are original, apart
    from exactly one core noun substituted from the verified product core pool.
    """
    if not isinstance(base,dict) or base.get('custom'):return None
    current=tidy(base.get('phrase',''))
    origin=tidy(base.get('derived_from') or current)
    source=_original_bank_row(origin,original_bank)
    if not source or not _sources(source):return None
    cleaned,removed_variant=strip_variant_markers(origin)
    if not cleaned:return None
    # A parent bank often has already stripped colours/sizes.
    if normalized(cleaned)!=normalized(current):return None
    if violating_brands(current):return None
    new=current;gender_removed=[]
    if remove_gender:new,gender_removed=normalize_audience(new)
    replaced=None
    if replace_with:
        key=normalized(replace_with)
        bank={normalized(r.get('phrase','')):r for r in core_rows}
        if key not in bank or violating_brands(replace_with):return None
        if _noun_conflict(replace_with,category,facts):return None
        original_nouns=re.findall(r'\b(?:sweatshirts?|sweaters?|jumpers?|pullovers?|tops?|hoodies?)\b',new,re.I)
        for noun in original_nouns:
            if normalized(noun)==key:continue
            tmp,count=re.subn(r'(?<![A-Za-z])'+re.escape(noun)+r'(?![A-Za-z])',replace_with,new,count=1,flags=re.I)
            if count and not _noun_conflict(tmp,category,facts):
                new=tmp;replaced={'from':noun,'to':replace_with};break
        if replaced is None:return None
    if new==current or len(new.split())<2 or len(new)>75:return None
    if violating_brands(new) or _noun_conflict(new,category,facts):return None
    result=dict(base,phrase=new,source=_sources(source),sources=_sources(source),
                derived_from=origin,origin_kind='v080_source_backed_tail_edit',
                v080_operations={'remove_gender':bool(gender_removed),'gender_removed':gender_removed,
                                 'category_replacement':replaced},
                removed_variant_tokens=removed_variant)
    if replaced:result.update(category_replacement=replaced,replacement_bank_core=replaced['to'])
    return result


def audit_derived_tail(row,original_bank,verified_core_bank,category,facts=''):
    if not isinstance(row,dict) or row.get('origin_kind')!='v080_source_backed_tail_edit':return False
    original=tidy(row.get('derived_from',''))
    ops=row.get('v080_operations') or {}
    if not isinstance(ops,dict):return False
    result=derived_tail({'phrase':strip_variant_markers(original)[0],
                        'derived_from':original, 'source':row.get('source')},
                        original_bank,verified_core_bank,category,
                        remove_gender=bool(ops.get('remove_gender')),
                        replace_with=(ops.get('category_replacement') or {}).get('to',''),facts=facts)
    return bool(result and normalized(result['phrase'])==normalized(row.get('phrase',''))
                and result.get('v080_operations')==ops and
                set(_sources(result))==set(_sources(row)))


def expand_source_pairs(raw,match,bank_tails,original_tails,verified_cores,product,evidence,
                        max_pairs=180):
    """Consider original and SOURCE-EDITABLE tails, not just six AI-suggested pairs.

    Search all AI-retrieved candidates, including supporting tails, without
    sending extra tokens. A derived pair is scored by length/feature diversity
    before the expensive beam planner sees it.
    """
    from itertools import combinations
    from .longtail_selection import longtail_pair_errors,feature_terms
    from .policy_v077 import approve_custom_longtails
    category=product.get('selected_keyword_category') or product.get('category','')
    facts=' '.join(str(x) for x in (evidence.get('verified_visual_observations') or {}).values())
    available={normalized(r.get('phrase','')):r for r in bank_tails or []}
    if match.get('custom_primary_longtails'):
        custom=approve_custom_longtails(match.get('custom_primary_longtails'),evidence,
                                        category,product.get('variant_count',1))
        for row in custom:
            if not violating_brands(row.get('phrase','')):
                available.setdefault(normalized(row['phrase']),row)
    original={normalized(r.get('phrase','')):r for r in original_tails or []}
    cores=[r.get('phrase','') for r in verified_cores if not violating_brands(r.get('phrase',''))]
    seeds=[];used=set()
    model_pairs=[p for p in raw if isinstance(p,list) and len(p)==2]
    for pair in model_pairs:
        for x in pair:
            name=tidy(x.get('phrase','') if isinstance(x,dict) else x)
            key=normalized(name)
            if key not in used and key in available and not violating_brands(name):
                used.add(key);seeds.append(available[key])
    for x in match.get('supporting_longtails') or []:
        name=tidy(x.get('phrase','') if isinstance(x,dict) else x)
        key=normalized(name)
        if key not in used and key in available and not violating_brands(name):
            used.add(key);seeds.append(available[key])
    seeds=seeds[:36]
    # Generate new pairs from all retrieved terms, not only the AI's explicit
    # pair list. An AI shortlist itself remains capped to protect token usage.
    combos=list(model_pairs)+[list(p) for p in combinations(seeds,2)]
    custom_rows=[x for x in available.values() if x.get('custom')]
    if custom_rows:
        for x in custom_rows[:8]:
            for y in seeds[:18]+custom_rows[:8]:
                if normalized(x['phrase'])!=normalized(y['phrase']):
                    combos.append([x,y])
    proposed=[];seen_pairs=set();derived_count=0
    for pair in combos[:900]:
        if not isinstance(pair,list) or len(pair)!=2:continue
        base=[]
        for item in pair:
            phrase=tidy(item.get('phrase','') if isinstance(item,dict) else item)
            row=available.get(normalized(phrase))
            if row is None:break
            base.append(row)
        if len(base)!=2:continue
        a,b=base
        from .source_tail_v132 import order_gender_first,has_gender
        a,b=order_gender_first(a,b);base=[a,b]
        if not has_gender(a['phrase']):continue
        # The FIRST gender occurrence is allowed, and the later one is
        # deleted in a source-audited way. This prevents 4x Women pileups.
        repeated=bool(AUDIENCE.search(a['phrase']) and AUDIENCE.search(b['phrase']))
        edited=derived_tail(b,original_tails,verified_cores,category,
                            remove_gender=True,facts=facts) if repeated else None
        versions=[(a,edited or b)]
        # A source term such as 'sweatshirt' may occur twice; replace ONE with
        # any VERIFIED relevant bank core, not a global 5-word allowlist.
        for k in cores:
            for slot in (1,0):
                source=base[slot]
                current=versions[0][slot]
                removal=(slot==1 and repeated)
                changed=derived_tail(source,original_tails,verified_cores,category,
                           remove_gender=removal,replace_with=k,facts=facts)
                if changed and normalized(changed['phrase'])!=normalized(current['phrase']):
                    variant=list(versions[0]);variant[slot]=changed
                    versions.append(tuple(variant))
        for x,y in versions:
            phrases=(x['phrase'],y['phrase'])
            key=tuple(map(normalized,phrases))
            if key in seen_pairs or len(' '.join(phrases))>75:continue
            if violating_brands(' '.join(phrases)) or _noun_conflict(' '.join(phrases),category,facts):continue
            if not has_gender(phrases[0]) or len(AUDIENCE.findall(' '.join(phrases)))>1:continue
            if longtail_pair_errors(phrases[0],phrases[1],strict=True,
                                    allow_audience_repeat=True):continue
            seen_pairs.add(key)
            novelty=len(feature_terms(phrases[0])|feature_terms(phrases[1]))
            origin_edits=sum(bool(v.get('v080_operations')) for v in (x,y))
            score=(novelty*9 + min(74,len(' '.join(phrases)))*0.25
                   - 1.8*origin_edits)
            proposed.append((score,[x,y]))
            derived_count+=origin_edits
    proposed.sort(key=lambda x:x[0],reverse=True)
    results=[x[1] for x in proposed[:max_pairs]]
    return results,{'source_pair_candidates':len(combos),
                    'audited_legal_pairs':len(proposed),
                    'sent_to_planner':len(results),'source_edits':derived_count,
                    'core_candidates':cores[:25], 'has_extra_ai_request':False}
