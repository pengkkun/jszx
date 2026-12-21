"""Shared binary constraint solver (HiGHS MILP, no candidate beam pruning).
Only pre-screened records enter; validators remain authoritative. Timeout and
infeasible are different; rejection of one ordering does not prove infeasible.
"""
from collections import Counter, defaultdict
from itertools import permutations
import re, time
from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW
from .title_word_cap import word_counts, word_cap_issues
from .source_tail_v132 import has_gender
from .holiday_theme_v095 import holidays_in, HOLIDAYS


def holidays_from_facts(facts):
    out=set()
    whitelist=('holiday_theme','holiday','theme','festival','pattern','print','motif','visual_signature','pattern_type','print_pattern','pattern_theme','season_theme','visual_type','garment_type_detail','garment_type')
    for k,v in (facts or {}).items():
        if k not in whitelist:continue
        if not isinstance(v,dict):continue
        confidence=v.get('confidence')
        if confidence not in ('high','confirmed','verified','documented',True) and not (isinstance(confidence,(int,float)) and confidence>=.8):continue
        # Some models fold the holiday observation into garment_type.value/evidence
        # instead of a dedicated holiday_theme field; scan both, not the value alone.
        text=str(v.get('value',''))+' '+str(v.get('evidence',''))
        for clause in re.split(r'[;。；]',text):
            if re.search(r'(?i)\b(?:no|not|without|uncertain|unknown|unclear|possibly|maybe|absent)\b',clause):continue
            for holiday,(literal,motif) in HOLIDAYS.items():
                if re.search(literal,clause,re.I) or (re.search(motif,clause,re.I) and not (holiday=='halloween' and re.search(r'(?i)\bpumpkin\b',clause) and not re.search(r'(?i)\b(?:halloween|jack[- ]?o[- ]?lantern|witch|spooky ghost)\b',clause))):out.add(holiday)
    return out


def holiday_issues(first, facts):
    expected=holidays_from_facts(facts)
    if expected and not expected <= holidays_in(first):
        return ['节日款第一条长尾必须含已确认的节日主题：'+','.join(sorted(expected))]
    return []


def _norm(s):return ' '.join(re.findall(r'[a-z0-9]+',str(s).casefold()))


def solve(tails, attrs, cores, *, feature, family, validate, facts=None, score=None,
          timeout=20, pair_ok=None, slot_ok=None, fixed_pair=None, terminal_ok=None,
          max_cores=None, min_cores=1, required=None, render=None, conflict=None, budgets=None):
    """Solve selection jointly; then try orders with independent validation.
    No-good cuts forbid only the rejected selection, not other selections.
    All orders are tried until the deadline; a timeout is never an UNSAT proof.
    The model is for STANDARD cycles only. No implicit shortage authorization.
    """
    import numpy as np
    from scipy.optimize import milp, Bounds, LinearConstraint
    from scipy.sparse import coo_matrix
    start=time.monotonic(); deadline=start+timeout
    diag={'engine':'v134_milp','status':'not_started','complete':False,'candidate_counts':{},'rejections':{},'solutions_checked':0,'orders_checked':0}
    reject=Counter(); items=[]
    for role,rows in (('first',tails),('second',tails),('attribute',attrs),('core',cores)):
        for row in rows:
            p=row.get('phrase','')
            if not p or p!=' '.join(p.split()) or word_cap_issues(p):continue
            if role=='first' and (not has_gender(p) or holiday_issues(p,facts)):continue
            if re.search(r'[,;，；|.!?：:、/]',p):continue
            if role in ('first','second') and len(p.split())<2:continue
            if role=='core' and not family(p):continue
            if fixed_pair and role in ('first','second') and p!=fixed_pair[role=='second']:continue
            items.append((role,row))
    diag['candidate_counts']=dict(Counter(r for r,_ in items))
    if not all(diag['candidate_counts'].get(r) for r in ('first','second','attribute','core')):
        diag.update(status='infeasible',complete=True,reason='missing_required_role');return None,diag
    n=len(items); matrix=[]; lower=[]; upper=[]
    def add(row,lo=-np.inf,hi=np.inf):
        if row:matrix.append(row);lower.append(lo);upper.append(hi)
    roles=defaultdict(dict); phrases=defaultdict(dict); features=defaultdict(dict); families=defaultdict(dict); words=defaultdict(dict); donors=defaultdict(dict)
    for i,(r,x) in enumerate(items):
        p=x['phrase']; roles[r][i]=1;phrases[_norm(p)][i]=1
        for f in set(feature(r,x))-{None,''}:features[f][i]=1
        if r=='core':families[family(p)][i]=1
        for w,c in word_counts(p).items():words[w][i]=c
        if r in ('first','second'):
            donor=x.get('original') or (x.get('audience_derivation_v132') or {}).get('original') or p
            donors[_norm(donor)][i]=1
        elif r=='attribute' and x.get('derived_from') and x.get('origin_kind')=='excel_longtail_fragment':donors[_norm(x['derived_from'])][i]=1
    for r in ('first','second'):add(roles[r],1,1)
    add(roles['core'],min_cores,max_cores if max_cores is not None else np.inf)
    add({**roles['attribute'],**{i:-2 for i in roles['core']}},0,0)
    add({i:len(x['phrase'])+1 for i,(_,x) in enumerate(items)},TITLE_MIN+1,TITLE_MAX+1)
    add({i:len(items[i][1]['phrase'])+1 for i in (*roles['first'],*roles['second'])},hi=MOBILE_WINDOW+1)
    for g in (phrases,features,families,donors):
        for v in g.values():
            if len(v)>1:add(v,hi=1)
    for w,v in words.items():add(v,hi=1 if w=='uk' else 3)
    audience_phrase={i:len(re.findall(r"(?i)\bfor\s+(?:women(?:['’]s|s)?|woman)\b",x['phrase'])) for i,(_,x) in enumerate(items)}
    add({i:v for i,v in audience_phrase.items() if v},hi=1)
    for pattern,limit in (budgets or []):
        hits={i:len(re.findall(pattern,x['phrase'],re.I)) for i,(_,x) in enumerate(items)}
        add({i:v for i,v in hits.items() if v},hi=limit)
    # Same full core phrase cannot be embedded in a selected longtail/core.
    from .two_stage_format_v117 import is_subphrase
    for i in roles['core']:
        p=items[i][1]['phrase']
        if len(p.split())<2:continue
        for j in (*roles['first'],*roles['second'],*roles['core']):
            if i!=j and is_subphrase(p,items[j][1]['phrase']):add({i:1,j:1},hi=1)
    if required:
        for predicate in required:
            group={i:1 for i,(r,x) in enumerate(items) if predicate(r,x)}
            if not group:
                diag.update(status='infeasible',complete=True,reason='required_feature_missing');return None,diag
            add(group,lo=1)
    if conflict:
        for i,(r,x) in enumerate(items):
            for j in range(i):
                if conflict(r,x,*items[j]):add({i:1,j:1},hi=1)
    if pair_ok:
        for i in roles['first']:
            for j in roles['second']:
                if not pair_ok(items[i][1],items[j][1]):add({i:1,j:1},hi=1)
    objective=np.array([-float(score(r,x) if score else (1 if r=='core' else 0)) for r,x in items])
    ordering_truncated=False
    while time.monotonic()<deadline:
        rr=[];cc=[];vv=[]
        for ri,row in enumerate(matrix):
            for ci,v in row.items():rr.append(ri);cc.append(ci);vv.append(v)
        A=coo_matrix((vv,(rr,cc)),shape=(len(matrix),n)).tocsc()
        left=deadline-time.monotonic()
        if left<=0:break
        res=milp(objective,integrality=np.ones(n),bounds=Bounds(0,1),constraints=LinearConstraint(A,lower,upper),options={'time_limit':max(.01,left),'mip_rel_gap':0})
        if res.status==2:
            diag.update(status='infeasible' if not ordering_truncated else 'incomplete_order_search',complete=not ordering_truncated);break
        if res.x is None:
            diag.update(status='timeout' if res.status==1 else 'solver_error',solver_message=str(res.message));break
        chosen=[i for i,v in enumerate(res.x) if v>.5]; rows=defaultdict(list)
        for i in chosen:r,x=items[i];rows[r].append(x)
        if len(rows['first'])!=1 or len(rows['second'])!=1 or not rows['core'] or len(rows['attribute'])!=2*len(rows['core']):
            diag.update(status='solver_error',solver_message='nonintegral incumbent');break
        diag['solutions_checked']+=1
        t=[rows['first'][0],rows['second'][0]]
        # Stable high-quality initial order, then all alternative orders if necessary.
        a=sorted(rows['attribute'],key=lambda x:-float(score('attribute',x) if score else 0))
        c=sorted(rows['core'],key=lambda x:-float(score('core',x) if score else 0))
        interrupted=False; order_count=0; max_orders=24
        for co in permutations(c):
            if terminal_ok and not terminal_ok(co[-1]):continue
            for ao in permutations(a):
                if time.monotonic()>=deadline:interrupted=True;break
                if order_count>=max_orders:ordering_truncated=True;break
                order_count+=1
                groups=[(ao[2*i:2*i+2],core) for i,core in enumerate(co)]
                if slot_ok and not slot_ok(t,groups):continue
                parts=[x['phrase'] for x in t]+[x['phrase'] for aa,k in groups for x in (*aa,k)]
                title=render(parts) if render else ' '.join(parts)
                diag['orders_checked']+=1
                errors=word_cap_issues(title)+validate(title,t,groups)
                if not TITLE_MIN<=len(title)<=TITLE_MAX:errors.append('length')
                if not errors:
                    diag.update(status='feasible',objective_proven=res.status==0 and not ordering_truncated,complete=False,rejections=dict(reject),elapsed=round(time.monotonic()-start,3))
                    return (title,t,groups),diag
                reject.update(str(e) for e in errors[:3])
            if interrupted or order_count>=max_orders:break
        if interrupted:break
        # Exact no-good, including non-selected variables: supersets with a
        # larger N remain possible. A subset cut would be an unsafe prune.
        chosen=set(chosen);add({i:1 if i in chosen else -1 for i in range(n)},hi=len(chosen)-1)
    if diag['status']=='not_started':diag['status']='timeout'
    diag.update(rejections=dict(reject.most_common(12)),elapsed=round(time.monotonic()-start,3))
    return None,diag
