"""v0.7.0: bank-only attributes / hero, naturalness-before-length, hard gates."""
from __future__ import annotations
import re
from .ai_title_v065 import TitleDraftError, _flatten_facts
from .copywriter import (collect_evidence, select_terms, _json_call, _quality_review,
                         _extend_attributes_from_evidence_v064)
from .llm import AIError, AIBalanceError, is_balance_error
from .title_v063 import banks_by_role, get_core_pool
from .title_v067 import (phrase, as_groups, canonical,
                          validate_structure, support_bank_attributes, plan_title)
from .title_v070 import (COPY_MODE_V070, VERSION, first_window,
                         normalize_groups, bounded_groups, validate_bank_title,
                         title_case_en, style_problems)
from .longtitle import tidy, merge, validate_long_title, TITLE_MIN, TITLE_MAX
from .locales import roots
from .keywords import normalized
from .stage_cache import load as cache_load, save as cache_save

WRITER_RULE_VERSION=VERSION


def _front(selection, locale='en_GB', evidence=None, attributes=None):
    """Two bank longtails + optional COMPLETE bank HERO phrase, never AI prose."""
    terms=[tidy(x.get('phrase','')) for x in selection.get('title_longtails',[])]
    if len(terms)!=2 or not all(terms):return ''
    front=' '.join(terms)
    if len(front)>75:return ''
    front=first_window(front,attributes or [],locale)
    return title_case_en(front) if locale.startswith('en') else front


def _same_category_nouns_only(a,b,locale):
    """Two longtails may share a generic noun but should not echo features."""
    from .title_rescue import CATEGORY_NOUNS
    overlap=roots(a,locale)&roots(b,locale)
    return not overlap or overlap<=CATEGORY_NOUNS.get(locale,set())


def _writer_prompt(cfg,evidence,selection,attributes,cores,feedback='',previous=None,golden=None):
    system="""You are a native British-English Amazon product TITLE writer,
not an image analyst. Choose, NEVER invent, complete source-bank phrases.

HARD LEXICAL CONTRACT:
1. FIRST WORDS: The app has already locked two EXACT, verified bank longtails
   in LOCKED_OPENING. Do not regenerate or edit them.
2. HERO: The app may add one COMPLETE verified BANK attribute to the opening.
   You MUST NOT compose a hero, add a fragment, shorten a phrase or describe
   what is visible. Only the app decides whether a bank hero fits.
3. ATTRIBUTES: In the JSON response every `attributes[]` string must be
   IDENTICAL to one item of APPROVED_BANK_ATTRS. Never write a new wording,
   synonym, hyphen change, observed detail or inferred function. The photos
   determine whether a bank phrase is true; they are NOT wording to copy.
4. CORE nouns: Each `keyword` string must be one entire term in
   ALLOWED_CORE_WORDS from 词根属性 A column ONLY. Never use traffic/hot terms as
   a core word. Do not use a word like Female as a garment noun.
5. Each phrase may appear in only one slot. NEVER reuse a core noun in two
   groups. Do not repeat distinct feature roots already in LOCKED_OPENING.
   One unavoidable garment category noun may overlap ONLY at the final core.
6. Write one continuous SELLABLE title, with spaces only, no punctuation or
   commas, consistent Title Case in UK English. The title must read like a
   genuine store listing, not a checklist of isolated modifiers. NEVER use
   'no visible pockets', 'short visible extent', '4 visible buttons',
   'topstitching along', 'jersey face', 'unverified', 'observed', 'inferred',
   'corduroy-like', incomplete dangling phrases, technical photo notes or
   repeated adjectives. Avoid four or more adjacent one-word attributes.
7. Target total length 187, permitted 180–195 INCLUDING spaces. You cannot
   solve length by repeating words or making up an attribute. Prefer
   attribute + attribute + distinct core when available. If relevant core
   nouns are scarce, use ONE final core after a compact, naturally sequenced
   span of different 2–6 verified bank attributes. The app will count it.
8. Do not fabricate fabric content, colour across variants, pocket type,
   closure type, garment weight, season, thermal properties or breathability.

Return only JSON {"extension_groups":[{"attributes":["EXACT bank attr",
"EXACT bank attr"], "keyword":"EXACT core noun"}],"uncertainties":[]}.
If the bank cannot support a convincing 180–195-character title, choose a
truthful small set of slots and add {"feasible":false,"reason":"..."};
never fake success or insert image notes just to reach 180 characters.
No custom attribute and no custom Hero Feature are EVER permitted."""
    return _json_call(cfg,system,{
        'locale':evidence.get('locale','en_GB'),
        'verified_product_evidence_NOT_wording_to_copy':_flatten_facts(evidence),
        'bank_longtails':[x.get('phrase','') for x in selection.get('title_longtails',[])],
        'APPROVED_BANK_ATTRS':[x['phrase'] for x in attributes],
        'ALLOWED_CORE_WORDS':[x['phrase'] for x in cores],
        'opening_has_been_locked_by_app':_front(selection,evidence.get('locale','en_GB'),evidence,attributes),
        'ideal_total_characters':187,'absolute_minimum':180,'absolute_maximum':195,
        'previous_issues_from_local_or_semantic_review':feedback,
        'previous_candidate':previous,
        'strict_no_custom_attribute_or_hero':True
    },max_tokens=2300,stage='v0.7.0 严格词库原标题写作')


def _from_groups(groups,selection,product,evidence,attrs,cores,existing=None,source_attrs=None):
    locale=evidence.get('locale','en_GB')
    front=_front(selection,locale,evidence,attrs)
    if not front:return None
    groups=bounded_groups(groups,front,locale)
    if not groups:return None
    extension=canonical(groups)
    title=merge(front,extension)
    if len(title)>195:return None
    assigned={
        **selection,'copy_mode':COPY_MODE_V070,'writer_rule_version':WRITER_RULE_VERSION,
        'hero_feature':next((p['phrase'] for p in attrs if
               title_case_en(p['phrase']) in front and p['phrase'].casefold() not in
               ' '.join(x['phrase'] for x in selection.get('title_longtails',[])).casefold()),''),
        'mobile_title':front,'extension':extension,'extension_groups':groups,
        'allowed_attributes':attrs,'allowed_keywords':cores,'source_core_words':cores,
        'bank_attribute_terms':source_attrs or attrs,
        'custom_attributes':[],
        'no_custom_hero_or_attributes':True,
        'attribute_policy':'仅使用当前品类词库属性原词；禁止自拟属性和自拟亮点；图像只用于适用性核实',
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
    """Never author a hero/attribute; select only evidence-supported bank rows."""
    return support_bank_attributes(bank_attrs,evidence,evidence.get('locale','en_GB')),[]


def _quality_review_v070(cfg,evidence,selection,draft):
    """Review as a UK customer-facing title, not as an image description."""
    response=_json_call(cfg,"""You are a native British English Amazon apparel
copy editor. Be STRICT, with no benefit of the doubt. Review the COMPLETE
single title as a CUSTOMER-FACING PRODUCT TITLE, NOT an image observation
log. Must be idiomatic, readable, distinctive, and search-relevant. Reject:
- unnatural piles of nouns/adjectives, token soup, bare SEO labels, empty
  marketing phrases, repetition or close synonyms;
- image analyst notes like 'short visible extent', 'smooth knit jersey face',
  'topstitching along raglan seams', descriptions of what is *visible*,
  indecisive wording, or unverified characteristics;
- a front 75-character preview ending on dangling 'With', 'Contrast', etc.;
- inconsistent English Title Case, inaccurate or unverifiable garment claims;
- words that sound like a sentence fragment rather than a UK shopping title.
Always return JSON:
{"pass":boolean,"problems":[short precise Chinese reasons],
 "unsupported_claims":[str],"confidence":integer 0..100}.
Mark pass=false if there is ANY material linguistic problem. The Python
validator handles counting/wordbank membership; you judge actual title quality.
""",{
        'locale':evidence.get('locale','en_GB'),
        'longtails':selection.get('title_longtails',[]),
        'image_evidence_only_for_factual_support':_flatten_facts(evidence),
        'title':draft.get('title',''), 'opening_before_keyword_cycle':draft.get('mobile_title','')
    },max_tokens=720,stage='v0.7.0 英式英语自然度严审')
    if not isinstance(response,dict) or response.get('pass') not in (True,False):
        raise AIError('英语审校未提供明确的通过/拒绝结论')
    return response


def generate_listing_v070(cfg,product,keyword_rows,existing=None,golden=None,store=None):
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
    for selection_attempt in range(3):
        feedback=last_errors[-1] if last_errors else ''
        selection=select_terms(cfg,product,keyword_rows,evidence,store,
                feedback=('v0.7.0 所有标题属性和Hero必须来自词库属性列；后段允许一条核心商品词收尾。 '+feedback)[:900],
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
        if not attrs:
            last_errors.append('当前商品没有从原词库核实的适用属性；不允许自拟')
            continue
        front=_front(selection,locale,evidence,attrs)
        selection=dict(selection,hero_feature=next((row['phrase'] for row in attrs
                 if row['phrase'].casefold() in front.casefold() and
                 row['phrase'].casefold() not in ' '.join(x['phrase'] for x in selection['title_longtails']).casefold()),''))
        # Generating with only source-backed attributes; do not copy the ERP title.
        acceptable=lambda gs: not style_problems(front,normalize_groups(gs,locale),
            merge(front,canonical(normalize_groups(gs,locale))),locale)
        candidate_plan=plan_title(front,attrs,cores,locale,
                                  max_attributes=6,accept_groups=acceptable)
        prompt_feedback='本地组装可行' if candidate_plan else (
            '当前真实词库属性可能不足180字符。必须自然地从现有属性选词，不允许自拟亮点、观察性描述或填充。')
        previous=None
        for attempt in range(3):
            try:
                response=_writer_prompt(cfg,evidence,selection,attrs,cores,
                                (prompt_feedback+' '+(last_errors[-1] if last_errors else ''))[:1000],previous,golden)
            except AIError as err:
                if is_balance_error(err):
                    raise AIBalanceError(str(err)) from err
                last_errors.append(str(err));continue
            if not isinstance(response,dict):
                last_errors.append('模型未返回 JSON 对象');continue
            groups=as_groups(response.get('extension_groups',[]))
            draft=_from_groups(groups,selection,product,evidence,attrs,cores,existing,source_attrs=banks['attribute'])
            # Model phrase selection is preferred, but deterministic code can
            # calculate exact legal length using the same approved source pool.
            legal_plan=plan_title(front,attrs,cores,locale,groups_hint=groups,
                                  max_attributes=6,accept_groups=acceptable)
            if legal_plan:
                fixed=_from_groups(legal_plan['extension_groups'],selection,product,evidence,attrs,cores,existing,source_attrs=banks['attribute'])
                if (fixed is not None and (draft is None or any(i.startswith('错误：') for i in draft['issues']))
                    and not any('标题不自然' in z or '形容词过多' in z or '关键词罗列' in z or '观察笔记' in z for z in fixed['issues'])
                    and (_score(draft) > _score(fixed))):
                    draft=fixed
                    draft['assigned']['local_length_planning']='仅组合有视觉证据的原词库属性和核心词'
            if draft is None:
                last_errors.append('模型返回的前段或扩展槽位无效');continue
            if best is None or _score(draft)<_score(best):best=draft
            hard=[x for x in draft['issues'] if x.startswith('错误：')]
            if not hard:
                try:
                    semantic=_quality_review_v070(cfg,evidence,selection,{
                        'title':draft['title'],'mobile_title':draft['front']})
                except AIError as err:
                    if is_balance_error(err):
                        raise AIBalanceError(str(err)) from err
                    last_errors.append('语义审查失败：'+str(err));continue
                draft['assigned']['semantic_review']=semantic
                if semantic.get('pass') is True and not semantic.get('unsupported_claims') and not semantic.get('problems'):
                    return draft['title'],'',draft['assigned'],draft['issues']
                last_errors.append('英式标题自然度审查未通过：'+str((semantic.get('problems') or [])[:3]))
            else:
                last_errors.append('；'.join(hard[:4]))
            previous={'mobile_title':front,'extension_groups':groups}
            prompt_feedback='按当前词库属性原词重新选择，禁止图片观察描述、残句、形容词堆砌；务必使长度180–195。'
    if best:
        best['issues']=list(dict.fromkeys(best['issues']+[
            '错误：生成结果未通过完整硬规则或语义审查，禁止自动确认和导出。']+
            ['提醒：'+x for x in last_errors[-2:]]))
        raise TitleDraftError('已经保存真实 AI 草稿供核查；尚未符合全部规则',best)
    raise AIError('AI 没有产生可检查的标题草稿；'+ ('；'.join(last_errors[-2:]) if last_errors else '请检查词库和图片属性'))
