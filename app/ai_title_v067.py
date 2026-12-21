"""v0.6.7 - evidence-guided writing, bank-only core keywords, flexible cadence.

Unlike v0.6.6, NEVER abort simply because two unique core words do not remain.
When the seller's attributes do not suffice, request source-anchored CUSTOM
ATTRIBUTE rewrites, but NEVER create core product keywords. Only accept a
complete, verified 180..195-char title for normal review/export.
"""
from __future__ import annotations
import re
from .ai_title_v065 import TitleDraftError, _flatten_facts
from .copywriter import (collect_evidence, select_terms, _json_call, _quality_review,
                         _extend_attributes_from_evidence_v064)
from .llm import AIError
from .title_v063 import banks_by_role, get_core_pool
from .title_v067 import (COPY_MODE_V067, phrase, as_groups, canonical,
                          validate_structure, support_bank_attributes, plan_title)
from .longtitle import tidy, merge, validate_long_title, TITLE_MIN, TITLE_MAX
from .locales import roots
from .keywords import normalized
from .stage_cache import load as cache_load, save as cache_save
from .custom_attributes import approve_custom_attributes, evidence_anchors
from .copywriter import _prompt_custom_attributes_v064

WRITER_RULE_VERSION='v067_trustworthy_custom_attributes_flexible_core'


def _front(selection,locale='en_GB',evidence=None):
    """Keep both longtails intact; show verified, non-repeated hero detail if it fits."""
    terms=[tidy(x.get('phrase','')) for x in selection.get('title_longtails',[])]
    if len(terms)!=2 or not all(terms):return ''
    front=' '.join(terms)
    if len(front)>75:return ''
    hero=tidy(selection.get('hero_feature',''))
    if not hero or not evidence:return front
    observations=list((evidence.get('verified_visual_observations') or {}).values())
    observations+=list((evidence.get('documented_attributes') or {}).values())
    observed_roots=set()
    for item in observations:
        if isinstance(item,(str,int,float)):
            observed_roots.update(roots(str(item),locale))
        elif isinstance(item,list):
            for part in item:observed_roots.update(roots(str(part),locale))
    if not roots(hero,locale).issubset(observed_roots):
        return front
    used=roots(front,locale)
    words=hero.split()
    # Remove an already used product-root phrase (e.g. Half-zip when Zip is
    # in a longtail), NOT the remaining evidence-backed stand collar detail.
    available=[]
    for w in words:
        r=roots(w,locale)
        if r & used:continue
        if len(front)+1+len(' '.join(available+[w]))>75:break
        available.append(w);used.update(r)
    while available and not roots(available[-1],locale):
        available.pop()
    return front+(' '+' '.join(available) if available else '')


def _same_category_nouns_only(a,b,locale):
    """Two longtails may share a generic noun but should not echo features."""
    from .title_rescue import CATEGORY_NOUNS
    overlap=roots(a,locale)&roots(b,locale)
    return not overlap or overlap<=CATEGORY_NOUNS.get(locale,set())


def _writer_prompt(cfg,evidence,selection,attributes,cores,feedback='',previous=None,golden=None):
    system='''You write highly specific, natural Amazon product titles.
The user expects ONE 180-195 CHARACTER title in en_GB/en_US/de_DE (not two
separate title/bullet fields). Write the most valuable two precise LONGTAILS
FIRST so they fit entirely within the first 75 characters. Prioritise the
hero visual feature in the opening where it honestly fits.

Then write SOURCE-CONTROLLED ATTRIBUTE and CORE groups. Ideal rhythm is
[ATTRIBUTE ATTRIBUTE CORE] [ATTRIBUTE ATTRIBUTE CORE]... ONLY if there are
enough DISTINCT RELEVANT CORE words. If there is only one usable core word,
do not repeat it. Use ONE LONG GROUP with many varied, verified ATTRIBUTES,
ending once on that bank CORE word. Never repeat Top Top Top. A group contains
an `attributes` JSON ARRAY and one `keyword` (the ending CORE noun).
The group may contain 2-18 evidence-supported attribute phrases (prefer
2 per group when enough different core nouns, otherwise more attributes).

CORE WORDS: only exact entries from ALLOWED_CORE_WORDS (词根属性 / 关键词 A列).
NEVER invent a CORE word or promote a traffic/search/longtail term to CORE.
ATTRIBUTES: prefer exact ALLOWED_ATTRIBUTES. When they cannot describe the
product or cannot supply enough true information, ask for short custom
attribute PHRASES derived from VERIFIED_EVIDENCE. Custom phrases must come
from approved evidence; do not guess cotton, fleece, fabric composition,
waterproof claims, specific necklines or functions. Only the app can approve
such phrases. Any unapproved attribute will be rejected.
Do NOT repeat meaningful feature roots between front/back or among attribute
phrases. Do NOT repeat any whole CORE word. An unavoidable generic product
noun (e.g. Top) may appear ONCE as the FINAL core even if in a longtail;
this is a documented review exception, not permission to repeat features.
NEVER use another garment category just to reach length.
NO commas, semicolons or filler punctuation: one space between phrases.
Your output must end in a complete allowed CORE word. Write title so combined
text is ideally 187-190 characters, never >195. Count ALL spaces and characters.
Do not sacrifice meaning for length. If impossible, provide the closest REAL
draft, not a fake fully compliant title. The local code will correct length
when possible and stop invalid results from being exported.

Return JSON exactly:
{"mobile_title":"both full longtails then optional verified hero phrase",
 "extension_groups":[{"attributes":["approved or proposed attribute phrase", "..."],
                      "keyword":"exact CORE word"}], "uncertainties":[]}.
Every attribute and keyword in the title must appear in these slots. No prose.'''
    return _json_call(cfg,system,{
        'locale':evidence.get('locale','en_GB'),
        'VERIFIED_EVIDENCE':_flatten_facts(evidence),
        'intro_longtails':[x.get('phrase','') for x in selection.get('title_longtails',[])],
        'hero_feature_hint':selection.get('hero_feature',''),
        'ALLOWED_ATTRIBUTES':[x['phrase'] for x in attributes],
        'ALLOWED_CORE_WORDS':[x['phrase'] for x in cores],
        'seller_approved_examples':[x.get('title','') for x in (golden or [])[:2]],
        'ideal_total_chars':187,'min_total_chars':180,'max_total_chars':195,
        'previous_issues':feedback,'previous_candidate':previous
    },max_tokens=2100,stage='v0.6.7 证据属性与核心词标题写作')


def _from_groups(groups, selection, product, evidence, attrs, cores, existing=None):
    locale=evidence.get('locale','en_GB')
    front=_front(selection,locale,evidence)
    if not front:return None
    groups=as_groups(groups)
    extension=canonical(groups)
    title=merge(front,extension)
    assigned={
        **selection,'copy_mode':COPY_MODE_V067,'writer_rule_version':WRITER_RULE_VERSION,
        'mobile_title':front,'extension':extension,'extension_groups':groups,
        'allowed_attributes':attrs,'allowed_keywords':cores,'source_core_words':cores,
        'custom_attributes':[x for x in attrs if x.get('custom')],
        'attribute_policy':'属性优先词库；无适用属性时只允许可核实证据自拟；核心商品词严禁自拟',
        'category_word_roles':'词根属性关键词=A列核心词；属性列=属性；热搜/流量/长尾=开头长尾',
        'evidence':evidence,'family_skus':product.get('member_skus',[product['sku']]),
        'uncertainties':list(dict.fromkeys(selection.get('uncertainties') or [])),
    }
    issues=validate_long_title(product,title,assigned,existing or [],front,extension)
    return {'title':title,'assigned':assigned,'issues':issues,'front':front,'back':extension}


def _score(candidate):
    if candidate is None:return (1000,1000)
    hard=sum(str(x).startswith('错误：') for x in candidate['issues'])
    return hard,abs(len(candidate['title'])-187)


def _relevant_cores(rows, product, evidence):
    """Never use a raincoat/vest noun for a verified sweatshirt style."""
    selected=get_core_pool(rows,product,evidence)
    cat=str(product.get('category','')).casefold()
    if not any(x in cat for x in ('卫衣','sweatshirt','hoodie')):
        return selected
    common={'sweatshirt','sweatshirts','pullover','top','tops','hoodie','hoodies'}
    facts=str(evidence.get('verified_visual_observations') or {}).casefold()
    if 'hood' not in facts and '帽' not in facts:
        common-= {'hoodie','hoodies'}
    return [r for r in selected if normalized(r.get('phrase','')) in common]


def _make_evidence_attributes(cfg,evidence,bank_attrs,cores,selection,store):
    locale=evidence.get('locale','en_GB')
    attrs=support_bank_attributes(bank_attrs,evidence,locale)
    test=plan_title(_front(selection,locale,evidence),attrs,cores,locale)
    if test is not None:
        return attrs,[]
    # Fresh v067 cache: old v064 "zero new attributes" entries must not
    # silently stop the user's new evidence-guided recovery policy.
    anchors=evidence_anchors(evidence)
    if not anchors:return attrs,[]
    cache_input={'sku':evidence.get('sku'), 'locale':locale,
                 'anchors':anchors,'bank':[x['phrase'] for x in attrs],
                 'model':cfg.model,'base':cfg.base_url,
                 'rule_version':'v067_custom_when_bank_insufficient'}
    proposals=cache_load(store,'custom_attributes',cache_input)
    if proposals is None:
        proposals=_prompt_custom_attributes_v064(cfg,evidence,attrs,
            '严格180–195字符，属性词库没有足够适合商品的表达。'
            '请从真实观察中拆解具体差异，尽可能多地提供不重复的属性短语，'
            '只使用明确证据，不得自拟关键词或成分。')
        cache_save(store,'custom_attributes',cache_input,proposals)
    additions=approve_custom_attributes(proposals,evidence,locale,attrs)
    return list(attrs)+additions,additions


def generate_listing_v067(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    if cfg.demo:
        raise AIError('正式标题需要实际 AI 模型，不能使用演示输出代替合格文案')
    evidence=collect_evidence(cfg,product,store)
    if not (evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('没有可信图片观察或商品属性，无法核实标题事实')
    banks=banks_by_role(keyword_rows)
    # Exact bank CORE words are the only ones that may end a title.
    cores=_relevant_cores(keyword_rows,product,evidence)
    if not cores:
        raise AIError('当前品类没有与商品相符的词库核心商品词（词根属性 A列）；不允许自拟关键词')
    if len(banks['longtails'])<2:
        raise AIError('当前品类词库没有足够的长尾候选')
    locale=evidence.get('locale','en_GB')
    existing=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    best=None;last_errors=[]
    for selection_attempt in range(2):
        feedback=last_errors[-1] if last_errors else ''
        selection=select_terms(cfg,product,keyword_rows,evidence,store,
                feedback=('v0.6.7 双长尾优先真实商品；后段允许一条核心商品词收尾。 '+feedback)[:900],
                relaxed_core_planning=True)
        front=_front(selection,locale,evidence)
        if not front:
            last_errors.append('双长尾超出前75字符或未选出两条精准长尾')
            continue
        phrases=[tidy(x.get('phrase','')) for x in selection.get('title_longtails',[])]
        if not _same_category_nouns_only(*phrases,locale):
            last_errors.append('两条长尾重复具体卖点，请改选互补搜索词')
            continue
        attrs,custom=_make_evidence_attributes(cfg,evidence,banks['attribute'],cores,selection,store)
        # Generating with only source-backed attributes; do not copy the ERP title.
        candidate_plan=plan_title(front,attrs,cores,locale)
        prompt_feedback='本地组装可行' if candidate_plan else (
            '词库真实属性及可核实自拟属性仍可能不足；请用实际商品特点完成最佳草稿，不得重复核心词或编造属性。')
        previous=None
        for attempt in range(2):
            try:
                response=_writer_prompt(cfg,evidence,selection,attrs,cores,
                                (prompt_feedback+' '+(last_errors[-1] if last_errors else ''))[:1000],previous,golden)
            except AIError as err:
                last_errors.append(str(err));continue
            if not isinstance(response,dict):
                last_errors.append('模型未返回 JSON 对象');continue
            groups=as_groups(response.get('extension_groups',[]))
            draft=_from_groups(groups,selection,product,evidence,attrs,cores,existing)
            # Model phrase selection is preferred, but deterministic code can
            # calculate exact legal length using the same approved source pool.
            legal_plan=plan_title(front,attrs,cores,locale,groups_hint=groups)
            if legal_plan:
                fixed=_from_groups(legal_plan['extension_groups'],selection,product,evidence,attrs,cores,existing)
                if fixed is not None and (_score(draft) > _score(fixed)):
                    draft=fixed
                    draft['assigned']['local_length_planning']='只组合有证据属性和词库核心词'
            if draft is None:
                last_errors.append('模型返回的前段或扩展槽位无效');continue
            if best is None or _score(draft)<_score(best):best=draft
            hard=[x for x in draft['issues'] if x.startswith('错误：')]
            if not hard:
                try:
                    semantic=_quality_review(cfg,evidence,selection,{
                        'title':draft['title'],'mobile_title':draft['front']})
                except AIError as err:
                    last_errors.append('语义审查失败：'+str(err));continue
                draft['assigned']['semantic_review']=semantic
                if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
                    return draft['title'],'',draft['assigned'],draft['issues']
                last_errors.append('语义审核没有通过：'+str((semantic.get('problems') or [])[:3]))
            else:
                last_errors.append('；'.join(hard[:4]))
            previous={'mobile_title':front,'extension_groups':groups}
            prompt_feedback='必须修正真实长度、词根或槽位来源；没有匹配事实的属性不得补入。'
    if best:
        best['issues']=list(dict.fromkeys(best['issues']+[
            '错误：生成结果未通过完整硬规则或语义审查，禁止自动确认和导出。']+
            ['提醒：'+x for x in last_errors[-2:]]))
        raise TitleDraftError('已经保存真实 AI 草稿供核查；尚未符合全部规则',best)
    raise AIError('AI 没有产生可检查的标题草稿；'+ ('；'.join(last_errors[-2:]) if last_errors else '请检查词库和图片属性'))
