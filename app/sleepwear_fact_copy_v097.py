"""v0.9.7: verified-image-fact copy rescue for UK pyjamas.

This is deliberately NOT another pass over generic Pyjamas/Pjs/Loungewear
synonyms. It renders independently observed construction details into coherent,
traceable English clauses. The older full source-backed two-attribute/core
composer remains the first choice; this path is used when the strict cycle has
no compliant solution because only near-synonym cores remain.
"""
from __future__ import annotations
from itertools import product
import re
from .title_global_v093 import TITLE_MIN, TITLE_MAX, length_issues
from .sleepwear_semantics_v096 import two_piece_verified, title_repetition_issues
from .product_theme_v098 import theme_signal, themes_in, theme_words

BANNED_COPY = re.compile(r'(?i)\b(?:cotton|silk|satin|wool|polyester|bamboo|flannel|modal|cashmere|organic|'
    r'plus[ -]?size|maternity|nursing|thermal|warm|winter|summer|soft|comfortable|cosy|cozy|'
    r'breathable|luxury|premium|gift|gifts|family|matching\s+family|\d\s*pack)\b')

def value(visual, key):
    entry=(visual or {}).get(key) or {}
    return str(entry.get('value','')).casefold() if isinstance(entry,dict) else ''

def observed(visual,key,words):
    s=value(visual,key)
    return bool(s) and any(w in s for w in words)

def has_holiday(visual):
    from .holiday_theme_v095 import holiday_signal
    return 'christmas' in set(holiday_signal(visual).get('verified') or [])

def _segment(group, phrase, fields):
    return {'group':group, 'text':phrase, 'fields':list(fields)}

def _options(visual, colour_scope='representative_only'):
    """All phrasing is gated by high-confidence recognized *values*.

    Each field is a mutually exclusive group: it can be expressed once. This
    keeps attributes factual and prevents splitting one observation into
    repetitive SEO filler. Segment text carries field-level provenance.
    """
    options={}
    two=two_piece_verified(visual)
    holiday=has_holiday(visual)
    long=observed(visual,'sleeves',('long',))
    zipfront=observed(visual,'closure',('zip',))
    button=observed(visual,'closure',('button',))
    stand=observed(visual,'neckline',('stand','mandarin','high neck','zip-up high'))
    notched=observed(visual,'neckline',('notched','collared v','notch','lapel'))
    collared=observed(visual,'neckline',('collar','lapel'))
    vneck=observed(visual,'neckline',('v neck','v-neck','collared v'))
    roundneck=observed(visual,'neckline',('round','crew'))
    piped_cuffs=observed(visual,'sleeves',('piping','piped','contrast trim'))
    plain_hem=observed(visual,'bottom_cuffs',('plain hem','no cuff','uncuffed'))
    piped_hem=observed(visual,'bottom_cuffs',('piping','piped','contrast trim'))
    wide=observed(visual,'bottoms',('wide',))
    full=observed(visual,'bottoms',('long','full','ankle','floor'))
    pocket=observed(visual,'pockets',('side pocket','pockets','pocket')) and not observed(visual,'pockets',('none','no pocket','not visible','unclear'))
    sidepocket=observed(visual,'pockets',('side',))
    striped=observed(visual,'pattern',('stripe','striped'))
    side_stripes=observed(visual,'pattern',('side stripe','side stripes','side seam stripe'))
    ribbed=observed(visual,'pattern',('ribbed','rib'))
    motif=' '.join(value(visual,k) for k in ('motif','pattern'))
    tree='christmas tree' in motif or ('tree' in motif and holiday)
    bow='bow' in motif
    red_bow=bow and ('red' in motif or 'red' in value(visual,'colour'))
    fit=observed(visual,'fit',('relaxed','loose'))

    top=[]
    if long and zipfront and stand:
        top += [_segment('top','Long Sleeve Zip Front Top with Stand Collar',('sleeves','closure','neckline')),
                _segment('top','Long Sleeve Zip Front Top with High Neck',('sleeves','closure','neckline'))]
    if long and button and notched:
        top += [_segment('top','Long Sleeve Button Front Top with Notched Collar',('sleeves','closure','neckline'))]
    if long and button and collared:
        top += [_segment('top','Long Sleeve Button Front Collared Top',('sleeves','closure','neckline'))]
    if long and button and roundneck:
        top += [_segment('top','Long Sleeve Button Front Top with Round Neckline',('sleeves','closure','neckline')),
                _segment('top','Long Sleeve Button Placket Top with Round Neck',('sleeves','closure','neckline'))]
    if long and button and notched and piped_cuffs:
        top += [_segment('top','Long Sleeve Button Front Top with Notched Collar and Piped Cuffs',('sleeves','closure','neckline'))]
    if long and zipfront:
        top += [_segment('top','Long Sleeve Zip Front Top',('sleeves','closure'))]
    if long and button:
        top += [_segment('top','Long Sleeve Button Front Top',('sleeves','closure'))]
    if long:
        top += [_segment('top','Long Sleeve Top',('sleeves',))]
    if stand and not zipfront:
        top += [_segment('top','Stand Collar Neckline',('neckline',))]
    if vneck and not button:
        top += [_segment('top','V Neck Top',('neckline',))]
    options['top']=top

    bottoms=[]
    if two and wide and pocket and sidepocket:
        bottoms += [_segment('bottoms','Matching Wide Leg Trousers with Side Pockets',('piece_count','bottoms','pockets'))]
        if full:bottoms += [_segment('bottoms','Matching Full Length Wide Leg Trousers with Side Pockets',('piece_count','bottoms','pockets'))]
    if two and wide and full:
        bottoms += [_segment('bottoms','Matching Full Length Wide Leg Trousers',('piece_count','bottoms'))]
    if two and wide:
        bottoms += [_segment('bottoms','Matching Wide Leg Trousers',('piece_count','bottoms'))]
    if wide and pocket and sidepocket:
        bottoms += [_segment('bottoms','Wide Leg Trousers with Side Pockets',('bottoms','pockets'))]
    if wide and full:
        bottoms += [_segment('bottoms','Full Length Wide Leg Trousers',('bottoms',))]
    if two and full and not wide:
        bottoms += [_segment('bottoms','Matching Full Length Trousers',('bottoms',)),
                    _segment('bottoms','Coordinated Full Length Trousers',('bottoms',))]
    if two and full and plain_hem and not wide:
        bottoms += [_segment('bottoms','Matching Full Length Trousers with Plain Uncuffed Hems',('bottoms','bottom_cuffs'))]
    if full:
        bottoms += [_segment('bottoms','Full Length Trousers',('bottoms',))]
    options['bottoms']=bottoms

    design=[]
    if holiday and tree and bow:
        if red_bow:design.append(_segment('design','All Over Christmas Tree and Red Bow Print',('theme','motif','pattern','colour')))
        design.append(_segment('design','Christmas Tree and Bow Print',('theme','motif','pattern')))
    elif holiday and tree:
        design += [_segment('design','All Over Christmas Tree Print',('theme','motif','pattern'))]
    if striped and ribbed:
        if side_stripes:design += [_segment('design','Ribbed Stripe Texture and Contrast Side Stripes',('pattern',)),
                   _segment('design','Ribbed Stripes with Contrast Side Detailing',('pattern',))]
        else:design += [_segment('design','Ribbed Stripes Across the Fabric',('pattern',))]
    elif striped:
        if side_stripes:design += [_segment('design','Contrast Side Stripe Detailing',('pattern',))]
        design += [_segment('design','Striped Pattern',('pattern',))]
    # Broader fashion/theme matching: independently verified sports motifs,
    # celebrations, and printed national flags. Do not claim country of origin.
    themes=set(theme_signal(visual).get('verified') or [])
    graphic=' '.join(value(visual,k) for k in ('theme','motif','pattern','print','sport','sports','flag','graphic'))
    if any(word in graphic for word in ('football','soccer','basketball','tennis','rugby','cricket')):
        for theme in sorted(themes):
            if theme.startswith('sport:'):
                design.append(_segment('design',theme_words(theme)+' Graphic Print',('theme','motif')))
    if 'flag:' in ','.join(themes):
        for theme in sorted(themes):
            if theme.startswith('flag:'):
                design.append(_segment('design',theme_words(theme)+' Flag Pattern',('theme','motif')))
    # Task 54: a high-confidence flower/script print is not an empty design!
    # Generic 'floral', original title, and text printed on fabric are different
    # kinds of evidence. Literal Bonne Nuit is allowed only when explicitly
    # observed in a high-confidence image field, not just the seller title.
    pattern_value=' '.join(value(visual,k) for k in ('pattern','motif','theme'))
    floral=any(x in pattern_value for x in ('floral','flower'))
    script=any(x in pattern_value for x in ('script','letter','text','writing','typography'))
    named_script='bonne nuit' in pattern_value and script
    small_flowers=floral and 'small' in pattern_value
    if floral and named_script:
        design += [_segment('design','Floral Motifs with Bonne Nuit Script Print',('pattern','motif','theme')),
                   _segment('design','Flower Print with Bonne Nuit Lettering',('pattern','motif','theme')),
                   _segment('design','Bonne Nuit Script Text with Floral Motifs',('pattern','motif','theme'))]
    if floral and script:
        design += [_segment('design','Floral Print with Decorative Script Lettering',('pattern','motif')),
                   _segment('design','Floral Motifs and Script Text Print',('pattern','motif'))]
    if small_flowers:
        design += [_segment('design','Small Flower Motif Print',('pattern','motif')),
                   _segment('design','Small Floral Motif Pattern',('pattern','motif'))]
    elif floral:
        design += [_segment('design','Floral Print Pattern',('pattern',))]
    options['design']=list({x['text']:x for x in design}.values())[:7]

    # A chest pocket and a piped hem are independent photographed features.
    # They cannot be replaced with a generic 'Comfortable' or another product
    # synonym merely to fill the 180-195-character hard range.
    pocket_value=value(visual,'pockets')
    pockets=[]
    if pocket and 'chest' in pocket_value:
        pockets += [_segment('pocket','Chest Pocket Detail on the Top',('pockets',)),
                    _segment('pocket','Single Chest Pocket',('pockets',))] if 'one' in pocket_value or 'single' in pocket_value else [
                    _segment('pocket','Chest Pocket Detail',('pockets',))]
    if pocket and 'front' in pocket_value:
        if 'two' in pocket_value and 'patch' in pocket_value:
            pockets += [_segment('pocket','Two Front Patch Pockets',('pockets',)),
                        _segment('pocket','Pair of Front Patch Pockets',('pockets',))]
        else:
            pockets += [_segment('pocket','Front Pocket Details',('pockets',))]
    options['pocket']=pockets
    finishing=[]
    if piped_hem:
        finishing += [_segment('finish','Contrast Piped Trouser Hems',('bottom_cuffs',)),
                      _segment('finish','Contrast Piping at Trouser Hems',('bottom_cuffs',))]
    elif plain_hem:
        finishing += [_segment('finish','Plain Uncuffed Trouser Hems',('bottom_cuffs',)),
                      _segment('finish','Plain Hem Finish on Trousers',('bottom_cuffs',))]
    options['finish']=finishing
    options['fit']=[_segment('fit','Relaxed Fit',('fit',)),
                    _segment('fit','Loose Relaxed Silhouette',('fit',))] if fit else []
    colour=value(visual,'colour')
    colours=[]
    if colour_scope!='unverified':
        if 'cream' in colour and 'black' in colour:
            colours.append(_segment('colour','Cream Tone with Black Accents',('colour',)))
        if ('green' in colour or 'mint' in colour) and 'red' in colour:
            colours.append(_segment('colour','Green with Red Motif Accents',('colour',)))
    options['colour']=colours
    # Do not fill 180 characters by adding another slogan, category synonym,
    # speculative material, temperature claim, or unrelated occasion.
    return options


def _opening(visual, core_sources):
    """Use an exact source-backed core phrase; never synthesize a synonym."""
    from .sleepwear_semantics_v096 import category_family, is_two_piece_term
    candidates=[];seen=set()
    for row in core_sources or []:
        if not isinstance(row,dict) or row.get('role')!='core':continue
        phrase=' '.join(str(row.get('phrase') or '').split())
        if not phrase or phrase.casefold() in seen:continue
        family=category_family(phrase)
        if family not in ('pyjamas','loungewear','nightwear'):continue
        if is_two_piece_term(phrase) and not two_piece_verified(visual):continue
        seen.add(phrase.casefold())
        candidates.append(phrase)
    return sorted(candidates,key=lambda x:(-len(x),x.casefold()))


def _assemble(tails,segments,opening,lead_separator=' '):
    """Two source-backed longtails first, evidence attributes, final source core."""
    parts=[str(x.get('phrase') if isinstance(x,dict) else x).strip() for x in (tails or [])]
    parts += [str(x.get('text') or '').strip() for x in (segments or [])]
    if opening:parts.append(str(opening).strip())
    return ' '.join(x for x in parts if x)


_REUSE_STOPWORDS={'women','womens','ladies','pyjama','pyjamas','pajama','pajamas','pjs',
    'sleepwear','nightwear','loungewear','lounge','set','sets','two','piece','top','tops',
    'trouser','trousers','pant','pants','bottom','bottoms','wear','for','and','with',
    'the','a','of','print','printed','style','design','detail','matching'}


def _distinctive_roots(phrase):
    return set(re.findall(r'[a-z0-9]+',str(phrase or '').casefold()))-_REUSE_STOPWORDS


def _has_reused_roots(tails,segments,opening):
    """Reject a factual fallback that repeats a distinctive word/feature."""
    seen=set()
    for tail in tails or []:
        phrase=tail.get('phrase') if isinstance(tail,dict) else tail
        roots=_distinctive_roots(phrase)
        if roots & seen:return True
        seen.update(roots)
    for segment in segments or []:
        roots=_distinctive_roots(segment.get('text',''))
        if roots & seen:return True
        seen.update(roots)
    core_roots=_distinctive_roots(opening)
    return bool(core_roots & seen)


def fact_title_issues(title, visual, colour_scope='representative_only'):
    """Cross-check a whole English candidate, not merely its character count."""
    from .sleepwear_v089 import (_phrase_suitable, BLOCKED_CATEGORY,
                                  MULTI_PERSON_RISK, violating_brands)
    title=' '.join(str(title or '').split())
    errs=[x for x in length_issues(title)]
    if re.search(r'[,;，；|.!?：:、]', title):
        errs.append('错误：标题只允许以空格连接，不得插入逗号、连字符或句子标点')
    errs.extend('错误：'+x for x in title_repetition_issues(title))
    if BANNED_COPY.search(title):errs.append('错误：使用了无法从图片直接证明的材质/舒适度/季节/营销描述')
    if BLOCKED_CATEGORY.search(title) or MULTI_PERSON_RISK.search(title):errs.append('错误：跨类或家庭组合描述')
    if violating_brands(title):errs.append('错误：品牌词需要核对')
    if not re.search(r'(?i)\b(?:pyjamas?|pajamas?|pjs|sleepwear|nightwear|loungewear|lounge\s*wear)\b',title):errs.append('错误：缺少睡衣或兼容家居服核心词')
    if colour_scope=='unverified' and re.search(r'(?i)\b(?:cream|green|red|black|white|mint|beige|blue|pink)\b',title):
        errs.append('错误：多颜色主体未完成颜色范围确认')
    if not _phrase_suitable(title,visual,{}):errs.append('错误：有词语缺少商品识图事实支持')
    # Additional spot-checks catch construction claims not covered by the old
    # static phrase gate (especially image descriptions with negated facts).
    guards=[(r'\bzip\b','closure',('zip',)),
            (r'\bbutton\b','closure',('button',)),
            (r'\bside pockets?\b','pockets',('side',)),
            (r'\bwide leg\b','bottoms',('wide',)),
            (r'\bstand collar|high neck\b','neckline',('stand','mandarin','high neck','zip-up high')),
            (r'\bnotched collar\b','neckline',('notch','collared v')),
            (r'\bchristmas tree\b','motif',('tree',)),
            (r'\bred bow\b','motif',('bow',)),
            (r'\bribbed\b','pattern',('rib','ribbed')),
            (r'\brelaxed fit\b','fit',('relaxed','loose')),
            (r'\bchest pocket\b','pockets',('chest',)),
            (r'\bfront patch pockets?\b','pockets',('front',)),
            (r'\b(?:piped|piping)\s+(?:trouser\s+)?hems?\b','bottom_cuffs',('piped','piping')),
            (r'\bpiped\s+cuffs\b','sleeves',('piped','piping'))]
    for pattern,key,hints in guards:
        if re.search(pattern,title,re.I) and not observed(visual,key,hints):
            errs.append(f'错误：{key} 所述具体特征未经识图确认')
    if re.search(r'(?i)\bbonne nuit\b',title) and not any(
          'bonne nuit' in value(visual,k) for k in ('pattern','motif','theme')):
        errs.append('错误：印花中的 Bonne Nuit 字样缺少独立识图证据')
    unmatched=themes_in(title)-set(theme_signal(visual).get('verified') or [])
    if unmatched:errs.append('错误：节日/运动/国旗主题没有主图证据：'+','.join(sorted(unmatched)))
    return list(dict.fromkeys(errs))


def validate_fact_plan(title,assigned):
    """Recheck the factual fallback against its exact tails, attributes and core."""
    from .sleepwear_v089 import _evidence
    from .sleepwear_semantics_v096 import category_family
    visual=_evidence(assigned.get('vision_facts'))
    plan=assigned.get('v097_fact_plan') or {}
    if not plan:return ['错误：缺少识图事实词槽记录']
    tails=plan.get('tails') or []
    if len(tails)!=2:return ['错误：识图补写必须保留两条来源长尾']
    snapshot=assigned.get('v095_bank_snapshot') or []
    source_rows={str(x.get('phrase','')).casefold():x for x in snapshot
                 if isinstance(x,dict) and x.get('role')=='longtail'}
    for tail in tails:
        phrase=str(tail.get('phrase') if isinstance(tail,dict) else tail)
        row=source_rows.get(phrase.casefold())
        if not row or not (row.get('sources') or row.get('source')):
            return ['错误：图片事实补写主长尾缺少原词库来源：'+phrase]
    allowed=_options(visual,assigned.get('variant_colour_scope','representative_only'))
    valid_openings=_opening(visual,assigned.get('v097_core_sources') or [])
    opening=plan.get('opening','')
    if opening not in valid_openings:return ['错误：末尾核心词不是当前睡衣词库中的原始核心词']
    segments=plan.get('segments') or []
    if len(segments)<2:return ['错误：图片事实补写至少需要两项独立属性形成循环']
    used_groups=set();used_fields=set()
    for seg in segments:
        group=seg.get('group')
        if group in used_groups:return ['错误：同一商品特征组重复占用']
        used_groups.add(group)
        segment_fields=set(seg.get('fields') or [])
        if segment_fields & used_fields:return ['错误：识图字段被多个属性片段重复占用']
        used_fields.update(segment_fields)
        if not any(seg==x for x in allowed.get(group,[])):
            return [f'错误：{group} 图片事实短语或来源不一致']
    standard_chars=len(_assemble(tails,segments[:2],opening))
    shortage=bool(plan.get('core_shortage_exception'))
    families={category_family(r.get('phrase')) for r in assigned.get('v097_core_sources') or []
              if r.get('role')=='core' and category_family(r.get('phrase')) in
              ('pyjamas','loungewear','nightwear')}
    if len(segments)>2 and (not shortage or standard_chars>=TITLE_MIN or len(families)>1):
        return ['错误：核心词不足例外未证明；必须先耗尽独立核心词，且标准循环仍不足180字符']
    if plan.get('standard_cycle_max_chars')!=standard_chars:
        return ['错误：核心词不足例外的标准循环字符数诊断不一致']
    if _has_reused_roots(tails,segments,opening):
        return ['错误：双长尾、图片属性与末尾核心词重复使用相同的有效词根']
    reconstructed=_assemble(tails,segments,opening,plan.get('lead_separator',' '))
    errors=[] if reconstructed==title else ['错误：标题文本与双长尾—属性—末尾核心词结构不一致']
    errors.extend(fact_title_issues(title,visual,assigned.get('variant_colour_scope','representative_only')))
    return list(dict.fromkeys(errors))


def compose_fact_title(visual,core_sources,colour_scope='representative_only',
                       candidate_pairs=None,tail_bank=None):
    """Evaluate the complete ranked tail-pair pool for factual fallback titles."""
    from .title_rules_v095 import verify_pair, pair_quality
    from .sleepwear_semantics_v096 import category_family
    openings=_opening(visual,core_sources)
    opts=_options(visual,colour_scope)
    if not openings:return {'candidate':None,'reason':'无可直接引用的睡衣核心词库原词'}
    if not opts.get('top') or not opts.get('bottoms'):
        return {'candidate':None,'reason':'当前睡衣分支需要可确认的上衣与裤装组合特征'}
    evidence={'product_type':'UK女士睡衣',
        'verified_visual_observations':{
            k:(v.get('value','') if isinstance(v,dict) else v) for k,v in (visual or {}).items()},
        'documented_attributes':{},'locale':'en_GB'}
    pair_records=[]
    for candidate in candidate_pairs or []:
        if isinstance(candidate,dict):
            pair=list(candidate.get('phrases') or [])
            score=float(candidate.get('score',0) or 0)
            priority=int(candidate.get('priority_tier',0) or 0)
        else:
            pair=list(candidate) if isinstance(candidate,(list,tuple)) else []
            score=0.0;priority=0
        if len(pair)!=2 or not all(str(x).strip() for x in pair):continue
        pair=[str(x).strip() for x in pair]
        if pair[0].casefold()==pair[1].casefold():continue
        if tail_bank is None or verify_pair(pair,evidence,tail_bank):continue
        source_by_phrase={str(x.get('phrase','')).casefold():x for x in tail_bank
                          if isinstance(x,dict) and x.get('role')=='longtail'}
        source_rows=[source_by_phrase.get(x.casefold()) for x in pair]
        if not all(source_rows):continue
        pair_records.append({'phrases':pair,'score':score,'priority':priority,
                             'source_rows':source_rows})
    pair_records.sort(key=lambda x:(-x['priority'],-x['score'],
                                   -len(' '.join(x['phrases']))))
    if not pair_records:return {'candidate':None,'reason':'没有两条可核实、互不重复的主长尾候选'}

    categories=('top','bottoms','design','pocket','finish','fit','colour')
    choices=[opts[k] if k in ('top','bottoms') else [None,*opts[k]] for k in categories]
    core_families={category_family(r.get('phrase')) for r in core_sources or []
                   if r.get('role')=='core' and category_family(r.get('phrase')) in
                   ('pyjamas','loungewear','nightwear')}
    shortage_proven=len(core_families)<=1
    candidates=[];tried=0;pair_count=0
    for pair_record in pair_records:
        pair=pair_record['phrases'];pair_count+=1
        for opening in openings:
            for combo in product(*choices):
                segments=[x for x in combo if x]
                if len(segments)<2:continue
                used_fields=[field for seg in segments for field in seg['fields']]
                if len(used_fields)!=len(set(used_fields)):continue
                if _has_reused_roots(pair_record['source_rows'],segments,opening):continue
                standard_chars=len(_assemble(pair_record['source_rows'],segments[:2],opening))
                if len(segments)>2 and (not shortage_proven or standard_chars>=TITLE_MIN):continue
                title=_assemble(pair_record['source_rows'],segments,opening)
                tried+=1
                if not TITLE_MIN<=len(title)<=TITLE_MAX:continue
                issues=fact_title_issues(title,visual,colour_scope)
                if issues:continue
                category_count=len(segments)
                length_quality=10-abs(len(title)-187)*.25
                distinctive_bonus=(43 if any(x['group']=='design' for x in segments) and opts['design'] else 0)
                distinctive_bonus+=(9 if any(x['group']=='pocket' for x in segments) and opts['pocket'] else 0)
                visual_quality=(distinctive_bonus+category_count*8+
                    len({k for x in segments for k in x['fields']})*12+length_quality+
                    pair_record['score']*.35+pair_record['priority']*120)
                core_source=next((r for r in core_sources or []
                    if r.get('role')=='core' and
                    ' '.join(str(r.get('phrase') or '').split()).casefold()==opening.casefold()),None)
                if not core_source:continue
                plan_segments=[]
                for seg in segments:
                    item=dict(seg)
                    item['source']=['image_evidence:'+str(k) for k in seg.get('fields',[])]
                    plan_segments.append(item)
                plan={'tails':pair_record['source_rows'],'opening':opening,
                    'core_source':core_source,'segments':plan_segments,
                    'lead_separator':' ','core_shortage_exception':len(segments)>2,
                    'available_distinct_cores':len(core_families),
                    'standard_cycle_max_chars':standard_chars,
                    'selected_pair_score':pair_record['score'],
                    'selected_pair_priority':pair_record['priority']}
                candidates.append({'title':title,'score':visual_quality,'plan':plan,
                    'audited_fields':sorted({k for x in segments for k in x['fields']})})
    candidates.sort(key=lambda x:(-x['score'],abs(len(x['title'])-187),x['title']))
    best=candidates[0] if candidates else None
    return {'candidate':best,'shortlist':candidates[:20],'trials':tried,
            'pairs_compared':pair_count,'successful_options':len(candidates),
            'reason':None if best else '完整双长尾池已比较，但没有满足180–195字符和图片事实审核的标题',
            'selected_primary_tails':list(best['plan']['tails']) if best else []}


def choose_audited_copy(config,visual,shortlist,tail_hints=()):
    """One optional bounded AI editorial pass; cannot invent a new title.

    The software creates and fact-audits the candidates first. A model then
    selects the most natural *existing* one via an explicit prompt. The model's
    response is only an integer index; no unverified model-generated words
    are ever copied into the published title. On API error, local ranking wins.
    """
    if len(shortlist or []) < 2 or not getattr(config,'model','') or not getattr(config,'api_key',''):
        return None,'not requested'
    import json
    from .llm import chat, extract_json
    payload={
       'marketplace':'UK','wording':'British English','hard_characters':[TITLE_MIN,TITLE_MAX],
       'verified_photo_facts':{k:v.get('value','') for k,v in (visual or {}).items() if isinstance(v,dict)},
       'seo_longtail_references':list(tail_hints)[:4],
       'alternatives':[{'index':i,'title':c['title'],'characters':len(c['title']),
                         'supported_visual_fields':c['audited_fields']}
                       for i,c in enumerate(shortlist[:10])],
       'instruction':('Choose ONE already audited candidate that sounds most natural to UK shoppers, '
                      'with the most concrete garment detail, especially verified holiday, sporting, flag-print and two-piece facts. '
                      'Do not choose on length alone; all options already meet 180-195. '
                      'Do not invent, rewrite, paraphrase, add words, or repeat product names. '
                      'Respond JSON object {"selected_index": integer, "reason": string} only.')}
    try:
        response=chat(config,[{'role':'system','content':'You are a cautious UK product-title editor. Choose only an existing audited option. JSON object.'},
                              {'role':'user','content':json.dumps(payload,ensure_ascii=False)}],
                      model=config.model,max_tokens=220,json_mode=True)
        value=extract_json(response)
        index=value.get('selected_index')
        if isinstance(index,int) and not isinstance(index,bool) and 0 <= index < min(10,len(shortlist)):
            picked=shortlist[index]
            if not fact_title_issues(picked['title'],visual):
                return picked,'selected from fact-audited shortlist'
        return None,'invalid selection; local audited choice used'
    except Exception as exc:
        return None,'editor call unavailable; local audited choice used: '+type(exc).__name__


def photo_specificity_score(title,visual,colour_scope='representative_only'):
    """Compare *distinctive verified facts* across valid titles, not keyword count.

    This is for deciding whether a syntactically valid but overly generic
    double-tail template should be replaced by a better factual description.
    """
    t=str(title or '').casefold()
    signals=[
      ('piece_count',20, two_piece_verified(visual),bool(re.search(r'\b(?:two|2)[ -]?piece\b',t))),
      ('festival',23,has_holiday(visual),'christmas' in t),
      ('sports_print',22,any(k.startswith('sport:') for k in theme_signal(visual)['verified']),
       bool(any(k in themes_in(title) for k in theme_signal(visual)['verified'] if k.startswith('sport:')))),
      ('national_flag_print',22,any(k.startswith('flag:') for k in theme_signal(visual)['verified']),
       bool(any(k in themes_in(title) for k in theme_signal(visual)['verified'] if k.startswith('flag:')))),
      ('tree',15,observed(visual,'motif',('tree',)),'tree' in t),
      ('bow',10,observed(visual,'motif',('bow',)),'bow' in t),
      ('closure_zip',15,observed(visual,'closure',('zip',)),'zip' in t),
      ('closure_button',15,observed(visual,'closure',('button',)),'button' in t),
      ('neckline',10,observed(visual,'neckline',('collar','mandarin','neck')),
       any(w in t for w in ('collar','neck'))),
      ('sleeves',8,observed(visual,'sleeves',('long',)),'long sleeve' in t),
      ('wide_leg',12,observed(visual,'bottoms',('wide',)),'wide leg' in t),
      ('trousers',9,observed(visual,'bottoms',('trouser','pants')),
       any(w in t for w in ('trouser','pants'))),
      ('pockets',9,observed(visual,'pockets',('pocket',)) and
       not observed(visual,'pockets',('none','no pocket','unclear','not visible')),'pocket' in t),
      ('stripes',12,observed(visual,'pattern',('stripe',)),'strip' in t),
      ('floral',14,observed(visual,'pattern',('floral','flower')),bool(re.search(r'\b(?:flower|floral)\b',t))),
      ('script',12,observed(visual,'pattern',('script','text','letter')),bool(re.search(r'\b(?:script|lettering)\b',t))),
      ('piped_hem',11,observed(visual,'bottom_cuffs',('piping','piped')),'piping' in t or 'piped' in t),
      ('fit',7,observed(visual,'fit',('relaxed','loose')),
       any(w in t for w in ('relaxed','loose')))]
    matched=[name for name,weight,available,present in signals if available and present]
    score=sum(weight for name,weight,available,present in signals if available and present)
    if re.search(r'\b(?:pyjamas?|pjs?)\b',t) and any(
            re.search(r'\b'+term+r'\b',t) for term in ('nightwear','sleepwear','loungewear')):
        score-=15  # category thesaurus instead of independently observed detail
    return score,matched


def prefer_factual_copy(strict_title,fact_title,visual,colour_scope='representative_only'):
    """Do not let a generic template win merely because its length passes."""
    if not fact_title or fact_title_issues(fact_title,visual,colour_scope):return False,{}
    old_score,old_fields=photo_specificity_score(strict_title,visual,colour_scope)
    new_score,new_fields=photo_specificity_score(fact_title,visual,colour_scope)
    report={'strict_visual_score':old_score,'factual_visual_score':new_score,
            'strict_photo_features':old_fields,'factual_photo_features':new_fields,
            'improvement':new_score-old_score}
    # A large real improvement is required before overriding a compliant
    # 2-attribute/core cycle. Keep the original when equally informative.
    return new_score-old_score>=22 and len(new_fields)>=len(old_fields)+2,report
