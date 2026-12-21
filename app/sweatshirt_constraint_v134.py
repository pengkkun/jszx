"""Fixed-pair bridge for the legacy sweatshirt evidence/word-root contract.
This does not claim joint all-bank pair enumeration for the old writer.
"""
from .constraint_title_v134 import solve
from .compose_v076 import phrase_roots,_display
from .policy_v077 import is_core_exception
from .policy_v081 import evidence_conflict,semantic_group
from .keywords import normalized
from .two_stage_format_v117 import audit

def recover_pair(primary,attrs,cores,evidence,timeout=2):
    locale=evidence.get('locale','en_GB')
    if len(primary)!=2:return None,{'status':'missing_pair'}
    opening_roots=phrase_roots(' '.join(x['phrase'] for x in primary),locale)
    def approved(rows,role):
        out=[]
        for x in rows:
            p=' '.join(str(x.get('phrase','')).split()); roots=phrase_roots(p,locale)
            if not p or not roots or evidence_conflict(p,evidence,role):continue
            overlap=roots&opening_roots
            if overlap and (role!='core' or not all(is_core_exception(k,p) for k in overlap)):continue
            out.append({**x,'phrase':p,'ending_only_v134':bool(overlap)})
        return out
    aa=approved(attrs,'attribute');cc=approved(cores,'core')
    def features(role,row):
        p=row['phrase'];rs=set(phrase_roots(p,locale))
        if role in ('first','second'):return set() # pair already independently vetted; preserve allowed generic overlap
        if role=='core':rs-=opening_roots
        if role=='attribute':
            group=semantic_group(p)
            if group:rs.add('semantic:'+str(group))
        return rs
    def family(p):return ' '.join(sorted(phrase_roots(p,locale)))
    def validate(title,t,gs):
        errors=list(audit(title,t,[{'attributes':list(a),'core':k} for a,k in gs],family=family).errors)
        if any(k.get('ending_only_v134') for _,k in gs[:-1]):errors.append('generic repeated category allowed only as final core')
        return errors
    facts={k:(v if isinstance(v,dict) else {'value':v,'confidence':'high'}) for k,v in (evidence.get('verified_visual_observations') or {}).items()}
    result,diag=solve(primary,aa,cc,feature=features,family=family,validate=validate,facts=facts,timeout=timeout,fixed_pair=tuple(x['phrase'] for x in primary),score=lambda r,x:6-int(x.get('priority',3) or 3),render=lambda p:_display(' '.join(p),locale))
    if not result:return None,diag
    title,t,groups=result;parts=[{'type':'primary_longtail','phrase':x['phrase'],'connector_before':''} for x in t];chosen=[]
    for i,(attributes,core) in enumerate(groups):
        for x in attributes:
            row={'type':'attribute','phrase':x['phrase'],'connector_before':'','priority':x.get('priority',3)};chosen.append(row);parts.append(row)
        last=i==len(groups)-1
        row={'type':'ending_core' if last else 'core','phrase':core['phrase'],'connector_before':'','priority':core.get('priority',3)}
        if last:row.update(reuse_exception=bool(core.get('ending_only_v134')),repeat_kind='front_category' if core.get('ending_only_v134') else '')
        else:chosen.append(row)
        parts.append(row)
    front=_display(' '.join(x['phrase'] for x in primary),locale)
    stats={'constraint_search':diag,'valid_length':True,'core_repeat_exception':bool(parts[-1].get('reuse_exception')),'core_repeat_kind':parts[-1].get('repeat_kind',''),'reason':'统一标准约束恢复；仍需生产独立审核'}
    return (title,front,chosen,parts,'',stats),diag
