"""v0.10.23 live UK women's outerwear writer for existing batch/review/export UI.

Two sources are separate: machine-checked photo facts and the user's uploaded
Excel keyword cells. Keyword occurrence in old listing text never proves a
feature. Search *all terms* for admissible candidates, then apply an explicit
and logged computation budget for title combinations. No exception attribute
mode without independent proof of exhaustion. Never output an invalid title as
'completed'.
"""
from __future__ import annotations
import hashlib
import itertools
import time
import re
from collections import Counter
from .outerwear_policy_v123 import (
 CATEGORY,VERSION,verified_facts,subtype_from_facts,subtype_label,term_compatible,
 supported_features,claim_features,core_intent,joined)
from .outerwear_attributes_v123 import extract_attributes,verify_attribute
from .two_stage_format_v117 import audit as slot_audit,is_subphrase,reconstruct
from .title_word_cap import overused_words,word_cap_issues,outerwear_noun_form_issues
from .attribute_priority_v120 import generic_title_errors
from .title_global_v093 import TITLE_MIN,TITLE_MAX
from .testlog_v078 import event as test_event
from .llm import chat,extract_json,AIError
from .outerwear_core_derivation_v126 import extract_core_subphrases, verify_derived_core
from .outerwear_top_fallback_v127 import shortage_proof, find_last_top, verify_top_shortage_proof, is_last_top_row

VISION_FIELDS=('garment_type','outerwear_style','construction','sleeves','hood','closure','pockets',
               'collar','length','fit','surface','fabric_appearance','inner_lining',
               'quilting','padding','pattern','scene','holiday_theme')
VISION_PROMPT=(
 "Inspect the supplied 1-3 photographs of ONE SKU of the SAME women's outerwear garment. "
 "Treat old seller title as unreliable and DO NOT read a keyword bank as evidence. "
 "Return JSON with keys garment_type, outerwear_style, construction, sleeves, hood, "
 "closure, pockets, collar, length, fit, surface, fabric_appearance, inner_lining, "
 "quilting, padding, pattern, scene, holiday_theme. For EACH present field use "
 '{"value":"brief objective observation","confidence":"high|uncertain","evidence":"Photo 1/2/3 clearly shows ..."}. '
 "For garment_type prefer one truthful label from cardigan, gilet/waistcoat, "
 "fleece jacket, puffer jacket, quilted jacket, trench coat, parka, coat, blazer, "
 "bomber jacket, denim jacket, jacket. Distinguish outer fleece pile vs actual inner lining. "
 "Only high if photograph visibly confirms this feature, cite specific photo. "
 "If a feature is missing or contradictory choose uncertain. Do not infer fibre "
 "composition, down feathers, waterproof rating, windproof performance, size, colour "
 "shared by all variants, or universal pattern across different coloured SKUs."
)


def _norm(value):return ' '.join(re.findall(r'[a-z0-9]+',str(value).casefold()))


def _record(row,origin=None):
    return {'phrase':' '.join(str(row.get('phrase') or '').split()),
            'sources':list(row.get('sources') or []),'source':str((row.get('sources') or [''])[0]),
            'source_role':row.get('role'),'origin_kind':origin or ('excel_'+str(row.get('role')))}


def _modifiers(text):
    # We permit category nouns to recur (up to global 3x cap); not duplicate
    # an independently observable sleeve/hood/closure/print/surface feature.
    features=claim_features(text)
    if 'lining' in features:features.discard('fleece_surface')
    return features


def _score_phrase(term,subtype,facts):
    f=_modifiers(term)
    observed=supported_features(facts,subtype)
    # Baseline garment-noun relevance, plus verified *distinguishing* features.
    # This score is independent of Excel position or first usable entry.
    return 20+len(f&observed)*13+min(8,len(str(term).split()))-max(0,len(str(term))-74)*0.3


def all_candidates(bank,subtype,facts,trusted=None):
    tails=[];cores=[];counts=Counter();seen=set();core_index={}
    for row in bank:
        role=row.get('role')
        if role not in ('longtail','hot','core','traffic'):continue
        counts['scanned']+=1
        phrase=' '.join(str(row.get('phrase') or '').split())
        if not phrase or not term_compatible(phrase,subtype,facts,trusted):
            counts['blocked_by_evidence']+=1;continue
        candidate=_record(row);candidate['score']=_score_phrase(phrase,subtype,facts)
        if role in ('longtail','hot','traffic') and len(phrase.split())>=3 and 13<=len(phrase)<=83:
            k=(_norm(phrase),'tail')
            if k not in seen:tails.append(candidate);seen.add(k);counts['matched_tails']+=1
        # CRITICAL: preserve the role declared by the Excel source column.
        # A longtail/hot phrase must never be promoted verbatim into a core slot
        # simply because it is short. A future *explicit* core-subphrase extractor
        # may have its own audited provenance, but this writer does not do that.
        # A broad mixed-category phrase (coats AND jackets) is not a single
        # precise core item, even if an Excel column labels it as such.
        mixed_nouns=bool(re.search(r'(?i)\b(?:coats?|jackets?)\s+and\s+(?:coats?|jackets?)\b',phrase))
        if role=='core' and not core_intent(phrase):
            counts['generic_core_without_intent_excluded']+=1
        if role=='core' and not mixed_nouns and core_intent(phrase) and len(phrase)<=49 and len(phrase.split())<=7:
            k=(_norm(phrase),'core')
            candidate['origin_kind']='excel_core'
            if k not in core_index:
                core_index[k]=len(cores)
                cores.append(candidate);counts['matched_cores']+=1
            else:
                # The authoritative core-column record must win if a derived
                # copy from an earlier longtail cell had the same phrase.
                prior_index=core_index[k]
                if cores[prior_index].get('origin_kind')!='excel_core':
                    cores[prior_index]=candidate
        elif role in ('longtail','hot'):
            counts['longtail_or_hot_not_promoted_to_core']+=1
            # A longtail is never itself a core. Only a shorter, bounded,
            # contiguous garment-noun subphrase may be a *derived* core,
            # retaining its original source_role and character-level span.
            if role=='longtail':
                for piece,span in extract_core_subphrases(phrase):
                    if not term_compatible(piece,subtype,facts,trusted):continue
                    k=(_norm(piece),'core')
                    if k in core_index:continue
                    rec=_record(row,origin='excel_derived_core')
                    rec.update(phrase=piece,derived_from=phrase,span=span,
                               score=_score_phrase(piece,subtype,facts))
                    if not verify_derived_core(rec):continue
                    core_index[k]=len(cores)
                    cores.append(rec)
                    counts['matched_derived_core_subphrases']+=1
    from .source_tail_v132 import gender_variant
    for row in list(tails):
        variant=gender_variant(row)
        if variant and term_compatible(variant['phrase'],subtype,facts,trusted):
            key=(_norm(variant['phrase']),'tail')
            if key not in seen:
                seen.add(key);tails.append(variant);counts['audience_trimmed_tails']+=1
    tails.sort(key=lambda x:(-x['score'],-len(_modifiers(x['phrase'])),-len(x['phrase']),x['phrase'].lower()))
    cores.sort(key=lambda x:(x['origin_kind']!='excel_core',-x['score'],-len(_modifiers(x['phrase'])),x['phrase'].lower()))
    return tails,cores,dict(counts)


def _word_ok(text):return not (word_cap_issues(text) or outerwear_noun_form_issues(text))


def _tail_intent_tokens(text):
    # Spellings like "body warmers" and "bodywarmers" are identical
    # user-search intents, even though their raw whitespace tokens differ.
    raw=_norm(text)
    # Apostrophes produce `women s`, `lady s` tokens; normalize before
    # overlap checks or synonymous UK audience searches evade deduplication.
    raw=re.sub(r'\b(?:women|lady) s\b',lambda m: {'women s':'womens','lady s':'ladies'}[m.group()],raw)
    raw=re.sub(r'\bbody warmers?\b','bodywarmer',raw)
    tokens=[]
    for token in raw.split():
        if token in ('for','women','womens','ladies','lady','uk','the','a','an','s'):
            continue
        token={'gilets':'gilet','waistcoats':'gilet','waistcoat':'gilet',
               'bodywarmer':'gilet','bodywarmers':'gilet',
               'vest':'gilet','vests':'gilet','coats':'coat',
               'jackets':'jacket','cardigans':'cardigan'}.get(token,token)
        tokens.append(token)
    return set(tokens)


def _pair_pool(tails,limit=120,offset=0):
    from .source_tail_v132 import has_gender,order_gender_first
    candidates=[]
    for i,left in enumerate(tails):
        for right in tails[i+1:]:
            a,b=order_gender_first(left,right)
            if not has_gender(a['phrase']):continue
            if a.get('audience_derivation_v132',{}).get('original',a['phrase']).casefold()==b.get('audience_derivation_v132',{}).get('original',b['phrase']).casefold():continue
            if _norm(a['phrase'])==_norm(b['phrase']):continue
            # A near-identical longtail with only 'womens/for/uk' reordering
            # is not a distinct product-specific lead.
            wa=_tail_intent_tokens(a['phrase'])
            wb=_tail_intent_tokens(b['phrase'])
            if wa and wb and len(wa&wb)/len(wa|wb)>=0.80:continue
            if is_subphrase(a['phrase'],b['phrase']) or is_subphrase(b['phrase'],a['phrase']):continue
            fa=_modifiers(a['phrase']);fb=_modifiers(b['phrase'])
            if fa&fb:continue
            front=a['phrase']+' '+b['phrase']
            if len(front)>75 or not _word_ok(front):continue
            # Source specificity trumps generic combinations. Later sources can win.
            score=a['score']+b['score']+len(fa|fb)*6-min(10,abs(73-len(front))*.2)
            candidates.append((score,a,b))
    candidates.sort(key=lambda x:(-x[0],x[1]['phrase'],x[2]['phrase']))
    # A recovery pass MUST start from a different part of the full eligible
    # pool, not rotate the same first 120 shortlisted pairs.
    if offset and candidates:
        pivot=offset%len(candidates)
        candidates=candidates[pivot:]+candidates[:pivot]
    # Once the eligible pool is objectively small, search every pair rather
    # than apply heuristic tier quotas that can erase the only valid title.
    if len(candidates)<=400:
        return candidates,len(candidates)
    # Quota by distinct feature occupancy and length bucket. Otherwise the
    # first dozens of tail pairs may be one near-duplicate SEO template.
    picked=[];quotas=Counter()
    for item in candidates:
        _,a,b=item
        signature=(tuple(sorted(_modifiers(a['phrase'])|_modifiers(b['phrase']))),
                   (len(a['phrase'])+len(b['phrase']))//8)
        if quotas[signature]>=5:continue
        quotas[signature]+=1;picked.append(item)
        if len(picked)>=max(120,limit*7):break
    # Reserve representation for lower-feature pairs. The old highest-score
    # frontier consisted only of 3-feature leads, occupying every useful
    # attribute before the first core group (especially sleeveless gilets).
    # We still rank *within* each feature tier by source/photo specificity.
    tiers={0:[],1:[],2:[],3:[]}
    for item in picked:
        count=min(3,len(_modifiers(item[1]['phrase'])|_modifiers(item[2]['phrase'])))
        tiers[count].append(item)
    quotas={3:max(3,limit*3//10),2:max(3,limit*3//10),
            1:max(2,limit*2//10),0:max(2,limit*2//10)}
    diverse=[]
    for n in (3,2,1,0):diverse.extend(tiers[n][:quotas[n]])
    if len(diverse)<limit:
        for item in picked:
            if len(diverse)>=limit:break
            if item not in diverse:diverse.append(item)
    return diverse[:limit],len(candidates)


def _attr_claims(a):
    # A single wording can imply more than its primary Excel feature class.
    # Example: `Fleece Trim Collar` claims both collar and contrast trim.
    return {a['feature']} | _modifiers(a['phrase'])


def _attr_pair_options(attrs,used_features,limit=85):
    pool=[a for a in attrs if not (_attr_claims(a)&used_features)]
    output=[]
    for i,one in enumerate(pool):
        for two in pool[i+1:]:
            if _attr_claims(one)&_attr_claims(two):continue
            # Different phrasings of the same fact are not two attributes.
            cost=(one['origin_kind']=='ai_visual')+(two['origin_kind']=='ai_visual')
            score=one['priority']+two['priority']+min(30,len(one['phrase'])+len(two['phrase']))
            output.append((cost,-score,one,two))
    output.sort(key=lambda x:(x[0],x[1],x[2]['phrase'],x[3]['phrase']))
    # Do not let the 17 cheapest Excel-only pairs erase a photographed
    # AI-only feature (e.g. raised pile). Keep diverse *feature pairings*
    # FIRST; then fill the remaining budget with Excel-preferred lengths.
    # This is still bounded and never manufactures unverified attributes.
    chosen=[];seen_pairs=set();feature_exposure=Counter()
    target_features={a['feature'] for a in pool}
    for item in output:
        ft=frozenset((item[2]['feature'],item[3]['feature']))
        if ft in seen_pairs:continue
        if any(feature_exposure[f]<2 for f in ft):
            chosen.append(item);seen_pairs.add(ft)
            feature_exposure.update(ft)
        if len(chosen)>=limit:break
        if target_features and all(feature_exposure[f]>=2 for f in target_features):break
    lengths=Counter(( (len(item[2]['phrase'])+len(item[3]['phrase']))//8,item[0]) for item in chosen)
    for item in output:
        if len(chosen)>=limit:break
        if item in chosen:continue
        bucket=((len(item[2]['phrase'])+len(item[3]['phrase']))//8,item[0])
        if lengths[bucket]>=5:continue
        lengths[bucket]+=1;chosen.append(item)
    return chosen


def _bucket_beam(states,width=75):
    """Keep distinct feasible futures under a bounded beam.

    Same-length states with different occupied product facts / core intents
    are NOT interchangeable. Deduplicate only identical semantic states, then
    fairly draw across length and intention buckets. This is still a bounded
    heuristic: it does not claim exhaustive proof when states exceed width.
    """
    if not states:return []
    dedup={}
    for s in states:
        key=(s['length'],s['used'],s['core_families'],s['ai_count'])
        old=dedup.get(key)
        if old is None or s['score']>old['score']:
            dedup[key]=s
    bins={}
    for s in dedup.values():
        bucket=(min(28,s['length']//7),min(s['ai_count'],2),len(s['core_families']))
        bins.setdefault(bucket,[]).append(s)
    for group in bins.values():
        group.sort(key=lambda s:(s['ai_count'],-s['score'],abs(TITLE_MIN-s['length']),
                                 tuple(sorted(s['used'])),tuple(sorted(s['core_families']))))
    out=[]
    # Round-robin instead of concatenating then globally slicing: a single
    # high-scoring but dead-end length bucket must not erase all alternatives.
    while bins and len(out)<width:
        ordered=sorted(bins,key=lambda key:(key[1],abs(TITLE_MIN-(key[0]*7)),key[2],key[0]))
        for key in ordered:
            out.append(bins[key].pop(0))
            if not bins[key]:del bins[key]
            if len(out)>=width:break
    return out


def _diverse_core_pool(rows, limit=44):
    """Retain two useful spellings per *independent intent*, including length diversity.

    The old ``core_pool[:16]`` was strongly biased toward one early spreadsheet
    section, so a later but valid source core never entered length search.
    """
    chosen=[];seen={}
    for c in rows:
        family=core_intent(c['phrase'])
        if not family:continue
        items=seen.setdefault(family,[])
        if items and (len(items)>=2 or abs(len(items[0]['phrase'])-len(c['phrase']))<5):
            continue
        items.append(c);chosen.append(c)
        if len(chosen)>=limit:break
    return chosen


def _slot_core_variants(core_pool,state,first_attr,second_attr,remaining,limit=5):
    """Choose *different core intentions* near the remaining character budget.

    This makes later (otherwise valid) core terms reachable without exploring
    every spelling against every attribute pair. No candidate is manufactured.
    """
    current=state['length']+len(first_attr['phrase'])+len(second_attr['phrase'])+3
    target=188-current-remaining*37
    candidates=[c for c in core_pool
                if not (_modifiers(c['phrase'])&{first_attr['feature'],second_attr['feature']})]
    candidates.sort(key=lambda c:(abs(len(c['phrase'])-target),
                                  c.get('origin_kind')!='excel_core',
                                  -c.get('score',0),c['phrase'].casefold()))
    chosen=[];families=set()
    for c in candidates:
        fam=core_intent(c['phrase'])
        if fam in families:continue
        chosen.append(c);families.add(fam)
        if len(chosen)>=limit:break
    return chosen


def _reachable_upper(size,used,core_families,remaining,attrs,cores):
    """Safe upper bound.  Reject only a branch that cannot reach 180 chars.

    This overestimates the length (ignores conflicts between future items);
    unlike the old fixed-length guess it must not discard a feasible branch.
    """
    if not remaining:return size>=TITLE_MIN
    features={}
    for a in attrs:
        f=a['feature']
        if f not in used:features[f]=max(features.get(f,0),len(a['phrase']))
    if len(features)<2*remaining:return False
    families={}
    for c in cores:
        f=core_intent(c['phrase'])
        if f in core_families or _modifiers(c['phrase'])&used:continue
        families[f]=max(families.get(f,0),len(c['phrase']))
    if len(families)<remaining:return False
    return (size+3*remaining+sum(sorted(features.values(),reverse=True)[:2*remaining])
            +sum(sorted(families.values(),reverse=True)[:remaining])>=TITLE_MIN)


def compose_outerwear(bank,raw_facts,product=None,*,max_pairs=20,beam_width=28,max_seconds=18,pair_shift=0):
    """Source-safe, length-aware bounded search over *standard* core cycles.

    Scan the complete selected bank first. Diversify tail pairs, core intents,
    lengths and remaining attribute features.  A bounded search failure is
    never confused with proof that core terms are exhausted; no exception
    stuffing branch is authorized by a timeout/beam cutoff.
    """
    product=product or {}
    trusted={**(product.get('attributes') or {}),
             'variant_count':int(product.get('variant_count') or 1)}
    facts=verified_facts(raw_facts)
    from .testlog_v078 import replay_snapshot
    if not pair_shift:replay_snapshot('outerwear_source_bank',bank,facts)
    subtype=subtype_from_facts(facts)
    diag={'subtype':subtype,'source_bank_terms':len(bank),'search_complete':False,
          'search_mode':'standard_only','search_budget_exhausted':False}
    if not subtype:
        return '',{'reason':'没有高可信图片证实外套子类型，禁止套用旧ERP标题',**diag}
    tails,cores,counters=all_candidates(bank,subtype,facts,trusted)
    attrs,attr_stats=extract_attributes(bank,facts,subtype,trusted)
    families={key for c in cores if (key:=core_intent(c['phrase']))}
    diag.update({**counters,'attribute_sources':attr_stats,'attribute_candidates':len(attrs),
                 'distinct_attribute_features':len({a['feature'] for a in attrs}),
                 'confirmed_visual_fields':list(facts),'core_candidate_count':len(cores),
                 'independent_core_families':len(families),'tail_candidate_count':len(tails),
                 'core_source_roles':dict(Counter(c.get('source_role') for c in cores)),
                 'core_origin_types':dict(Counter(c.get('origin_kind') for c in cores))})
    # Shared exact standard-cycle model first; retain the legacy bounded
    # search only as compatibility fallback, never as exhaustion proof.
    if not pair_shift:
        from .outerwear_constraint_v134 import solve_outerwear
        solved,solver_diag=solve_outerwear(tails,attrs,cores,raw_facts,product,subtype,timeout=min(7,max_seconds))
        diag['constraint_search']=solver_diag
        if solved:
            diag.update(selected=solved,valid_standard_candidates=1,search_pruning_mode='v134_constraint_model')
            replay_snapshot('outerwear_solution',[],facts,solved,solver_diag)
            return solved['title'],diag
    # A generic `Top` never enters the regular core pool. It may only be
    # considered AFTER an independently checkable shortage proof. Search
    # truncation is not such a proof.
    proof=shortage_proof(cores,attrs)
    diag['top_last_fallback_eligible']=bool(proof)
    diag['top_last_fallback_reason']=(proof or {}).get('reason') or '现有独立核心词仍可能组成标准循环，禁止使用 Top'
    if len(tails)<2 or (len(families)<2 and not proof) or len({a['feature'] for a in attrs})<4:
        errors=[]
        if len(tails)<2:errors.append(f'合规长尾{len(tails)}/2')
        if len(families)<2 and not proof:errors.append(f'独立核心搜索意图{len(families)}/2')
        if len({a['feature'] for a in attrs})<4:
            errors.append(f'独立商品属性{len({a["feature"] for a in attrs})}/4')
        diag['insufficient_components']=errors
        return '',{'reason':'已证实候选不足：'+'；'.join(errors),**diag}

    # Search a broad, feature/length-diverse frontier before declaring
    # failure. The previous 16-20 pair cap missed nearly all valid pairs.
    search_pair_budget=max(120,max_pairs)
    pairs,pair_count=_pair_pool(tails,limit=search_pair_budget,offset=pair_shift)
    diag['compatible_tail_pairs']=pair_count
    if pair_count==0:
        return '',{'reason':'全部合规长尾中未找到两条能够互补且不复用的配对',**diag,
                   'evaluated_partials':0,'valid_standard_candidates':0}
    # A small fully-screened pool is cheap enough to evaluate without
    # another arbitrary 120-pair cutoff; retain the time ceiling below.
    if pair_count<=400:
        pairs,pair_count=_pair_pool(tails,limit=pair_count,offset=pair_shift)
    pairs=pairs[:max(search_pair_budget,pair_count if pair_count<=400 else search_pair_budget)]
    # The source pairing frontier is rotated across the FULL screened pool
    # inside _pair_pool, not here across the same selected subset.
    diag['pair_search_start_offset']=pair_shift
    diag['reviewed_pair_count']=len(pairs)
    diag['tail_pair_screen_complete']=pair_count<=len(pairs)
    diag['search_budget_exhausted']=pair_count>len(pairs)
    # Small denomination-specific pools can afford near-complete length
    # exploration. Large general outerwear banks must keep the faster old
    # beam, or the first longtail burns the entire 18-second search budget.
    expanded=(subtype=='denim_jacket' and pair_count<=500)
    active_beam_width=max(beam_width,60) if expanded else beam_width
    active_attr_options=42 if expanded else 24
    active_core_variants=10 if expanded else 6
    per_pair_cap=4500
    best=None;best_key=None;tested=0;valid=0;attempts=0;budget_hit=False
    independent_rejections=Counter()
    started=time.monotonic()
    tail_failure=Counter()
    pairs_started=0; pairs_completed=0; pairs_truncated=0
    n_pruned=Counter(); target_n_attempts=Counter()
    # On every stage use current used features (not the initial tail set),
    # otherwise second/third core groups may have no usable attribute pair.
    for tail_score,first,second in pairs:
        if time.monotonic()-started>max_seconds:
            budget_hit=True;break
        pairs_started+=1
        pair_attempts=0;valid_this_pair=0
        fronts=(first['phrase'],second['phrase']);opening=' '.join(fronts)
        # Evaluate every source phrase independently. In a joined string,
        # `fleece lined` previously erased a *different* tail's teddy pile.
        occupied=frozenset(_modifiers(first['phrase'])|_modifiers(second['phrase']))
        initial_core=_diverse_core_pool([
            c for c in cores
            if not (_modifiers(c['phrase'])&occupied)
            and not any(is_subphrase(c['phrase'],t) for t in fronts)
            and not any(is_subphrase(t,c['phrase']) for t in fronts)
        ])
        initial_families={core_intent(c['phrase']) for c in initial_core}
        if len(initial_families)<2:
            tail_failure['core_slots_blocked_by_longtail']+=1;continue
        # Attribute availability must account for the *whole phrase* of
        # each attribute, not just its primary feature. In particular, a
        # longtail claiming pockets/zip/hood consumes those facts before
        # any core cycle begins.
        remaining_attrs=[a for a in attrs if not (_attr_claims(a)&occupied)]
        remaining_features={a['feature'] for a in remaining_attrs}
        if len(remaining_features)<4:
            tail_failure['attribute_slots_blocked_by_longtail']+=1;continue
        # Work out N for THIS double-tail; trying 3-core first when only
        # 4-5 independent attributes remain previously exhausted the timer
        # before the viable two-core path could be considered. A generous
        # upper bound rejects only provably too-short cycles.
        feasible_n=[]
        for n in (2,3,4):
            if len(remaining_features)<2*n:
                n_pruned['insufficient_free_attribute_slots']+=1;continue
            if len(initial_families)<n:
                n_pruned['insufficient_distinct_core_intents']+=1;continue
            if not _reachable_upper(len(opening),occupied,frozenset(),n,remaining_attrs,initial_core):
                n_pruned['cannot_reach_180_even_with_longest_slots']+=1;continue
            feasible_n.append(n)
        if not feasible_n:
            tail_failure['no_feasible_standard_n_for_pair']+=1;continue
        for target_n in feasible_n:
            if valid_this_pair>=24 or budget_hit:break
            target_n_attempts[target_n]+=1
            beam=[{'text':opening,'length':len(opening),'groups':[],
                   'used':occupied,'core_families':frozenset(),
                   'ai_count':0,'score':tail_score,'attribute_rows':[]}]
            pair_cache={}
            for group_index in range(target_n):
                if budget_hit:break
                next_states=[]
                for state in beam:
                    if valid_this_pair>=24 or budget_hit:break
                    if time.monotonic()-started>max_seconds:
                        budget_hit=True;break
                    remaining=target_n-group_index-1
                    used=state['used']
                    if used not in pair_cache:
                        pair_cache[used]=_attr_pair_options(attrs,used,limit=active_attr_options)
                    attr_options=pair_cache[used]
                    if not attr_options:continue
                    core_options=[c for c in initial_core
                                  if (core_intent(c['phrase']) not in state['core_families']
                                      and not (_modifiers(c['phrase'])&used)
                                      and not is_subphrase(c['phrase'],state['text'])
                                      and not any(len(g['core'].split())>=2 and
                                              (is_subphrase(g['core'],c['phrase']) or
                                               is_subphrase(c['phrase'],g['core']))
                                              for g in state['groups']))]
                    for cost,neg_score,a,b in attr_options:
                        if pair_attempts>=per_pair_cap or valid_this_pair>=24 or budget_hit:break
                        if (_attr_claims(a)&used or _attr_claims(b)&used
                                or _attr_claims(a)&_attr_claims(b)):continue
                        if is_subphrase(a['phrase'],state['text']) or is_subphrase(b['phrase'],state['text']):continue
                        attr_used=used|_attr_claims(a)|_attr_claims(b)
                        for core in _slot_core_variants(core_options,state,a,b,remaining,limit=active_core_variants):
                            pair_attempts+=1;attempts+=1
                            if pair_attempts>per_pair_cap:break
                            fam=core_intent(core['phrase'])
                            core_feats=_modifiers(core['phrase'])
                            if core_feats&attr_used:continue
                            text=state['text']+' '+a['phrase']+' '+b['phrase']+' '+core['phrase']
                            size=len(text)
                            if size>TITLE_MAX or not _word_ok(text):continue
                            next_used=attr_used|core_feats
                            next_families=state['core_families']|{fam}
                            tested+=1
                            group={'attributes':[a['phrase'],b['phrase']],'core':core['phrase'],
                                   'attribute_rows':[a,b],'core_row':core}
                            new={'text':text,'length':size,'groups':state['groups']+[group],
                                 'used':next_used,'core_families':next_families,
                                 'ai_count':state['ai_count']+cost,
                                 'score':state['score']-neg_score+core['score']+target_n*8,
                                 'attribute_rows':state['attribute_rows']+[a,b]}
                            if remaining:
                                if _reachable_upper(size,next_used,next_families,
                                                    remaining,attrs,initial_core):
                                    next_states.append(new)
                            else:
                                if not TITLE_MIN<=size<=TITLE_MAX:continue
                                if not slot_audit(text,fronts,group_slots(new['groups']),
                                                  mode='standard',family=core_intent).ok:continue
                                if generic_title_errors(text):continue
                                # A reconstructed structure is not yet an audited title.
                                # For visually confirmed denim outerwear, a
                                # true denim core or lead should outrank two
                                # unrelated generic jacket SEO prefixes.
                                signature=(int(subtype=='denim_jacket' and any(
                                    re.search(r'(?i)\bdenim\b',t) for t in
                                    [opening]+[g['core'] for g in new['groups']])),
                                    int(subtype=='denim_jacket' and any(
                                    re.search(r'(?i)\b(?:fleece[ -]?lined|shearling[ -]?lined)\b',t)
                                    for t in [opening]+[g['core'] for g in new['groups']])))
                                lead_denim=int(subtype=='denim_jacket' and
                                    bool(re.search(r'(?i)\bdenim\b',opening)))
                                key=(-lead_denim,-sum(signature),new['ai_count'],
                                     -len(new['core_families']),
                                     -new['score'],abs(size-188))
                                if best is None or key<best_key:
                                    # No candidate may become the selected
                                    # title until the same independent checker
                                    # used by manual review and Excel export
                                    # has accepted the actual source slots.
                                    probe={'writer_rule_version':VERSION,
                                           'selected_composition':{
                                               'search_phase':'standard',
                                               'subtype':subtype,
                                               'tails':[first,second],
                                               'cycle_groups':new['groups']},
                                           'vision_facts':raw_facts,
                                           'trusted_product_attributes':product.get('attributes') or {},
                                           'variant_count':int(product.get('variant_count') or 1)}
                                    errors=validate_outerwear_title(text,probe)
                                    if errors:
                                        independent_rejections[errors[0]]+=1
                                        continue
                                    valid+=1;valid_this_pair+=1
                                    best=(new,first,second,subtype);best_key=key
                if remaining:
                    beam=_bucket_beam(next_states,active_beam_width)
                    if not beam:break
        if budget_hit or pair_attempts>=per_pair_cap or valid_this_pair>=24:
            pairs_truncated+=1
        else:
            # Only this measure counts pairs whose finite search finished;
            # the number *scheduled* in `pairs` does not mean explored.
            pairs_completed+=1
    diag.update(scheduled_pair_count=len(pairs),pairs_started=pairs_started,
                pairs_completed=pairs_completed,pairs_truncated=pairs_truncated,
                n_search_attempts=dict(target_n_attempts),
                n_pruning_reasons=dict(n_pruned),
                evaluated_partials=tested,attempted_slot_combinations=attempts,
                valid_standard_candidates=valid,excluded_pair_reasons=dict(tail_failure),
                independent_rejection_count=sum(independent_rejections.values()),
                independent_rejection_reasons=dict(independent_rejections.most_common(5)))
    if budget_hit or pairs_started<len(pairs) or pairs_truncated or pair_count>len(pairs):diag['search_budget_exhausted']=True
    diag['time_budget_reached']=bool(budget_hit)
    diag['search_elapsed_seconds']=round(time.monotonic()-started,2)
    diag['per_pair_attempt_budget']=per_pair_cap
    diag['search_pruning_mode']='semantic_diversity_bounded'
    # A beam, per-pair cap, or depth restriction cannot prove exhaustion.
    diag['search_complete']=False
    if best is None and proof and not valid:
        # The eligibility proof is purely structural: either <2 genuine core
        # intentions exist, or exactly two exist and a conservative all-bank
        # length upper bound makes even the longest two-core title <180.
        # Under NO circumstances does '20 pairs checked / search cut off'
        # authorize Top.
        fallback=find_last_top(pairs,cores,attrs,proof,max_seconds=max(6,max_seconds))
        diag['top_last_fallback_attempted']=True
        if fallback:
            title,selected=fallback
            selected['subtype']=subtype
            diag['selected']=selected
            diag['valid_top_fallback_candidates']=1
            return title,diag
    if best is None:
        diag['reason']=(f'标准循环有限搜索未找到合规标题：计划{len(pairs)}/{pair_count}组双长尾，实际开始{pairs_started}组、完成{pairs_completed}组，'
                        f'中间组合{tested}次，核心意图{len(families)}个、属性特征'
                        f'{len({a["feature"] for a in attrs})}个；未证明标准组合穷尽，禁止补属性例外；'
                        f'Top末位兜底：{diag["top_last_fallback_reason"]}')
        return '',diag
    state,first,second,subtype=best
    source_counts=dict(Counter(a['origin_kind'] for a in state['attribute_rows']))
    selected={'search_phase':'standard','subtype':subtype,'tails':[first,second],
              'cycle_groups':state['groups'],'cores':[g['core_row'] for g in state['groups']],
              'attributes':state['attribute_rows'],'attribute_source_counts':source_counts,
              'core_count':len(state['groups']),'title':state['text'],
              'source_library_count':len({s.split('!')[0] for row in
                    [first,second]+[g['core_row'] for g in state['groups']]
                    for s in row.get('sources',[])})}
    diag['selected']=selected
    return state['text'],diag

def group_slots(groups):
    return [{'attributes':g['attributes'],'core':g['core']} for g in groups]


def validate_outerwear_title(title,assigned):
    """Offline independent reviewer for generation, manual save and Excel export."""
    errors=[]
    if assigned.get('writer_rule_version')!=VERSION:return ['错误：外套标题缺少正确的写作规则版本']
    selection=(assigned.get('selected_composition') or {})
    facts=verified_facts(assigned.get('vision_facts') or {})
    subtype=subtype_from_facts(facts)
    if not subtype or subtype!=selection.get('subtype'):
        errors.append('图片没有证实保存的外套细分类目')
    tails=selection.get('tails') or []
    groups=selection.get('cycle_groups') or []
    from .constraint_title_v134 import holiday_issues
    if tails:errors.extend(holiday_issues(tails[0].get('phrase',''),facts))
    audit=slot_audit(title,[x.get('phrase') for x in tails],group_slots(groups),
                      mode='standard' if selection.get('search_phase')=='top_core_fallback' else selection.get('search_phase',''),family=core_intent)
    errors.extend(audit.errors)
    from .source_tail_v132 import verify_gender_variant
    for tail in tails:
        if not verify_gender_variant(tail):errors.append('长尾性别删减记录无法重建')
    # Top is not a source-bank keyword: it is one reserved UK outerwear
    # terminal token, requiring a separate numerical shortage certificate.
    used_features=set(); core_intents=set()
    top_groups=[i for i,g in enumerate(groups) if is_last_top_row(g.get('core_row') or {}) or
                str(g.get('core') or '').strip().casefold()=='top']
    if top_groups or selection.get('search_phase')=='top_core_fallback':
        appearances=list(re.finditer(r'(?i)\btop\b',str(title or '')))
        if len(appearances)!=1 or appearances[0].start()!=len(str(title or ''))-3:
            errors.append('Top必须仅出现一次，且只能作为最终标题的最后一个单词')
        if top_groups != [len(groups)-1] or not groups or groups[-1].get('core')!='Top':
            errors.append('Top只能在核心词不足时作为标题最后一个核心词槽，且只能出现一次')
        if selection.get('search_phase')!='top_core_fallback':
            errors.append('Top不允许在标准核心词循环中使用')
        if not verify_top_shortage_proof(selection.get('top_shortage_proof'),groups):
            errors.append('Top缺少完整独立核心词不足证明，禁止末位兜底')
    product={'attributes':{**(assigned.get('trusted_product_attributes') or {}),'variant_count':int(assigned.get('variant_count') or 1)}}
    for row in list(tails)+[g.get('core_row') for g in groups]:
        if is_last_top_row(row):
            if not top_groups or row is not groups[-1].get('core_row'):
                errors.append('Top仅允许占据最后一个核心词槽')
            continue
        if not row or not row.get('sources') or not row.get('source') or row['source'] not in row['sources']:
            errors.append('长尾或核心词缺少真实Excel来源');continue
        if not re.search(r'(?i)\.(?:xlsx|xlsm|xls)![^!]+![A-Z]{1,3}[1-9][0-9]*$',str(row.get('source'))):
            errors.append('词槽来源不是可追踪的Excel工作表单元格：'+str(row.get('source')))
        if subtype and not term_compatible(row.get('phrase'),subtype,facts,product['attributes']):
            errors.append('长尾或核心词含未经核实的外套特征：'+str(row.get('phrase')))
        new_features=_modifiers(row.get('phrase'))
        if new_features&used_features:errors.append('长尾/核心词复用商品特征：'+str(new_features&used_features))
        used_features|=new_features
    for i,prior in enumerate(groups):
        pcore=str(prior.get('core') or '')
        for later in groups[i+1:]:
            lcore=str(later.get('core') or '')
            if len(pcore.split())>=2 and is_subphrase(pcore,lcore):
                errors.append('核心词整段被后续核心词包含复用：'+pcore)
            if len(lcore.split())>=2 and is_subphrase(lcore,pcore):
                errors.append('核心词整段被前面核心词包含复用：'+lcore)
    for g in groups:
        core=g.get('core_row') or {}
        # A title from an older release may still hold a longtail incorrectly
        # placed in a core slot. Reject it during review/export, too.
        if is_last_top_row(core):
            if g is not groups[-1] or selection.get('search_phase')!='top_core_fallback':
                errors.append('Top不得用于中间核心词或标准搜索')
        elif core.get('origin_kind')=='excel_core':
            if core.get('source_role')!='core' or re.search(r'!长尾[^!]*!',str(core.get('source') or '')):
                errors.append('核心词来源分类错误：词库长尾词不得直接当作核心词：'+str(core.get('phrase') or ''))
        elif core.get('origin_kind')=='excel_derived_core':
            if not verify_derived_core(core):
                errors.append('核心词提取证据不足：没有可验证的长尾连续子词组：'+str(core.get('phrase') or ''))
        else:
            errors.append('核心词来源分类错误：禁止整条长尾词或热搜词直接充当核心词：'+str(core.get('phrase') or ''))
        if core.get('phrase')!=g.get('core'):
            errors.append('核心词与记录的原始来源不一致')
        fam=core_intent(core.get('phrase'))
        if fam in core_intents:errors.append('核心词搜索意图重复')
        core_intents.add(fam)
        for a in g.get('attribute_rows') or []:
            if not verify_attribute(a,facts,subtype,product['attributes']):
                errors.append('属性未通过词库来源/图片事实复核：'+str(a.get('phrase')))
        if [a.get('phrase') for a in g.get('attribute_rows') or []]!=g.get('attributes'):
            errors.append('属性槽与来源记录不一致')
    # Reconstruct in the *actual title order*, not tail+all cores then all attrs.
    flat=[('tail',r) for r in tails]
    for g in groups:
        flat.extend(('attr',a) for a in g.get('attribute_rows') or [])
        flat.append(('core',g.get('core_row') or {}))
    seen=set()
    for role,row in flat:
        features=_attr_claims(row) if role=='attr' else _modifiers(row.get('phrase'))
        for feat in features:
            if not feat:continue
            if feat in seen:errors.append('独立属性跨长尾/属性/核心词重复占用：'+feat)
            seen.add(feat)
    errors.extend(generic_title_errors(title))
    errors.extend(outerwear_noun_form_issues(title))
    return ['错误：'+msg for msg in dict.fromkeys(errors)]


def generate_outerwear_listing(config,product,bank,*,vision_facts=None):
    """Full production path; injected visual JSON is only for offline tests."""
    if not bank:raise ValueError('外套当前选中的两份来源词库为空')
    model_inspection=vision_facts is None
    images=[];failures=[]
    if model_inspection:
        from .image_transport_v121 import prepare_images_for_vision
        images,success,failures=prepare_images_for_vision(product.get('image_candidates') or product.get('images'),target=3)
        if not images:raise AIError('外套所有同SKU图片链接均无法读取，不能按原标题猜测视觉事实')
        from .title_policy_v133 import prompt_for
        parts=[{'type':'text','text':VISION_PROMPT+prompt_for("outerwear")}]
        for i,img in enumerate(images,1):parts.extend([{'type':'text','text':f'Photo {i}'},img])
        vision_facts=extract_json(chat(config,[{'role':'system','content':'Return objective visual JSON only.'},
                                        {'role':'user','content':parts}],
            model=config.vision_model or config.model,max_tokens=2100,json_mode=True))
        urls=success
    else:urls=list(product.get('images') or [])
    # Record only model-generated observations, never image pixels, URLs,
    # API credentials, or an unverified claim of product fact. This makes
    # inconsistent garment subtype decisions across two tasks inspectable.
    vision_summary={k:str(v.get('value') or '')[:180]
                    for k,v in verified_facts(vision_facts).items()
                    if k in VISION_FIELDS}
    test_event('outerwear_visual_v125',observed_fields=vision_summary,
               raw_observation_count=len(vision_facts) if isinstance(vision_facts,dict) else 0)
    title,diag=compose_outerwear(bank,vision_facts,product)
    # Only when the first bounded standard search finds no result, try a
    # distinct part of the *same eligible* tail pool for at most 10 seconds.
    # This never invents keywords, does not authorize Top, and never turns a
    # limited search into a dishonest 'fully exhausted' status.
    if (not title and diag.get('compatible_tail_pairs',0)>1
            and str(diag.get('reason') or '').startswith('标准循环有限搜索')):
        original_reason=diag.get('reason')
        shift=max(1,diag.get('scheduled_pair_count') or diag.get('reviewed_pair_count') or 1)
        recovery_title,recovery_diag=compose_outerwear(
            bank,vision_facts,product,max_seconds=10,beam_width=36,
            pair_shift=shift)
        if recovery_title:
            title,diag=recovery_title,recovery_diag
            diag['recovery_pass_succeeded']=True
        else:
            diag['recovery_pass_succeeded']=False
            diag['first_pass_reason']=original_reason
        diag['recovery_pass_attempted']=True
        diag['recovery_pass_offset']=shift
        # Regardless of outcome the search is bounded and cannot certify
        # the exceptional attribute branch.
        diag['search_complete']=False
    selected=diag.get('selected') or {}
    assigned={'writer_rule_version':VERSION,'selected_keyword_category':CATEGORY,
              'selected_site_locale':'en_GB','copy_mode':'long_title',
              'vision_facts':vision_facts,'visual_subtype_used':diag.get('subtype'),
              'selected_composition':selected,'composition_diagnostics':{k:v for k,v in diag.items() if k!='selected'},
              'trusted_product_attributes':product.get('attributes') or {},
              'variant_count':int(product.get('variant_count') or 1),
              'inspection_image_urls':urls,'inspection_failed_links':failures,
              'inspection_image_count':len(images) if model_inspection else 0,
              'vision_injected_for_offline_testing':not model_inspection}
    issues=(validate_outerwear_title(title,assigned) if title else ['错误：'+str(diag.get('reason'))])
    test_event('outerwear_v123_generation',subtype=diag.get('subtype'),chars=len(title),
               candidate_tails=diag.get('tail_candidate_count'),candidate_cores=diag.get('core_candidate_count'),
               attr_sources=diag.get('attribute_sources'),standard_candidates=diag.get('valid_standard_candidates'),
               compatible_tail_pairs=diag.get('compatible_tail_pairs'),
               evaluated_partials=diag.get('evaluated_partials'),
               independent_core_families=diag.get('independent_core_families'),
               source_bank_terms=diag.get('source_bank_terms'),
               selected_attribute_sources=selected.get('attribute_source_counts'),
               selected_title=title,
               selected_tails=[{'phrase':r.get('phrase'),'source':r.get('source')} for r in selected.get('tails',[])],
               selected_core_slots=[{'phrase':r.get('phrase'),'origin':r.get('origin_kind'),
                                     'role':r.get('source_role'),'source':r.get('source')}
                                    for r in selected.get('cores',[])],
               selected_attribute_slots=[{'phrase':r.get('phrase'),'origin':r.get('origin_kind'),
                                          'source':r.get('source')}
                                         for r in selected.get('attributes',[])],
               attempted_slot_combinations=diag.get('attempted_slot_combinations'),
               scheduled_pair_count=diag.get('scheduled_pair_count'),
               pairs_started=diag.get('pairs_started'),
               pairs_completed=diag.get('pairs_completed'),
               n_pruning_reasons=diag.get('n_pruning_reasons'),
               n_search_attempts=diag.get('n_search_attempts'),
               search_budget_exhausted=diag.get('search_budget_exhausted'),
               independent_rejection_count=diag.get('independent_rejection_count'),
               independent_rejection_reasons=diag.get('independent_rejection_reasons'),
               recovery_pass_attempted=diag.get('recovery_pass_attempted'),
               recovery_pass_succeeded=diag.get('recovery_pass_succeeded'),
               top_last_fallback_eligible=diag.get('top_last_fallback_eligible'),
               top_last_fallback_used=selected.get('search_phase')=='top_core_fallback',
               top_last_fallback_reason=diag.get('top_last_fallback_reason'),
               issues=issues[:10])
    return title,assigned,issues
