"""v0.7.2: full scoped keyword catalog, evidence-grounded AI title writing."""
from __future__ import annotations
import json
import re
from .ai_title_v065 import TitleDraftError, _flatten_facts
from .copywriter import collect_evidence, select_terms, _json_call
from .llm import AIError, AIBalanceError, is_balance_error
from .title_v063 import banks_by_role
from .title_v070 import title_case_en
from .title_v071 import (COPY_MODE_V071, VERSION, validate_written_title)
from .title_v067 import phrase, support_bank_attributes
from .ai_title_v070 import _relevant_cores, _same_category_nouns_only, _quality_review_v070
from .longtitle import tidy, TITLE_MIN, TITLE_MAX, validate_long_title
from .keywords import normalized
from .locales import roots


def _safe_quote(text, facts):
    """Reject negated citations even if the quoted substring itself is positive."""
    q=tidy(text)
    if not q or len(q)<3:return False
    deny=r'\b(?:no|not|unknown|possibly|uncertain|unverified|cannot|without|seems|unable)\b'
    if re.search(deny,q,re.I):return False
    for fact in facts:
        source=tidy(fact)
        pos=source.casefold().find(q.casefold())
        if pos<0:continue
        # E.g. quoting just "pockets" cannot establish pockets from
        # "no visible pockets" or "not sure about pockets".
        lead=source[max(0,pos-35):pos]
        if re.search(deny,lead,re.I):continue
        return True
    return False

def _trusted_facts(evidence):
    visual=[v for v in (evidence.get('verified_visual_observations') or {}).values()
            if isinstance(v,str) and v.strip()]
    documented=[v for v in (evidence.get('documented_attributes') or {}).values()
                if isinstance(v,str) and v.strip()]
    return visual+documented, documented


# Appearance cannot establish fibre composition or performance promises.
DOCUMENTATION_ONLY_ROOTS=frozenset('cotton fleece wool leather linen cashmere sherpa waterproof water-resistant breathable warm warmth soft softness comfortable comfort lightweight stretch compression cooling thermal'.split())


def _verify_bank_choice(term, quote, bank_by, evidence, locale):
    """Validate a catalog phrase and an actual evidence excerpt without lexical-overlap bias.

    The original mapper rejected synonyms such as 'raised ribs' => 'Ribbed'
    because their stems differed. Semantic plausibility is decided by the
    model, while Python proves the phrase exists in the bank, the cited quote
    exists in the evidence, and no high-risk unsupported composition is added.
    """
    row=bank_by.get(normalized(tidy(term)))
    if row is None:return None
    facts,documented=_trusted_facts(evidence)
    if not _safe_quote(quote,facts):return None
    if roots(tidy(term),locale) & DOCUMENTATION_ONLY_ROOTS and not _safe_quote(quote,documented):
        return None
    return dict(row,provenance='词库原词＋真实图文证据',evidence_quote=tidy(quote))


def _expand_writer_attributes(evidence, catalog, approved, response, locale):
    """The AI can rescue a missed catalog phrase only with a verifiable citation."""
    catalog_by={normalized(phrase(x)):x for x in catalog if phrase(x)}
    found={normalized(phrase(x)):dict(x) for x in approved if phrase(x)}
    citations=response.get('attribute_evidence',[])
    if isinstance(citations,dict):
        citations=[{'phrase':k,'evidence_quote':v} for k,v in citations.items()]
    if isinstance(citations,list):
        for c in citations:
            if not isinstance(c,dict):continue
            name=tidy(c.get('phrase',''));quote=tidy(c.get('evidence_quote',''))
            if normalized(name) in found:continue
            verified=_verify_bank_choice(name,quote,catalog_by,evidence,locale)
            if verified is not None:found[normalized(name)]=verified
    return list(found.values())


def _approve_bank_attributes(cfg, evidence, bank, locale):
    """AI resolves wording variants between image facts and bank attributes.

    The AI cannot add a new phrase. A cited evidence quote must be present in
    actual visual/documented evidence, and share an informative word root with
    the claimed bank term; fibre/weight claims need documented fields.
    The quote must exist but the English roots need not coincide.
    """
    facts,trusted=_trusted_facts(evidence)
    if not facts:return []
    bank_by={normalized(phrase(x)):x for x in bank if phrase(x)}
    # Exact observation match is a useful seed, but unlike v0.7.0 it is NOT
    # the sole path to verification: the model can map variant phrasing.
    seeded=support_bank_attributes(bank,evidence,locale)
    selected={}
    for row in seeded:
        term=phrase(row)
        if not _safe_quote(term,facts):
            continue  # "no visible pockets" must not authorise Pockets
        if roots(term,locale)&DOCUMENTATION_ONLY_ROOTS and not _safe_quote(term,trusted):
            continue  # never treat an image-model claim as fibre/performance proof
        selected[normalized(term)]=dict(row,provenance='词库原词＋图文核实')
    response=_json_call(cfg,"""You are a strict evidence-to-vocabulary mapper.
DO NOT WRITE A TITLE. Find which ORIGINAL ATTRIBUTE TERMS from BANK_ATTRS
are true of THIS individual product. Every output phrase must be copied
VERBATIM from BANK_ATTRS. Provide an exact substring quote from VISUAL_FACTS
or DOCUMENTED_FACTS proving it. Do not use old ERP titles. Avoid inferring
material composition, comfort, breathability, season, weatherproofing, warmth,
weight, size or colour from photos. Generic attributes may be selected only
when evidence supports them. Do not select merely to increase the word count.
A bank word may be one-word even if the evidence sentence uses more words.
You MUST scan the ENTIRE supplied BANK_ATTRS. Semantically equivalent phrases
can match even when their English word roots differ, such as an observed
"raised vertical ridge pattern" supporting the bank term "Ribbed".
Consider collar, cuff, closure, trim, fit, style and credible use cases.
Do not select claims simply to increase length; require affirmative evidence.
Return only {"supported":[{"phrase":"EXACT BANK ATTR",
"evidence_quote":"exact substring of one supplied factual value"}]}.""",{
        'VISUAL_FACTS':evidence.get('verified_visual_observations') or {},
        'DOCUMENTED_FACTS':evidence.get('documented_attributes') or {},
        'BANK_ATTRS':[phrase(x) for x in bank],
        'already_exact_matched':[phrase(x) for x in seeded],
        'locale':locale},max_tokens=1800,stage='v0.7.2 全属性词库语义核实')
    rows=response.get('supported',[]) if isinstance(response,dict) else []
    if not isinstance(rows,list):rows=[]
    for item in rows:
        if not isinstance(item,dict):continue
        term=tidy(item.get('phrase',''));quote=tidy(item.get('evidence_quote',''))
        verified=_verify_bank_choice(term,quote,bank_by,evidence,locale)
        if verified is not None:selected.setdefault(normalized(term),verified)
    # Never truncate the approved list to an arbitrary count. The actual
    # document can contain more than 55 relevant attribute phrases.
    return list(selected.values())


def _longtails(selection):
    return [tidy(x.get('phrase','')) for x in selection.get('title_longtails',[]) if isinstance(x,dict)]


def _make_draft(title, listed_attrs, core, selection, evidence, attrs, cores,
                product, others=None, semantic=None):
    locale=evidence.get('locale','en_GB')
    tails=_longtails(selection)
    title=tidy(title)
    listed=[tidy(x) for x in listed_attrs if isinstance(x,str) and tidy(x)]
    errors,warnings=validate_written_title(title,tails,listed,core,attrs,cores,locale,
        other_titles=[x.get('title','') if isinstance(x,dict) else str(x) for x in (others or [])])
    front=(title_case_en(' '.join(tails)) if locale.startswith('en') else ' '.join(tails)) if len(tails)==2 else ''
    extension=title[len(front):].strip() if title.casefold().startswith(front.casefold()) else ''
    bank_by={normalized(phrase(x)):x for x in attrs}
    hero=next((x for x in listed if x and normalized(x) in bank_by and
               x.casefold() in title[:75].casefold() and
               x.casefold() not in front.casefold()),'')
    assigned={**selection,
        'copy_mode':COPY_MODE_V071,'writer_rule_version':VERSION,
        'mobile_title':front,'extension':extension,'hero_feature':hero,
        'extension_groups':[{'attributes':listed,'keyword':core}],
        'used_bank_attributes':listed,'ending_core':core,
        'allowed_attributes':attrs,'allowed_keywords':cores,'bank_attribute_terms':attrs,
        'custom_attributes':[],'no_custom_hero_or_attributes':True,
        'attribute_policy':'词库原词白名单；模型完整写标题；仅允许中性英文连接词',
        'evidence':evidence,'family_skus':product.get('member_skus',[product['sku']]),
        'semantic_review':semantic or {'pass':False,'problems':['尚未经过语义审稿']},
        'uncertainties':list(dict.fromkeys(selection.get('uncertainties') or [])),
    }
    issues=validate_long_title(product,title,assigned,others or [],front,extension)
    # New lexical validator owns source/length and precision check; it is also
    # invoked from longtitle at save and export to avoid metadata bypass.
    issues=list(dict.fromkeys(issues+['错误：'+x for x in errors]+['提醒：'+x for x in warnings]))
    return {'title':title,'assigned':assigned,'issues':issues,'front':front,'back':extension}


def _writer(cfg, selection, evidence, attrs, cores, other_titles, feedback,previous,attribute_catalog=None):
    tails=_longtails(selection)
    front=' '.join(tails)
    system="""You are an expert native UK-English Amazon apparel TITLE COPYWRITER.
WRITE THE COMPLETE TITLE YOURSELF. Do NOT output groups or an automatically
concatenated sequence. The preceding software's mechanical joining produced
bad 68-character titles like 'Solid Collar Ribbed Top': NEVER do that.

Use EXACTLY the two LOCKED_LONGTAILS as the first words in that order.
After them, write a genuine fluent British shopping title using ORIGINAL
source phrases selected from the FULL_ATTRIBUTE_CATALOG. ATTRIBUTE_BANK is a
pre-verified shortlist, NOT the complete spreadsheet. You may choose another
catalog phrase ONLY if it is genuinely supported by VERIFIED_PRODUCT_FACTS,
and you MUST return its exact evidence_quote. Do not assume that only the
pre-verified six words exist. End with one CORE_BANK product noun.
Do not invent or reword any attribute or hero; the source phrase MUST appear
unbroken in the actual text. Between complete bank phrases you may use ONLY
neutral grammar words: With And For In On Of The A An To As By From Featuring
Plus Or. Do not use commas, full stops or filler. Natural UK Title Case.
Core nouns come ONLY from CORE_BANK. The last words must be an entire CORE_BANK
noun. Use the source-bank term exactly, and only ONCE in the extension.
Avoid duplicate distinct roots across the longtails, attributes and final core;
a generic garment-class noun is permitted once in the opening and once as the
very final core only if needed. No unrelated coats or rainwear.

Hard goal: 180–195 actual characters including spaces, TARGET 187. Plan the
number and order of phrase slots BEFORE writing. Count your drafted title,
not the instructions. If your title is too short, choose DIFFERENT, real,
verified longer phrases from ATTRIBUTE_BANK and rewrite; DO NOT repeat words.
If it is too long, remove a complete attribute and rewrite. Do not force a
keyword every two attributes: one final core is enough if truly relevant.
Distinct variants / product families MUST NOT get identical titles. Their
verified unique construction determines word choice.
Before returning feasible=false, inspect ALL appropriate phrases in the FULL
ATTRIBUTE CATALOG (not only the pre-verified shortlist), verify them against
the product evidence, and try different natural arrangements and long phrases.
Never use false product claims, unrelated garment types or image-analysis notes.
If no truthful solution exists, return feasible=false with an exact reason.
A 60-character title must never masquerade as a valid 180–195-character result.
Return ONLY JSON {
  "feasible":true,
  "title":"Exact composed customer-facing title",
  "used_attributes":["attribute bank phrase in exact appearance order",...],
  "attribute_evidence":[{"phrase":"exact FULL_ATTRIBUTE_CATALOG phrase",
                          "evidence_quote":"exact excerpt from supplied product facts"},...],
  "ending_core":"exact core bank phrase",
  "reason":"brief"
}.
No phrases outside the approved banks except neutral grammar; no custom hero."""
    locale=evidence.get('locale','en_GB')
    if locale=='de_DE':
        system=system.replace('native UK-English','native German').replace(
            'Natural UK Title Case.',
            'Use natural German and capitalise nouns correctly. Approved bank phrases remain unchanged.').replace(
            'With And For In On Of The A An To As By From Featuring\nPlus Or.',
            'Mit Und Für In Auf Im Am An Der Die Das Den Dem Des Zu Zum Zur Aus Von Als Bei Oder Sowie.')
    elif locale=='en_US':
        system=system.replace('native UK-English','native American English').replace(
            'Natural UK Title Case.','Natural US English Title Case.')
    return _json_call(cfg,system,{
        'LOCKED_LONGTAILS':tails,'opening_characters':len(front),
        'minimum_extension_characters':max(0,TITLE_MIN-len(front)-1),
        'maximum_extension_characters':TITLE_MAX-len(front)-1,
        'target_complete_characters':187,
        'ATTRIBUTE_BANK':[phrase(x) for x in attrs],
        'FULL_ATTRIBUTE_CATALOG':[phrase(x) for x in (attribute_catalog if attribute_catalog is not None else attrs)],
        'CORE_BANK':[phrase(x) for x in cores],
        'VERIFIED_PRODUCT_FACTS_NOT_COPYABLE_AS_TITLE':_flatten_facts(evidence),
        'OTHER_PARENT_TITLES_TO_AVOID':other_titles[:15],
        'PREVIOUS_DRAFT_AND_LOCAL_ERRORS':previous,
        'EXACT_REPAIR_FEEDBACK':feedback,
        'wording_must_be_from_source_bank':True,
        'locale':evidence.get('locale','en_GB')},max_tokens=2700,stage='v0.7.2 AI完整英文标题写作')


def _quality_review_v071(cfg,evidence,selection,title):
    locale=evidence.get('locale','en_GB')
    if locale=='en_GB':
        return _quality_review_v070(cfg,evidence,selection,{'title':title,'mobile_title':''})
    lang='German for Amazon.de' if locale=='de_DE' else 'American English for Amazon.com'
    return _json_call(cfg,f"""You are a strict native {lang} customer-facing ecommerce
TITLE editor. Judge fluent natural shopping language, NOT a photo notebook.
Reject keyword piles, unreadable sentence fragments, awkward repetition,
unsupported fabric/function claims, poor grammar, wrong noun capitalisation,
and other category nouns misleading the buyer. Python separately checks bank
wording and actual character counts. Return only JSON
{{"pass":boolean,"problems":[short specific reasons],
"unsupported_claims":[str],"confidence":integer}}.""",
        {'title':title,'actual_evidence':_flatten_facts(evidence),
         'locked_longtails':selection.get('title_longtails',[]),
         'locale':locale},max_tokens=750,stage='v0.7.1 本地语言标题自然度审校')


def generate_listing_v071(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    if cfg.demo:raise AIError('正式商品标题需要模型；演示模式不能生成合格标题')
    evidence=collect_evidence(cfg,product,store)
    if not (evidence.get('verified_visual_observations') or evidence.get('documented_attributes')):
        raise AIError('缺乏可信商品图文信息，不能核实属性')
    banks=banks_by_role(keyword_rows)
    cores=_relevant_cores(keyword_rows,product,evidence)
    if not cores:raise AIError('当前品类没有真实相关的词库核心商品词（词根属性A列）')
    others=[d for d in (existing or []) if d.get('sku') not in product.get('member_skus',[])]
    other_titles=[d.get('title','') for d in others if d.get('title')]
    locale=evidence.get('locale','en_GB')
    best=None;errors=[]
    full_attrs=banks['attribute']
    attrs=_approve_bank_attributes(cfg,evidence,full_attrs,locale)
    # A zero-sized pre-approved shortlist is NOT proof the full bank has no
    # matching phrases: the writer can cite a missed catalog term.
    counts={'category_rows':len(keyword_rows),'longtail_bank':len(banks['longtails']),
            'attribute_catalog':len(full_attrs),'preapproved_attributes':len(attrs),
            'core_bank':len(banks['core']),'relevant_core':len(cores)}
    for select_attempt in range(2):
        try:
            selection=select_terms(cfg,product,keyword_rows,evidence,store,
                feedback=('v0.7.2 全词库属性目录＋证据引用写作；不得把初筛结果当作完整词表。 '+
                          ' '.join(errors[-2:]))[:700],relaxed_core_planning=True)
        except AIError as exc:
            if is_balance_error(exc):raise AIBalanceError(str(exc)) from exc
            errors.append(str(exc));continue
        tails=_longtails(selection)
        if len(tails)!=2 or len(' '.join(tails))>75 or not _same_category_nouns_only(*tails,locale):
            errors.append('双长尾不完整、过长或重复了辨识特征');continue
        feedback=''
        previous=None
        for attempt in range(2):
            try:resp=_writer(cfg,selection,evidence,attrs,cores,other_titles,feedback,previous,attribute_catalog=full_attrs)
            except AIError as exc:
                if is_balance_error(exc):raise AIBalanceError(str(exc)) from exc
                errors.append(str(exc));continue
            if not isinstance(resp,dict):errors.append('模型没有返回可审核的JSON');continue
            title=tidy(resp.get('title',''))
            used=resp.get('used_attributes') or []
            core=tidy(resp.get('ending_core',''))
            if not title:
                reason=str(resp.get('reason','') or '没有可组成180–195字符的原词库词组')
                errors.append(reason[:180]);feedback='请重新挑选词库中的较长且确实适用的原词短语';continue
            usable=_expand_writer_attributes(evidence,full_attrs,attrs,resp,locale)
            draft=_make_draft(title,used,core,selection,evidence,usable,cores,product,others)
            draft['assigned']['bank_diagnostics']=dict(counts,writer_allowed_attributes=len(usable))
            hard=[x for x in draft['issues'] if x.startswith('错误：')]
            if best is None or (len(hard),abs(len(title)-187)) < (len([e for e in best['issues'] if e.startswith('错误：')]),abs(len(best['title'])-187)):
                best=draft
            if not hard:
                try:
                    semantic=_quality_review_v071(cfg,evidence,selection,title)
                except AIError as exc:
                    if is_balance_error(exc):raise AIBalanceError(str(exc)) from exc
                    errors.append('语义审稿失败：'+str(exc));continue
                if semantic.get('pass') is True and not semantic.get('problems') and not semantic.get('unsupported_claims'):
                    draft['assigned']['semantic_review']=semantic
                    return title,'',draft['assigned'],draft['issues']
                errors.append('英语自然度未通过：'+str((semantic.get('problems') or [])[:2]))
                previous={'title':title,'used_attributes':used,'ending_core':core}
                feedback=errors[-1]+'；重新安排词库中的完整原词，禁止描述观察笔记。'
                continue
            problems='；'.join(hard[:6]);errors.append(problems[:500])
            previous={'title':title,'used_attributes':used,'ending_core':core}
            feedback=f'前次实际 {len(title)} 字符，目标187，差距 {187-len(title):+d}；'+problems[:500]
    if best:
        best['issues']=list(dict.fromkeys(best['issues']+['错误：AI草稿尚未满足全部硬规则与自然度审稿，禁止导出']+
                   ['提醒：'+x for x in errors[-2:]]))
        raise TitleDraftError('已保存真实AI完整标题草稿，但未达到180–195字符或质量标准',best)
    raise AIError('AI 没有写出可审核的完整标题；本品类词库属性共'+str(counts['attribute_catalog'])+
            '条，图文初筛通过'+str(counts['preapproved_attributes'])+'条。'+
            ('；'.join(errors[-2:]) if errors else '请检查词库/证据'))
