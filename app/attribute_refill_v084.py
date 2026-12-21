"""v0.8.4: bounded, provenance-preserving WHOLE-TITLE attribute repair.

Unlike the v0.8.2 append-only tool, this optimizer can insert source-backed
attributes before *any* core, replace a weak attribute with a longer verified
one, and move existing attributes to break a run of isolated adjectives.
The two primary longtails, any front hero, all core terms and the ending core
are fixed.  Every state is rendered from composition_parts and revalidated.
No API call is made, and no new words are invented.
"""
from __future__ import annotations
from collections import Counter
from .longtitle import TITLE_MIN, TITLE_MAX, tidy
from .title_v073 import _render_parts
from .keywords import normalized
from .compose_v076 import phrase_roots
from .policy_v081 import semantic_group, evidence_conflict, combination_conflict
from .policy_v080 import violating_brands
from .policy_v077 import is_material_forbidden


def _phrase(row):
    return tidy(row.get('phrase', '') if isinstance(row, dict) else str(row))


def _attribute_issues(parts, evidence, locale, v085=False):
    """State-level gates mirror the final auditor, including the adjective runs.

    The opening's two longtails may share a category noun by existing source
    exceptions. New attributes may *never* reuse any roots already present.
    """
    count=0; singles=0; consecutive=0; problems=[]; groups={}
    for part in parts:
        typ=part.get('type','')
        if typ=='attribute':
            phrase=_phrase(part)
            count+=1
            single=len(phrase.split())==1
            singles+=int(single)
            consecutive=consecutive+1 if single else 0
            if consecutive>=4 and not v085:problems.append('four_consecutive_single_attributes')
            if count>8 and singles>5 and not v085:problems.append('overlong_single_attribute_chain')
            if evidence is not None and evidence_conflict(phrase,evidence,'attribute'):
                problems.append('evidence_conflict')
            group=semantic_group(phrase)
            if group and group in groups and groups[group]!=normalized(phrase):
                problems.append('repeated_semantic_group')
            if group:groups[group]=normalized(phrase)
        elif typ in ('core','ending_core'):
            if count<2:problems.append('core_without_two_attributes')
            count=singles=consecutive=0
        else:
            consecutive=0
    # Independent semantic validation rather than hoping the model catches it.
    if evidence is not None and combination_conflict(
            [_phrase(p) for p in parts if p.get('type') in ('attribute','hero')],evidence):
        problems.append('semantic_combination_conflict')
    return list(dict.fromkeys(problems))


def _new_roots_ok(candidate, parts, skip_index, locale):
    roots=set(phrase_roots(candidate,locale))
    if not roots:return False
    for j,p in enumerate(parts):
        if j==skip_index:continue
        if roots.intersection(phrase_roots(_phrase(p),locale)):
            return False
    return True


def _groups_ok(candidate, parts, skip_index):
    group=semantic_group(candidate)
    if not group:return True
    return not any(j!=skip_index and p.get('type') in ('attribute','hero')
                   and semantic_group(_phrase(p))==group for j,p in enumerate(parts))


def _immutable_signature(parts):
    return [(p.get('type'),normalized(_phrase(p))) for p in parts
            if p.get('type')!='attribute']


def _selected_for_parts(parts, old_selected, pool_map):
    old={(x.get('type'),normalized(_phrase(x))):x for x in old_selected}
    out=[]
    for p in parts:
        typ=p.get('type')
        if typ not in ('attribute','core','longtail'):continue
        key=(typ,normalized(_phrase(p)))
        if key in old:
            out.append(dict(old[key]))
        else:
            item=pool_map.get(key[1],{})
            out.append({'type':typ,'phrase':_phrase(p),'priority':item.get('priority',3),
                        'connector_before':''})
    return out


def _derive_changes(initial,final):
    original=[_phrase(p) for p in initial if p.get('type')=='attribute']
    current=[_phrase(p) for p in final if p.get('type')=='attribute']
    remaining=Counter(map(normalized,original))
    added=[]
    for p in current:
        k=normalized(p)
        if remaining[k]:remaining[k]-=1
        else:added.append(p)
    # Compute removals separately; no source phrases are silently edited.
    old_count=Counter(map(normalized,current))
    removed=[]
    for p in original:
        k=normalized(p)
        if old_count[k]:old_count[k]-=1
        else:removed.append(p)
    return original,added,removed


def _seed_from_verified(primary, attrs, ending, locale, evidence, v085=False):
    """If the old planner returned no parts, build a short *real* seed.

    This is not a title written by an LLM; it can succeed only with at least
    two distinct, verifiable attributes and a genuine approved ending core.
    """
    if len(primary)!=2 or not ending:return None
    base=[{'type':'primary_longtail','phrase':_phrase(x),'connector_before':''}
          for x in primary]
    if not all(_phrase(x) for x in base) or len(' '.join(_phrase(x) for x in base))>75:
        return None
    core={'type':'ending_core','phrase':_phrase(ending),'connector_before':'',
          'reuse_exception':False,'repeat_kind':''}
    # The ending core may be an authenticated generic front category repeat,
    # but do not silently manufacture a repeat exception here.
    if not _new_roots_ok(_phrase(ending),base,None,locale):
        from .policy_v077 import is_core_exception
        from .compose_v076 import phrase_roots
        opening_roots=set(phrase_roots(' '.join(_phrase(p) for p in base),locale))
        overlap=set(phrase_roots(_phrase(ending),locale)) & opening_roots
        if not overlap or not all(is_core_exception(root,_phrase(ending)) for root in overlap):
            return None
        core['reuse_exception']=True
        core['repeat_kind']='front_category'
    sample=sorted(attrs,key=lambda x:(int(x.get('priority',3) or 3),-len(_phrase(x))))
    for a in sample[:35]:
        pa=_phrase(a)
        if not _new_roots_ok(pa,base+[core],None,locale):continue
        for b in sample[:35]:
            pb=_phrase(b)
            if normalized(pa)==normalized(pb):continue
            parts=base+[{'type':'attribute','phrase':pa,'connector_before':''},
                        {'type':'attribute','phrase':pb,'connector_before':''},core]
            if not _new_roots_ok(pb,parts,3,locale):continue
            if not _attribute_issues(parts,evidence,locale,v085=v085):return parts
    return None


def refill_short_plan(result, attributes, evidence=None, locale='en_GB', *,
                      primary=None, ending=None, max_additions=7,
                      beam_width=42, max_expansions=2200, v085=False):
    """Return source-backed title repair, with explicit rejections and changes.

    The search budget counts explored concrete title layouts, not only
    successful additions. A failed result stays untouched and reports why.
    """
    title, front, chosen, old_parts, hero, stats=result
    stats=dict(stats or {})
    diag={'attempted':False,'original_characters':len(title),
          'candidate_attributes':0,'eligible_attributes':0,
          'expansions':0,'added':[],'removed':[],'replacements':[],
          'reordered':False,'result_characters':len(title),
          'best_reachable_characters':len(title),'rejection_counts':{},
          'strategy':'whole_title_insert_replace_reorder'}
    if TITLE_MIN<=len(title)<=TITLE_MAX:
        diag['reason']='标题已经达标，无需补足'
        return (title,front,chosen,old_parts,hero,{**stats,'attribute_refill':diag})

    parts=[dict(x) for x in old_parts or []]
    if not parts or parts[-1].get('type')!='ending_core':
        seed=_seed_from_verified(primary or [],attributes,ending or {},locale,evidence,v085=v085)
        if seed is None:
            diag.update(attempted=True,reason='旧规划无完整序列，且无法用两个核实属性建立合法基础结构')
            return (title,front,chosen,old_parts,hero,{**stats,'attribute_refill':diag})
        parts=seed
        front=_render_parts(parts[:2],locale)
        diag['seed_recovered']=True
    else:diag['seed_recovered']=False
    if len([p for p in parts if p.get('type')=='primary_longtail'])!=2:
        diag.update(attempted=True,reason='开头不是两条精准长尾')
        return (title,front,chosen,old_parts,hero,{**stats,'attribute_refill':diag})
    anchor=2
    if len(parts)>2 and parts[2].get('type')=='hero':anchor=3
    immutable=_immutable_signature(parts)
    before_title=_render_parts(parts,locale)
    if len(before_title)>TITLE_MAX:
        diag.update(attempted=True,reason='基础标题已经超过195字符')
        return (title,front,chosen,old_parts,hero,{**stats,'attribute_refill':diag})

    # v085: a grammatical bridge is preferable to inventing an additional
    # keyword when a verified title is only 1-5 characters short. 'With' adds
    # no factual claim; the following noun phrase already has a bank/AI source.
    if v085 and 174<=len(before_title)<TITLE_MIN:
        for ix in range(anchor,len(parts)-1):
            item=parts[ix]
            phrase=_phrase(item).casefold()
            if item.get('type')!='attribute' or item.get('connector_before') or ' with ' in ' '+phrase+' ':continue
            if not any(word in phrase for word in ('pocket','cuff','sleeve','hem','collar','neck','zip','ribbing')):
                continue
            alternative=[dict(x) for x in parts]
            alternative[ix]['connector_before']='with'
            rendered=_render_parts(alternative,locale)
            if TITLE_MIN<=len(rendered)<=TITLE_MAX and not _attribute_issues(alternative,evidence,locale,v085=True):
                diag.update(attempted=True,original_attribute_phrases=[_phrase(x) for x in parts if x.get('type')=='attribute'],
                    operations=[['connector','with',ix]],reordered=False,added=[],removed=[],
                    result_characters=len(rendered),best_reachable_characters=len(rendered),
                    reason='真实属性前自动加入英文连接词，保持词库来源与结尾核心词')
                return (rendered,front,_selected_for_parts(alternative,chosen,{}),alternative,hero,
                    {**stats,'attribute_refill':diag,'best_length':len(rendered),'valid_length':True})

    source=[];seen=set();source_rejections=Counter()
    for row in attributes or []:
        p=_phrase(row);k=normalized(p)
        if not p or not k or k in seen:continue
        seen.add(k)
        if len(p)>65:
            source_rejections['too_long_for_one_attribute']+=1;continue
        if violating_brands(p):
            source_rejections['blocked_brand']+=1;continue
        if is_material_forbidden(p,
             (evidence or {}).get('verified_visual_observations'),
             (evidence or {}).get('product_type','')):
            source_rejections['unsupported_material_or_lining']+=1;continue
        if evidence is not None and evidence_conflict(p,evidence,'attribute'):
            source_rejections['contradicts_photo_or_category']+=1;continue
        source.append({'phrase':p,'priority':max(1,min(5,int((row.get('priority',3) if isinstance(row,dict) else 3) or 3)))})
    diag['candidate_attributes']=len(source)
    # Initial core/longtail roots are immutable. Conflicts with *existing*
    # attributes can be resolved by substitution; do not reject prematurely.
    fixed=[p for p in parts if p.get('type')!='attribute']
    pool=[x for x in source if _new_roots_ok(x['phrase'],fixed,None,locale)]
    blocked_fixed=[x['phrase'] for x in source if not _new_roots_ok(x['phrase'],fixed,None,locale)]
    diag['blocked_by_fixed_opening_or_core']=len(blocked_fixed)
    diag['blocked_by_fixed_examples']=blocked_fixed[:12]
    diag['pool_rejection_counts']=dict(source_rejections)
    pool.sort(key=lambda x:(x['priority'], -len(x['phrase']),x['phrase'].casefold()))
    # Capping branch choices is a COMPUTATION budget, not a restriction on
    # number of attributes allowed in a final title.
    pool=pool[:85]
    diag['eligible_attributes']=len(pool)
    diag['attempted']=True
    if not pool:
        diag['reason']='图片/词库候选与固定长尾、核心词词根冲突，无可添加或替换的属性'
        return (title,front,chosen,old_parts,hero,{**stats,'attribute_refill':diag})

    pool_map={normalized(x['phrase']):x for x in pool}
    starting_parts=[dict(p) for p in parts]
    rejected=Counter();expansions=0;visited=set();valid=[]
    # A layout contains all intermediate cores exactly as originally matched.
    # The beginning/last core are never regenerated or text-edited.
    states=[(parts,(),0)]
    best_seen=len(before_title)
    for depth in range(max_additions+1):
        candidates=[]
        for current,operations,cost in states:
            rendered=_render_parts(current,locale)
            size=len(rendered)
            best_seen=max(best_seen,size)
            if TITLE_MIN<=size<=TITLE_MAX and not _attribute_issues(current,evidence,locale,v085=v085):
                valid.append((abs(size-187),cost,len(operations),current,operations))
                continue
            if depth==max_additions:continue
            if expansions>=max_expansions:break
            seen_roots={normalized(_phrase(p)) for p in current if p.get('type')=='attribute'}
            # Genuine ADDITIONS can go before any middle core or inside any
            # attribute run, not just at the last core's trailing span.
            for item in pool:
                phrase=item['phrase'];key=normalized(phrase)
                if key not in seen_roots:
                    if not _new_roots_ok(phrase,current,None,locale) or not _groups_ok(phrase,current,None):
                        rejected['overlap_or_semantic_group']+=1
                    else:
                        for ix in range(anchor,len(current)):
                            if expansions>=max_expansions:break
                            expansions+=1
                            new=current[:ix]+[{'type':'attribute','phrase':phrase,'connector_before':''}]+current[ix:]
                            new_size=len(_render_parts(new,locale))
                            if new_size>TITLE_MAX:
                                rejected['above_195']+=1;continue
                            errs=_attribute_issues(new,evidence,locale,v085=v085)
                            if errs:
                                for e in errs:rejected[e]+=1
                                continue
                            signature=tuple((p.get('type'),normalized(_phrase(p))) for p in new)
                            if signature in visited:continue
                            visited.add(signature)
                            candidates.append((new,operations+(('insert',phrase,ix),),cost+1))
                # Replace one inferior existing attribute; this frees its
                # roots/groups and can rescue a chain of many single adjectives.
                for ix in range(anchor,len(current)-1):
                    if expansions>=max_expansions:break
                    old=current[ix]
                    if old.get('type')!='attribute':continue
                    old_phrase=_phrase(old)
                    if normalized(old_phrase)==key or len(phrase)<=len(old_phrase):continue
                    if not _new_roots_ok(phrase,current,ix,locale) or not _groups_ok(phrase,current,ix):continue
                    expansions+=1
                    new=current[:ix]+[{'type':'attribute','phrase':phrase,'connector_before':''}]+current[ix+1:]
                    new_size=len(_render_parts(new,locale))
                    if new_size>TITLE_MAX:
                        rejected['above_195']+=1;continue
                    errs=_attribute_issues(new,evidence,locale,v085=v085)
                    if errs:
                        for e in errs:rejected[e]+=1
                        continue
                    signature=tuple((p.get('type'),normalized(_phrase(p))) for p in new)
                    if signature in visited:continue
                    visited.add(signature)
                    candidates.append((new,operations+(('replace',old_phrase,phrase,ix),),cost+2))
            # Reorder verified attributes between eligible positions; the
            # 2-attribute-before-each-core rule remains a hard audit.
            if not candidates and depth==0 and expansions<max_expansions:
                for ix in range(anchor,len(current)-1):
                    if current[ix].get('type')!='attribute':continue
                    for jx in range(anchor,len(current)-1):
                        if ix==jx or current[jx].get('type')!='attribute':continue
                        if expansions>=max_expansions:break
                        next_parts=[dict(x) for x in current]
                        element=next_parts.pop(ix);next_parts.insert(jx,element)
                        expansions+=1
                        if _attribute_issues(next_parts,evidence,locale,v085=v085):continue
                        signature=tuple((p.get('type'),normalized(_phrase(p))) for p in next_parts)
                        if signature in visited:continue
                        visited.add(signature)
                        candidates.append((next_parts,operations+(('move',_phrase(element),ix,jx),),cost+1))
            if expansions>=max_expansions:break
        if valid or not candidates:break
        # Retain both the nearest-to-target layouts and less costly layouts;
        # longer does not always mean more correct or more useful.
        candidates.sort(key=lambda x:(
            max(0,TITLE_MIN-len(_render_parts(x[0],locale))),
            abs(len(_render_parts(x[0],locale))-187),x[2],len(x[1])))
        states=candidates[:max(1,beam_width)]
    diag.update(expansions=expansions,best_reachable_characters=best_seen,
                rejection_counts=dict(rejected.most_common(12)))
    if not valid:
        if not rejected:diag['rejection_counts']={'length_gap_unfilled':1}
        diag['reason']=('搜索预算耗尽；已尝试插入/替换/重排但没有找到合格标题' if expansions>=max_expansions
                        else '搜索已结束；没有满足长度、词根及属性链的合格组合')
        return (title,front,chosen,old_parts,hero,{**stats,'attribute_refill':diag})
    _,_,_,winning,operations=min(valid,key=lambda x:x[:3])
    rendered=_render_parts(winning,locale)
    original,added,removed=_derive_changes(starting_parts,winning)
    original_order=[normalized(_phrase(p)) for p in starting_parts if p.get('type')=='attribute']
    final_order=[normalized(_phrase(p)) for p in winning if p.get('type')=='attribute']
    diag.update(added=added,removed=removed,
                replacements=[{'from':op[1],'to':op[2]} for op in operations if op[0]=='replace'],
                reordered=any(op[0]=='move' for op in operations) or
                   [x for x in final_order if x in original_order]!=[x for x in original_order if x in final_order],
                operations=[list(op) for op in operations],
                original_attribute_phrases=original,result_characters=len(rendered),
                reason='本地属性智能插入/替换/重排成功')
    # Source-derived phrases; selected inventory must be identical to the
    # composition sequence for the final independent provenance validator.
    selected=_selected_for_parts(winning,chosen,pool_map)
    return (rendered,front,selected,winning,hero,
            {**stats,'attribute_refill':diag,'best_length':len(rendered),
             'valid_length':True})
