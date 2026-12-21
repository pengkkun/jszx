"""v0.8.2: bounded, source-preserving attribute refill before the final core.

The planner must not treat 180 characters as a reason to invent search words.
Only the per-product, already verified attribute rows are eligible.  The two
source-backed longtails and ending core are immutable.  Every candidate is
rebuilt as composition_parts for the unchanged final source/structure audit.
"""
from __future__ import annotations
from .keywords import normalized
from .longtitle import TITLE_MIN, TITLE_MAX, tidy
from .title_v070 import title_case_en
from .compose_v076 import phrase_roots
from .policy_v081 import evidence_conflict, semantic_group


def refill_short_plan(result, attributes, evidence=None, locale='en_GB', *,
                      max_additions=6, beam_width=55, max_expansions=2400):
    """Extend (title, front, selected, parts, hero, stats) without any AI call.

    Does not make up new attribute text, remove source phrases, change the final
    core, or waive repetition/material/category/brand rules. Returns the best
    found compliant-length *candidate*, which is still subject to the complete
    Python validator and AI semantic review. Incomplete results are unchanged.
    """
    title, front, chosen, parts, hero, stats = result
    stats=dict(stats or {})
    diag={'attempted':False,'original_characters':len(title),
          'candidate_attributes':0,'expansions':0,'added':[], 'result_characters':len(title)}
    if not title or len(title)>=TITLE_MIN or not parts or parts[-1].get('type')!='ending_core':
        diag['reason']='不需要补足或标题结构不完整'
        return (title,front,chosen,parts,hero,{**stats,'attribute_refill':diag})
    ending=dict(parts[-1]);suffix=tidy(ending.get('phrase',''))
    if not suffix:
        diag['reason']='无来源核心结尾'
        return (title,front,chosen,parts,hero,{**stats,'attribute_refill':diag})

    visible_parts=[dict(p) for p in parts[:-1]]
    used_roots=set()
    used_phrases=set()
    used_groups=set()
    for p in visible_parts:
        phrase=tidy(p.get('phrase',''))
        used_phrases.add(normalized(phrase))
        used_roots.update(phrase_roots(phrase,locale))
        if p.get('type') in ('attribute','hero'):
            group=semantic_group(phrase)
            if group:used_groups.add(group)
    ending_roots=set(phrase_roots(suffix,locale))
    seen=set();pool=[]
    for row in attributes or []:
        phrase=tidy(row.get('phrase','') if isinstance(row,dict) else str(row))
        key=normalized(phrase)
        if not phrase or key in seen or key in used_phrases or len(phrase)>65:
            continue
        seen.add(key)
        if evidence is not None and evidence_conflict(phrase,evidence,'attribute'):
            continue
        roots=set(phrase_roots(phrase,locale))
        if not roots or (roots & (used_roots | ending_roots)):
            continue
        group=semantic_group(phrase)
        if group and group in used_groups:
            continue
        if isinstance(row,dict):
            priority=int(row.get('priority',3) or 3)
        else:priority=3
        pool.append({'phrase':phrase,'roots':roots,'group':group,
                     'priority':max(1,min(5,priority)),
                     'single':len(phrase.split())==1})
    # Unlike the original 48-item planner window, these are the unused source
    # attributes, including long, genuinely evidenced pocket/cuff/zip phrases.
    pool.sort(key=lambda x:(x['priority'], x['single'], -len(x['phrase'])))
    diag.update(attempted=True,candidate_attributes=len(pool))
    if not pool:
        diag['reason']='经过事实、来源和词根过滤后没有可补属性'
        return (title,front,chosen,parts,hero,{**stats,'attribute_refill':diag})

    # The validator allows long multiword attribute runs, but not 4 standalone
    # adjectives consecutively, nor >5 standalone words in a long run.
    since_core=[]
    for p in visible_parts:
        if p.get('type')=='core':since_core=[]
        elif p.get('type')=='attribute':since_core.append(tidy(p.get('phrase','')))
    start_single=sum(len(x.split())==1 for x in since_core)
    last_single=0
    for x in reversed(since_core):
        if len(x.split())!=1:break
        last_single+=1

    base=tidy(title[:-(len(suffix)+1)])
    if base+' '+title_case_en(suffix)!=title and locale.startswith('en'):
        # Never edit a title whose existing sequence cannot be reconstructed.
        diag['reason']='原始结尾与标题文本不一致'
        return (title,front,chosen,parts,hero,{**stats,'attribute_refill':diag})

    init={'text':base,'roots':frozenset(used_roots),'groups':frozenset(used_groups),
          'used':frozenset(),'added':(), 'single_total':start_single,
          'single_run':last_single,'attr_run':len(since_core),'priority_sum':0}
    states=[init];good=[];expansions=0;best_length=len(title)
    for depth in range(1,max_additions+1):
        candidates=[]
        for s in states:
            for i,item in enumerate(pool):
                if expansions>=max_expansions:break
                if i in s['used'] or (item['roots']&s['roots']):continue
                if item['group'] and item['group'] in s['groups']:continue
                one=item['single']
                run=s['single_run']+1 if one else 0
                count=s['single_total']+int(one)
                attr_run=s['attr_run']+1
                if run>=4 or (attr_run>8 and count>5):continue
                addition=title_case_en(item['phrase']) if locale.startswith('en') else item['phrase']
                next_text=s['text']+' '+addition
                size=len(next_text)+len(suffix)+1
                if size>TITLE_MAX:continue
                expansions+=1
                nxt={'text':next_text,'roots':s['roots']|item['roots'],
                     'groups':s['groups']|({item['group']} if item['group'] else set()),
                     'used':s['used']|{i},'added':s['added']+(i,),
                     'single_total':count,'single_run':run,'attr_run':attr_run,
                     'priority_sum':s['priority_sum']+item['priority']}
                best_length=max(best_length,size)
                if size>=TITLE_MIN:
                    good.append((abs(size-187),len(nxt['added']),
                                 nxt['priority_sum'],nxt))
                else:candidates.append((size,nxt))
            if expansions>=max_expansions:break
        if good or not candidates:break
        # Beam keeps both near-target and distinctive attribute sequences.  It
        # never repeats the same selected set just to permute adjectives.
        unique={}
        for size,s in candidates:
            k=s['used']
            old=unique.get(k)
            if old is None or (size,-s['priority_sum'])>(old[0],-old[1]['priority_sum']):
                unique[k]=(size,s)
        states=[s for _,s in sorted(unique.values(),key=lambda z:
                  (z[0],-z[1]['priority_sum']),reverse=True)[:beam_width]]
        if expansions>=max_expansions:break
    diag.update(expansions=expansions,best_reachable_characters=best_length)
    if not good:
        diag['reason']='在有界属性搜索中没有找到180–195字符的无冲突补足'
        return (title,front,chosen,parts,hero,{**stats,'attribute_refill':diag})
    _,_,_,best=min(good,key=lambda t:(t[0],t[1],t[2]))
    new_title=best['text']+' '+(title_case_en(suffix) if locale.startswith('en') else suffix)
    additions=[pool[i]['phrase'] for i in best['added']]
    new_parts=visible_parts+[
        {'type':'attribute','phrase':p,'connector_before':''} for p in additions]+[ending]
    new_chosen=list(chosen)+[
        {'type':'attribute','phrase':p,'connector_before':'','priority':pool[i]['priority']}
        for i,p in zip(best['added'],additions)]
    diag.update(added=additions,result_characters=len(new_title),reason='使用已核实属性本地补足')
    return (new_title,front,new_chosen,new_parts,hero,
            {**stats,'attribute_refill':diag,'best_length':len(new_title),
             'valid_length':TITLE_MIN<=len(new_title)<=TITLE_MAX})
