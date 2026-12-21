"""Evidence-first dual longtail selection; NEVER choose the first passing pair.

Every pair is scored without needing another AI request.  Original bank/source
rows are preserved; scoring does not magically verify a product claim.  The
existing semantic, brand, provenance and category truth gates still apply.
"""
from __future__ import annotations
import re
from collections import Counter
from functools import lru_cache
from .keywords import normalized
from .longtail_selection import feature_terms

# Deliberately restricted to visible apparel constructions and other concrete
# distinguishing features. Generic marketing, use-cases and audience words have
# no positive feature value. Chinese image evidence is mapped conservatively.
FEATURES={
 'hood': (r'\b(?:hooded|hoodie|hoods?)\b',r'连帽|兜帽'),
 'zip': (r'\b(?:zip|zipper|zipped|zip-up)\b',r'拉链'),
 'button': (r'\b(?:button(?:ed)?|buttons?|button-down)\b',r'纽扣|扣子|排扣'),
 'long sleeve': (r'\blong[- ]?sleeves?\b',r'长袖'),
 'short sleeve': (r'\bshort[- ]?sleeves?\b',r'短袖'),
 'pocket': (r'\bpockets?\b',r'口袋|贴袋'),
 'ribbed cuffs': (r'\bribbed[- ]?cuffs?\b',r'罗纹.{0,6}袖口|袖口.{0,6}罗纹'),
 'ribbed hem': (r'\bribbed[- ]?hem\b',r'罗纹.{0,6}下摆|下摆.{0,6}罗纹'),
 'drop shoulder': (r'\bdrop(?:ped)?[- ]?shoulders?\b',r'落肩'),
 'collar': (r'\b(?:collar|collared|lapel)\b',r'翻领|衣领|领口'),
 'crew neck': (r'\b(?:crew[- ]?neck|round[- ]?neck)\b',r'圆领'),
 'v neck': (r'\bv[- ]?neck\b',r'V领'),
 'mock neck': (r'\b(?:mock[- ]?neck|stand[- ]?collar|funnel[- ]?neck)\b',r'立领|高领'),
 'loose fit': (r'\b(?:loose|relaxed|oversized)\b',r'宽松|落肩'),
 'floral': (r'\b(?:floral|flower)\b',r'花卉|碎花|花朵'),
 'stripe': (r'\b(?:stripe|striped|stripes)\b',r'条纹'),
 'check': (r'\b(?:checked|plaid|checkered|gingham)\b',r'格纹|格子'),
 'christmas': (r'\bchristmas\b',r'圣诞'),
 'print': (r'\b(?:printed|graphic|patterned|print)\b',r'印花|图案|印字'),
 'two piece': (r'\b(?:two[- ]?pieces?|2[- ]?pieces?)\b',r'两件套|上下两件'),
 'cuffed bottoms': (r'\b(?:cuffed[- ]?bottoms?|bottoms?[- ]?cuffed|cuffed[- ]?trousers?)\b',r'束口裤脚|收口裤脚'),
 'full length': (r'\b(?:full[- ]?length[- ]?(?:trousers?|pants?)|long[- ]?(?:trousers?|pants?))\b',r'长裤|全长裤'),
 'waistband': (r'\b(?:elastic(?:ated|ized)?[- ]waist(?:band)?|stretch[- ]waistband)\b',r'松紧腰|弹力腰'),
 'drawstring': (r'\bdrawstring\b',r'抽绳'),
 'elastic cuffs': (r'\b(?:elastic(?:ated|ized)?|gathered)[- ]cuffs?\b',r'松紧袖口'),
 'straight leg': (r'\bstraight[- ]leg\b',r'直筒'),
 'bow print': (r'\b(?:bows?[- ]print|bows?[- ]pattern|printed[- ]bows?|bow motifs?)\b',r'蝴蝶结印花'),
 'pile texture': (r'\b(?:textured[- ]pile|raised[- ]pile|plush[- ]texture)\b',r'绒面纹理'),
 'contrast piping': (r'\b(?:contrast(?:ing)?[- ]pip(?:ing|ed)|contrast(?:ing)?[- ]trim)\b',r'撞色滚边|对比色滚边'),
 'feather print': (r'\b(?:feather[- ]print|feather motifs?|feather pattern)\b',r'羽毛印花'),
 'pull on': (r'\bpull[- ]on\b',r'套穿'),
 'trousers': (r'\b(?:trousers|pants|bottoms)\b',r'长裤|裤装|裤子'),
}
NEGATION=re.compile(r'\b(?:no|not|without|never|uncertain|unknown|unclear|unverified|maybe|possibly|cannot|absent)\b|没有|未见|不带|无拉链|无帽|无口袋|不确定|疑似|无法',re.I)
GENERIC=re.compile(r'\b(?:everyday|casual|fashion|stylish|popular|trend|wear|clothing|apparel|gift|gifts|for|women|womens|ladies|uk|outfit|outfits|essential|basic|style|styles|summer|winter)\b',re.I)

def _positive_facts(evidence):
    facts=[]
    for origin in ('verified_visual_observations','documented_attributes'):
        d=(evidence or {}).get(origin) or {}
        if not isinstance(d,dict):continue
        for v in d.values():
            for item in v if isinstance(v,(list,tuple)) else [v]:
                text=str(item or '').strip()
                from .title_policy_v133 import positive_text
                text=positive_text(text)
                if text:facts.append(text)
    return facts

@lru_cache(maxsize=32768)
def _cached_features(text):
    return frozenset(key for key,(en,zh) in FEATURES.items()
            if re.search(en,text,re.I) or re.search(zh,text,re.I))

def _features(text):
    return set(_cached_features(str(text)))

def phrase_quality(phrase,evidence):
    return _quality_cached(str(phrase),tuple(_positive_facts(evidence))).copy()

@lru_cache(maxsize=32768)
def _quality_cached(phrase,facts):
    observed=set().union(*(_features(f) for f in facts)) if facts else set()
    asserted=_features(phrase)
    supported=asserted&observed
    unsupported=asserted-observed
    # Some constructions overlap (e.g. print + floral): retain distinct
    # identities but value each matched concrete feature.
    meaningful=feature_terms(phrase)
    plain={x for x in meaningful if x not in {'for','and','with','fashion','casual','style','basic','everyday','pyjama','pyjamas','pajama','pajamas','pjs','sleepwear','loungewear'}}
    evidence_tokens=set(re.findall(r'[a-z]{3,}', ' '.join(facts).casefold()))
    lexical=len(plain&evidence_tokens)
    generic_count=len(GENERIC.findall(phrase))
    unsupported_penalty=len(unsupported)*6
    score=12*len(supported)+min(4,lexical)*2-unsupported_penalty-min(7,generic_count)
    if not supported:score-=8
    if len(phrase.split())<3:score-=2
    return {'score':score,'supported':sorted(supported),'unsupported':sorted(unsupported),
            'generic_count':generic_count,'lexical_overlap':lexical,
            'feature_terms':sorted(meaningful)}

def pair_quality(pair,evidence):
    if not isinstance(pair,(list,tuple)) or len(pair)!=2:return {'score':-9999,'coverage':0,'supported':[]}
    names=[p.get('phrase','') if isinstance(p,dict) else str(p) for p in pair]
    a,b=(phrase_quality(n,evidence) for n in names)
    unique=set(a['supported'])|set(b['supported'])
    shared=set(a['supported'])&set(b['supported'])
    common=feature_terms(names[0])&feature_terms(names[1])
    # Prefer BOTH phrases carrying meaningful, independently observed details;
    # tolerate a generic name only as a lower-quality fallback.
    score=a['score']+b['score']+9*len(unique)-12*len(shared)-5*len(common)
    if a['supported'] and b['supported']:score+=10
    if not unique:score-=20
    return {'score':score,'coverage':len(unique),'supported':sorted(unique),
            'unsupported':sorted(set(a['unsupported'])|set(b['unsupported'])),
            'generic_penalty':a['generic_count']+b['generic_count'],
            'matched_first':a['supported'],'matched_second':b['supported']}

def prioritize_pairs(rows,evidence,product=None,limit=220):
    """Rank WHOLE candidate pool and diversify feature signatures.

    Does not depend on workbook order or model suggestion order.  For expensive
    composition, bounded representative finalists are selected by score first.
    """
    scored=[];seen=set()
    for pair in rows:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2:continue
        names=[str(x.get('phrase','') if isinstance(x,dict) else x).strip() for x in pair]
        key=tuple(normalized(s) for s in names)
        if not all(key) or key in seen:continue
        seen.add(key)
        q=pair_quality(pair,evidence)
        scored.append((q['score'],q['coverage'],q['generic_penalty'],key,pair,q))
    scored.sort(key=lambda s:(-s[0],-s[1],s[2],s[3]))
    taken=[];groups=Counter()
    for item in scored:
        signature=tuple(item[5]['supported'])
        if groups[signature]>=12:continue
        taken.append(item);groups[signature]+=1
        if len(taken)>=limit:break
    return [item[4] for item in taken], {'candidate_pairs_ranked':len(scored),
        'returned_pairs':len(taken),
        'top_pairs':[{'phrases':[x.get('phrase','') if isinstance(x,dict) else x for x in s[4]],
                      'score':s[0],'facts':s[5]['supported']}
                     for s in taken[:10]]}

def recall_specific_tails(rows,evidence,product=None,limit=70):
    """Recover picture-specific tails buried deep in an unrelated/general bank.

    Score EVERY bank tail cheaply, then apply the *existing* full semantic and
    category safety gates to the best evidence-backed finalists only. This is
    a supplementary source of candidates, never a shortcut around checking.
    """
    from .policy_v087 import tail_issues
    checked=[];seen=set()
    for row in rows or []:
        name=str(row.get('phrase') or '').strip()
        key=normalized(name)
        if not key or key in seen or len(name)>65:continue
        seen.add(key)
        q=phrase_quality(name,evidence)
        if not q['supported']:continue
        checked.append((q['score'],q['generic_count'],key,row,q))
    checked.sort(key=lambda r:(-r[0],r[1],r[2]))
    selected=[];buckets=Counter();rejected=0
    for score,_,_,row,q in checked[:max(limit*5,180)]:
        signature=tuple(q['supported'])
        if buckets[signature]>=10:continue
        if tail_issues(row.get('phrase',''),evidence,product):
            rejected+=1;continue
        selected.append(row);buckets[signature]+=1
        if len(selected)>=limit:break
    return selected,{'full_bank_scanned':len(seen),
                     'distinctive_source_candidates':len(checked),
                     'distinctive_source_added':len(selected),
                     'finalist_rejected_by_truth_gates':rejected}
