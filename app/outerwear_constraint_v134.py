"""Outerwear adapter: retain actual source rows and independent review."""
from collections import Counter
from .constraint_title_v134 import solve

def solve_outerwear(tails,attrs,cores,raw_facts,product,subtype,*,timeout=7):
    from . import outerwear_v123 as o
    def feature(role,row):
        return o._attr_claims(row) if role=='attribute' else o._modifiers(row['phrase'])
    def score(role,row):
        if role=='attribute':return (18 if str(row.get('origin_kind','')).startswith('excel') else 0)+float(row.get('score',0) or 0)
        return float(row.get('score',0) or 0)+(12 if role=='core' else 0)
    def selection(title,t,groups):
        a=[x for aa,_ in groups for x in aa];c=[k for _,k in groups]
        return {'search_phase':'standard','subtype':subtype,'tails':t,'cycle_groups':[{'attributes':[x['phrase'] for x in aa], 'attribute_rows':list(aa),'core':k['phrase'],'core_row':k} for aa,k in groups], 'cores':c,'attributes':a,'core_count':len(c),'title':title,'attribute_source_counts':dict(Counter(x.get('origin_kind','') for x in a))}
    def validate(title,t,groups):
        return o.validate_outerwear_title(title,{'writer_rule_version':o.VERSION,'selected_composition':selection(title,t,groups),'vision_facts':raw_facts,'trusted_product_attributes':product.get('attributes') or {},'variant_count':int(product.get('variant_count') or 1)})
    def pair_ok(a,b):
        pa,pb=a['phrase'],b['phrase'];wa,wb=o._tail_intent_tokens(pa),o._tail_intent_tokens(pb)
        return not (o.is_subphrase(pa,pb) or o.is_subphrase(pb,pa) or (wa and wb and len(wa&wb)/len(wa|wb)>=.8)) and o._word_ok(pa+' '+pb)
    result,diag=solve(tails,attrs,cores,feature=feature,family=o.core_intent,validate=validate,facts=o.verified_facts(raw_facts),score=score,timeout=timeout,pair_ok=pair_ok,min_cores=1,budgets=[(r'\bcoats?\b',3),(r'\bjackets?\b',3),(r'\bcardigans?\b',3),(r'\bgilets?\b',3)])
    return (selection(*result) if result else None),diag
