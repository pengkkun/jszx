"""Sleepwear uses shared solver on category-approved opening pairs."""
from .constraint_title_v134 import solve

def solve_sleepwear(pairs,bank,attrs,cores,evidence,candidate_check,timeout=6):
    from . import title_rules_v095 as r
    from .source_tail_v132 import has_gender
    from .keywords import normalized
    facts={k:{'value':v,'confidence':'high'} for k,v in (evidence.get('verified_visual_observations') or {}).items()}
    # Use all already-admitted pair records, not just the old search prefix.
    index={normalized(x['phrase']):x for x in bank if x.get('role')=='longtail'}; allowed={};tails={}
    import time
    deadline=time.monotonic()+timeout
    for entry in pairs:
        if time.monotonic()>=deadline:return None,{'status':'timeout','complete':False,'reason':'pair preprocessing'}
        original=list(entry.get('phrases') or entry) if isinstance(entry,dict) else list(entry)
        for pair in r._display_pair_options(original,bank):
            if r.verify_pair(pair,evidence,bank):continue
            key=tuple(map(normalized,pair));allowed[key]=(original,int(entry.get('priority_tier',0)) if isinstance(entry,dict) else 0)
            for phrase in pair:tails[normalized(phrase)]={**index[normalized(phrase)],'phrase':phrase}
    def feat(role,row):return r._features(row['phrase'])-{'print','trousers'}
    def sc(role,row):return r.phrase_quality(row['phrase'],evidence)['score']+(18 if role=='attribute' and not row.get('derived_from') and 'image' not in str(row.get('origin_kind','')) else 0)
    def pair_ok(a,b):return (normalized(a['phrase']),normalized(b['phrase'])) in allowed
    def validate(title,t,gs):
        pair=[x['phrase'] for x in t];g=[{'attributes':[x['phrase'] for x in aa],'keyword':k['phrase']} for aa,k in gs]
        rebuilt,issues=r.compose(pair,g,bank,evidence)
        if rebuilt!=title:issues.append('title reconstruction differs')
        return issues+(candidate_check(title,pair,g) if candidate_check else [])
    result,diag=solve(list(tails.values()),attrs,cores,feature=feat,family=r.core_intent,validate=validate,score=sc,facts=facts,pair_ok=pair_ok,timeout=max(.01,deadline-time.monotonic()),budgets=[(r"\b(?:women(?:['’]s|s)?|ladies|woman)\b",1)])
    if not result:return None,diag
    title,t,gs=result;pair=[x['phrase'] for x in t];original,priority=allowed[tuple(map(normalized,pair))]
    return {'title':title,'groups':[{'attributes':[x['phrase'] for x in aa],'keyword':k['phrase']} for aa,k in gs],'pair':pair,'original_pair':original,'priority_tier':priority,'tail_separator':' ','score':0},diag
