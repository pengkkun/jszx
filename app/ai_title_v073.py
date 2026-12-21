"""v0.7.3: AI recognises and matches exact bank terms; Python composes the title.

No model-authored title is accepted. The model returns only bank phrase selections
and evidence. The desktop app joins those exact phrases, counts characters and
validates provenance/reuse before the result can reach review/export.
"""
from __future__ import annotations
import json
from collections import OrderedDict

from .ai_title_v065 import TitleDraftError, _flatten_facts
from .copywriter import _json_call
from .llm import AIError, AIBalanceError, is_balance_error, chat, extract_json, _image_content
from .title_v063 import banks_by_role
from .title_v070 import title_case_en
from .ai_title_v071 import _safe_quote, _trusted_facts
from .title_v073 import (COPY_MODE_V073, VERSION, VERSION_V079, VERSION_V080, VERSION_V081, VERSION_V082, VERSION_V083, VERSION_V084, VERSION_V085, VERSION_V086, VERSION_V087, CONNECTORS, GENERIC_ROOTS,
                         _canonical_roots, too_similar, validate_v073_title)
from .longtitle import tidy, TITLE_MIN, TITLE_MAX, merge, validate_long_title
from .keywords import normalized
from .locales import roots
from .stage_cache import load as cache_load, save as cache_save
from .policy_v077 import (variant_safe_tail_bank, is_material_forbidden,
    approve_custom_longtails, strip_variant_markers)
from .prefilter_v078 import shortlist, active_shortlist, current as active_match_pool
from .policy_v079 import category_replacements, sweatshirt_category, warmth_allowed
from .policy_v080 import (AUDIENCE as V080_AUDIENCE, derived_tail, audit_derived_tail,
                          normalize_audience, compatible_core_bank, violating_brands)
from .policy_v081 import (approve_visual_terms, audit_visual_terms, evidence_conflict,
                          sweatshirt_core_ok, combination_conflict)
# Supersedes cache rule v077_single_main_photo_semantic_trimmed_bank_visual_fleece
from .testlog_v078 import event as test_event, stage as test_stage
from .longtail_rank_v093 import prioritize_pairs, pair_quality, recall_specific_tails
from .longtail_attribute_v093 import extract_attribute_rows


def _writer_version(v081=False,v082=False,v083=False,v084=False,v085=False,v086=False,v087=False):
    if v087:return VERSION_V087
    if v086:return VERSION_V086
    if v085:return VERSION_V085
    if v084:return VERSION_V084
    if v083:return VERSION_V083
    if v082:return VERSION_V082
    if v081:return VERSION_V081
    return VERSION_V080


def _dedupe_rows(rows):
    out=[];seen=set()
    for row in rows:
        p=tidy(row.get('phrase','')) if isinstance(row,dict) else tidy(row)
        n=normalized(p)
        if p and n and n not in seen:
            seen.add(n);out.append(row if isinstance(row,dict) else {'phrase':p})
    return out


def _catalog_match(cfg, product, banks, store=None, feedback='', v081=False, v084=False, v085=False, v086=False,v087=False):
    """Match a Python-ranked subset, keeping the entire source bank for validation.

    First pass sends one representative main photo; optional expansion uses
    the same prior visual evidence with no image attachment.
    """
    attrs=_dedupe_rows(banks['attribute'])
    cores=_dedupe_rows(banks['core'])
    tails=_dedupe_rows(banks['longtails'])
    active=active_match_pool()
    selected,prior_visual=active if active else (banks,None)
    match_attrs=_dedupe_rows(selected.get('attribute') or [])
    match_cores=_dedupe_rows(selected.get('core') or [])
    match_tails=_dedupe_rows(selected.get('longtails') or [])
    locale=(product.get('attributes') or {}).get('site_locale','en_GB')
    images=(product.get('images') or [])[:1] if prior_visual is None else []
    raw_attrs={k:v for k,v in (product.get('attributes') or {}).items()
               if v and not str(k).startswith(('原','视觉待确认_'))
               and k not in ('color','colour','size','parentage','site_locale')}
    evidence={
        'sku':product.get('sku'),'product_type':product.get('selected_keyword_category') or product.get('category',''),
        'documented_attributes':raw_attrs,'locale':locale,
        'seller_description':product.get('description',''),
        'seller_description_status':'ERP旧文案，仅供线索，不能单独证明属性',
        'old_title_hints_not_verified':product.get('source_title_hints') or [product.get('name','')],
        'verified_visual_observations':{},'visual_uncertainties':[],
        'images_supplied':bool(images),'visual_evidence_is_model_inferred':True,
        'image_count':len(images),'image_representative_sku':product.get('image_representative_sku',''),
        'image_roles':['主图'][:len(images)],
        'evidence_conflicts':[]
    }
    bank_fingerprint=[(x.get('phrase'),x.get('kind'),x.get('source'),x.get('subcategory'))
                      for group in (attrs,cores,tails) for x in group]
    from .learning_memory_v135 import fingerprint
    cache_input={'memory_revision':fingerprint(),'sku':product.get('sku'),'images':images,'attributes':raw_attrs,
                 'description':product.get('description',''),'title_hints':product.get('source_title_hints'),
                 'category':product.get('category',''),'selected_keyword_category':product.get('selected_keyword_category',''),
                 'locale':locale,'bank':bank_fingerprint,
                 'model':cfg.model,'vision_model':cfg.vision_model,'base':cfg.base_url,
                 'feedback':feedback,
                 'candidate_bank':[(r.get('phrase',''),r.get('kind','')) for part in
                     (match_attrs,match_cores,match_tails) for r in part],
                 'prior_visual':prior_visual,
                 'prompt_revision':'v134_holiday_constraint_gate',
                 'match_rule':('v086_photo_truth_and_review_recovery' if v086 else ('v085_unified_fact_gate_joint_core_refill' if v085 else ('v084_new_photo_attribute_diagnostics' if v084 else ('v081_visual_evidence_keyword_suggestions' if v081 else 'v080_audience_trim_dynamic_core_brand_safe_completion'))))}
    cached=cache_load(store,'v077_bank_match',cache_input)
    if cached is not None:
        response=cached
        test_event('match_cache',hit=True,initial_photo_count=len(images),
                   candidate_counts={'attributes':len(match_attrs),'cores':len(match_cores),
                                     'tails':len(match_tails)})
    else:
        test_event('match_cache',hit=False,initial_photo_count=len(images),
                   candidate_counts={'attributes':len(match_attrs),'cores':len(match_cores),
                                     'tails':len(match_tails)})
        from .title_v071 import phrase
        payload={
            'PRODUCT':{
                'sku':product.get('sku',''),'product_category':product.get('selected_keyword_category') or product.get('category',''),
                'site_locale':locale,'documented_product_fields':raw_attrs,
                'old_erp_title_hints_NOT_FACTS':(product.get('source_title_hints') or [product.get('name','')])[:5],
                'old_erp_description_NOT_FACTS':str(product.get('description',''))[:1800],
                'variant_count':product.get('variant_count',1),
                'variant_specific_fields_not_for_parent_title':['colour','size'],
                'photo_count':len(images),'representative_photo_sku':product.get('image_representative_sku','')
            },
            'ATTRIBUTE_CATALOG':[{'phrase':phrase(x),'category':x.get('subcategory','')}
                                 for x in match_attrs],
            'CORE_CATALOG':[phrase(x) for x in match_cores],
            'LONGTAIL_CATALOG':[phrase(x) for x in match_tails],
            'COUNTS':{'attributes':len(match_attrs),'core_terms':len(match_cores),
                      'longtails':len(match_tails)},
            'WHOLE_CATALOG_COUNTS':{'attributes':len(attrs),'cores':len(cores),'longtails':len(tails)},
            'PRIOR_MAIN_PHOTO_OBSERVATIONS':prior_visual or {},
            'PREVIOUS_MATCH_FEEDBACK':feedback[:600]
        }
        system="""You are an Amazon apparel PHOTO RECOGNITION AND KEYWORD-BANK MATCHER.
You are NOT a title writer. You must inspect the supplied product photos AND
match the product against ALL supplied candidate keywords selected from the complete local bank. The app will
compose the title from the exact phrases you select.

SOURCE RULES — ABSOLUTE
- ATTRIBUTE phrases must be copied character-for-character from ATTRIBUTE_CATALOG.
- Do NOT select any material/fibre names or any trademark/brand name. Fleece texture may be visually confirmed and is not a fibre-content claim.
- CORE phrases must be copied character-for-character from CORE_CATALOG (the
  词根属性 A-column 关键词 bank only).
- Select LONGTAIL phrases verbatim from LONGTAIL_CATALOG; the Python composer
  may later replace one repeated garment noun (Sweatshirt -> another relevant core) ONLY with a
  real context-verified CORE_CATALOG term and retain original source.
  You MUST NOT fabricate or perform these replacements yourself.
  A source-backed variant-safe phrase may also have colour/size removed.
- IF no sufficiently accurate bank longtail pair exists, propose 2-8 NEW precise
  image-grounded longtails in custom_primary_longtails, each with exact evidence_quote.
  Never hallucinate a neckline, pocket, opening, style or colour; no fabric composition claims.
- Never invent or paraphrase ATTRIBUTE or CORE phrase content. Custom LONGTAILS
  alone are a last resort and must be explicitly cited to a visible main-photo fact.
  Never return a finished title; the program combines source phrases.
- Return source phrase text only; the desktop app resolves its exact workbook source.

PHOTO AND PRODUCT ANALYSIS
- Inspect exactly ONE representative product MAIN photo (no other images). Use it to inspect neckline,
  collar, closure, cuffs, sleeves, hem, pockets, seams, surface texture, print,
  pattern and silhouette. Do not infer a feature from the category alone.
- Use documented structured fields as facts. Old ERP title and description are
  hints only because they may be truncated or wrong; they can direct attention,
  but an image contradiction wins.
- MATERIAL NAMES (Cotton/Polyester/Wool/Linen etc.) must NEVER appear in the title, even if documented.
- Fleece surface appearance MAY be selected when unmistakably visible in this main photo.
  Fleece lining/inner fleece may be selected ONLY if the main photo actually shows the inside pile.
  Do not infer inner fleece from an exterior photo.
- For a confirmed sweatshirt category, bank-sourced warm/cosy/winter/thermal
  descriptors ARE available as normal warmth wording. Do not infer exact fibre
  composition, waterproofing, electric heating or fleece lining from outer photos.
  Other performance claims require explicit trustworthy fields.
- Do not use a child colour or size in a parent title.
- Do not return observation notes such as 'short visible extent', 'topstitching
  along raglan seams', 'no visible pockets' or 'smooth jersey face'. Match only
  the concise original bank phrase that the photo supports.

MATCHING TASK
1. Scan ALL {attr_count} attributes, ALL {core_count} core terms and ALL
   {tail_count} longtail phrases. Do not stop after six/eight matches.
2. Return EVERY distinct attribute phrase that is genuinely supported by
   photos or documented fields. Scan all attribute categories, not only visual
   construction: style, fit, silhouette, pattern/design and accessories also
   matter when the images support them. A semantic match is allowed even when
   the wording differs. Return EVERY supported phrase (no arbitrary 6, 8 or 24 item cap). Do not
   omit supported but distinct garment attributes just because another chosen
   phrase uses a related word: the software will choose which one fits. Each evidence quote must be an exact
   excerpt from visual_observations or a documented field. For low-risk style,
   fit and use-case words only, an exact old ERP title/description excerpt may
   also be cited IF the photos do not contradict it. Never use old ERP text alone
   for fabric, construction, closure, pocket, neckline, sleeve, pattern or colour.
3. Return TWO complementary primary longtails from the bank. Together they must
   fit in 75 characters. Do not force a zipper/hood/neckline phrase unless seen.
   Gender forms (Women/Womens/Ladies and singular/plural forms) MAY REPEAT
   across two valuable longtails, but do not put Women Womens directly adjacent.
   If a garment noun (e.g. Sweatshirt) repeats, software may replace ONE with
   an equivalent exact A-column CORE noun (e.g. Top) and audit its source. However, each chosen pair should bring genuinely useful
   search information; avoid repeating the same distinctive construction
   (e.g. Zip + Zip) or choosing two synonymous generic phrases.
   Select alternate pairs whenever the first two duplicate actual features.
4. Return 8–24 genuinely relevant supporting longtails from the bank when they
   exist. These are exact search phrases from the supplied bank, not custom text.
   The title has a 180–195 character target, so provide enough relevant source
   candidates for the local composer to choose a legal combination. Do not use
   wrong product types, colour/size variants or unrelated phrases as padding.
5. Return all accurate core nouns from the core bank, not just the first lexical
   match. Use the selected product category and the actual garment structure to
   judge UK category synonyms. Never select an unrelated garment type as padding.
6. Preserve the model's natural ordering: lower priority number means earlier.
   Return alternative pairs of precise primary longtails when available. The
   software will globally test multiple openings and core endings against
   the exact title length. Supply 6–10 truly different alternative longtail
   pairs when available; some should have 60–75-character openings. Do not
   keep returning the same pair with only Women/Womens varied.
   Do not add connector words; Python joins verified phrases with spaces only.
8. Match more relevant attributes: prefer actual visual construction, cuff, hem,
   neckline, printed patterns, pockets, silhouette and style; expand genuine
   synonyms only if the bank phrase is a truthful description of what is visible.
   Do not require literal identical wording in the observation for a semantic match.
   Never use material-composition keywords. Use visually observed fleece/lining
   when clearly shown on this single image.
7. Do not decide whether 180–195 characters are possible. Return all supported
   candidates and let Python do the exact character budgeting.

RETURN JSON ONLY. Never include a title field or prose title:
{
 "visual_observations":{"neckline":"...","closure":"...","fit":"..."},
 "primary_longtails":["BANK PHRASE 1","BANK PHRASE 2"],
 "custom_primary_longtails":[{"phrase":"ONLY IF NO SUITABLE BANK PAIR",
    "evidence_quote":"EXACT affirmative quote from visual_observations or documented fields"}],
 "alternate_primary_pairs":[["EXACT BANK PHRASE 3","EXACT BANK PHRASE 4"]],
 "matched_attributes":[{"phrase":"EXACT ATTRIBUTE BANK PHRASE",
   "evidence_quote":"exact excerpt from visual_observations/documented fields, or low-risk ERP style/fit/use-case hint when photo does not contradict",
   "priority":1,"category":"bank category"}],
 "matched_core_terms":[{"phrase":"EXACT CORE BANK PHRASE","priority":1}],
 "supporting_longtails":[{"phrase":"EXACT LONGTAIL BANK PHRASE","priority":1}],
 "hero_attribute":"one exact matched attribute phrase or empty string",
 "uncertainties":["only important uncertainties"],
 "conflicts":[{"field":"...","photo":"...","old_text":"..."}],
 "match_summary":"brief Chinese summary of the product and matching choices"
}
Do not write any title, title fragment, or invented CORE/ATTRIBUTE keyword.
Only EVIDENCE-ANCHORED custom PRIMARY LONGTAILS are permitted when bank options fail."""
        if v081:
            # Supersede the old bank-only rules, instead of appending a
            # contradictory "MUST NOT invent" policy below them.
            system=system.replace(
                '- ATTRIBUTE phrases must be copied character-for-character from ATTRIBUTE_CATALOG.',
                '- matched_attributes must be exact ATTRIBUTE_CATALOG words. Separate visual_attribute_suggestions may contain source-backed phrases beyond the bank.')
            system=system.replace(
                '- CORE phrases must be copied character-for-character from CORE_CATALOG (the\n  词根属性 A-column 关键词 bank only).',
                '- matched_core_terms must use exact CORE_CATALOG. Separate visual_core_suggestions may contain fact-proven product nouns beyond the bank.')
            system=system.replace('Do not write any title, title fragment, or invented CORE/ATTRIBUTE keyword.',
                'Do not write any final title; new evidenced CORE/ATTRIBUTE suggestions are allowed only in separately labelled visual fields.')
            system=system.replace('Never invent or paraphrase ATTRIBUTE or CORE phrase content. Custom LONGTAILS',
                'Never invent or paraphrase bank-matched terms. Verified visual suggestion fields may be original. Custom LONGTAILS')
            system += """
V0.8.1 EXTRA FACT-FIRST VOCABULARY — IMAGES ARE THE SOURCE, NOT THE BANK:
In addition to ALL exact seller-bank matches, propose 5–6 (or as many as
really visible) distinct MAIN-PHOTO ATTRIBUTE terms in visual_attribute_suggestions.
You MAY propose original words outside the supplied ATTRIBUTE_CATALOG;
prefer 2–4-word natural product descriptors over isolated empty adjectives.
Also return visual_core_suggestions (0–N): truly accurate garment class
keywords which need NOT appear in CORE_CATALOG. Core phrases must still name
THIS real product (e.g. a zip-neck sweatshirt, not a bolero or coat).
Each proposal MUST have {phrase,evidence_quote,priority}; evidence_quote
MUST be an exact affirmative excerpt from visual_observations or a trusted
product field. Only propose features visible in the ONE main photo or genuine
structured fields. Missing or ambiguous traits MUST NOT be invented.
Do NOT call a sweatshirt a cover-up, bolero, shrug, robe, raincoat or outwear.
Do NOT propose Cotton/Polyester/material fibre, unrelated garment category,
brand/trademark, colour/size of a child variant, or internally contradictory
neck/hood/pocket/lining claims. A zip tab is not proof of a 'short sweatshirt'.
If the model cannot prove a proposal, omit it. The app verifies and may reject
all suggestions. These fields do NOT replace the mandatory bank matching.
Add the following JSON keys:
"visual_attribute_suggestions":[{"phrase":"Ribbed Cuffs",
 "evidence_quote":"exact excerpt from visual_observations","priority":2}],
"visual_core_suggestions":[{"phrase":"Zip Neck Sweatshirt",
 "evidence_quote":"exact excerpt from visual_observations","priority":3}].
Do not write the final title. No extra image is used for later rounds.
"""
        system=system.replace('{attr_count}',str(len(match_attrs))).replace(
            '{core_count}',str(len(match_cores))).replace('{tail_count}',str(len(match_tails)))
        if prior_visual is not None:
            system=("TEXT-ONLY FOLLOW-UP. The same product MAIN photo was already inspected. "
                    "No image is supplied now. Use ONLY PRIOR_MAIN_PHOTO_OBSERVATIONS as prior "
                    "photo evidence. Do NOT invent or overwrite visual facts. "
                    "Return visual_observations exactly as the supplied prior observations. "
                    "Search this expanded candidate subset for additional supported words.\n"
                    +system)
        user_content=[{'type':'text','text':json.dumps(payload,ensure_ascii=False)}]
        if images:
            from .image_transport_v121 import prepare_images_for_vision
            image_parts,loaded,failed=prepare_images_for_vision(
                product.get('image_candidates') or images,target=1)
            test_event('title_image_fallback',used=loaded,failed_links=failed)
            if not image_parts:
                raise AIError('商品全部同SKU图片下载失败，无法核实产品特征')
            image_parts[0]['image_url']['detail']='high'
            user_content.append(image_parts[0])
        from .title_policy_v133 import prompt_for
        system += prompt_for('sweatshirt')
        messages=[{'role':'system','content':system},
                  {'role':'user','content':user_content}]
        try:
            try:
                with test_stage('单主图初次匹配' if images else '文字候选扩展匹配'):
                    raw=chat(cfg,messages,model=(cfg.vision_model or cfg.model) if images else cfg.model,
                             max_tokens=4600 if images else 3500,json_mode=True)
            except AIError as first_json_error:
                # Some OpenAI-compatible vision endpoints accept image_url but
                # reject response_format=json_object. Retry once in plain mode;
                # extract_json still enforces a real JSON object.
                if 'response_format' not in str(first_json_error).casefold():raise
                with test_stage('主图匹配_接口兼容重试' if images else '文字匹配_接口兼容重试'):
                    raw=chat(cfg,messages,model=(cfg.vision_model or cfg.model) if images else cfg.model,
                             max_tokens=4600 if images else 3500,json_mode=False)
            response=extract_json(raw)
        except AIError as exc:
            if is_balance_error(exc):raise AIBalanceError('图片识别与词库匹配阶段中断：API余额不足') from exc
            msg=str(exc)
            low=msg.casefold()
            if any(x in low for x in ('image_url','image input','vision','image content','does not support image','unsupported image','图片输入','视觉输入')):
                raise AIError('当前图片模型可能不支持图片输入。请在「AI模型设置」的“图片模型ID”填写支持视觉识图的模型；文案模型仍可单独使用 DeepSeek Flash。原始错误：'+msg) from exc
            raise AIError('图片识别与完整词库匹配失败：'+msg) from exc
        if not isinstance(response,dict):raise AIError('图片识别与词库匹配未返回JSON对象')
        cache_save(store,'v077_bank_match',cache_input,response)

    visual=response.get('visual_observations') or {}
    if not isinstance(visual,dict):visual={}
    if prior_visual is not None:
        visual=dict(prior_visual)
    evidence['verified_visual_observations']={str(k):str(v) for k,v in visual.items()
        if v and str(k).casefold() not in ('color','colour','size')}
    test_event('match_response',matched_attributes=len(response.get('matched_attributes') or []),
               matched_core_terms=len(response.get('matched_core_terms') or []),
               matched_supporting_longtails=len(response.get('supporting_longtails') or []),
               pairs=1+len(response.get('alternate_primary_pairs') or []),
               custom_longtail_proposals=len(response.get('custom_primary_longtails') or []),
               visual_attribute_proposals=len(response.get('visual_attribute_suggestions') or []),
               visual_core_proposals=len(response.get('visual_core_suggestions') or []),
               used_image=len(images),from_cache=cached is not None)
    evidence['visual_uncertainties']=response.get('uncertainties') or []
    evidence['evidence_conflicts']=response.get('conflicts') or []
    evidence['vision_product_name']=response.get('product_type','')
    evidence['visual_details']=response.get('detail_evidence',[])
    if v081:
        product_context={'category':evidence.get('product_type',''),
                         'selected_keyword_category':evidence.get('product_type',''),
                         'variant_count':product.get('variant_count',1)}
        if v087:
            from .policy_v087 import audit_visual_terms as vision_audit
        elif v086:
            from .policy_v086 import audit_visual_terms as vision_audit
        else:
            vision_audit=audit_visual_terms
        approved_attrs,attr_decisions=vision_audit(
            response.get('visual_attribute_suggestions') or [],evidence,product_context,'attribute')
        approved_cores,core_decisions=vision_audit(
            response.get('visual_core_suggestions') or [],evidence,product_context,'core')
        test_event('v081_visual_term_audit',
            proposed_attrs=len(response.get('visual_attribute_suggestions') or []),
            approved_attrs=len(approved_attrs),
            proposed_cores=len(response.get('visual_core_suggestions') or []),
            approved_cores=len(approved_cores))
        # A shareable per-SKU audit showing what the model REALLY recognised,
        # which proposed words were removed and precisely WHY. No image pixels,
        # API credentials or full request/response prompt are recorded here.
        test_event('v084_vision_observations',
            source='主图初轮' if images else '补充轮/复用主图观察',
            observations=evidence.get('verified_visual_observations') or {},
            uncertainties=evidence.get('visual_uncertainties') or [],
            conflicts=evidence.get('evidence_conflicts') or [],
            cached=cached is not None,photo_supplied=bool(images))
        test_event('v084_vision_attribute_decisions',
            ai_proposed_count=len(response.get('visual_attribute_suggestions') or []),
            approved_count=len(approved_attrs),rejected_count=len(attr_decisions)-len(approved_attrs),
            decisions=attr_decisions,
            bank_attribute_proposals=[{'phrase':x.get('phrase',''),
                'evidence_quote':x.get('evidence_quote',''),
                'priority':x.get('priority',3)} for x in
                (response.get('matched_attributes') or []) if isinstance(x,dict)],
            note='模型识图观察是模型判断；通过代码核验不等于真实照片人工复核')
        test_event('v084_vision_core_decisions',
            approved_count=len(approved_cores),decisions=core_decisions)
        # Independently inspect model-selected *bank* attributes too. An exact
        # workbook phrase can still be rejected because its evidence is weak,
        # negated or unrelated. This event makes losses inspectable per SKU.
        bank_map={normalized(x.get('phrase','')):x for x in attrs}
        bank_decisions=[]
        for item in response.get('matched_attributes') or []:
            if not isinstance(item,dict):continue
            name=tidy(item.get('phrase',''))
            quote=tidy(item.get('evidence_quote',''))
            if normalized(name) not in bank_map:
                reason='模型词不在本次完整属性词库快照'
            elif violating_brands(name):reason='禁用品牌词'
            elif evidence_conflict(name,evidence,'attribute'):reason='与已识别商品事实冲突'
            else:
                verified=_verify_v073_bank_choice(name,quote,bank_map,evidence,locale,v081=True)
                reason='' if verified else '引用证据不足/材质规则/否定语句未通过'
            bank_decisions.append({'phrase':name,'evidence_quote':quote,
                'status':'approved' if not reason else 'rejected',
                'reason':'本地核验通过' if not reason else reason})
        test_event('v084_bank_attribute_decisions',
            proposed_count=len(bank_decisions),
            passed_count=sum(x['status']=='approved' for x in bank_decisions),
            decisions=bank_decisions)
    return response,evidence,attrs,cores,tails

def _colour_or_size_phrase(text):
    words=set(normalized(text).split())
    return bool(words & {'black','white','red','blue','green','pink','yellow','purple','orange',
                         'beige','grey','gray','navy','brown','cream','wine','small','medium',
                         'large','xl','xxl','xxxl'})


def _compatible_cores(core_rows, product, evidence):
    """Keep category-correct A-column nouns; allow genuine UK garment synonyms."""
    category=(str(product.get('selected_keyword_category',''))+' '+str(product.get('category',''))+' '+str(evidence.get('product_type',''))).casefold()
    visual=' '.join(str(v) for v in (evidence.get('verified_visual_observations') or {}).values()).casefold()
    text=' '.join([category,visual]).casefold()
    if any(x in text for x in ('sweatshirt','卫衣')):
        allowed={'top','sweatshirt','sweaters','jumper'}
        if any(x in visual for x in ('hood','hooded','hoodie')):allowed.add('hoodies')
        if any(x in visual for x in ('sport','gym','athletic','running')):allowed.add('activewear')
        return [x for x in core_rows if normalized(x.get('phrase','')) in allowed]
    if any(x in text for x in ('sweater','jumper','毛衣','针织衫')):
        allowed={'top','sweaters','jumper','cardigan'}
        return [x for x in core_rows if normalized(x.get('phrase','')) in allowed]
    if any(x in text for x in ('jacket','夹克')):
        allowed={'jacket','jean jacket','windbreaker','coat','top'}
        return [x for x in core_rows if normalized(x.get('phrase','')) in allowed]
    if any(x in text for x in ('raincoat','雨衣')):
        allowed={'raincoat','coat','outwear'}
        return [x for x in core_rows if normalized(x.get('phrase','')) in allowed]
    if any(x in text for x in ('vest','waistcoat','背心')):
        allowed={'vest','waistcoat','top'}
        return [x for x in core_rows if normalized(x.get('phrase','')) in allowed]
    if any(x in text for x in ('cardigan','开衫')):
        allowed={'cardigan','sweaters','jumper','top'}
        return [x for x in core_rows if normalized(x.get('phrase','')) in allowed]
    return core_rows


# These claims need a structured field; old ERP bullets or pixels are not enough.
STRICT_DOCUMENTED_ROOTS=frozenset('cotton polyester polyamide nylon elastane spandex wool cashmere linen leather suede silk waterproof water-resistant breathable warmth warm lightweight stretch compression cooling thermal windproof showerproof quickdry durable'.split())
# These construction details must be supported by the actual photographs, not
# just an old ERP title that may be truncated or wrong.
VISUAL_REQUIRED_ROOTS=frozenset('zip zipper button collar neckline hood pocket sleeve cuff hem rib ribbed print pattern solid seam stitching placket hooded'.split())


def _verify_v073_bank_choice(term, quote, bank_by, evidence, locale, v081=False):
    row=bank_by.get(normalized(tidy(term)))
    if row is None:return None
    if v081 and evidence_conflict(term,evidence):return None
    if v081 and row.get('custom_provenance')=='v081_main_image_evidence_term':
        # The model term was already independently approved against the
        # exact visual/field quote; no XLSX membership is required.
        return dict(row)
    # User v0.7.7: composition / fibre / material words never belong in the
    # title. The sole visual exception is photographed fleece surface or
    # clearly exposed fleece lining (not inferred from the exterior).
    category=evidence.get('product_type','')
    if warmth_allowed(term,category,evidence.get('verified_visual_observations')):
        return dict(row,provenance='当前卫衣品类可用保暖词库属性',
                    evidence_quote='商品品类：'+category)
    if is_material_forbidden(term,evidence.get('verified_visual_observations'),category):
        return None
    # A negative/uncertain photo statement is never positive evidence for a
    # keyword: 'no visible pockets' must NOT approve bank term 'Pockets'.
    import re
    if re.search(r'\b(?:no|not|without|uncertain|unsure|unclear|unknown|unverified|cannot|possibly|maybe|whether|lack|absent)\b',
                 tidy(quote),re.I):
        return None
    facts,documented=_trusted_facts(evidence)
    visual=list((evidence.get('verified_visual_observations') or {}).values())
    hints=[]
    hints.extend(evidence.get('old_title_hints_not_verified') or [])
    if evidence.get('seller_description'):hints.append(evidence.get('seller_description'))
    conflicts=evidence.get('evidence_conflicts') or []
    if not _safe_quote(quote,facts):
        # Relaxed semantic matcher: allow the bank's exact descriptive word
        # to be supported by an affirmative observation even when the model's
        # quote paraphrases the field. Never apply this to material,
        # performance, missing pockets, unobserved construction or a negation.
        term_roots=_term_roots(tidy(term),locale)
        for visual_fact in visual:
            vf=tidy(visual_fact)
            if (not vf or re.search(r'\b(?:no|not|without|unclear|uncertain|maybe|cannot|unverified)\b',vf,re.I)):
                continue
            observed=_term_roots(vf,locale)
            if term_roots and term_roots.issubset(observed) and not(term_roots&STRICT_DOCUMENTED_ROOTS):
                return dict(row, provenance='词库原词＋主图语义匹配',evidence_quote=vf)
        # Style/fit/scene wording from the original ERP description can be a
        # low-risk source only when the photo analysis did not contradict it.
        if not _safe_quote(quote,hints):return None
        low=roots(tidy(term),locale)
        if low & (STRICT_DOCUMENTED_ROOTS|VISUAL_REQUIRED_ROOTS):return None
        for c in conflicts:
            if not isinstance(c,dict):continue
            field=str(c.get('field','')).casefold()
            if any(x in field for x in ('style','fit','scene','occasion')):return None
        provenance='词库原词＋ERP风格/版型/场景线索（图片未见冲突）'
    else:
        low=roots(tidy(term),locale)
        if low & STRICT_DOCUMENTED_ROOTS and not _safe_quote(quote,documented):return None
        if low & VISUAL_REQUIRED_ROOTS and not _safe_quote(quote,visual):return None
        provenance='词库原词＋图片/可信字段核实'
    return dict(row,provenance=provenance,evidence_quote=tidy(quote))


def _validate_match(response, attrs, cores, tails, evidence, product, allow_custom=False,
                    v079=False, v080=False, original_tails=None, v081=False, v085=False, v086=False,v087=False):
    """Resolve AI output back to exact rows; invented strings are discarded."""
    from .title_v071 import phrase
    attr_map={normalized(phrase(x)):x for x in attrs}
    eligible_core_rows=compatible_core_bank(cores,product,evidence) if v080 else _compatible_cores(cores,product,evidence)
    if v081:
        if v087:
            from .policy_v087 import approve_visual_terms as visual_approve
        elif v086:
            from .policy_v086 import approve_visual_terms as visual_approve
        else:
            visual_approve=approve_visual_terms
        visual_attrs=visual_approve(response.get('visual_attribute_suggestions',[]),
                                           evidence,product,'attribute',limit=24)
        visual_cores=visual_approve(response.get('visual_core_suggestions',[]),
                                           evidence,product,'core',limit=12)
        for row in visual_attrs:attr_map.setdefault(normalized(row['phrase']),row)
        old={normalized(x['phrase']) for x in eligible_core_rows}
        eligible_core_rows=list(eligible_core_rows)+[c for c in visual_cores
            if normalized(c['phrase']) not in old]
    else:visual_attrs=[];visual_cores=[]
    core_map={normalized(phrase(x)):x for x in eligible_core_rows}
    tail_map={normalized(phrase(x)):x for x in tails}
    if v079:
        # O(used pair), not O(1,902 bank entries * every pair). The only
        # derived phrases eligible here were submitted by Python's own local
        # pair builder. Reconstruct them from the stored source bank row.
        original_pairs=[]
        if isinstance(response.get('primary_longtails'),list):
            original_pairs.append(response['primary_longtails'])
        original_pairs.extend(response.get('alternate_primary_pairs') or [])
        compatible=eligible_core_rows
        for pair in original_pairs:
            for x in pair if isinstance(pair,list) else []:
                if not isinstance(x,dict) or not x.get('category_replacement'):continue
                base=tail_map.get(normalized(x.get('category_source_phrase','')))
                if base is None:continue
                for candidate in category_replacements(base,compatible,
                        product.get('selected_keyword_category') or product.get('category','')):
                    if normalized(candidate['phrase'])==normalized(x.get('phrase','')):
                        tail_map.setdefault(normalized(candidate['phrase']),candidate)
    if v080:
        original_bank=list(original_tails or [r for r in tails if not r.get('derived_from')])
        # The complete original bank is attached via function-local source rows,
        # as in the existing variant-safe and category-derivative code.
        original_bank=original_bank
        visual=' '.join(str(x) for x in (evidence.get('verified_visual_observations') or {}).values())
        category=product.get('selected_keyword_category') or product.get('category','')
        for pair in ([response.get('primary_longtails')]+list(response.get('alternate_primary_pairs') or [])):
            for item in pair if isinstance(pair,list) else []:
                if (isinstance(item,dict) and item.get('origin_kind')=='v080_source_backed_tail_edit'
                    and audit_derived_tail(item,original_bank,eligible_core_rows,category,visual)):
                    tail_map[normalized(item['phrase'])]=item
    locale=evidence.get('locale','en_GB')
    custom=[]
    if allow_custom:
        custom=approve_custom_longtails(response.get('custom_primary_longtails',[]),
            evidence,product.get('selected_keyword_category') or product.get('category',''),
            product.get('variant_count',1))
    custom_map={normalized(x['phrase']):x for x in custom}
    # AI-made tails can only be used after genuine bank-tail planning failed.
    # Never silently allow them as a primary source on the first pass.
    if custom:
        tail_map.update(custom_map)

    raw_attr_items=response.get('matched_attributes',[]) if isinstance(response.get('matched_attributes'),list) else []
    raw_support_items=response.get('supporting_longtails',[]) if isinstance(response.get('supporting_longtails'),list) else []
    raw_pairs=[]
    first=response.get('primary_longtails',[])
    if isinstance(first,list) and len(first)==2:raw_pairs.append(first)
    for pair in response.get('alternate_primary_pairs',[]) if isinstance(response.get('alternate_primary_pairs'),list) else []:
        if isinstance(pair,list) and len(pair)==2:raw_pairs.append(pair)
    valid_pairs=[];seen_pairs=set()
    if allow_custom and custom:
        entries=list(custom_map.values())
        for ia,x in enumerate(entries):
            for y in entries[ia+1:]:raw_pairs.append([x,y])
        for x in entries:
            for y in list(tail_map.values()):
                if normalized(x['phrase'])!=normalized(y['phrase']):
                    raw_pairs.append([x,y])
    for idx,pair in enumerate(raw_pairs):
        resolved=[];ok=True
        for x in pair:
            p=tidy(x.get('phrase','') if isinstance(x,dict) else x)
            row=tail_map.get(normalized(p))
            if not row:ok=False;break
            if product.get('variant_count',1)>1 and _colour_or_size_phrase(p):ok=False;break
            if (violating_brands(p) or is_material_forbidden(p,evidence.get('verified_visual_observations'),
                                         product.get('selected_keyword_category') or product.get('category',''))):ok=False;break
            if v085:
                if v086:
                    from .policy_v086 import tail_issues
                else:
                    from .policy_v085 import tail_issues
                if tail_issues(p,evidence,product):ok=False;break
            resolved.append({'phrase':phrase(row),
                             'sources':([row['source']] if isinstance(row.get('source'),str) else list(row.get('sources') or row.get('source') or [])),
                             'kind':row.get('kind','longtail'),
                             'custom':bool(row.get('custom',False)),
                             'evidence_quote':row.get('evidence_quote',''),
                             'evidence_source':row.get('evidence_source',''),
                             'derived_from':row.get('derived_from',''),
                             'category_source_phrase':row.get('category_source_phrase',''),
                             'category_replacement':row.get('category_replacement'),
                             'replacement_bank_core':row.get('replacement_bank_core',''),
                             'removed_variant_tokens':row.get('removed_variant_tokens',[]),
                             'origin_kind':row.get('origin_kind',''),
                             'v080_operations':row.get('v080_operations',{})})
        if not ok:continue
        pair_key=tuple(normalized(x['phrase']) for x in resolved)
        if pair_key in seen_pairs:continue
        seen_pairs.add(pair_key)
        opening=' '.join(x['phrase'] for x in resolved)
        if len(opening)>75:continue
        from .longtail_selection import longtail_pair_errors
        if longtail_pair_errors(resolved[0]['phrase'],resolved[1]['phrase'],strict=True,
                                allow_audience_repeat=(v079 or v080)):continue
        pair_roots=(_term_roots(resolved[0]['phrase'],locale)|_term_roots(resolved[1]['phrase'],locale))
        # Choose the pair that leaves the largest number of distinct, supported
        # bank attributes/secondary longtails available for the title extension.
        attr_roots=[]
        for item in raw_attr_items:
            if isinstance(item,dict):
                r=_term_roots(tidy(item.get('phrase','')),locale)
                if r and not r&pair_roots:attr_roots.append(r)
        tail_roots=[]
        for item in raw_support_items:
            p=tidy(item.get('phrase','') if isinstance(item,dict) else item)
            r=_term_roots(p,locale)
            if r and not r&pair_roots:tail_roots.append(r)
        coverage=len(attr_roots)*3+len(tail_roots)+max(0,5-idx)*0.01
        valid_pairs.append((coverage,idx,resolved))
    if not valid_pairs:
        raise AIError('AI没有从当前品类词库选出两条有效且不超过75字符的精准长尾；不允许自拟关键词')
    valid_pairs.sort(key=lambda x:(x[0],-x[1]),reverse=True)
    primary=valid_pairs[0][2]

    matched_attrs=[];seen=set()
    for item in response.get('matched_attributes',[]) if isinstance(response.get('matched_attributes'),list) else []:
        if not isinstance(item,dict):continue
        p=tidy(item.get('phrase',''));q=tidy(item.get('evidence_quote',''))
        key=normalized(p)
        if not key or key in seen or violating_brands(p):continue
        verified=_verify_v073_bank_choice(p,q,attr_map,evidence,locale,v081=v081)
        if verified is None:continue
        verified['priority']=max(1,min(5,int(item.get('priority',3) or 3)))
        verified['match_category']=str(item.get('category') or verified.get('subcategory') or '')
        verified['connector_before']=''
        seen.add(key);matched_attrs.append(verified)
    # A deterministic SECOND chance for exact, positively documented phrases.
    # The model may omit visually obvious source phrases while processing a
    # 2,400+ phrase traffic catalog.  Do not invent terms or infer fibre claims;
    # only literal whole-phrase matches in affirmative observations/fields.
    import re
    positive=[]
    for v in list((evidence.get('verified_visual_observations') or {}).values())+list((evidence.get('documented_attributes') or {}).values()):
        value=tidy(v)
        if not value or re.search(r'\b(?:no|not|without|uncertain|unsure|unclear|unknown|unverified|cannot|possibly|maybe|whether|lack)\b',value,re.I):
            continue
        positive.append(value)
    for bank_row in attrs:
        phrase=tidy(bank_row.get('phrase',''))
        key=normalized(phrase)
        if not key or key in seen:continue
        if product.get('variant_count',1)>1 and _colour_or_size_phrase(phrase):continue
        pattern=re.compile(r'(?<![a-z0-9])'+re.escape(key).replace(r'\ ',r'\s+')+r'(?![a-z0-9])')
        for observation in positive:
            if not pattern.search(normalized(observation)):continue
            verified=_verify_v073_bank_choice(phrase,observation,attr_map,evidence,locale,v081=v081)
            if verified is not None:
                verified['priority']=4
                verified['match_category']=verified.get('subcategory','')
                verified['connector_before']=''
                verified['provenance']='词库原词＋图片/可信字段直接字面核实（遗漏自动补充）'
                matched_attrs.append(verified);seen.add(key)
                break
    if v081:
        for suggested in visual_attrs:
            key=normalized(suggested['phrase'])
            if key not in seen and not evidence_conflict(suggested['phrase'],evidence):
                matched_attrs.append(dict(suggested,match_category='主图AI特征',connector_before=''))
                seen.add(key)
    if (v079 or v080) and sweatshirt_category(product.get('selected_keyword_category') or product.get('category','')):
        added=[]
        for bank_row in attrs:
            key=normalized(bank_row.get('phrase',''))
            if key in seen:continue
            if v081 and evidence_conflict(bank_row.get('phrase',''),evidence):continue
            if not warmth_allowed(bank_row.get('phrase',''),
                                  product.get('selected_keyword_category') or product.get('category',''),
                                  evidence.get('verified_visual_observations')):continue
            if product.get('variant_count',1)>1 and _colour_or_size_phrase(bank_row['phrase']):continue
            entry=dict(bank_row,priority=4,connector_before='',
                       provenance='卫衣类目保暖属性词库原词',
                       evidence_quote='卫衣类目保暖描述')
            matched_attrs.append(entry);seen.add(key);added.append(bank_row['phrase'])
        if not v081:test_event('warmth_bank_expansion',added_count=len(added),examples=added[:20])
    if v085:
        if v086:
            from .policy_v086 import attribute_issues
        else:
            from .policy_v085 import attribute_issues
        filtered=[];rejections={}
        for row in matched_attrs:
            reasons=attribute_issues(row.get('phrase',''),evidence)
            if reasons:
                rejections[row.get('phrase','')]=reasons
            else:filtered.append(row)
        matched_attrs=filtered
        if rejections:test_event('v085_attribute_admission',blocked=rejections,
                                 approved_count=len(filtered))
    matched_attrs.sort(key=lambda x:(x.get('priority',3),-len(x.get('phrase',''))))

    matched_cores=[];seen=set()
    for item in response.get('matched_core_terms',[]) if isinstance(response.get('matched_core_terms'),list) else []:
        p=tidy(item.get('phrase','') if isinstance(item,dict) else item)
        key=normalized(p);row=core_map.get(key)
        if row and key not in seen and not violating_brands(p):
            matched_cores.append(dict(row,priority=(max(1,min(5,int(item.get('priority',3) or 3))) if isinstance(item,dict) else 3)))
            seen.add(key)
    if v081:
        for suggested in visual_cores:
            key=normalized(suggested['phrase'])
            if key not in seen and sweatshirt_core_ok(suggested['phrase'],product,evidence):
                matched_cores.append(dict(suggested));seen.add(key)
    if (v079 or v080) and sweatshirt_category(product.get('selected_keyword_category') or product.get('category','')):
        recovered=[]
        for key in (core_map if v080 else ('sweatshirt','top','jumper','sweaters')):
            if key in core_map and key not in seen:
                matched_cores.append(dict(core_map[key],priority=4));seen.add(key)
                recovered.append(core_map[key]['phrase'])
        if recovered and not v081:test_event('compatible_core_recovery',terms=recovered)
    if not matched_cores:
        # A full 2,000+ keyword catalog may cause the vision matcher to omit
        # even the obvious category A-column core term. Recover only an
        # actually category-compatible bank noun, never fabricate a new core.
        category=str(product.get('selected_keyword_category') or product.get('category','')).casefold()
        preference=('sweatshirt','top','jumper','sweaters') if ('卫衣' in category or 'sweatshirt' in category) else ()
        matched_cores=[dict(core_map[k],priority=4) for k in (core_map if v080 else preference) if k in core_map]
    if not matched_cores:
        raise AIError('词根属性A列没有找到适合当前商品的真实核心商品词；不能用其他服装类别凑长度')
    # Prefer the exact garment class as the final core noun; retain AI's
    # relevant UK synonyms as intermediate cycle nouns where available.
    category_text=(str(product.get('category',''))+' '+str(evidence.get('vision_product_name',''))).casefold()
    if 'sweatshirt' in category_text or '卫衣' in category_text:
        pref={'sweatshirt':0,'jumper':1,'sweaters':2,'top':3}
    elif 'hood' in category_text or '连帽' in category_text:
        pref={'hoodies':0,'sweatshirt':1,'jumper':2,'sweaters':3,'top':4}
    elif 'jacket' in category_text or '夹克' in category_text:
        pref={'jacket':0,'top':3}
    else:pref={}
    matched_cores.sort(key=lambda x:(pref.get(normalized(x.get('phrase','')),99),x.get('priority',3)))

    support=[];seen=set(normalized(x['phrase']) for x in primary)
    def gender_mentions(text):
        return len([x for x in normalized(text).split() if x in {'women','womens','woman','ladies','lady'}])
    gender_used=sum(gender_mentions(x['phrase']) for x in primary)
    for item in raw_support_items:
        p=tidy(item.get('phrase','') if isinstance(item,dict) else item)
        key=normalized(p);row=tail_map.get(key)
        if not row or key in seen:continue
        if is_material_forbidden(p,evidence.get('verified_visual_observations')):continue
        if v085:
            if v087:
                from .policy_v087 import tail_issues
            elif v086:
                from .policy_v086 import tail_issues
            else:
                from .policy_v085 import tail_issues
            if tail_issues(p,evidence,product):continue
        if product.get('variant_count',1)>1 and _colour_or_size_phrase(p):continue
        gm=gender_mentions(p)
        if v080 and gm and gender_used:
            # A supporting source longtail is still useful after removing its
            # duplicated gender token, so retain a verifiable derivative.
            cleaned=derived_tail(row,original_tails or tails,eligible_core_rows,
                product.get('selected_keyword_category') or product.get('category',''),
                remove_gender=True,
                facts=' '.join(str(x) for x in (evidence.get('verified_visual_observations') or {}).values()))
            if cleaned:
                row=cleaned;p=cleaned['phrase'];key=normalized(p);gm=0
            else:continue
        elif not v080 and gender_used+gm>3:continue
        if key in seen or violating_brands(p):continue
        support.append(dict(row,priority=(max(1,min(5,int(item.get('priority',2) or 2))) if isinstance(item,dict) else 2),
                            connector_before=''))
        gender_used+=gm
        seen.add(key)
    support.sort(key=lambda x:(x.get('priority',2),-len(x.get('phrase',''))))

    hero=tidy(response.get('hero_attribute',''))
    if normalized(hero) not in {normalized(x['phrase']) for x in matched_attrs}:hero=''
    if v081 and response.get('_excluded_terms'):
        barred=set(response.get('_excluded_terms') or [])
        matched_attrs=[x for x in matched_attrs if normalized(x['phrase']) not in barred]
        matched_cores=[x for x in matched_cores if normalized(x['phrase']) not in barred]
        support=[x for x in support if normalized(x['phrase']) not in barred]
        if normalized(hero) in barred:hero=''
    return primary,matched_attrs,matched_cores,support,hero


def _term_roots(term,locale):
    return _canonical_roots(term,locale)-GENERIC_ROOTS


def _build_candidates(attrs, cores, support, primary, hero, locale):
    """Preserve the complete verified pool. Do NOT greedily lock roots."""
    opening=' '.join(x['phrase'] for x in primary)
    if hero:opening+=' '+hero
    from .compose_v076 import phrase_roots
    locked=phrase_roots(opening,locale)
    candidates=[]
    for kind,rows in [('attribute',attrs),('core',cores[1:]),('longtail',support)]:
        for row in rows:
            p=tidy(row.get('phrase',''))
            if p and not(phrase_roots(p,locale)&locked):
                candidates.append({'type':kind,'phrase':p,
                                   'priority':row.get('priority',3),
                                   'subcategory':row.get('subcategory',''),
                                   'connector_before':''})
    return candidates,[x for x in attrs if not(phrase_roots(x['phrase'],locale)&locked)],tidy(cores[0]['phrase']) if cores else ''


def _compose_title(primary, hero, sequence, ending, locale='en_GB'):
    from .compose_v076 import plan_single_pair
    # Compatibility wrapper: the production path plans alternative core endings.
    core=[{'phrase':ending,'priority':1}]
    core +=[x for x in sequence if x['type']=='core']
    attrs=[x for x in sequence if x['type']=='attribute']
    supports=[x for x in sequence if x['type']=='longtail']
    title,front,selected,parts,hero_used,_=plan_single_pair(
        primary,attrs,core,supports,hero,locale,ending_only=ending)
    return title,front,selected,parts,hero_used


def _choose_composition(primary,hero,sequence,ending,locale='en_GB'):
    return _compose_title(primary,hero,sequence,ending,locale)


def _plan_all_pairs(match,evidence,attrs_bank,cores_bank,tails_bank,product,
                    allow_custom=False,exclude_title='',v079=False,v080=False,original_tails=None,
                    v081=False,v082=False,v083=False,v084=False,excluded_phrases=None,review_pool=None,v085=False,v086=False,v087=False):
    """Choose the best ACTUALLY feasible pair/core, not the highest raw match score."""
    from .compose_v076 import plan_single_pair
    import copy
    combos=[];seen=set()
    excluded_keys={normalized(x) for x in (excluded_phrases or []) if x}
    if v086:
        from .policy_v086 import phrase_is_rejected
    if v081 and excluded_keys:
        # Don't ask AI to re-select phrases it explicitly rejected. Keep
        # evidence and provenance intact; filter only the candidate arrays.
        match=dict(match)
        match['_excluded_terms']=excluded_keys
        for field in ('matched_attributes','matched_core_terms','supporting_longtails'):
            match[field]=[x for x in (match.get(field) or [])
                if (not phrase_is_rejected(x.get('phrase','') if isinstance(x,dict) else x,excluded_keys) if v086
                    else normalized(x.get('phrase','') if isinstance(x,dict) else x) not in excluded_keys)]
    raw=[match.get('primary_longtails')]+list(match.get('alternate_primary_pairs') or [])
    from .constraint_title_v134 import holiday_issues
    holiday_facts={k:(v if isinstance(v,dict) else {'value':v,'confidence':'high'}) for k,v in (evidence.get('verified_visual_observations') or {}).items()}
    from .testlog_v078 import replay_snapshot
    replay_snapshot('sweatshirt_source_bank',[{**r,'role':role} for role,rows in (('attribute',attrs_bank),('core',cores_bank),('longtail',original_tails or tails_bank)) for r in rows],holiday_facts)

    if allow_custom:
        custom=approve_custom_longtails(match.get('custom_primary_longtails',[]),
            evidence,product.get('selected_keyword_category') or product.get('category',''),
            product.get('variant_count',1))
        for ia,x in enumerate(custom[:6]):
            for y in custom[ia+1:6]:raw.append([x,y])
        existing=[r for pair in raw if isinstance(pair,list) for r in pair]
        for x in custom[:6]:
            for other in existing[:8]:
                if normalized(x.get('phrase',''))!=normalized(other.get('phrase','') if isinstance(other,dict) else other):
                    raw.append([x,other])
    if v079:
        from itertools import combinations
        from .longtail_selection import longtail_pair_errors
        # Retain the original source row AND a verified, category-safe variant.
        # e.g. the second 'Sweatshirt' in a pair may become a real A-column
        # 'Top', never a made-up core noun or an unrelated garment type.
        source_by_name={normalized(r.get('phrase','')):r for r in tails_bank}
        compatible=_compatible_cores(cores_bank,product,evidence)
        candidates=list(raw)
        extra=[]
        for pair in candidates:
            if not isinstance(pair,list) or len(pair)!=2:continue
            for idx in (1,0):
                obj=pair[idx]
                key=normalized(obj.get('phrase','') if isinstance(obj,dict) else obj)
                base=source_by_name.get(key)
                if base is None:continue
                for variant in category_replacements(base,compatible,
                            product.get('selected_keyword_category') or product.get('category','')):
                    transformed=list(pair);transformed[idx]=variant
                    if len(' '.join(x.get('phrase','') if isinstance(x,dict) else str(x)
                                    for x in transformed))>75:continue
                    if longtail_pair_errors(
                        transformed[0].get('phrase','') if isinstance(transformed[0],dict) else transformed[0],
                        transformed[1].get('phrase','') if isinstance(transformed[1],dict) else transformed[1],
                        strict=True,allow_audience_repeat=True):continue
                    extra.append(transformed)
                    test_event('category_tail_replacement',original=base['phrase'],
                               replacement=variant['phrase'],core_word=variant['category_replacement']['to'],
                               source_count=len(variant.get('sources') or []))
                    if len(extra)>=65:break
                if len(extra)>=65:break
            if len(extra)>=65:break
        # Generate NEW pairings locally from the actual AI-matched bank longtails.
        # No extra image or text-model call. Avoid Cartesian pairing 1,902 rows.
        chosen=[];seen_names=set()
        for item in ([x for p in candidates if isinstance(p,list) for x in p]
                     +list(match.get('supporting_longtails') or [])):
            text=tidy(item.get('phrase','') if isinstance(item,dict) else item)
            key=normalized(text)
            if key and key in source_by_name and key not in seen_names:
                chosen.append(source_by_name[key]);seen_names.add(key)
            if len(chosen)>=22:break
        for x,y in combinations(chosen,2):
            if len(extra)>=90:break
            if len(x['phrase']+' '+y['phrase'])>75:continue
            if not longtail_pair_errors(x['phrase'],y['phrase'],strict=True,
                                        allow_audience_repeat=True):
                extra.append([x,y])
        raw=candidates[:6]+extra+candidates[6:]
        test_event('local_pair_replanning',model_pairs=len(candidates),
                   local_or_replaced_pairs=len(extra),candidate_bank_longtails=len(chosen),
                   requires_additional_ai_calls=False)
    if v080:
        from .policy_v080 import expand_source_pairs
        raw,source_stats=expand_source_pairs(raw,match,tails_bank,
            original_tails or tails_bank,
            compatible_core_bank(cores_bank,product,evidence),
            product,evidence)
        test_event('v080_source_pair_planning',**source_stats)
    # v085: construct a few independently quotable multi-word descriptions
    # from already captured photo facts, without another AI call. Preserve
    # them in the match source snapshot so export validates them identically.
    if v085:
        from .policy_v085 import image_attribute_expansions
        proposals=image_attribute_expansions(evidence)
        if v087:
            from .policy_v087 import visual_photo_expansions
            proposals=proposals+visual_photo_expansions(evidence)
        old=list(match.get('visual_attribute_suggestions') or [])
        names={normalized(x.get('phrase','')) for x in old if isinstance(x,dict)}
        new=[x for x in proposals if normalized(x['phrase']) not in names]
        if new:
            match['visual_attribute_suggestions']=old+new
            test_event('v085_verified_visual_expansion_proposals',count=len(new),
                       phrases=[x['phrase'] for x in new],additional_api_calls=False)
            if v087:
                from .policy_v087 import audit_visual_terms as photo_audit
                accepted,decisions=photo_audit(match['visual_attribute_suggestions'],evidence,product,'attribute')
                test_event('v087_photo_attribute_audit',
                           total_proposed=len(match['visual_attribute_suggestions']),
                           accepted=[x['phrase'] for x in accepted],
                           decisions=decisions,
                           note='AI原始建议与本地照片结构建议逐项核验；非Excel原词')
    # v085: shared picture-fact gate BEFORE expensive title searches.
    if v085:
        if v087:
            from .policy_v087 import tail_issues, rank_bank_tails
        elif v086:
            from .policy_v086 import tail_issues, rank_bank_tails
        else:
            from .policy_v085 import tail_issues, rank_bank_tails
        from .longtail_selection import longtail_pair_errors
        clean=[];declined={};dupes=set()
        from .source_tail_v132 import has_gender
        for pair in raw:
            if not isinstance(pair,list) or len(pair)!=2:continue
            pair=list(pair)
            if not has_gender(pair[0].get('phrase','') if isinstance(pair[0],dict) else pair[0]) and has_gender(pair[1].get('phrase','') if isinstance(pair[1],dict) else pair[1]):pair.reverse()
            phrases=[tidy(x.get('phrase','') if isinstance(x,dict) else x) for x in pair]
            causes=[cause for p in phrases for cause in tail_issues(p,evidence,product)]
            if not has_gender(phrases[0]):causes.append('first_tail_missing_gender')
            from .policy_v080 import AUDIENCE as AUDIENCE_PATTERN
            if sum(len(AUDIENCE_PATTERN.findall(p)) for p in phrases)>1:
                causes.append('untrimmed_multiple_audience_terms')
            if v086 and excluded_keys and any(phrase_is_rejected(p,excluded_keys) for p in phrases):
                causes.append('reviewer_rejected_source_or_derivative')
            if causes:
                for cause in causes:declined[cause]=declined.get(cause,0)+1
                continue
            key=tuple(map(normalized,phrases))
            if key in dupes:continue
            dupes.add(key);clean.append(pair)
        fallback,recall=rank_bank_tails(tails_bank,evidence,product,limit=max(1,len(tails_bank)))
        specific,specific_diag=recall_specific_tails(tails_bank,evidence,product,limit=max(1,len(tails_bank)))
        # Recall the complete evidence-supported vocabulary even when an old
        # lexical shortlist placed those precise items after generic ones.
        recall_seen={normalized(x['phrase']) for x in fallback}
        fallback=list(fallback)+[x for x in specific if normalized(x['phrase']) not in recall_seen]
        test_event('v093_full_bank_distinctive_recall',**specific_diag)
        supplementary=[]
        from itertools import combinations
        from .source_tail_v132 import order_gender_first,has_gender
        core_verified=compatible_core_bank(cores_bank,product,evidence)
        positive=' '.join(str(x) for x in (evidence.get('verified_visual_observations') or {}).values())
        # Cache each deletion once per source, not once per Cartesian pair.
        trimmed={}
        for entry in fallback:
            if has_gender(entry['phrase']):
                candidate=derived_tail(entry,original_tails or tails_bank,core_verified,
                    product.get('selected_keyword_category') or product.get('category',''),remove_gender=True,facts=positive)
                if candidate and not tail_issues(candidate['phrase'],evidence,product):trimmed[normalized(entry['phrase'])]=candidate
        for first,second in combinations(fallback,2):
            a,b=order_gender_first(first,second)
            if not has_gender(a['phrase']):continue
            if has_gender(b['phrase']):
                b=trimmed.get(normalized(b['phrase']))
                if b is None:continue
            left,right=a['phrase'],b['phrase']
            if len(left+' '+right)>75:continue
            # Every recalled row has already passed the complete v086/v087
            # tail gate; do not repeat expensive checks O(n squared).
            if v086 and excluded_keys and (phrase_is_rejected(left,excluded_keys) or phrase_is_rejected(right,excluded_keys)):continue
            if longtail_pair_errors(left,right,strict=True,allow_audience_repeat=True):continue
            from .policy_v080 import AUDIENCE as AUDIENCE_PATTERN
            if len(AUDIENCE_PATTERN.findall(left))+len(AUDIENCE_PATTERN.findall(right))>1:
                continue
            key=(normalized(left),normalized(right))
            if key in dupes:continue
            dupes.add(key);supplementary.append([a,b])
        # Rank all local pairs by observed details rather than workbook order.
        # Exhaustively score every eligible pair assembled from the complete
        # truth-gated source bank. The 240 cap is only the expensive full-title
        # composition budget AFTER all pairs have been compared and ranked.
        holiday_pairs=[p for p in clean+supplementary if not holiday_issues(p[0].get("phrase", "") if isinstance(p[0],dict) else p[0],holiday_facts)]
        raw,rank_audit=prioritize_pairs(holiday_pairs,evidence,product,limit=240)
        test_event('v093_dual_tail_ranking',**rank_audit)
        test_event('v085_tail_preflight',model_and_derived_pairs=len(clean),
                   rejected_reasons=declined,**recall,
                   source_backed_fallback_pairs=len(supplementary),
                   full_bank_tail_rows=len(tails_bank),
                   exhaustive_pair_scoring=True,
                   title_composition_budget=240)
    # Extraction is purely evidence + source based, so compute it once per
    # parent SKU; individual pairs then enforce no-reuse against their opening.
    extracted_candidates=extract_attribute_rows(original_tails or tails_bank,evidence,product) if v085 else []
    validated_pair_count=0
    for raw_pair in raw:
        if not isinstance(raw_pair,list) or len(raw_pair)!=2:continue
        if holiday_issues(raw_pair[0].get("phrase", "") if isinstance(raw_pair[0],dict) else raw_pair[0],holiday_facts):continue
        key=tuple(normalized(x.get('phrase','') if isinstance(x,dict) else x) for x in raw_pair)
        if key in seen:continue
        seen.add(key)
        if excluded_keys and any((phrase_is_rejected(x.get('phrase','') if isinstance(x,dict) else x,excluded_keys) if v086
                                  else normalized(x.get('phrase','') if isinstance(x,dict) else x) in excluded_keys)
                                  for x in raw_pair):continue
        response=dict(match,primary_longtails=raw_pair,alternate_primary_pairs=[])
        try:
            primary,attrs,cores,support,hero=_validate_match(response,attrs_bank,cores_bank,tails_bank,evidence,product,allow_custom=allow_custom,v079=v079,v080=v080,original_tails=original_tails,v081=v081,v085=v085,v086=v086,v087=v087)
        except AIError as exc:
            if len(seen)<=32:
                from .longtail_selection import longtail_pair_errors
                pair_phrases=[x.get('phrase','') if isinstance(x,dict) else str(x) for x in raw_pair]
                reasons=longtail_pair_errors(*pair_phrases,strict=True,
                                             allow_audience_repeat=(v079 or v080))
                if len(' '.join(pair_phrases))>75:reasons.append('前段双长尾超过75字符')
                if not reasons:reasons=['词库来源、变体、材质或真实商品证据未通过']
                test_event('pair_rejected',pair=pair_phrases,reason=str(exc)[:300],
                           specific_reasons=reasons)
            continue
        if v080 and validated_pair_count >= (240 if v085 else 36):
            continue
        if v079 and not v080 and validated_pair_count>=24:
            continue
        validated_pair_count+=1
        if v085:
            already={normalized(a.get('phrase','')) for a in attrs}
            attrs=attrs+[a for a in extracted_candidates if normalized(a['phrase']) not in already]
            if validated_pair_count==1:
                test_event('v093_longtail_attribute_candidates',
                           count=len(extracted_candidates),examples=[x['phrase'] for x in extracted_candidates[:12]],
                           policy='only source literal phrase + real evidence; no repeat allowed')
        if v084 and validated_pair_count==1:
            test_event('v084_verified_attribute_pool',
                       count=len(attrs),attributes=[{'phrase':x.get('phrase',''),
                            'source':x.get('source') or x.get('sources',[]),
                            'evidence_quote':x.get('evidence_quote',''),
                            'provenance':x.get('provenance',''),
                            'priority':x.get('priority',3)} for x in attrs],
                       usable_cores=[x.get('phrase','') for x in cores],
                       note='校验通过的属性池；实际入标题的词另见 v084_final_attribute_usage')
        result=plan_single_pair(primary,attrs,cores,support,hero,evidence.get('locale','en_GB'),
                                allow_audience_repeat=(v079 or v080),enforce_natural_runs=(v079 or v080),
                                verified_evidence=evidence if v081 else None,
                                max_mid_cores=None if v083 else (4 if v082 else 2),
                                allow_category_ending_repeat=v085,
                                dynamic_core_count=v083,v085=v085)
        title,front,selected,parts,hero_used,stats=result
        if len(seen)<=16:
            test_event('pair_evaluated',pair=[x['phrase'] for x in primary],
                       characters=len(title),matched_attributes=len(attrs),
                       matched_cores=len(cores),supporting_longtails=len(support),
                       excluded_by_opening=stats.get('excluded_by_opening_count',0),
                       considered_states=stats.get('considered_states',0),
                       used_mid_cores=stats.get('mid_core_terms_used',0),
                       verified_core_candidates=stats.get('verified_core_candidates',0),
                       core_count_limit=stats.get('core_count_limit'),
                       search_budget_exhausted=stats.get('search_budget_exhausted',False))
        # Prefer a genuinely compliant length before any match/ranking score.
        valid=TITLE_MIN<=len(title)<=TITLE_MAX
        # After satisfying the hard gates, prefer a shorter generic tail and
        # more specific, evidence-backed visual attributes.
        quality=pair_quality(primary,evidence) if v085 else {'score':0,'coverage':0,'generic_penalty':0}
        # Valid length remains mandatory, but photo-supported uniqueness
        # outranks proximity to 187 and unrelated filler length.
        score=(int(valid),quality['score'],quality['coverage'],
               -quality['generic_penalty'],-abs(len(title)-187) if valid else len(title),
               sum(x['type']=='attribute' for x in selected),
               -sum(x['type']=='longtail' for x in selected))
        combos.append((score,result,primary,attrs,cores,support,hero))
        # v093: no early-exit merely because 3 length-valid generic pairs appeared.
        # Finish the evidence-ranked shortlist so the final comparison can select
        # a more recognisable, non-template opening.
    if not combos:
        test_event('planner_error',reason='没有任何双长尾组合通过来源和结构核验',
                   raw_pair_count=len(raw),examined=len(seen),allow_custom=allow_custom)
        raise AIError('AI未匹配到有效的双长尾、真实属性和核心词组合；可在无合适词库长尾时启用经图片证据核实的AI自拟长尾')
    # Shared standard model recovery for the old sweatshirt writer's already
    # evidence-approved pair-specific pools. No refill or exception is used.
    if v085 and not any(x[0][0] for x in combos):
        from .sweatshirt_constraint_v134 import recover_pair
        import time
        deadline_v134=time.monotonic()+6
        for _,old_result,primary,attrs,cores,support,hero in sorted(combos,key=lambda x:x[0],reverse=True):
            left=deadline_v134-time.monotonic()
            if left<=0:break
            solved,diag=recover_pair(primary,attrs,cores,evidence,timeout=min(left,2))
            test_event('v134_sweatshirt_constraint',**diag)
            if solved:
                q=pair_quality(primary,evidence)
                score=(1,q['score'],q['coverage'],-q['generic_penalty'],-abs(len(solved[0])-187),sum(x['type']=='attribute' for x in solved[2]),0)
                combos.append((score,solved,primary,attrs,cores,support,hero))
                break
    # v0.8.2: first try a bounded, fully source-verified ATTRIBUTE refill.
    # It preserves the two opening longtails and the last source-backed core.
    # This happens BEFORE category/core reuse and BEFORE extra AI calls.
    if v082 and not any(x[0][0] for x in combos):
        if v084:
            from .attribute_refill_v084 import refill_short_plan
        else:
            from .attribute_refill_v082 import refill_short_plan
        targets=sorted(enumerate(combos),key=lambda z:z[1][0],reverse=True)[:5]
        for idx,(_,old_result,primary,attrs,cores,support,hero) in targets:
            if v084:
                # Old planner can report an EMPTY result without trying any
                # attributes. Recover a valid short seed if possible.
                refill=refill_short_plan(old_result,attrs,evidence,evidence.get('locale','en_GB'),
                    primary=primary,ending=cores[0] if cores else None,
                    v085=v085,max_expansions=(1200 if v085 else 2200))
            else:
                refill=refill_short_plan(old_result,attrs,evidence,evidence.get('locale','en_GB'))
            info=refill[5].get('attribute_refill') or {}
            test_event('v084_attribute_repair' if v084 else 'v082_attribute_refill',
                       pair=[r['phrase'] for r in primary],
                       original_characters=info.get('original_characters'),
                       candidate_attributes=info.get('candidate_attributes'),
                       eligible_attributes=info.get('eligible_attributes'),
                       added=info.get('added'),removed=info.get('removed'),
                       replacements=info.get('replacements'),reordered=info.get('reordered'),
                       rejection_counts=info.get('rejection_counts'),
                       pool_rejection_counts=info.get('pool_rejection_counts'),
                       blocked_by_fixed_opening_or_core=info.get('blocked_by_fixed_opening_or_core'),
                       blocked_by_fixed_examples=info.get('blocked_by_fixed_examples'),
                       expansions=info.get('expansions'),
                       best_reachable_characters=info.get('best_reachable_characters'),
                       result_characters=info.get('result_characters'),
                       reason=info.get('reason'))
            if v085 and len(refill[0]) < TITLE_MIN and not old_result[0] and cores:
                # A failed first ending is not evidence that no category core works.
                for candidate_end in cores[1:5]:
                    attempt=refill_short_plan(old_result,attrs,evidence,evidence.get('locale','en_GB'),
                        primary=primary,ending=candidate_end,v085=True,max_expansions=800)
                    if len(attempt[0])>len(refill[0]):refill=attempt
            if TITLE_MIN<=len(refill[0])<=TITLE_MAX:
                q=pair_quality(primary,evidence) if v085 else {'score':0,'coverage':0,'generic_penalty':0}
                fresh=(1,q['score'],q['coverage'],-q['generic_penalty'],
                       -abs(len(refill[0])-187),
                       sum(x['type']=='attribute' for x in refill[2]),
                       -sum(x['type']=='longtail' for x in refill[2]))
                combos[idx]=(fresh,refill,primary,attrs,cores,support,hero)
    # Second-stage LOCAL rescue: only if ALL standard non-reusing titles are
    # shorter than 180. Allow ONE final generic category/core reuse, or TWO
    # well-separated occurrences of one genuine bank core. Never repeat a
    # specific feature, or use an unrelated garment to pad the character count.
    if not any(x[0][0] for x in combos):
        for score,result,primary,attrs,cores,support,hero in sorted(combos,key=lambda x:x[0],reverse=True)[:6]:
            relaxed=plan_single_pair(primary,attrs,cores,support,hero,
                   evidence.get('locale','en_GB'),max_states=600,max_steps=19,
                   allow_category_ending_repeat=True,allow_core_repeat=True,
                   allow_audience_repeat=(v079 or v080),enforce_natural_runs=(v079 or v080),
                   verified_evidence=evidence if v081 else None,
                   max_mid_cores=None if v083 else (4 if v082 else 2),
                                dynamic_core_count=v083,v085=v085)
            best_title,_,chosen,_,_,rstats=relaxed
            if not TITLE_MIN<=len(best_title)<=TITLE_MAX:continue
            repeated=int(bool(rstats.get('core_repeat_exception')))
            q=pair_quality(primary,evidence) if v085 else {'score':0,'coverage':0,'generic_penalty':0}
            relaxed_score=(1,q['score'],q['coverage'],-q['generic_penalty'],
                           -repeated,-abs(len(best_title)-187),
                           sum(x['type']=='attribute' for x in chosen),
                           -sum(x['type']=='longtail' for x in chosen))
            combos.append((relaxed_score,relaxed,primary,attrs,cores,support,hero))
    combos.sort(key=lambda x:x[0],reverse=True)
    if review_pool is not None and v081:
        review_pool.extend(combos[:6])
    if exclude_title:
        from .title_v073 import same_title
        alternatives=[c for c in combos if c[1][0] and not same_title(c[1][0],exclude_title)
                      and TITLE_MIN <= len(c[1][0]) <= TITLE_MAX]
        if not alternatives:
            raise AIError('没有第二条不同的合规标题候选')
        combos=alternatives
    _,result,primary,attrs,cores,support,hero=combos[0]
    if v085:
        result[5]['v093_longtail_selection']={
            'selection_policy':'evidence_first_not_first_valid',
            'evaluated_compositions':len(combos),
            'chosen_pair':[x.get('phrase','') for x in primary],
            'chosen_quality':pair_quality(primary,evidence),
            'top_valid_pairs':[{'pair':[p.get('phrase','') for p in item[2]],
                                'score':item[0][1],'length':len(item[1][0])}
                               for item in combos if item[0][0]][:5]}
    # Keep chosen ending core at index 0 for _make_assigned compatibility.
    ending=tidy(result[3][-1]['phrase']) if result[3] and result[3][-1]['type']=='ending_core' else ''
    cores=sorted(cores,key=lambda c:0 if normalized(c['phrase'])==normalized(ending) else 1)
    return result,primary,attrs,cores,support,hero,len(combos)

def _make_assigned(product,evidence,banks,primary,attrs,cores,support,hero,title,front,selected,
                   composition_parts,hero_used,match_summary,uncertainties,others,v081=False):
    extension=title[len(front):].strip() if title.casefold().startswith(front.casefold()) else ''
    used_attrs=[x['phrase'] for x in selected if x['type']=='attribute']
    if hero_used:used_attrs.insert(0,hero_used)
    used_support=[x['phrase'] for x in selected if x['type']=='longtail']
    used_cores=[x['phrase'] for x in selected if x['type']=='core']
    ending=tidy(cores[0]['phrase']) if cores else ''
    extracted_used=[r for r in attrs if r.get('origin_kind')=='v093_longtail_attribute'
                    and normalized(r.get('phrase','')) in {normalized(x) for x in used_attrs}]
    assigned={
        'copy_mode':COPY_MODE_V073,'writer_rule_version':VERSION_V081 if v081 else VERSION_V080,
        'title_longtails':primary,'mobile_title':front,'extension':extension,
        'hero_feature':hero_used,'used_bank_attributes':used_attrs,
        'used_supporting_longtails':used_support,'used_core_terms':used_cores,
        'ending_core':ending,'composition_parts':composition_parts,
        'core_reuse_exception':bool(composition_parts and composition_parts[-1].get('reuse_exception')),
        'core_reuse_kind':composition_parts[-1].get('repeat_kind','') if composition_parts else '',
        'bank_attribute_terms':banks['attribute']+extracted_used,
        'bank_longtail_terms':banks['longtails'] + [dict(x,source=x.get('sources',[])) for x in primary if x.get('custom')]
            + [dict(x,source=x.get('sources',[])) for x in primary+support if x.get('category_replacement') or x.get('v080_operations')],
        'original_longtail_terms':banks.get('original_longtail_terms',banks['longtails']),
        'bank_core_terms':banks['core'],
        'custom_attributes':([r for r in banks['attribute'] if r.get('custom_provenance')=='v081_main_image_evidence_term' and normalized(r['phrase']) in {normalized(a) for a in used_attrs}] if v081 else []),
        'custom_keywords':([r for r in banks['core'] if r.get('custom_provenance')=='v081_main_image_evidence_term' and normalized(r['phrase']) in {normalized(a) for a in used_cores+[ending]}] if v081 else []),
        'custom_longtails':[x for x in primary if x.get('custom')],
        'allow_custom_longtail_v077':bool(any(x.get('custom') for x in primary)),
        'no_custom_attributes_or_keywords':(not any(x.get('custom') for x in primary) if not v081 else False),
        'attribute_policy':('词库优先＋经主图/可信字段引用证实的AI属性/核心词，来源明确并二次核查' if v081 else 'AI只识图并匹配词库原词；软件按选词结果组合，不生成自拟属性/关键词'),
        'composition_method':'本地全词库预筛+AI候选词匹配；Python全局组合',
        'matched_attribute_count':len(attrs),'matched_core_count':len(cores),
        'matched_supporting_longtail_count':len(support),
        'matched_attributes':attrs,'matched_cores':cores,'matched_supporting_longtails':support,
        'variant_count':product.get('variant_count',1),
        'match_summary':match_summary,'evidence':evidence,
        'longtail_attribute_extractions':extracted_used,
        'family_skus':product.get('member_skus',[product['sku']]),
        'uncertainties':list(dict.fromkeys(uncertainties or [])),
        'semantic_review':{'pass':False,'problems':['等待最终标题语义审稿'],'unsupported_claims':[]}
    }
    return assigned

def _effective_banks_v081(banks,match,evidence,product,v086=False,v087=False):
    """Build a per-SKU *source snapshot*, never mutate the imported bank.

    A model word does not become an imported word. Its independent provenance
    is the exact affirmative main-photo/field observation.
    """
    combined=dict(banks)
    if v087:
        from .policy_v087 import approve_visual_terms as visual_approve
    elif v086:
        from .policy_v086 import approve_visual_terms as visual_approve
    else:
        visual_approve=approve_visual_terms
    for role,field,key,cap in (('attribute','visual_attribute_suggestions','attribute',24),
                               ('core','visual_core_suggestions','core',12)):
        extra=visual_approve(match.get(field) or [],evidence,product,role,limit=cap)
        current=list(banks.get(key) or []);seen={normalized(x.get('phrase','')) for x in current}
        current.extend(x for x in extra if normalized(x.get('phrase','')) not in seen)
        combined[key]=current
    return combined


def _review_rejected_words(semantic, assigned):
    """Only ban explicit reviewer words that exist in this exact candidate.
    AI's free-text explanation is not trusted as a list of complete phrases.
    """
    proposed=semantic.get('rejected_phrases') or semantic.get('unsupported_terms') or []
    if not isinstance(proposed,list):proposed=[]
    allowed={normalized(x.get('phrase','')) for x in assigned.get('composition_parts') or []}
    rejected={normalized(x) for x in proposed if isinstance(x,str) and normalized(x) in allowed}
    return rejected


def _quality_review_v073(cfg,evidence,selection,draft,assigned):
    """Review a software-composed bank phrase title; never rewrite it."""
    prompt="""You are a native British English Amazon apparel title reviewer.
This title is intentionally assembled by software from a mix of authentic
seller-bank keywords and separately verified main-photo/field attribute phrases. It is NOT supposed to be a full grammatical sentence. The intended
structure is: two precise longtails first, then bank attributes in pairs with
an appropriate core product noun, with any additional exact bank phrases
before the final core noun. Terms are separated by spaces and there are no
commas. Do NOT reject merely because the title is phrase-based or lacks a verb.

Judge only these points:
1. Does the phrase order still read like a recognisable UK Amazon product title?
2. Are any selected terms contradictory, obviously irrelevant, or unnatural
   when placed next to one another?
3. Does it repeat the same feature or sound like a meaningless keyword pile?
4. Does it contain image-analysis notes, uncertain language, or claims not
   supported by the supplied evidence?
5. Is the first part understandable on mobile, without a dangling connector?

Do not write or rewrite the title. Do not ask for commas or a full sentence.
The Python program has already checked the 180–195 character range, source
provenance (either seller-bank exact phrase OR independently checked main-photo
visual AI phrase), root reuse and final core noun. Only the product class is
allowed to decide whether a phrase fits; a bank entry is not proof of fact.
If you reject, return `rejected_phrases` listing exact phrases from the supplied
candidate responsible for the error. Do not blacklist all noun phrases merely
because one phrase is wrong; e.g. Top may be valid while Bolero is not.
Return JSON only:
{"pass":true,"problems":[],"unsupported_claims":[],"rejected_phrases":[],"confidence":90}
If the title is acceptable as an Amazon SEO title, pass=true even though it is
not a full sentence. Only reject a genuine contradiction, unnatural phrase
sequence or unsupported claim."""
    from .title_policy_v133 import prompt_for
    response=_json_call(cfg,prompt+prompt_for('sweatshirt'),{
        'locale':evidence.get('locale','en_GB'),
        'primary_longtails':selection.get('title_longtails',[]),
        'matched_visual_facts':evidence.get('verified_visual_observations') or {},
        'documented_fields':evidence.get('documented_attributes') or {},
        'selected_bank_attributes':assigned.get('used_bank_attributes') or [],
        'selected_supporting_longtails':assigned.get('used_supporting_longtails') or [],
        'selected_core_terms':(assigned.get('used_core_terms') or [])+[assigned.get('ending_core','')],
        'title':draft.get('title',''),'mobile_opening':draft.get('mobile_title','')
    },max_tokens=600,stage='v0.7.3 词库组合标题自然度审核')
    if not isinstance(response,dict) or response.get('pass') not in (True,False):
        raise AIError('标题自然度审核没有返回明确结论')
    return response


def _merge_match_responses(first, second):
    """Merge a supplemental exact-bank match pass without changing the first opening."""
    merged=dict(first)
    merged['primary_longtails']=first.get('primary_longtails') or second.get('primary_longtails') or []
    for field in ('matched_attributes','matched_core_terms','supporting_longtails','custom_primary_longtails',
                  'visual_attribute_suggestions','visual_core_suggestions'):
        values=[];seen=set()
        for item in list(first.get(field) or [])+list(second.get(field) or []):
            phrase=item.get('phrase','') if isinstance(item,dict) else item
            key=normalized(phrase)
            if key and key not in seen:values.append(item);seen.add(key)
        merged[field]=values
    pairs=[];seen=set()
    for pair in list(first.get('alternate_primary_pairs') or [])+([second.get('primary_longtails')] if second.get('primary_longtails') else [])+list(second.get('alternate_primary_pairs') or []):
        key=tuple(normalized(x.get('phrase','') if isinstance(x,dict) else x) for x in pair) if isinstance(pair,list) else ()
        if key and key not in seen:pairs.append(pair);seen.add(key)
    merged['alternate_primary_pairs']=pairs
    visual=dict(first.get('visual_observations') or {})
    for k,v in (second.get('visual_observations') or {}).items():visual.setdefault(k,v)
    merged['visual_observations']=visual
    merged['uncertainties']=list(dict.fromkeys((first.get('uncertainties') or [])+(second.get('uncertainties') or [])))
    conflict_map={json.dumps(x,ensure_ascii=False,sort_keys=True):x for x in
        (first.get('conflicts') or [])+(second.get('conflicts') or [])}
    merged['conflicts']=list(conflict_map.values())
    merged['match_summary']='；'.join(x for x in (first.get('match_summary',''),second.get('match_summary','')) if x)
    return merged


def _ai_complete_with_bank(cfg,match,evidence,banks,product,short_title,v081=False,rejected_terms=None):
    """One TEXT-ONLY source-bank completion request after two local attempts.

    AI may propose a full title as a layout example, but may NOT introduce
    unverified words into the exported result. Python uses exact bank records
    only, verifies attribute evidence, then recomposes/audits the final text.
    """
    from .testlog_v078 import event as test_event
    source_attrs={normalized(x.get('phrase','')):x for x in banks.get('attribute',[])}
    source_tails={normalized(x.get('phrase','')):x for x in banks.get('longtails',[])}
    core=compatible_core_bank(banks.get('core',[]),product,evidence)
    # Re-rank the FULL local bank with known visual evidence; never ship an
    # arbitrary first 120 rows to the model during its rescue attempt.
    focused,_=shortlist(banks,product,evidence,total=150,wide=True)
    matched_tail_phrases=[x.get('phrase','') if isinstance(x,dict) else x
                          for x in match.get('supporting_longtails',[]) or []]
    sent_tails=list(dict.fromkeys(matched_tail_phrases +
                [x['phrase'] for x in focused.get('longtails',[])]))[:100]
    system="""You are an expert Amazon UK women's sweatshirt TITLE FINISHER.
A source-backed Python composer failed to make a genuinely natural 180-195
character title from approved match terms. You may FINISH THE TITLE as a
reference draft, but the application will NOT copy unverified words into its
final output. Return additional SOURCE-BANK PHRASES so the program can safely
build a full title. Minimise AI tokens and do not request new product images.

STRICT RULES:
- Select ATTRIBUTE phrases EXACTLY from ALL_ATTRIBUTE_BANK (not generated).
- Use exact quotes from AFFIRMATIVE_VISUAL_OR_DOCUMENTED_FACTS proving each
  newly selected attribute, or select only general sweatshirt winter/warmth
  adjectives explicitly in the seller's category bank.
- Select any CORE noun only from VERIFIED_CORE_BANK. This is NOT a fixed Top
  list, and never includes unrelated jackets, raincoats, etc.
- Source LONGTAIL phrases must be exact bank entries. Software may remove
  extra Women/Womens/Ladies or swap a duplicate garment noun using a VERIFIED
  CORE word, preserving the original workbook source.
- Avoid repeated gender words in the FINAL title (prefer one Women/Womens),
  contradictory constructions (Hoodies With No Hood), brand names, cotton/
  polyester/fibre claims and colour or size specific to a child SKU.
- Natural UK shopping language; 180-195 TOTAL characters including spaces.
- No commas, no branded terms, no fabricated features or filler.
- Keep two longtails at the start, finish in ONE genuine bank core word.
- If factual bank phrases cannot support 180 characters, say so rather than
  hallucinate attributes or arbitrary garment categories.

Return JSON ONLY:
{"matched_attributes":[{"phrase":"EXACT ATTRIBUTE","evidence_quote":"EXACT FACT QUOTE","priority":2}],
 "supporting_longtails":[{"phrase":"EXACT LONGTAIL","priority":2}],
 "matched_core_terms":[{"phrase":"EXACT BANK CORE","priority":2}],
 "alternate_primary_pairs":[["EXACT LONGTAIL","EXACT LONGTAIL"]],
 "proposed_full_title":"optional draft using only the same bank phrases",
 "feasible":true,"reason":""}
"""
    if v081:
        system=system.replace('- Select ATTRIBUTE phrases EXACTLY from ALL_ATTRIBUTE_BANK (not generated).',
            '- matched_attributes must be exact bank terms. New visual suggestions in separate fields may use original evidence-backed words.')
        system += """
V0.8.1: You may ALSO suggest new photo-evidenced ATTRIBUTE or CORE terms
outside the bank in visual_attribute_suggestions and visual_core_suggestions,
but NEVER invent a material, unrelated garment, unsupported closure or brand.
Every suggestion needs an exact evidence_quote copied from supplied
AFFIRMATIVE_VISUAL_OR_DOCUMENTED_FACTS. This is a TEXT-ONLY follow-up:
no picture is sent and you may NOT imagine additional features. Exact bank
phrases remain preferred. If a suggested phrase is not supported, omit it.
Return original JSON keys and optional two suggestion arrays.
"""
    if rejected_terms:
        system += '\nDo not select any phrases in REJECTED_BY_NATURALNESS_REVIEW, or source-derived phrases containing them.\n'
    from .title_policy_v133 import prompt_for
    response=_json_call(cfg,system+prompt_for('sweatshirt'),{
        'REJECTED_BY_NATURALNESS_REVIEW':sorted(set(rejected_terms or [])),
        'SHORT_TITLE':short_title[:210], 'short_length':len(short_title),
        'target_length':187,'current_primary_longtails':match.get('primary_longtails'),
        'already_matched_attribute_phrases':[x.get('phrase','') for x in match.get('matched_attributes',[]) if isinstance(x,dict)],
        'ALL_ATTRIBUTE_BANK':[x['phrase'] for x in banks.get('attribute',[])],
        'VERIFIED_CORE_BANK':[x['phrase'] for x in core],
        'SOURCE_LONGTAIL_BANK':sent_tails,
        'AFFIRMATIVE_VISUAL_OR_DOCUMENTED_FACTS':{
            'main_photo':evidence.get('verified_visual_observations') or {},
            'documented':evidence.get('documented_attributes') or {}},
        'locale':evidence.get('locale','en_GB')},
        max_tokens=1900,stage='v0.8.0 词库属性AI标题补全（无图片）')
    if not isinstance(response,dict):
        raise AIError('词库标题补全没有返回可解析的 JSON 对象')
    new=dict(response)
    proposed=tidy(response.get('proposed_full_title',''))
    test_event('v080_ai_title_completion',suggestion_characters=len(proposed),
               suggestion_brand_block=violating_brands(proposed),
               candidate_attributes=len(response.get('matched_attributes') or []),
               candidate_longtails=len(response.get('supporting_longtails') or []),
               sends_image=False)
    # Do not admit invented terms even into next-stage ranking. Only exact
    # existing bank words are allowed; attributes are verified on the next pass.
    new['matched_attributes']=[x for x in (response.get('matched_attributes') or [])
        if isinstance(x,dict) and normalized(x.get('phrase','')) in source_attrs
        and not violating_brands(x.get('phrase',''))]
    new['matched_core_terms']=[x for x in (response.get('matched_core_terms') or [])
        if normalized(x.get('phrase','') if isinstance(x,dict) else x)
            in {normalized(v['phrase']) for v in core}]
    new['supporting_longtails']=[x for x in (response.get('supporting_longtails') or [])
        if normalized(x.get('phrase','') if isinstance(x,dict) else x) in source_tails
        and not violating_brands(x.get('phrase','') if isinstance(x,dict) else x)]
    valid_pairs=[]
    for pair in response.get('alternate_primary_pairs') or []:
        if isinstance(pair,list) and len(pair)==2 and all(
           normalized(x.get('phrase','') if isinstance(x,dict) else x) in source_tails
           for x in pair):valid_pairs.append(pair)
    new['alternate_primary_pairs']=valid_pairs
    # Keep offbank suggestions separate; _validate_match re-approves them
    # against the existing photo evidence before any length planning.
    if v081:
        new['visual_attribute_suggestions']=response.get('visual_attribute_suggestions') or []
        new['visual_core_suggestions']=response.get('visual_core_suggestions') or []
    # Merge only candidate metadata; no raw AI title enters final composition.
    return _merge_match_responses(match,new)


def generate_listing_v073(cfg,product,keyword_rows,existing=None,golden=None,store=None,v081=False,v082=False,v083=False,v084=False,v085=False,v086=False,v087=False):
    if cfg.demo:raise AIError('正式商品标题必须调用你配置的AI模型；演示模式不能生成可导出标题')
    banks=banks_by_role(keyword_rows)
    # v0.7.7: source-backed variant-safe longtail phrases for shared parents.
    banks['original_longtail_terms']=list(banks['longtails'])
    banks['longtails']=variant_safe_tail_bank(banks['longtails'],product.get('variant_count',1))
    v086=v086 or v087
    v085=v085 or v086
    v084=v084 or v085
    v083=v083 or v084  # New whole-title refill retains dynamic core planning.
    v082=v082 or v083  # Keep earlier low-Token pipeline and evidence gates.
    v081=v081 or v082  # Includes the v0.8.1 visual-evidence gates.
    # Brand safety is a hard gate from the very first shortlist. Unknown
    # trademark names can also be added to config/禁止品牌词.txt.
    banned_counts={}
    for role in ('attribute','core','longtails'):
        before=len(banks[role]);banks[role]=[r for r in banks[role] if not violating_brands(r.get('phrase',''))]
        banned_counts[role]=before-len(banks[role])
    test_event('brand_bank_filter',blocked=banned_counts,
               blacklist_size=len(__import__('app.policy_v080',fromlist=['blocked_brands']).blocked_brands()))
    if not banks['attribute'] and not v081:raise AIError('当前品类没有属性词库')
    if not banks['core'] and not v081:raise AIError('当前品类没有词根属性A列核心商品词')

    others=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    other_titles=[x.get('title','') for x in others if x.get('title')]
    # v0.7.8: Python scores EVERY row, but the paid AI only receives a bounded
    # candidate shortlist. The complete original bank remains authoritative
    # for provenance checks and all later title planning.
    first_pool,first_stats=shortlist(banks,product,total=getattr(cfg,'candidate_cap',90))
    test_event('prefilter',round=1,**first_stats)
    with active_shortlist(first_pool):
        match,evidence,attrs_bank,cores_bank,tails_bank=_catalog_match(cfg,product,banks,store,**({'v081':True,'v084':v084,'v085':v085,'v086':v086,'v087':v087} if v081 else {}))
    if not (evidence.get('verified_visual_observations') or evidence.get('documented_attributes')):
        raise AIError('AI没有识别到可用图片特征或可信商品字段，无法匹配词库')
    if v087:
        from .policy_v087 import with_photo_fact_aliases
        evidence,aliases=with_photo_fact_aliases(evidence)
        test_event('v087_photo_fact_search_aliases',aliases=aliases,
                   note='中文识图事实的本地英文同义索引；不可独立替代主图证据')
    supplemental_passes=0
    preliminary_error=''
    review_pool=[]  # v081: reuse already computed valid candidates after semantic rejection
    try:
        (title,front,selected,composition_parts,hero_used,plan_stats),primary,attrs,cores,support,hero,pairs_considered=\
            _plan_all_pairs(match,evidence,attrs_bank,cores_bank,tails_bank,product,v080=True,original_tails=banks['original_longtail_terms'],v081=v081,v082=v082,v083=v083,v084=v084,review_pool=review_pool if v081 else None,v085=v085,v086=v086,v087=v087)
    except AIError as exc:
        # No usable bank pair may be rescued with evidenced custom longtails.
        preliminary_error=str(exc)
        title='';front='';selected=[];composition_parts=[];hero_used=''
        plan_stats={'candidate_terms':0,'core_after_opening':0,
                    'excluded_by_opening_count':0,'excluded_by_opening':[],
                    'blocked_roots':[]}
        primary=[];attrs=[];cores=[];support=[];hero='';pairs_considered=0
    if len(title)<TITLE_MIN and getattr(cfg,'extra_match_passes',1)>0:
        # A short first composition triggers a text-only source-bank re-scan. The second pass sees the already-used exact phrases
        # and is asked to find additional supported source terms only.
        used_now=[x['phrase'] for x in attrs]+[x['phrase'] for x in support]
        feedback=(f'首次软件组合只有 {len(title)} 字符，至少还差 {TITLE_MIN-len(title)} 字符。'
                  f'已选属性/长尾请勿重复：{used_now[:50]}。请再次扫描完整属性库和长尾库，'
                  '补充更多真实适用、此前未选中的词库原词；图片可见特征与原始商品描述可作为依据，'
                  '禁止添加材质成分；主图可见抓绒外观可以匹配，内里抓绒需露出内里。'
                  '若词库长尾无法支持正确且完整的标题，可提出有主图依据的自拟精准长尾，'
                  '提供 custom_primary_longtails 与对应 evidence_quote。不能自拟核心词。'
                  +(' 原规划失败：'+preliminary_error if preliminary_error else ''))
        # Expand only when needed, using visual facts already captured. A
        # second call sends TEXT ONLY; the main image is NOT resent.
        wider,wider_stats=shortlist(banks,product,evidence,
            total=min(240,max(100,int(getattr(cfg,'candidate_cap',90)*1.7))),wide=True)
        test_event('prefilter',round=2,**wider_stats)
        with active_shortlist(wider,evidence.get('verified_visual_observations') or {}):
            second,evidence2,_,_,_=_catalog_match(cfg,product,banks,store,feedback=feedback,**({'v081':True,'v084':v084,'v085':v085,'v086':v086,'v087':v087} if v081 else {}))
        match=_merge_match_responses(match,second)
        for k,v in (evidence2.get('verified_visual_observations') or {}).items():
            evidence.setdefault('verified_visual_observations',{}).setdefault(k,v)
        evidence['visual_uncertainties']=list(dict.fromkeys((evidence.get('visual_uncertainties') or [])+
                                                            (evidence2.get('visual_uncertainties') or [])))
        evidence['evidence_conflicts']=list(evidence.get('evidence_conflicts') or [])+list(evidence2.get('evidence_conflicts') or [])
        try:
            (title,front,selected,composition_parts,hero_used,plan_stats),primary,attrs,cores,support,hero,pairs_considered=\
                _plan_all_pairs(match,evidence,attrs_bank,cores_bank,tails_bank,product,allow_custom=True,v080=True,original_tails=banks['original_longtail_terms'],v081=v081,v082=v082,v083=v083,v084=v084,review_pool=review_pool if v081 else None,v085=v085,v086=v086,v087=v087)
        except AIError as err:
            preliminary_error=str(err)
            title='';front='';selected=[];composition_parts=[];hero_used=''
            plan_stats={'candidate_terms':0,'core_after_opening':0,'excluded_by_opening_count':0,
                        'excluded_by_opening':[],'blocked_roots':[]}
            primary=[];attrs=[];cores=[];support=[];hero='';pairs_considered=0
        supplemental_passes=1
    # Expensive AI title completion is the LAST resort: only after the
    # existing source-match pass and local multi-pair optimizer failed.
    completion_attempted=False
    if len(title)<TITLE_MIN and getattr(cfg,'extra_match_passes',1)>0:
        completion_attempted=True
        try:
            match=_ai_complete_with_bank(cfg,match,evidence,banks,product,title,v081=v081)
            (new_title,new_front,new_selected,new_parts,new_hero,new_stats),new_primary,new_attrs,new_cores,new_support,new_hint,new_pairs=\
                _plan_all_pairs(match,evidence,attrs_bank,cores_bank,tails_bank,product,
                                allow_custom=True,v080=True,
                                original_tails=banks['original_longtail_terms'],v081=v081,v082=v082,v083=v083,v084=v084,review_pool=review_pool if v081 else None,v085=v085,v086=v086,v087=v087)
            if len(new_title)>len(title) or (TITLE_MIN<=len(new_title)<=TITLE_MAX):
                title,front,selected,composition_parts,hero_used,plan_stats=(
                    new_title,new_front,new_selected,new_parts,new_hero,new_stats)
                primary,attrs,cores,support,hero,pairs_considered=(
                    new_primary,new_attrs,new_cores,new_support,new_hint,new_pairs)
        except AIError as err:
            test_event('v080_ai_completion_unavailable',reason=str(err)[:250])
        except Exception as err:
            # Surface a diagnosable stage error; never silently claim success.
            test_event('v080_ai_completion_error',error_type=type(err).__name__,
                       reason=str(err)[:250])
    test_event('v080_completion_summary',attempted=completion_attempted,
               after_completion_characters=len(title))
    test_event('planner',best_characters=len(title),pairs_considered=pairs_considered,
               matched_attributes=len(attrs),matched_cores=len(cores),
               matched_supporting_longtails=len(support),
               used_mid_cores=plan_stats.get('mid_core_terms_used',0),
               dynamic_core_count=v083,
               supplemental_passes=supplemental_passes,diagnostics=plan_stats,
               title=title)
    if not TITLE_MIN<=len(title)<=TITLE_MAX:
        diag=(f'词库匹配通过但严格组合无解：AI已核实属性 {len(attrs)} 条、核心商品词 {len(cores)} 条、'
              f'补充长尾 {len(support)} 条；规划 {pairs_considered} 对双长尾，'
              f'保留候选 {plan_stats["candidate_terms"]} 条，'
              f'扣除开头后可用不同核心词 {plan_stats["core_after_opening"]} 条；'
              f'最优合法结构仅 {len(title)} 字符（要求180–195），'
              f'开头占用词根排除 {plan_stats["excluded_by_opening_count"]} 条，'
              f'示例 {plan_stats["excluded_by_opening"][:4]}；'
              f'后段内部冲突 {plan_stats["blocked_roots"][:8]}。'
              '不能用重复人群、同义类目或无关商品属性强行补足。')
        candidate={'title':title,'assigned':{
            'copy_mode':COPY_MODE_V073,'writer_rule_version':_writer_version(v081,v082,v083,v084,v085,v086,v087),
            'title_longtails':primary,'mobile_title':front,'extension':title[len(front):].strip(),
            'matched_attribute_count':len(attrs),'matched_core_count':len(cores),
            'matched_supporting_longtail_count':len(support),'matched_attributes':attrs,
            'matched_cores':cores,'matched_supporting_longtails':support,
            'supplemental_match_passes':supplemental_passes,
            'planner_diagnostics':plan_stats,
            'bank_diagnostics':{'attribute_catalog':len(attrs_bank),'core_catalog':len(cores_bank),
                'longtail_catalog':len(tails_bank),'matched_attributes':len(attrs),
                'matched_core_terms':len(cores),'matched_supporting_longtails':len(support),
                'supplemental_match_passes':supplemental_passes,'pair_count':pairs_considered,'planner':plan_stats,
                'image_count':evidence.get('image_count',0)},
            'composition_parts':composition_parts,
        'core_reuse_exception':bool(composition_parts and composition_parts[-1].get('reuse_exception')),
        'core_reuse_kind':composition_parts[-1].get('repeat_kind','') if composition_parts else '','custom_attributes':[],'custom_keywords':[],'no_custom_attributes_or_keywords':True,
            'evidence':evidence,'family_skus':product.get('member_skus',[product['sku']])},
            'issues':['错误：'+diag]}
        raise TitleDraftError(diag,candidate)

    effective_banks=_effective_banks_v081(banks,match,evidence,product,v086=v086,v087=v087) if v081 else banks
    assigned=_make_assigned(product,evidence,effective_banks,primary,attrs,cores,support,hero,title,front,
                            selected,composition_parts,hero_used,match.get('match_summary',''),match.get('uncertainties',[]),others,v081=v081)
    assigned['writer_rule_version']=_writer_version(v081,v082,v083,v084,v085,v086,v087)
    assigned['v093_longtail_selection']=plan_stats.get('v093_longtail_selection',{})
    assigned['v094_strict_cycle']=True
    if v082:
        assigned['attribute_refill']=plan_stats.get('attribute_refill')
    if v084:
        test_event('v084_final_attribute_usage',title_characters=len(title),
                   source_attributes=assigned.get('used_bank_attributes') or [],
                   source_cores=assigned.get('used_core_terms') or [],
                   ending_core=assigned.get('ending_core',''),
                   image_evidence_terms_used=[x.get('phrase','') for x in assigned.get('custom_attributes') or []],
                   refill=assigned.get('attribute_refill'),
                   note='规划阶段实际使用属性；最终导出仍需AI审稿与本地审核')
    if v081:
        assigned['bank_diagnostics']={
            'attribute_catalog':len(attrs_bank),'core_catalog':len(cores_bank),
            'longtail_catalog':len(tails_bank),'matched_attributes':len(attrs),
            'matched_core_terms':len(cores),'matched_supporting_longtails':len(support),
            'visual_ai_attributes_used':len(assigned.get('custom_attributes') or []),
            'visual_ai_cores_used':len(assigned.get('custom_keywords') or []),
            'title_characters':len(title),'pair_count':pairs_considered,
            'planner':plan_stats,'image_count':evidence.get('image_count',0)}
    issues=validate_long_title(product,title,assigned,others,front,assigned['extension'])
    problems,warnings=validate_v073_title(title,assigned,evidence.get('locale','en_GB'),other_titles)
    issues=list(dict.fromkeys(issues+['错误：'+x for x in problems]+['提醒：'+x for x in warnings]))
    hard=[x for x in issues if x.startswith('错误：')]
    if hard:
        candidate={'title':title,'assigned':assigned,'issues':issues}
        raise TitleDraftError('软件组合校验未通过：'+'；'.join(hard[:5]),candidate)

    assigned['bank_diagnostics']={
        'category_rows':len(keyword_rows),'longtail_catalog':len(tails_bank),
        'attribute_catalog':len(attrs_bank),'core_catalog':len(cores_bank),
        'matched_attributes':len(attrs),'matched_core_terms':len(cores),
        'matched_supporting_longtails':len(support),'supplemental_match_passes':supplemental_passes,
        'used_attributes':len(assigned['used_bank_attributes']),
        'used_supporting_longtails':len(assigned['used_supporting_longtails']),
        'title_characters':len(title),'thinking_mode':'disabled',
        'pair_count':pairs_considered,'planner':plan_stats,
        'image_count':evidence.get('image_count',0), 'image_representative_sku':evidence.get('image_representative_sku',''),
        'vision_model':cfg.vision_model or cfg.model,
        'writer_mode':('词库优先、AI主图证据词与Python规划，审核错误定向修复' if v081 else 'Python全词库筛选、AI候选词匹配、Python组合标题')
    }

    # The model is not allowed to rewrite the title. It only performs a final
    # language-quality check on the deterministic bank-only composition.
    try:
        semantic=_quality_review_v073(cfg,evidence,{'title_longtails':primary},
                                      {'title':title,'mobile_title':front},assigned)
    except AIError as exc:
        if is_balance_error(exc):raise AIBalanceError(str(exc)) from exc
        raise
    assigned['semantic_review']=semantic
    if v081 and (semantic.get('pass') is not True or semantic.get('problems') or semantic.get('unsupported_claims')):
        # Reviewer-selected exact error phrases drive targeted LOCAL replanning,
        # not another photo recognition or another unfiltered 2,400-word scan.
        from .title_v073 import same_title
        if v086:
            from .policy_v086 import phrase_is_rejected
        rejected=_review_rejected_words(semantic,assigned)
        for part in assigned.get('composition_parts') or []:
            phrase=part.get('phrase','')
            role=part.get('type','')
            if (role in ('core','ending_core') and not sweatshirt_core_ok(phrase,product,evidence)) or (
                role in ('attribute','hero','primary_longtail','longtail') and evidence_conflict(phrase,evidence)):
                rejected.add(normalized(phrase))
        test_event('v081_review_repair',original_length=len(title),rejected_phrases=sorted(rejected),
                   cached_candidate_count=len(review_pool),review_cap=getattr(cfg,'review_cap',2))
        alternative=None
        # Reuse candidates from the original bounded beam search first.
        for _,result2,primary2,attrs2,cores2,support2,hero_hint2 in review_pool:
            title2,front2,selected2,parts2,hero2,stats2=result2
            if not 180<=len(title2)<=195 or same_title(title2,title):continue
            if any((phrase_is_rejected(part.get('phrase',''),rejected) if v086 else normalized(part.get('phrase','')) in rejected)
               for part in parts2):continue
            ending2=tidy(parts2[-1]['phrase']) if parts2 else ''
            cores2=sorted(cores2,key=lambda c:0 if normalized(c['phrase'])==normalized(ending2) else 1)
            candidate=(result2,primary2,attrs2,cores2,support2,hero_hint2)
            alternative=candidate;break
        if alternative is None and rejected and getattr(cfg,'review_cap',2)>1:
            # One bounded targeted search only if no reusable candidate exists.
            try:
                rr=_plan_all_pairs(match,evidence,attrs_bank,cores_bank,tails_bank,product,
                   allow_custom=bool(match.get('custom_primary_longtails')),v080=True,v081=True,
                   original_tails=banks['original_longtail_terms'],exclude_title=title,v082=v082,v083=v083,v084=v084,
                   excluded_phrases=rejected,v085=v085,v086=v086,v087=v087)
                alternative=rr[:6]
            except AIError as exc:
                test_event('v081_review_repair_unavailable',reason=str(exc)[:280])
        if alternative is None and v086 and rejected and getattr(cfg,'review_cap',2)>1 and getattr(cfg,'extra_match_passes',1)>0:
            # Task #41: length was 184 so the old length-only AI completion
            # never ran. One text-only recovery is allowed for a REVIEW failure.
            test_event('v086_review_source_recovery',rejected_phrases=sorted(rejected),
                       image_resent=False,attempts=1)
            try:
                updated=_ai_complete_with_bank(cfg,match,evidence,banks,product,title,
                        v081=True,rejected_terms=rejected)
                effective_banks=_effective_banks_v081(banks,updated,evidence,product,v086=v086,v087=v087)
                alternative=_plan_all_pairs(updated,evidence,attrs_bank,cores_bank,tails_bank,product,
                        allow_custom=True,v080=True,v081=True,v082=v082,v083=v083,v084=v084,v085=v085,v086=True,v087=v087,
                        original_tails=banks['original_longtail_terms'],excluded_phrases=rejected,
                        exclude_title=title)[:6]
            except AIError as exc:
                test_event('v086_review_source_recovery_unavailable',reason=str(exc)[:200])
        if alternative is not None and getattr(cfg,'review_cap',2)>1:
            result2,primary2,attrs2,cores2,support2,hero_hint2=alternative
            title2,front2,selected2,parts2,hero2,stats2=result2
            assigned2=_make_assigned(product,evidence,effective_banks,primary2,attrs2,cores2,
                support2,hero_hint2,title2,front2,selected2,parts2,hero2,
                match.get('match_summary',''),match.get('uncertainties',[]),others,v081=True)
            if v082:
                assigned2['writer_rule_version']=_writer_version(v081,v082,v083,v084,v085,v086,v087)
                assigned2['attribute_refill']=stats2.get('attribute_refill')
            issues2=validate_long_title(product,title2,assigned2,others,front2,assigned2['extension'])
            problems2,warnings2=validate_v073_title(title2,assigned2,evidence.get('locale','en_GB'),other_titles)
            issues2=list(dict.fromkeys(issues2+['错误：'+x for x in problems2]+
                             ['提醒：'+x for x in warnings2]))
            test_event('v081_review_repair_candidate',title_characters=len(title2),
                       hard_errors=[x for x in issues2 if x.startswith('错误：')][:5])
            if not any(x.startswith('错误：') for x in issues2):
                semantic2=_quality_review_v073(cfg,evidence,{'title_longtails':primary2},
                                      {'title':title2,'mobile_title':front2},assigned2)
                assigned2['semantic_review']=semantic2
                if semantic2.get('pass') is True and not semantic2.get('problems') and not semantic2.get('unsupported_claims'):
                    assigned2['review_fallback_used']=True
                    assigned2['bank_diagnostics']=dict(assigned.get('bank_diagnostics') or {},
                            title_characters=len(title2),semantic_review_candidates=2)
                    return title2,'',assigned2,issues2
        issues.append('错误：AI指出商品类别/特征语义错误；备选标题也未通过审核，拒绝导出')
        issues.extend('提醒：'+str(x) for x in (semantic.get('problems') or [])[:5])
        candidate={'title':title,'assigned':assigned,'issues':list(dict.fromkeys(issues))}
        raise TitleDraftError('AI已给出需剔除的词，程序未能形成通过全部审核的完整标题',candidate)
    if semantic.get('pass') is not True or semantic.get('problems') or semantic.get('unsupported_claims'):
        test_event('review_candidate',rank=1,approved=False,
                   title_characters=len(title),problems=(semantic.get('problems') or [])[:4])
        # Up to two best candidates receive AI semantic review; we do not
        # rerun image recognition or keyword matching to fix a bad word order.
        try:
            if getattr(cfg,'review_cap',2)<2:
                raise AIError('用户配置仅允许审核一条标题')
            (title2,front2,selected2,parts2,hero2,stats2),primary2,attrs2,cores2,support2,hero_hint2,pairs2=\
                _plan_all_pairs(match,evidence,attrs_bank,cores_bank,tails_bank,product,
                                allow_custom=bool(match.get('custom_primary_longtails')),v080=True,
                                original_tails=banks['original_longtail_terms'],
                                exclude_title=title,v081=v081,v082=v082,v083=v083,v084=v084,v085=v085,v086=v086,v087=v087)
            assigned2=_make_assigned(product,evidence,banks,primary2,attrs2,cores2,
                support2,hero_hint2,title2,front2,selected2,parts2,hero2,
                match.get('match_summary',''),match.get('uncertainties',[]),others)
            assigned2['writer_rule_version']=VERSION_V081 if v081 else VERSION_V080
            if v082:
                assigned2['writer_rule_version']=_writer_version(v081,v082,v083,v084,v085,v086,v087)
                assigned2['attribute_refill']=stats2.get('attribute_refill')
            issues2=validate_long_title(product,title2,assigned2,others,front2,assigned2['extension'])
            problems2,warnings2=validate_v073_title(title2,assigned2,
                                      evidence.get('locale','en_GB'),other_titles)
            issues2=list(dict.fromkeys(issues2+['错误：'+x for x in problems2]+
                                          ['提醒：'+x for x in warnings2]))
            test_event('review_candidate',rank=2,title_characters=len(title2),
                       hard_error_count=sum(i.startswith('错误：') for i in issues2))
            if not any(i.startswith('错误：') for i in issues2):
                semantic2=_quality_review_v073(cfg,evidence,{'title_longtails':primary2},
                               {'title':title2,'mobile_title':front2},assigned2)
                assigned2['semantic_review']=semantic2
                if semantic2.get('pass') is True and not semantic2.get('problems') and not semantic2.get('unsupported_claims'):
                    assigned2['review_fallback_used']=True
                    assigned2['bank_diagnostics']={**assigned.get('bank_diagnostics',{}),
                        'title_characters':len(title2),'pair_count':pairs2,
                        'planner':stats2,'semantic_review_candidates':2}
                    return title2,'',assigned2,issues2
        except AIError as exc:
            if is_balance_error(exc):raise
            test_event('review_fallback_unavailable',reason=str(exc)[:250])
        issues.append('错误：词库原词组合后的标题未通过英文自然度审稿；请调整词库匹配结果')
        issues.extend('提醒：'+str(x) for x in (semantic.get('problems') or [])[:4])
        candidate={'title':title,'assigned':assigned,'issues':list(dict.fromkeys(issues))}
        raise TitleDraftError('软件已组合出180–195字符标题，但自然度审稿未通过',candidate)
    test_event('review_candidate',rank=1,approved=True,title_characters=len(title))
    if v084:
        test_event('v084_final_review_passed',title_characters=len(title),
                   used_attributes=assigned.get('used_bank_attributes') or [])
    return title,'',assigned,issues
