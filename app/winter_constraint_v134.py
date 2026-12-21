"""Adapter: all vetted winter lexical alternatives -> shared exact constraint model."""
import re
from collections import Counter
from .constraint_title_v134 import solve,holidays_from_facts
from .title_word_cap import word_cap_issues

FEATURES={
 'thermal':r'\b(?:warm|winter|thermal)\b','fit':r'\b(?:relaxed|loose|slim|snug|close[ -]?fitting|fitted|skinny)\b',
 'leg_shape':r'\b(?:wide[ -]?leg|flared?|boot[ -]?cut|straight[ -]?leg|tapered)\b',
 'texture':r'\b(?:ribbed|knit|quilted|fluffy|plush|fuzzy|teddy)\b','leg_length':r'\b(?:full[ -]?length|ankle[ -]?length|cropped|capri)\b',
 'lining':r'\b(?:fleece|lined|lining|brushed inner)\b','waistband':r'\b(?:elastic(?:ated)?|drawstring|waistband)\b',
 'rise':r'\b(?:high|mid|low)[ -]?(?:rise|waist(?:ed)?)\b','pattern':r'\b(?:floral|striped?|stripes|leopard|checked|plaid|tartan|fair[ -]?isle|pattern(?:ed)?|print(?:ed)?)\b',
 'pockets':r'\bpockets?\b','foot_coverage':r'\b(?:footed|footless|foot coverage|waist to foot)\b','leg_cuffs':r'\b(?:cuffs?|cuffed|hems?)\b',
 'scene_yoga':r'\byoga\b','scene_gym':r'\b(?:gym|fitness)\b','scene_sport':r'\b(?:sport[s]?|workout|activewear|athletic|exercise|training)\b',
 'theme':r'\b(?:christmas|xmas|halloween|santa)\b','closure':r'\b(?:pull[ -]?on|zip|button fastening)\b',
 'scene_casual':r'\bcasual\b',
}

def feature(role,row):
    p=row['phrase']; f={k for k,rx in FEATURES.items() if re.search(rx,p,re.I)}
    if 'lining' in f:f.discard('texture')
    if re.search(r'(?i)\b(?:fluffy|plush|fuzzy)\s+trim\b',p):f.discard('texture');f.add('trim_detail')
    if role=='attribute':
        k=row.get('feature'); k={'leg_fit':'fit','leg_fit_relaxed':'fit','drawstring_detail':'waistband','pattern_striped':'pattern'}.get(k,k)
        if k:f.add(k)
    return f


def solve_winter(tails,attrs,cores,facts,raw,product,category,suggestions,derived,trusted,signatures,focus,thermal,fleece):
    from . import winter_bottoms_v101 as w
    from .winter_visual_signature_v103 import signature_covered,visual_claim_errors
    attrs=[a for a in attrs if w._candidate_claims_valid(a['phrase'],category,suggestions,derived,trusted,facts)
           and not visual_claim_errors(a['phrase'],facts) and not w._conflicts_with_verified_construction(a['phrase'],facts)]
    # Normal product words remain legal in multiple roles, but whole phrase
    # duplicates, specific features and repeated source donors do not.
    def score(role,row):
        p=row['phrase'];origin=row.get('origin_kind','')
        primary=bool(re.search(r'(?i)\bleggings?\b',p)) if category=='UK女士紧身裤' else bool(re.search(r'(?i)\b(?:tights?|hosiery|pantyhose)\b',p)) if category=='UK女士连裤袜' else w._focal_phrase_matches(p,focus)
        if role=='core':return 40+22*primary+35*w._focal_phrase_matches(p,focus)+5*(origin!='source_core_fragment')-25*bool(re.search(r'(?i)\b(?:base[ -]?layer|underlayer)\b',p))
        if role in ('first','second'):
            return (18*w._focal_phrase_matches(p,focus)+ (35 if role=='first' else 15)*primary+12*sum(signature_covered(p,s) for s in signatures)
                    + (8 if role=='first' and w._focal_phrase_matches(p,focus) else 0)-12*bool(re.search(r'(?i)\b(?:exercise|training|yoga|gym|fitness|sports?|workout|activewear)\b',p)))
        return {'excel_attribute':24,'excel_longtail_fragment':18,'ai_visual':3}.get(origin,1)+int(row.get('importance',0) or 0)/20+25*bool(re.search(r'(?i)\b(?:block stripe|ribbed knit|enclosed foot|belt with buckle|fluffy trim|ornate scroll)\b',p))-20*bool(re.search(r'(?i)\b(?:gym|fitness|workout|yoga|sports?|activewear)\b',p))
    def selection(title,t,gs):
        a=[x for aa,_ in gs for x in aa];c=[k for _,k in gs]
        groups=[{'attributes':list(aa),'core':k} for aa,k in gs]
        counts=dict(Counter(x.get('origin_kind','ai_visual') for x in a))
        return {'title':title,'tails':t,'attributes':a,'cores':c,'cycle_groups':groups,
                'terminal_core':c[-1]['phrase'],'constraint_model_v134':True,'search_phase':'standard','core_shortage_exception':False,
                'standard_search_exhausted':False,'standard_candidate_count':1,'core_roster_complete':True,
                'available_distinct_cores':len({w._core_semantic_family(x['phrase']) for x in cores}),
                'candidate_core_roster':[x['phrase'] for x in cores],
                'focal_tail_available':any(w._focal_phrase_matches(x['phrase'],focus) for x in tails),
                'focal_core_available':any(w._focal_phrase_matches(x['phrase'],focus) for x in cores),
                'verified_primary_product':focus,'verified_attributes':suggestions,
                'visual_signatures':signatures,'fleece_proven':bool(fleece),
                'fleece_lined_selected':bool(w.FLEECE_CLAIM.search(title)),
                'attribute_source_counts':counts,'source_backed_attribute_count':sum(v for k,v in counts.items() if k.startswith('excel'))}
    def validate(title,t,gs):
        s=selection(title,t,gs)
        return w.validate_winter_title(title,{'writer_rule_version':w.VERSION,'selected_composition':s,
            'vision_facts':raw,'trusted_product_attributes':{k:str(v) for k,v in (product.get('attributes') or {}).items() if k.startswith('verified_') or k in ('apparel_fabric_stretch','fabric_stretchability')},'thermal_category_bound':thermal})
    required=[lambda r,x,s=s:signature_covered(x['phrase'],s) for s in signatures]
    # The same search intent in both opening positions is not a distinct tail.
    def pair_ok(a,b):
        def intent(x):
            p=re.sub(r"(?i)\b(?:for|women(?:['’]s|s)?|ladies|woman|uk)\b",' ',x['phrase'])
            return set(re.findall(r'[a-z]+',p.lower()))
        aa,bb=intent(a),intent(b)
        return bool(aa and bb and aa!=bb and len(aa&bb)/len(aa|bb)<.85)
    festive=holidays_from_facts(facts)
    if festive:
        # festive design outranks sports-style keyword expansions.
        base_score=score
        def score(role,row,base_score=base_score):
            return base_score(role,row)-35*bool(re.search(r'(?i)\b(?:yoga|gym|fitness|sports?|workout|activewear)\b',row['phrase']))+30*bool(re.search(r'(?i)\b(?:trim|scroll|buckle)\b',row['phrase']))

    if any(w._focal_phrase_matches(x['phrase'],focus) for x in tails):required.append(lambda r,x:r in ('first','second') and w._focal_phrase_matches(x['phrase'],focus))
    result,d=solve(tails,attrs,cores,feature=feature,family=w._core_semantic_family,
                   validate=validate,facts=facts,score=score,required=required,render=w._format_title,timeout=15,pair_ok=pair_ok,
                   budgets=[(r"\b(?:women(?:['’]s|s)?|ladies|woman)\b",2)])
    return (selection(*result) if result else None),d
