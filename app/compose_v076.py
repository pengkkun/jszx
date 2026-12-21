"""v0.7.6 bank-only, evidence-backed global title planner.

Unlike v0.7.5, nothing is removed merely because an *earlier candidate*
contains a root.  Root exclusion applies only to words ACTUALLY selected in a
candidate title.  Exhaustive-ish beam search considers alternate word orders
and whole source-backed phrases, not character truncation/filler.
"""
from __future__ import annotations
from dataclasses import dataclass
from .longtitle import tidy, TITLE_MIN, TITLE_MAX
from .keywords import normalized
from .title_v070 import title_case_en
from .title_v073 import _canonical_roots
from .policy_v077 import is_core_exception


def phrase_roots(text, locale='en_GB'):
    # Unlike GENERIC_ROOTS, ALL nouns/audience roots are protected after
    # the two source longtails.  Within the two longtails, overlapping generic
    # words are only tolerated when both phrases genuinely add distinct facts.
    roots=set(_canonical_roots(text,locale))
    # 'Ribbed Cuffs' and 'Ribbed Hem' are independent, photo-checkable details.
    # The old global 'rib' root incorrectly excluded the second phrase.
    words=set(normalized(text).split())
    if 'rib' in roots and ('cuff' in roots or 'hem' in roots):
        roots.discard('rib')
        if 'cuff' in roots:roots.add('rib_cuff')
        if 'hem' in roots:roots.add('rib_hem')
    return frozenset(roots)


def _display(text,locale):
    text=tidy(text)
    return title_case_en(text) if locale.startswith('en') else text


def _style_penalty(last_types,kind,attrs_since,phrase):
    # Short words are often acceptable, but a run of six adjectives is not.
    penalty=0.0
    if kind=='attribute':
        if len(phrase.split())==1:
            run=0
            for typ,one_word in reversed(last_types):
                if typ!='attribute' or not one_word:break
                run+=1
            if run>=3:penalty+=(run-2)*3.0
        if attrs_since>=6:penalty+=3.0
    elif kind=='longtail':
        penalty+=3.5   # use supplementary longtails only when they add value
    return penalty


def _make_parts(primary,hero,locale):
    return ([{'type':'primary_longtail','phrase':x['phrase'],'connector_before':''} for x in primary]
           + ([{'type':'hero','phrase':hero,'connector_before':''}] if hero else []))


def plan_single_pair(primary,attributes,cores,supports,hero='',locale='en_GB',
                     max_states=400,max_steps=15,ending_only=None,allow_category_ending_repeat=False,allow_core_repeat=False,
                     allow_audience_repeat=False,enforce_natural_runs=False,verified_evidence=None,
                     max_mid_cores=2, dynamic_core_count=False, v085=False):
    """Returns (title, front, selected, parts, used_hero, diagnostics).

    Approved pools ONLY. Core candidates are never invented. The last word
    is exactly one source-backed core term, and that core must not repeat any
    existing title root.  Longer titles are accepted only when fully valid.
    """
    front=' '.join(tidy(x['phrase']) for x in primary)
    if not front or len(front)>75:return ('','',[],[], '',{'reason':'双长尾超出前75字符'})
    front=_display(front,locale)
    selected_hero=''
    if hero and len(front)+1+len(tidy(hero))<=75 and not phrase_roots(hero,locale)&phrase_roots(front,locale):
        selected_hero=tidy(hero);front+=' '+_display(hero,locale)
    opening_roots=phrase_roots(front,locale)
    items=[];seen=set();excluded_by_opening=[]
    # v081: reject evidence contradictions BEFORE scoring by character count.
    if verified_evidence is not None:
        from .policy_v081 import evidence_conflict, semantic_group
    else:
        evidence_conflict=semantic_group=None
    # Supporting longtails are retrieval evidence only. They must not occupy
    # extension slots: the user's universal sequence is 2 attributes -> core.
    for kind,rows in [('attribute',attributes),('core',cores)]:
        for row in rows:
            p=tidy(row.get('phrase',''))
            key=(kind,normalized(p))
            if not p or key in seen or len(p)>65:continue
            if verified_evidence is not None and evidence_conflict(p,verified_evidence,kind):continue
            seen.add(key)
            r=phrase_roots(p,locale)
            overlap=r&opening_roots if r else frozenset()
            if allow_audience_repeat and kind=='longtail':
                overlap=overlap-{'woman','man'}
            # Only a CORE may repeat a broad category noun. Never waive an
            # attribute's repeated root or any repeated opening feature.
            allow_core=(kind=='core' and allow_category_ending_repeat and r and
                        overlap and all(is_core_exception(x,p) for x in overlap))
            # v085: a genuine final category noun may repeat the broad garment
            # class from the two longtails. It must not repeat a distinctive
            # construction feature, and never becomes an intermediate core.
            ending_only_generic=(v085 and kind=='core' and allow_category_ending_repeat
                  and overlap and all(is_core_exception(x,p) for x in overlap))
            if not r or (overlap and not allow_core and not ending_only_generic):
                excluded_by_opening.append((p,sorted(overlap)));continue
            items.append({'type':kind,'phrase':p,'roots':r,
                          'priority':max(1,min(5,int(row.get('priority',3) or 3))),
                          'subcategory':row.get('subcategory',''),
                          'semantic_group':(semantic_group(p) if verified_evidence is not None and kind=='attribute' else '')})
    verified_cores=[x for x in items if x['type']=='core']
    ending_candidates=[x for x in verified_cores if
                       ending_only is None or normalized(x['phrase'])==normalized(ending_only)]
    others=[x for x in items if x['type']!='core']
    # Do not use many near-identical core nouns merely to stretch a title.
    mid_cores=([x for x in verified_cores if not (v085 and x['roots'] & opening_roots)] if dynamic_core_count else list(ending_candidates))
    # In v0.8.3, an ending-only constraint never hides verified middle cores.
    # Legacy planner calls keep their original, smaller search space.
    best_good=None;best_short=None;blocked_roots=set();explored=0
    budget_exhausted=False;candidate_core_count=len(mid_cores)
    for ending in ending_candidates:
        local_explored=0
        pool=[x for x in others]+[x for x in mid_cores if x['phrase']!=ending['phrase']]
        # A genuine CORE may be used exactly twice only in the ultimate
        # fallback, with at least two attributes and 38 chars between uses.
        # If the opening already contains that core, do not permit a third.
        if allow_core_repeat and not dynamic_core_count and not (ending['roots']&opening_roots):
            pool.append(ending)
        # Stable order: semantically strong, more readable phrases first.
        pool.sort(key=lambda x:(x['type']=='longtail', x['priority'], -len(x['phrase'].split()),-len(x['phrase'])))
        if dynamic_core_count:
            # Reserve room for every VERIFIED core. A 48-term top-N truncation
            # previously dropped matched cores simply because attributes came
            # first. Restrict only non-core exploration; no cap on core count.
            core_items=[x for x in pool if x['type']=='core']
            descriptive=[x for x in pool if x['type']!='core'][:48]
            pool=sorted(core_items+descriptive,key=lambda x:(
                x['type']=='longtail',x['priority'],-len(x['phrase'].split()),-len(x['phrase'])))
            # Derive a step horizon from the ACTUAL remaining text room and the
            # shortest available phrase, not from a fixed number of core slots.
            remaining=TITLE_MAX-len(front)-len(ending['phrase'])-1
            least_cost=min((len(x['phrase'])+1 for x in pool),default=TITLE_MAX)
            depth_limit=max_steps if not pool else min(len(pool),max(max_steps,remaining//least_cost))
            # A fixed number of *search operations*, rather than core terms,
            # prevents excessive runtime on large matched keyword pools.
            beam_limit=min(max_states,85)
            search_budget=(max(700,2800//max(1,len(ending_candidates))) if v085 else max(1800,9500//max(1,len(ending_candidates))))
        else:
            if len(pool)>48:pool=pool[:48]
            depth_limit=max_steps
            beam_limit=max_states
        front_parts=_make_parts(primary,selected_hero,locale)
        initial={'used':frozenset(),'roots':opening_roots,'text':front,
                 'parts':front_parts,'selected':[], 'attrs':int(bool(selected_hero)) if dynamic_core_count else 0,'core_count':0,
                 'score':0.0,'last':tuple(),'cat':frozenset(),'single_total':0,
                 'semantic_used':frozenset()}
        states=[initial]
        for depth in range(depth_limit+1):
            next_states=[]
            for s in states:
                explored+=1
                local_explored+=1
                overlap=s['roots']&ending['roots']
                opening_repeat=bool(overlap) and overlap.issubset(opening_roots) and all(
                    is_core_exception(x,ending['phrase']) for x in overlap)
                core_mid_repeat=(bool(overlap) and not (ending['roots']&opening_roots) and
                    any(x.get('type')=='core' and normalized(x.get('phrase',''))==normalized(ending['phrase'])
                        for x in s['parts']) and s['core_count']==1 and
                    len(s['text'])-s['text'].casefold().rfind(ending['phrase'].casefold())
                        -len(ending['phrase'])>=38)
                can_end=not overlap or (allow_category_ending_repeat and opening_repeat) or (
                    allow_core_repeat and core_mid_repeat)
                if (s['attrs']==2 if dynamic_core_count else s['attrs']>=2) and can_end:
                    text=s['text']+' '+_display(ending['phrase'],locale)
                    if len(text)<=TITLE_MAX:
                        reused=bool(overlap)
                        ending_part={'type':'ending_core','phrase':ending['phrase'],
                            'connector_before':'','reuse_exception':reused,
                            'repeat_kind':('front_category' if opening_repeat else
                                           'separated_core' if core_mid_repeat else '')}
                        result=(text,front,s['selected'],s['parts']+[ending_part],selected_hero)
                        if TITLE_MIN<=len(text)<=TITLE_MAX:
                            if dynamic_core_count:
                                from .title_word_cap import word_cap_issues
                                if word_cap_issues(text):continue
                            # Prefer 187 chars, natural phrase order and a
                            # modest number of descriptive attributes.
                            score=s['score']-0.12*abs(187-len(text))-(10 if reused else 0)
                            if best_good is None or score>best_good[0]:best_good=(score,result)
                        elif best_short is None or len(text)>len(best_short[1][0]):
                            best_short=(s['score'],result)
                if depth==depth_limit:continue
                if dynamic_core_count and local_explored>=search_budget:
                    budget_exhausted=True
                    continue
                for i,item in enumerate(pool):
                    if i in s['used']:continue
                    repeated=item['roots']&s['roots']
                    if allow_audience_repeat and item['type']=='longtail':
                        repeated=repeated-{'woman','man'}
                    if repeated:
                        blocked_roots.update(repeated);continue
                    kind=item['type']
                    category=item.get('semantic_group','')
                    if category and category in s['semantic_used']:continue
                    if kind=='core' and ((s['attrs']!=2 if dynamic_core_count else s['attrs']<2) or (not dynamic_core_count and max_mid_cores is not None and s['core_count']>=max_mid_cores)):continue
                    if kind=='attribute' and s['attrs']>=2 and dynamic_core_count:continue
                    if kind=='attribute' and len(item['phrase'].split())==1:
                        run=0
                        for prior_kind,was_single in reversed(s['last']):
                            if prior_kind!='attribute' or not was_single:break
                            run+=1
                        if run>=3 and not v085:continue
                    text=s['text']+' '+_display(item['phrase'],locale)
                    if len(text)+1+len(ending['phrase'])>TITLE_MAX:continue
                    attr_count=s['attrs']+1 if kind=='attribute' else (0 if kind=='core' else s['attrs'])
                    one_word=len(item['phrase'].split())==1
                    # The actual title auditor rejects >8 attributes with
                    # >5 standalone adjectives before one core noun. Prune
                    # those sequences BEFORE beam selection, not afterwards.
                    if (enforce_natural_runs and kind=='attribute' and
                        attr_count>8 and s['single_total']+int(one_word)>5 and not v085):
                        continue
                    single_total=(s['single_total']+int(one_word) if kind=='attribute' else
                                  (0 if kind=='core' else s['single_total']))
                    quality=(6-item['priority'])*1.2+(2.0 if kind=='attribute' else (1.0 if kind=='core' else 0.5))
                    quality-=_style_penalty(s['last'],kind,s['attrs'],item['phrase'])
                    if kind=='attribute' and item['subcategory']:
                        quality+=1.0 if item['subcategory'] not in s['cat'] else -0.4
                    next_states.append({'used':s['used']|{i},'roots':s['roots']|item['roots'],
                        'text':text,'parts':s['parts']+[{'type':kind,'phrase':item['phrase'],'connector_before':''}],
                        'selected':s['selected']+[{'type':kind,'phrase':item['phrase'],
                                                'connector_before':'','priority':item['priority']}],
                        'attrs':attr_count,'core_count':s['core_count']+(1 if kind=='core' else 0),
                        'score':s['score']+quality,'last':(s['last']+((kind,one_word),))[-5:],
                        'cat':s['cat']|({item['subcategory']} if kind=='attribute' else set()),
                        'single_total':single_total,
                        'semantic_used':s['semantic_used']|({category} if category else set())})
            if not next_states:break
            # Same source-term subset and slot count means only the best order
            # remains. Importantly: rejected candidates never lock any roots.
            unique={}
            for s in next_states:
                k=(s['used'],s['attrs'],s['core_count'])
                old=unique.get(k)
                if old is None or s['score']>old['score']:unique[k]=s
            ranking=lambda s:(
                s['score'] - 0.11*abs(min(187,len(s['text'])+len(ending['phrase'])+1)-187),
                len(s['text']))
            ranked=sorted(unique.values(),key=ranking,reverse=True)
            if dynamic_core_count:
                # Attribute-heavy states usually win raw beam scores and used
                # to crowd out every branch that had actually inserted more
                # cores. Reserve a few states for each (core count, attribute
                # progress) bucket; the rest compete by naturalness score.
                buckets={}
                for candidate in ranked:
                    group=(candidate['core_count'],min(candidate['attrs'],2))
                    buckets.setdefault(group,[]).append(candidate)
                per_group=max(2,beam_limit//max(1,2*len(buckets)))
                reserved=[state for group in buckets.values() for state in group[:per_group]]
                if len(reserved)>beam_limit:
                    reserved=sorted(reserved,key=ranking,reverse=True)[:beam_limit]
                ids={id(x) for x in reserved}
                states=reserved+[x for x in ranked if id(x) not in ids][:beam_limit-len(reserved)]
            else:
                states=ranked[:beam_limit]
    outcome=best_good or best_short
    if outcome:
        title,opening,chosen,parts,used_hero=outcome[1]
    else:
        title,opening,chosen,parts,used_hero='',front,[],_make_parts(primary,selected_hero,locale),selected_hero
    stats={'core_repeat_exception':bool(parts and parts[-1].get('reuse_exception')),
           'core_repeat_kind':parts[-1].get('repeat_kind','') if parts else '',
           'attributes_supplied':len(attributes),'cores_supplied':len(cores),
           'dynamic_core_count':bool(dynamic_core_count),'v085_fact_joint_planning':bool(v085),
           'mid_core_terms_used':sum(p.get('type')=='core' for p in parts),
           'verified_core_candidates':len(verified_cores),
           'core_count_limit':None if dynamic_core_count else max_mid_cores,
           'search_budget_exhausted':budget_exhausted,
           'supporting_longtails_supplied':len(supports),
           'core_after_opening':len(ending_candidates),'candidate_terms':len(items),
           'considered_states':explored,'best_length':len(title),
           'blocked_roots':sorted(blocked_roots)[:16],
           'excluded_by_opening':excluded_by_opening[:12],
           'excluded_by_opening_count':len(excluded_by_opening),
           'valid_length':TITLE_MIN<=len(title)<=TITLE_MAX,
           'reason':('合格组合已找到' if best_good else
                     '所有候选组合都不足或不符合词根与结构约束，绝不使用短标题冒充成功')}
    return title,opening,chosen,parts,used_hero,stats
