"""v0.9.5: usable, source-traceable pyjama title planning.

Do not let the first ranked longtail pair block every other pair.  Generic
category/audience nouns are not unique product features; actual observed
construction/design details ARE unique and must not be reused.  Never misreport
an unverified 180--195-char candidate as a completed title.
"""
from __future__ import annotations
import re
import random
from collections import Counter
from functools import lru_cache
from .keywords import normalized
from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW, length_issues
from .longtail_rank_v093 import pair_quality, _features, phrase_quality
from .sleepwear_semantics_v096 import (title_repetition_issues,counts,category_family,
    audience_reduced,distinctive_tail_reduced,two_piece_verified,is_two_piece_term,full_set_core,core_intent)

# Category and audience words legitimately recur in longtails and core search
# phrases.  Only exact whole terms and distinctive assertions are exclusive.
CATEGORY_TOKENS = frozenset('''a an the and for with of to in on at by women woman womens
woman's women's ladies lady girl girls female uk set sets pyjama pyjamas
pajama pajamas pj pjs sleepwear nightwear loungewear lounge wear clothing
outfit outfits apparel top tops bottom bottoms suit suits matching'''.split())


def clean(value):
    return ' '.join(str(value or '').split()).strip(' ,;|')


def words(value):
    return re.findall(r'[a-z0-9]+', clean(value).casefold())


@lru_cache(maxsize=8192)
def salient(value):
    return tuple(word for word in words(value) if word not in CATEGORY_TOKENS)


@lru_cache(maxsize=131072)
def fragment_collision(a,b):
    """Repeated claimed detail or exact phrase: never penalize category nouns."""
    if normalized(a)==normalized(b):return True
    # 'print' is a generic category of pattern, not a unique motif.
    af=_features(a)-{'print','trousers'}; bf=_features(b)-{'print','trousers'}
    if af&bf:return True
    aa,bb=salient(a),salient(b)
    if len(aa)>=2 and len(bb)>=2:
        return any(aa[i:i+len(bb)]==bb for i in range(len(aa)-len(bb)+1)) or any(
            bb[i:i+len(aa)]==aa for i in range(len(bb)-len(aa)+1))
    return False


def invalid_term(text):
    """Reject malformed strings; factual risks were filtered by the category gate."""
    s=clean(text)
    # Content was already checked by the selected category's evidence gate.
    # Here reject only malformed strings, not legitimate verified holidays or
    # documented fabrics. Otherwise a Christmas title can never be generated.
    return not s or '/' in s or '\\' in s or len(s)>100 or bool(re.search(r'[{}<>\\]',s))


def verify_pair(pair,evidence,bank):
    if len(pair or [])!=2:return ['双长尾数量不是2']
    from .source_tail_v132 import first_tail_issues
    if first_tail_issues(pair):return first_tail_issues(pair)
    sources={normalized(r.get('phrase')) for r in bank if r.get('role')=='longtail'}
    if any(normalized(p) not in sources for p in pair):return ['双长尾缺少当前品类长尾词来源']
    if any(invalid_term(p) for p in pair):return ['双长尾存在非自然词组或未经核实的高风险营销词']
    if len(' '.join(pair))>MOBILE_WINDOW:return [f'双长尾合计超过{MOBILE_WINDOW}字符，挤占可用标题长度']
    if fragment_collision(pair[0],pair[1]):return ['两条长尾重复占用同一个商品特征']
    score=pair_quality(pair,evidence)
    if score.get('unsupported'):return ['双长尾包含未经证实的具体商品特征']
    # Generic but truthful pairs are allowed as a lower-priority fallback;
    # the selection stage strongly prefers corroborated visual themes/features.
    return []


def compose(pair,groups,bank,evidence,tail_separator=' '):
    """Hard validation; len 180--195 + each group two attributes then a core.

    Does not use LLM judgment or spreadsheet row order to waive constraints.
    """
    pair=[clean(p) for p in (pair or [])]
    errors=verify_pair(pair,evidence,bank)
    if tail_separator != ' ':errors.append('双长尾必须仅以空格连接，不允许逗号或其他符号')
    if len(pair)!=2:return '',errors
    cores={normalized(r['phrase']) for r in bank if r.get('role')=='core'}
    attributes={normalized(r['phrase']) for r in bank if r.get('role')=='attribute'}
    groups=groups or []
    if not groups:errors.append('没有属性1、属性2、关键词1循环组')
    used=list(pair);used_cores=set();parts=list(pair)
    for idx,g in enumerate(groups,1):
        if not isinstance(g,dict):errors.append('词槽结构不是对象');continue
        ats=g.get('attributes') or [];core=clean(g.get('keyword'))
        is_shortage_extra=(isinstance(ats,list) and len(ats)>2 and
            bool(g.get('fallback_extra_attributes')) and idx==len(groups))
        if not isinstance(ats,list) or (len(ats)!=2 and not is_shortage_extra):
            errors.append(f'第{idx}组未严格执行属性1、属性2、关键词1循环');continue
        if any(not salient(clean(a)) for a in ats):errors.append(f'第{idx}组包含仅有品类名/受众名的伪属性')
        if normalized(core) not in cores:errors.append(f'第{idx}组核心词缺少当前词库来源：{core}')
        if normalized(core) in used_cores:errors.append(f'第{idx}组重复核心词：{core}')
        used_cores.add(normalized(core))
        for term in [*ats,core]:
            term=clean(term)
            if term!=core and normalized(term) not in attributes:errors.append(f'属性词缺少可信词库或图片派生来源：{term}')
            if any(fragment_collision(term,prior) for prior in used):errors.append(f'商品特征或词组重复占用：{term}')
            used.append(term);parts.append(term)
    # A grammatical comma between the *two sourced tails* changes no facts.
    # It can legitimately repair an otherwise exact 179-character title.
    title=tail_separator.join(parts[:2])+(' '+' '.join(parts[2:]) if len(parts)>2 else '')
    core_families=[core_intent(g.get('keyword','')) for g in groups if g.get('keyword')]
    if len(set(core_families))<len(core_families):
        errors.append('核心词语义复用：Pyjamas/Pjs/Pajamas 等不同写法不可重复占核心槽')
    errors.extend(title_repetition_issues(title))
    from .title_word_cap import word_cap_issues
    errors.extend(word_cap_issues(title))
    if re.search(r'[,;，；|.!?：:、]', title):errors.append('标题只能用空格连接，不允许插入标点')
    # Extra attributes in the final group are ONLY legal when another distinct,
    # non-colliding category keyword cannot be used under the semantic budget.
    if any(g.get('fallback_extra_attributes') for g in groups):
        # This legacy bounded search cannot certify global exhaustion.
        errors.append('标准循环未获得完整穷尽证明，禁止补属性例外')
        eligible_core=False
        for r in bank:
            if r.get('role')!='core':continue
            candidate=clean(r.get('phrase'))
            if core_intent(candidate) in core_families:continue
            if any(fragment_collision(candidate,part) for part in parts):continue
            if title_repetition_issues(title+' '+candidate):continue
            eligible_core=True;break
        if eligible_core:errors.append('词库中仍有未占用的独立核心词，禁止用额外属性替代核心词循环')
    errors.extend(length_issues(title))
    if not any(re.search(r'(?i)\b(?:pyjamas?|pajamas?|pjs|nightwear|sleepwear|loungewear|lounge\s*wear)\b',p) for p in parts):
        errors.append('标题缺少睡衣商品名')
    return title,list(dict.fromkeys(errors))


def _shortest_missing_note(pair,bank,evidence):
    attrs=[r['phrase'] for r in bank if r.get('role')=='attribute' and not invalid_term(r['phrase'])]
    cores=[r['phrase'] for r in bank if r.get('role')=='core' and not invalid_term(r['phrase'])]
    independent=[]
    for a in attrs:
        if any(fragment_collision(a,p) for p in pair):continue
        if not any(fragment_collision(a,p) for p in independent):independent.append(a)
    return {'usable_core_terms':len(cores),'independent_attributes_after_primary_tails':len(independent),
            'minimum_attributes_for_one_cycle':2}


def _display_pair_options(raw_pair,bank):
    """Prefer source-backed deletion of repeated gender/product nouns in tail 2.

    The original Excel phrase is never overwritten; alias records contain its
    exact source and deletion-only operation. The non-tail core slots are also
    checked for redundant audience/category words during construction.
    """
    sources={normalized(r.get('phrase','')) for r in bank if r.get('role')=='longtail'}
    first,second=map(clean,raw_pair)
    from .source_tail_v132 import has_gender
    if not has_gender(first) and has_gender(second):first,second=second,first
    if not has_gender(first):return []
    proposed=[]
    # Keep first holiday/two-piece tail in its original sourced form.
    options=[second]
    if counts(first)['audience'] and counts(second)['audience']:
        options=[audience_reduced(second),second]
    if counts(first)['pyjamas'] and counts(second)['pyjamas']:
        reduced=distinctive_tail_reduced(second)
        if reduced:options.insert(0,reduced)
    for b in dict.fromkeys(options):
        if b and normalized(first) in sources and normalized(b) in sources:
            value=[first,b]
            if not fragment_collision(*value) and not title_repetition_issues(' '.join(value)):
                proposed.append(value)
    return proposed


def _valid_budget(a,b):
    return not title_repetition_issues((a+' '+b).strip())


def search_pairs(pairs,bank,evidence,max_pairs=60,beam=65,rng=None, *, candidate_check=None, max_seconds=12):
    """Evaluate a diverse bounded set *fully*, not until first passing template.

    Structural truth and semantic repetition are checked before expensive title
    composition. Realistic product-specific descriptions, not count of synonym
    tokens, determine final quality. Never make 180-195 by spam repetition.
    """
    import time
    started=time.monotonic();deadline=started+max_seconds
    rng=rng or random.Random()
    if not pairs:return {'candidate':None,'partial':None,'diagnostics':{'reason':'no eligible longtail pairs'}}
    attrs=[r for r in bank if r.get('role')=='attribute' and not invalid_term(r.get('phrase','')) and salient(r.get('phrase',''))]
    cores=[r for r in bank if r.get('role')=='core' and not invalid_term(r.get('phrase',''))]
    # Every category must be a truthful FULL-product label, not a trouser-only
    # or top-only item mislabeled as a core for an entire pyjama set.
    cores=[r for r in cores if full_set_core(r['phrase'])]
    def origin_rank(row):
        kind=str(row.get('origin_kind') or '')
        return 2 if 'image_attribute' in kind else (1 if row.get('derived_from') else 0)
    from .sleepwear_constraint_v134 import solve_sleepwear
    solved,solver_diag=solve_sleepwear(pairs,bank,attrs,cores,evidence,candidate_check,timeout=min(6,max_seconds))
    if solved:
        return {'candidate':solved,'partial':None,'diagnostics':{'constraint_search':solver_diag,'valid_candidates':1,'search_complete':False}}
    # The compatibility search retains its own time budget. Never treat a
    # restricted approved-pair model as proof of complete source-bank shortage.
    deadline=time.monotonic()+max_seconds
    attrs=sorted(attrs,key=lambda r:(origin_rank(r),-phrase_quality(r['phrase'],evidence)['score'],
                 -len(r['phrase']),normalized(r['phrase'])))[:140]
    cores=sorted(cores,key=lambda r:(-phrase_quality(r['phrase'],evidence)['score'],
                 -len(r['phrase']),normalized(r['phrase'])))[:180]
    diagnostics={'constraint_search':solver_diag,'pairs_received':len(pairs),'pairs_tested':0,'pair_display_variants':0,
                 'attributes_available':len(attrs),'cores_available':len(cores),
                 'cycle_options':0,'failure_reasons':{},'max_reached_length':0,
                 'semantic_rejections':0,'all_festival_and_two_piece_first':True,
                 'search_complete':False,'bounded_search':True,'search_budget_exhausted':False,'independent_rejections':{},'pairs_started':0}
    if len(attrs)<2 or not cores:
        diagnostics['reason']='image-matched attributes fewer than 2 or no product-appropriate core words'
        return {'candidate':None,'partial':None,'diagnostics':diagnostics}

    options=[]
    seen_options=set()
    # Precompute quality and claims; never recompute image evidence for every triple.
    terms={clean(r['phrase']) for r in attrs+cores}
    quality={t:phrase_quality(t,evidence)['score'] for t in terms}
    feature_map={t:_features(t)-{'print','trousers'} for t in terms}
    for i,ar in enumerate(attrs):
        if time.monotonic()>deadline:
            diagnostics['search_budget_exhausted']=True;break
        a=clean(ar['phrase'])
        for j in range(i+1,len(attrs)):
            b=clean(attrs[j]['phrase'])
            if fragment_collision(a,b):continue
            for cr in cores:
                c=clean(cr['phrase'])
                if any(fragment_collision(c,t) for t in (a,b)):continue
                group=(' '.join((a,b,c)))
                if title_repetition_issues(group):continue
                fam=core_intent(c)
                key=(normalized(a),normalized(b),normalized(c))
                if key in seen_options:continue
                seen_options.add(key)
                gs={'attributes':[a,b],'keyword':c}
                feature=feature_map[a]|feature_map[b]|feature_map[c]
                relevance=quality[a]+quality[b]+quality[c]*.35-5*(origin_rank(ar)+origin_rank(attrs[j]))
                options.append((relevance,gs,(a,b,c),feature,len(group)+1,fam,counts(group)))
    options.sort(key=lambda op:(-op[0],normalized(op[1]['keyword']),normalized(op[1]['attributes'][0])))
    # Diversity in actual image features, category intent, and title length;
    # otherwise hundreds of near-duplicate pyjama core variants crowd out the rest.
    chosen=[];sig_count=Counter()
    for op in options:
        signature=(tuple(sorted(op[3])),op[5],op[4])
        if sig_count[signature]>=4:continue
        chosen.append(op);sig_count[signature]+=1
        if len(chosen)>=3600:break
    options=chosen
    diagnostics['cycle_options']=len(options)
    if not options:
        diagnostics['reason']='no collision-free, semantic-clean attribute-attribute-core triples'
        return {'candidate':None,'partial':None,'diagnostics':diagnostics}

    candidates=[];partial=None
    examined=set()
    limits={'audience':1,'pyjamas':2,'loungewear':1,'nightwear':1,'set':2,'two_piece':1}
    for entry in pairs[:max_pairs]:
        if time.monotonic()>deadline:
            diagnostics['search_budget_exhausted']=True;break
        diagnostics['pairs_started']+=1
        source_pair=list(entry.get('phrases') or entry) if isinstance(entry,dict) else list(entry)
        priority=int(entry.get('priority_tier',0)) if isinstance(entry,dict) else 0
        display_pairs=_display_pair_options(source_pair,bank)
        if not display_pairs:
            key='no nonrepeating, sourced double-longtail display'
            diagnostics['failure_reasons'][key]=diagnostics['failure_reasons'].get(key,0)+1
            continue
        for pair in display_pairs:
            signature=tuple(normalized(t) for t in pair)
            if signature in examined:continue
            examined.add(signature)
            problems=verify_pair(pair,evidence,bank)
            if problems:
                for reason in problems:diagnostics['failure_reasons'][reason]=diagnostics['failure_reasons'].get(reason,0)+1
                continue
            diagnostics['pairs_tested']+=1
            diagnostics['pair_display_variants']+=1
            pair_features=(_features(pair[0])|_features(pair[1]))-{'print','trousers'}
            pair_options=[o for o in options if not pair_features&o[3] and not any(fragment_collision(t,p) for t in o[2] for p in pair)]
            if not pair_options:continue
            base_title=' '.join(pair);base_counts=counts(base_title)
            states=[(len(base_title),0,[],list(pair),pair_features,base_counts,frozenset())]
            minimum_increment=min((option[4] for option in pair_options),default=TITLE_MAX)
            dynamic_depth=max(1,min(len({o[5] for o in pair_options}),
                max(1,(TITLE_MAX-len(base_title))//max(1,minimum_increment))))
            if len(base_title)+sum(sorted((max(o[4] for o in pair_options if o[5]==fam) for fam in {o[5] for o in pair_options}),reverse=True)[:dynamic_depth])<TITLE_MIN:
                diagnostics['length_upper_bound_pruned']=diagnostics.get('length_upper_bound_pruned',0)+1
                continue
            for depth in range(dynamic_depth):
                if time.monotonic()>deadline:
                    diagnostics['search_budget_exhausted']=True;break
                follow=[]
                for size,score,gs,used,features,wordcounts,used_families in states:
                    if time.monotonic()>deadline:
                        diagnostics['search_budget_exhausted']=True;break
                    for opt in pair_options:
                        option_score,g,terms,feat,increment,family,oc=opt
                        if family in used_families:continue
                        if features&feat:continue
                        if any(fragment_collision(x,previous) for x in terms for previous in used):continue
                        if any(wordcounts[k]+oc[k]>limit for k,limit in limits.items()):
                            diagnostics['semantic_rejections']+=1
                            continue
                        new_size=size+increment
                        if new_size>TITLE_MAX:continue
                        ng=gs+[g];nu=used+list(terms);nf=features|feat
                        nc={k:wordcounts[k]+oc[k] for k in limits}
                        new_families=used_families|{family}
                        diagnostics['max_reached_length']=max(diagnostics['max_reached_length'],new_size)
                        if new_size>=TITLE_MIN:
                            # User contract: words are separated by spaces only.
                            # Never use punctuation as a character-count rescue.
                            separators=(' ',)
                            for separator in separators:
                                title,issues=compose(pair,ng,bank,evidence,tail_separator=separator)
                                if issues:continue
                                if candidate_check:
                                    rejected=candidate_check(title,pair,ng) or []
                                    if rejected:
                                        for problem in rejected:
                                            d=diagnostics['independent_rejections'];d[problem]=d.get(problem,0)+1
                                        continue
                                quality=(pair_quality(pair,evidence)['score']*3+
                                    score+option_score + priority*210 +
                                    len(nf)*9-abs(188-len(title))*.6-
                                    (0.2 if separator==', ' else 0))
                                candidates.append({'title':title,'groups':ng,'pair':pair,
                                                   'original_pair':source_pair,'priority_tier':priority,
                                                   'tail_separator':separator,'score':quality})
                        else:
                            follow.append((new_size,score+option_score,ng,nu,nf,nc,new_families))
                            if partial is None or new_size>len(partial['title']):
                                partial={'title':' '.join(nu),'groups':ng,'pair':pair,
                                         'diagnostic':'当前已搜索的组合未达到统一长度；尚未证明无解'}
                # Beam explicitly diversifies by character length, unique core
                # family, and observed-feature coverage. It cannot pick the
                # first template just because it completed 180 characters.
                bucket={}
                for state in follow:
                    signature=(state[0],tuple(sorted(normalized(t) for t in state[3])),tuple(sorted(state[6])))
                    if signature not in bucket or bucket[signature][1]<state[1]:bucket[signature]=state
                states=sorted(bucket.values(),key=lambda st:(-st[1],abs(TITLE_MIN-st[0]),-st[0]))[:beam]
                if not states:break
    # No bounded search can prove the shortage exception.
    diagnostics['search_budget_exhausted'] |= diagnostics['pairs_started']<len(pairs)
    diagnostics['valid_candidates']=len(candidates)
    diagnostics['distinct_pairs_explored']=len(examined)
    if candidates:
        candidates.sort(key=lambda r:-r['score'])
        # No first-valid exit; sampling only among distinct, source-backed,
        # high-quality complete titles in the *best available* evidence tier.
        best_tier=max(r['priority_tier'] for r in candidates)
        elite=[c for c in candidates if c['priority_tier']==best_tier]
        best=elite[0]['score']
        suitable=[c for c in elite if c['score']>=best-22]
        unique=[];seen_titles=set()
        for c in suitable:
            n=normalized(c['title'])
            if n not in seen_titles:
                seen_titles.add(n);unique.append(c)
        picked=rng.choice(unique[:min(len(unique),25)])
        diagnostics['randomised_valid_choice_pool']=min(len(unique),25)
        diagnostics['chosen_priority_tier']=picked['priority_tier']
        return {'candidate':picked,'partial':partial,'diagnostics':diagnostics}
    diagnostics['reason']=('bounded standard search found no verified 180-195-char title; '
                           'do not solve by reusing Women/Pyjamas/Loungewear')
    diagnostics['shortage']=_shortest_missing_note(pairs[0]['phrases'] if isinstance(pairs[0],dict) else pairs[0],bank,evidence)
    return {'candidate':None,'partial':partial,'diagnostics':diagnostics}
