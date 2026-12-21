"""UK women's outerwear: reserved terminal 'Top' only upon proven core scarcity.

`Top` is NOT imported as a normal core keyword and can never rescue a bounded
standard-search timeout. The proof is conservative and re-evaluated in review.
"""
from __future__ import annotations
import time
from collections import defaultdict

TOP_SOURCE='规则:UK女士外套:核心数量不足末位Top'
TOP_ROLE='top_terminal_exception'


def is_last_top_row(row):
    return (isinstance(row,dict) and row.get('phrase')=='Top'
            and row.get('origin_kind')==TOP_ROLE
            and row.get('source_role')=='rule_only'
            and row.get('source')==TOP_SOURCE)


def _maximum_by_family(cores):
    from .outerwear_policy_v123 import core_intent
    best={}
    for c in cores:
        fam=core_intent(c.get('phrase'))
        if fam and (fam not in best or len(c['phrase'])>len(best[fam]['phrase'])):
            best[fam]=c
    return best


def _max_attrs(attrs):
    best={}
    for a in attrs:
        feat=a.get('feature')
        if feat and (feat not in best or len(a['phrase'])>best[feat]):
            best[feat]=len(a['phrase'])
    return best


def shortage_proof(cores,attrs):
    """Return an auditable mathematical shortage certificate, or None.

    * 1 genuine intent: any normal two-core standard title is impossible.
    * 2 genuine intents: N>=3 is impossible; N=2 is impossible ONLY if a
      deliberately optimistic length upper bound is below TITLE_MIN.
    A failed beam search or limited tail-pair scan is never considered proof.
    """
    families=_maximum_by_family(cores)
    lengths=_max_attrs(attrs)
    n=len(families)
    if n<1 or n>2:return None
    needed=2*(n+1)
    if len(lengths)<needed:return None
    proof={'proof_type':'all_admissible_core_families',
           'families':sorted((fam,len(row['phrase'])) for fam,row in families.items()),
           'attribute_max_lengths':sorted(lengths.items()),
           'real_core_family_count':n,'last_core':'Top',
           'reason':'全品类可用核心意图仅1个，无法组成最少两核心标准循环' if n==1 else ''}
    if n==2:
        # 75 is an unconditional upper bound on the two-longtail front,
        # ignoring extra word cap and feature conflicts. Six spaces for two
        # groups (attr+attr+core) may also overestimate in this bound.
        optimistic=75+sum(sorted(lengths.values(),reverse=True)[:4]) + sum(
            sorted((len(c['phrase']) for c in families.values()),reverse=True)[:2])+6
        proof['max_two_core_title_length']=optimistic
        if optimistic>=180:return None
        proof['reason']='可用核心意图仅2个，且所有标准两核心标题的保守长度上界仍不足180'
    return proof


def verify_top_shortage_proof(proof,groups):
    from .outerwear_policy_v123 import core_intent
    if not isinstance(proof,dict) or proof.get('last_core')!='Top':return False
    if proof.get('proof_type')!='all_admissible_core_families':return False
    try:
        families=proof['families']; attrmax=dict(proof['attribute_max_lengths'])
        n=int(proof['real_core_family_count'])
        if n not in (1,2) or len(families)!=n or len(attrmax)<2*(n+1):return False
        if len(groups)!=n+1 or groups[-1].get('core')!='Top':return False
        if len({fam for fam,_ in families})!=n or any(int(size)<=0 for _,size in families):return False
        actual=[core_intent(g.get('core','')) for g in groups[:-1]]
        if set(actual)!={fam for fam,_ in families} or len(actual)!=n:return False
        if any(not isinstance(g.get('attributes'),list) or len(g['attributes'])!=2 for g in groups):return False
        if n==2:
            optimistic=75+sum(sorted((int(x) for x in attrmax.values()),reverse=True)[:4]) +sum(sorted((int(size) for _,size in families),reverse=True)[:2])+6
            if optimistic>=180 or optimistic!=proof.get('max_two_core_title_length'):return False
        return True
    except (ValueError,KeyError,TypeError):return False



def _fallback_beam(states,width=420):
    """Keep longer, diverse-length possibilities; AI-cost first lost all valid finals."""
    from collections import defaultdict
    buckets=defaultdict(list)
    for state in states:
        # Preserve distinct feature occupancy; two states with the same length
        # but different unused attributes have different future possibilities.
        bucket=(state['length']//6,min(3,state['ai_count']),
                tuple(sorted(state['used'])),tuple(sorted(state['families'])))
        buckets[bucket].append(state)
    retained=[]
    for group in buckets.values():
        group.sort(key=lambda x:(-x['length'],x['ai_count'],-x['score']))
        retained.extend(group[:2])
    # Search long-enough states first, but keep a spread of lengths and AI tiers.
    retained.sort(key=lambda x:(-x['length'],x['ai_count'],-x['score']))
    selected=[];quotas={}
    for state in retained:
        key=(state['length']//8,min(state['ai_count'],3))
        if quotas.get(key,0)>=45:continue
        quotas[key]=quotas.get(key,0)+1
        selected.append(state)
        if len(selected)>=width:break
    return selected

def find_last_top(pairs,cores,attrs,proof,max_seconds=8):
    """Bounded constructive fallback: all genuine core intents, then Top.

    It preserves the exact 2 attributes + 1 core rhythm. It may fail honestly
    if source-backed attribute phrases cannot yield 180-195 chars.
    """
    if not proof:return None
    from .outerwear_v123 import (_modifiers,_norm,_word_ok,_attr_pair_options,
        _diverse_core_pool,group_slots)
    from .outerwear_policy_v123 import core_intent
    from .two_stage_format_v117 import audit as slot_audit,is_subphrase
    from .attribute_priority_v120 import generic_title_errors
    from .title_global_v093 import TITLE_MIN,TITLE_MAX
    real_count=proof['real_core_family_count']
    family_ids={f for f,_ in proof['families']}
    last={'phrase':'Top','sources':[TOP_SOURCE],'source':TOP_SOURCE,
          'source_role':'rule_only','origin_kind':TOP_ROLE,'score':0}
    started=time.monotonic()
    best=None;best_key=None
    for tail_score,left,right in pairs:
        if time.monotonic()-started>max_seconds:break
        opening=left['phrase']+' '+right['phrase']
        if 'top' in _norm(opening).split():continue
        occupied=frozenset(_modifiers(opening))
        base_cores=_diverse_core_pool([c for c in cores
            if core_intent(c['phrase']) in family_ids
            and not (_modifiers(c['phrase'])&occupied)
            and not any(is_subphrase(c['phrase'],t) or is_subphrase(t,c['phrase'])
                        for t in (left['phrase'],right['phrase']))],limit=30)
        if {core_intent(c['phrase']) for c in base_cores}!=family_ids:continue
        if len({a['feature'] for a in attrs if a['feature'] not in occupied})<2*(real_count+1):continue
        states=[{'text':opening,'length':len(opening),'groups':[],
                 'used':occupied,'families':frozenset(),
                 'ai_count':0,'score':tail_score,'attr_rows':[]}]
        for idx in range(real_count+1):
            final=(idx==real_count)
            next_states=[]
            for state in states:
                if time.monotonic()-started>max_seconds:break
                for cost,neg,a,b in _attr_pair_options(attrs,state['used'],limit=34):
                    features={a['feature'],b['feature']}
                    if features&state['used']:continue
                    if is_subphrase(a['phrase'],state['text']) or is_subphrase(b['phrase'],state['text']):continue
                    new_used=state['used']|features
                    options=([last] if final else [c for c in base_cores
                         if core_intent(c['phrase']) not in state['families']
                         and not (_modifiers(c['phrase'])&new_used)
                         and not is_subphrase(c['phrase'],state['text'])])
                    for core in options[:30]:
                        new_families=state['families']|({core_intent(core['phrase'])} if not final else set())
                        if final and new_families!=family_ids:continue
                        new_text=' '.join((state['text'],a['phrase'],b['phrase'],core['phrase']))
                        if len(new_text)>TITLE_MAX or not _word_ok(new_text):continue
                        new_core_used=_modifiers(core['phrase'])
                        if new_core_used&new_used:continue
                        group={'attributes':[a['phrase'],b['phrase']],'core':core['phrase'],
                               'attribute_rows':[a,b],'core_row':core}
                        new={'text':new_text,'length':len(new_text),'groups':state['groups']+[group],
                             'used':new_used|new_core_used,'families':new_families,
                             'ai_count':state['ai_count']+cost,'score':state['score']-neg+core.get('score',0),
                             'attr_rows':state['attr_rows']+[a,b]}
                        if not final:
                            next_states.append(new)
                        elif TITLE_MIN<=len(new_text)<=TITLE_MAX and not generic_title_errors(new_text):
                            slots=group_slots(new['groups'])
                            if slot_audit(new_text,[left['phrase'],right['phrase']],slots,
                                          mode='standard',family=core_intent).ok:
                                key=(new['ai_count'],-new['score'],abs(len(new_text)-188))
                                if best_key is None or key<best_key:
                                    best=new,left,right;best_key=key
            if final:break
            states=_fallback_beam(next_states,width=420)
            if not states:break
        if best and time.monotonic()-started>max_seconds*.6:break
    if not best:return None
    state,left,right=best
    from collections import Counter
    counts=dict(Counter(a['origin_kind'] for a in state['attr_rows']))
    selection={'search_phase':'top_core_fallback','tails':[left,right],
               'cycle_groups':state['groups'],'cores':[g['core_row'] for g in state['groups']],
               'attributes':state['attr_rows'],'attribute_source_counts':counts,
               'core_count':len(state['groups']),'title':state['text'],
               'top_shortage_proof':proof,'top_fallback_explicit':True}
    return state['text'],selection
