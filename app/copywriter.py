"""High-quality parent-family listing copy engine (v0.3).

Stages: shared product facts -> visual analysis when possible -> full-bank local
keyword retrieval -> AI comparison/selection -> 2-longtail title + ONE highlight
-> deterministic checks -> AI quality criticism -> feedback-guided rewrite.

A model's judgment is never proof of product truth or marketplace compliance.
"""
import json
import re
from difflib import SequenceMatcher
from .llm import chat, extract_json, recognize_images, AIError, AIBalanceError, is_balance_error
from .keywords import rank_keywords, normalized, content_roots, tokens
from .locales import writing_profile, roots
from .longtitle import tidy, merge, validate_long_title, balance_long_title, locked_front_roots, repeated_roots, repeated_mobile_roots, TITLE_MIN, TITLE_MAX
from .stage_cache import load as cache_load, save as cache_save
from .testlog_v078 import stage as log_stage



def _json_call(cfg,role,payload,max_tokens=1500,stage='结构化输出'):
    try:
        with log_stage(stage):
            return extract_json(chat(cfg,[
                {'role':'system','content':role+' Return one valid JSON object, no markdown.'},
                {'role':'user','content':json.dumps(payload,ensure_ascii=False)}],max_tokens=max_tokens,json_mode=True))
    except AIError as exc:
        if is_balance_error(exc):
            raise AIBalanceError('API 额度不足，'+stage+'阶段已停止；请先检查 DeepSeek 账户余额。') from exc
        raise AIError(stage+'阶段失败：'+str(exc)) from exc


def _text(v):
    return re.sub(r'\s+',' ',str(v or '')).strip()


def collect_evidence(cfg,product,store=None):
    images=(product.get('images') or [])[:4]
    locale=(product.get('attributes') or {}).get('site_locale','en_GB')
    raw_attrs={k:v for k,v in (product.get('attributes') or {}).items()
               if not str(k).startswith(('原','视觉待确认_')) and k not in ('color','colour','size','parentage','site_locale')}
    evidence={'sku':product.get('sku'), 'product_type':product.get('category',''),
              'documented_attributes':raw_attrs,'locale':locale,'language_profile':writing_profile(locale),
              'seller_description':product.get('description',''),
              'seller_description_status':'UNVERIFIED ERP/text; hints only, never conclusive product evidence',
              'old_title_hints_not_verified':product.get('source_title_hints') or [product.get('name','')],
              'verified_visual_observations':{}, 'visual_uncertainties':[],
              'images_supplied':bool(images),'visual_evidence_is_model_inferred':True,'image_count':len(images),
              'image_representative_sku':product.get('image_representative_sku',''),
              'image_roles':['主图','细节附图1','细节附图2','细节附图3'][:len(images)],
              'evidence_conflicts':[]}
    cache_input={'sku':product.get('sku'),'site_locale':locale,'images':images,'attributes':raw_attrs,
                 'description':product.get('description',''),'category':product.get('category',''),
                 'vision':cfg.vision_model or cfg.model,'endpoint':cfg.base_url,
                 'vision_rule_version':'v073_parent_uses_best_detail_image_set'}
    cached=cache_load(store,'evidence',cache_input)
    if cached is not None:return cached
    if images:
        # Images are read by the user-selected model; these are model observations,
        # not a guarantee and not license to infer fabric composition.
        visual=recognize_images(cfg,product)
        evidence['verified_visual_observations']={k:v for k,v in (visual.get('attributes') or {}).items()
                                                 if str(k).lower() not in ('color','colour','size')}
        # Never let the visual model's sampled colour/size become a claim about every child.
        evidence['visual_uncertainties']=visual.get('uncertain') or []
        evidence['vision_product_name']=visual.get('name','')
        evidence['visual_details']=visual.get('detail_evidence',[])
        arbitration=_json_call(cfg,'''You are an independent evidence arbitrator.
Use the visual observations and directly documented attributes, NOT the old title or ERP bullets.
For visible construction, photo observations outrank old text. Fabric composition is NOT
provable from pixels; only trust an explicit non-contradictory material field.
Return {supported_visual_features:{feature:value},conflicts:[{field,observed,claimed,reason}],
needs_human_confirmation:[string]}. Exclude any uncertain or contradictory feature
from supported_visual_features. Never invent details.''',
            {'visual_analysis':visual,'trusted_attribute_fields':raw_attrs},max_tokens=900,stage='Stage 0 图文仲裁')
        if not isinstance(arbitration,dict):raise AIError('图文仲裁未返回结构化结果')
        evidence['evidence_conflicts']=arbitration.get('conflicts',[])
        evidence['visual_uncertainties']+=arbitration.get('needs_human_confirmation',[])
        supported=arbitration.get('supported_visual_features',{})
        if not isinstance(supported,dict):raise AIError('图文仲裁的视觉特征不是有效对象')
        evidence['verified_visual_observations']=supported
        conflict_fields={str(c.get('field','')).casefold() for c in evidence['evidence_conflicts'] if isinstance(c,dict)}
        evidence['documented_attributes']={k:v for k,v in raw_attrs.items()
                              if k.casefold() not in conflict_fields}
        if evidence['evidence_conflicts']:evidence['requires_visual_conflict_review']=True
    cache_save(store,'evidence',cache_input,evidence)
    return evidence


def _rank_all(product,keyword_rows):
    """Screens the complete local bank, not an early-stopping first-match lookup."""
    ranked=rank_keywords(product,keyword_rows)
    # Prefer exact longtails but retain attributes and traffic terms for secondary slots.
    locale=(product.get('attributes') or {}).get('site_locale','en_GB')
    title_terms=[k for k in ranked if (len(tokens(k['phrase']))>=3 or
                 (locale=='de_DE' and len(tokens(k['phrase']))>=1 and len(k['phrase'])>=10)) and
                 k.get('kind') in ('longtail','amazon_suggest','hot','traffic')]
    attrs=[k for k in ranked if k.get('kind') in ('attribute','core')]
    return ranked,title_terms,attrs


def select_terms(cfg,product,keyword_rows,evidence,store=None,feedback='',relaxed_core_planning=False):
    """Full-bank local retrieval, small diverse AI shortlist, cached by bank version."""
    enriched=dict(product)
    visual=evidence.get('verified_visual_observations') or {}
    enriched['attributes']={**evidence.get('documented_attributes',{}),**visual,
                            'site_locale':evidence.get('locale','en_GB')}
    enriched['name']=''
    enriched['description']=' '.join(filter(None,[evidence.get('vision_product_name',''),
                            ' '.join(str(v) for v in visual.values())]))
    ranked,tails,attrs=_rank_all(enriched,keyword_rows)
    # A sweatshirt workbook can contain jackets, coats and unrelated generic
    # traffic phrases. The category scope alone does not prove individual
    # phrases belong to this actual product. Apply the same safety screen in
    # stage-1 longtail suggestions as in stage-2 core keyword selection.
    from .title_contract import _keyword_matches_confirmed_product
    tails=[k for k in tails if _keyword_matches_confirmed_product(product,evidence,k['phrase'])]
    # Do not send full keyword bank or the same giant attribute list to the API.
    # Keep a small diversity tail so one overloaded phrase family cannot drown
    # out a more accurate niche candidate. The entire bank was ranked locally.
    # The old search only passed 48 ranked hits. Supplement that ranking with
    # safe matching terms from the whole scoped longtail bank, so spelling and
    # descriptive synonyms are not silently lost before the AI sees them.
    from .title_v063 import banks_by_role
    from .title_contract import _keyword_matches_confirmed_product
    role_bank=banks_by_role(keyword_rows)
    additional=[k for k in keyword_rows if k.get('kind') in ('longtail','hot','traffic','amazon_suggest')
                and len(tokens(k.get('phrase','')))>=3
                and _keyword_matches_confirmed_product(product,evidence,k.get('phrase',''))]
    shortlist=[];seen=set()
    for k in tails+additional:
        norm=normalized(k['phrase'])
        if norm in seen:continue
        # OLD BUG: grouping by the alphabetically first root collapsed most
        # sweatshirt phrases into a 'long' or 'sweatshirt' bucket and capped
        # the entire apparent catalog at six or sixteen options.
        seen.add(norm)
        shortlist.append(k)
        if len(shortlist)>=180:break
    candidates=[{'p':k['phrase'],'src':(k.get('sources') or [''])[0],
                 'rel':k.get('relevance',0)} for k in shortlist]
    attributes=[{'p':k['phrase'],'kind':k.get('kind')} for k in role_bank['attribute']]
    from .title_v063 import get_core_pool
    reserved_cores=[x['phrase'] for x in get_core_pool(keyword_rows,product,evidence)][:20]
    # Hash the complete bank so any keyword import/change invalidates selection.
    # Previous selection cache identifier: v063_separate_core_attribute_and_tail_banks
    # v066 intentionally supersedes it to discard badly reserved longtail pairs.
    bank_fingerprint=[(k.get('phrase'),k.get('kind'),k.get('priority'),k.get('sources'),k.get('placements')) for k in keyword_rows]
    cache_input={'sku':product.get('sku'),'evidence':evidence,'bank':bank_fingerprint,
                 'model':cfg.model,'base':cfg.base_url,'feedback':feedback,'selection_rule_version':('v072_full_bank_semantic_matching' if relaxed_core_planning else 'v072_full_bank_keyword_planning')}
    response=cache_load(store,'selection',cache_input)
    if response is None:
        selection_system="""You are an ecommerce search-language analyst. All keyword records
have already been searched and scored locally; these are the strongest distinct
candidates. Use factual observations, not old ERP titles. Choose TWO precise,
complementary, independent longtail phrases with NO overlapping meaningful
word roots at all (no duplicate gender or category noun). Both MUST fit within the
mobile-first first 75 characters, with enough room for a genuine visual Hero
Feature; combined longtail length preferably under 61 characters. Reject
inaccurate materials, garment construction, seasons, ages, colours and any
unverified attribute. If none is precise, create one labelled custom longtail;
never pretend a made-up term came from the supplied bank. Do not choose generic
synonyms with no independent search value. Return JSON keys:
{hero_feature:string, title_longtails:[{phrase:string,custom:boolean},...],
extension_keywords:[4-8 distinct true CORE words only], extension_attributes:
[8-16 supported phrases], short_reason:string, uncertainties:[string]}.
CORE words are only words marked kind=core from the seller's 词根属性 / 关键词 column. Never treat traffic/hot/longtail as CORE. CRITICAL PLANNING RULE: first reserve at least TWO actually relevant CORE product nouns for the later attribute-attribute-CORE extension cycles, ideally three or more if available. The selected introductory longtails MUST NOT consume those reserved core roots. For example, using both 'Sweatshirt' and 'Top' in introductory longtails while these are the ONLY honest CORE nouns causes an unsatisfiable title: do not choose that pair. If no factual pair can reserve sufficient core nouns, explicitly report the conflict in short_reason; do not invent or use unrelated garments. Do not repeat first-stage facts. Follow locale spelling and natural syntax."""
        if relaxed_core_planning:
            selection_system=selection_system.replace(
                'complementary, independent longtail phrases with NO overlapping meaningful\nword roots at all (no duplicate gender or category noun).',
                'complementary longtail phrases with no duplicated distinctive\nfeature roots (one generic garment noun overlap is permitted).')
            selection_system=selection_system.replace(
                'If none is precise, create one labelled custom longtail;\nnever pretend a made-up term came from the supplied bank.',
                'If no precise pair is in the bank, report shortage; do not invent a longtail.')
            selection_system=selection_system.replace(
                'extension_keywords:[4-8 distinct true CORE words only]',
                'extension_keywords:[optional REAL CORE words if any]')
            intro=selection_system.index('CORE words are only words marked kind=core')
            selection_system=selection_system[:intro]+"""CORE words are strictly from the
seller's 词根属性 column 关键词. DO NOT insist on TWO reserved distinct core
nouns. If only one authentic core noun is possible, the headline may end
ONCE in that noun after a longer span of non-repeated real product attributes.
Prefer two complementary longtails with natural UK phrasing and hero-feature
priority in the first 75 characters. Sharing an unavoidable generic garment
noun between longtails is okay; repeating distinctive features is not.
Never invent ANY keyword, including longtails: the two selected longtails
must be exact phrases from the supplied longtail shortlist. Do not add unrelated clothing. Return the same JSON keys."""
        response=_json_call(cfg,selection_system,{
            'locale':evidence.get('locale','en_GB'),
            'facts':{'visual':visual,'documented':evidence.get('documented_attributes',{}),
                     'product_type':evidence.get('product_type',''),
                     'uncertainties':evidence.get('visual_uncertainties',[])[:5]},
            'longtail_shortlist':candidates,'attribute_shortlist':attributes,
            'bank_role_counts':{'longtails':len(role_bank['longtails']),
                      'attributes':len(role_bank['attribute']),'cores':len(role_bank['core'])},
            'bank_rows_screened':len(keyword_rows),'filtered_matches':len(ranked),
            'previous_selection_problem':feedback,
            'core_bank_to_reserve_for_later_cycles':reserved_cores,
            'core_selection_rule':('One genuine bank CORE can end the title after longer supported ATTRIBUTES; never duplicate feature roots.' if relaxed_core_planning else 'Do NOT use up every product-class word in the two longtails; leave exact core terms for later 2-attribute + core cycles.')},max_tokens=1250,stage='精准关键词筛选')
    if not isinstance(response,dict):raise AIError('选词模型没有返回对象')
    picks=response.get('title_longtails')
    if not isinstance(picks,list) or len(picks)!=2:raise AIError('必须选择两条完整精准长尾词')
    from .title_v063 import TAIL_KINDS
    by_phrase={normalized(k['phrase']):k for k in keyword_rows if k.get('kind') in TAIL_KINDS}
    selected=[]
    if relaxed_core_planning:
        # New user rule: all KEYWORDS come from the seller's bank. This
        # applies to introductory longtails AS WELL AS ending CORE nouns.
        # If the model invents a longtail, correct it using the locally ranked
        # full bank rather than silently relabelling it 'self authored'.
        chosen=[by_phrase.get(normalized(tidy(x.get('phrase') if isinstance(x,dict) else x))) for x in picks]
        chosen=[c for c in chosen if c]
        pool=[];seen_keys=set()
        for row in chosen+tails:
            p=tidy(row.get('phrase',''));n=normalized(p)
            if (not p or n in seen_keys or n not in by_phrase or
                (len(tokens(p))<3 and not (evidence.get('locale')=='de_DE' and len(p)>=10))):continue
            seen_keys.add(n);pool.append(by_phrase[n])
        from .title_rescue import CATEGORY_NOUNS
        locale=evidence.get('locale','en_GB');generic=CATEGORY_NOUNS.get(locale,set())
        pair=None
        for ia,a in enumerate(pool):
            for b in pool[ia+1:]:
                if (len(a['phrase']+' '+b['phrase'])<=75 and
                    not (roots(a['phrase'],locale)&roots(b['phrase'],locale))-generic):
                    pair=(a,b);break
            if pair:break
        if not pair:
            raise AIError('当前词库没有两条适合商品、互补且能完整放入前75字符的原始长尾词。禁止自拟关键词。')
        for row in pair:
            selected.append({'phrase':row['phrase'],'custom':False,
                             'sources':list(row.get('sources',[])),
                             'kind':row.get('kind','longtail')})
    else:
        for x in picks:
            phrase=tidy(x.get('phrase') if isinstance(x,dict) else x)
            if len(tokens(phrase))<3 and not (evidence.get('locale')=='de_DE' and len(phrase)>=10):
                raise AIError('选出的长尾词缺乏精准搜索信息')
            known=by_phrase.get(normalized(phrase))
            selected.append({'phrase':phrase,'custom':not bool(known),
                             'sources':list(known.get('sources',[])) if known else ['自拟精准长尾（不属于原词库）'],
                             'kind':known.get('kind','custom') if known else 'custom'})
    response['title_longtails']=selected
    response['candidate_count']=len(ranked)
    response['bank_count']=len(keyword_rows)
    cache_save(store,'selection',cache_input,response)
    return response


def _prepare_keyword_budget(selection,locale):
    """Prevent the model from being offered extension terms that violate reuse.

    The full bank still participates in local search, but the written title must
    only use evidence-backed distinct phrases. If the shortlist is insufficient,
    the model must ask for clarification rather than fabricate attributes.
    """
    front_phrases=[x.get('phrase','') for x in selection.get('title_longtails',[]) if isinstance(x,dict)]
    front_phrases.append(str(selection.get('hero_feature','')))
    locked=roots(' '.join(front_phrases),locale)
    seen=set(locked)
    def distinct(values):
        result=[]
        for item in values or []:
            val=str(item.get('phrase','') if isinstance(item,dict) else item).strip()
            term_roots=roots(val,locale)
            if not val or not term_roots or term_roots&seen:continue
            result.append(val)
            seen.update(term_roots)
        return result
    selected_keywords=distinct(selection.get('extension_keywords',[]))
    selected_attributes=distinct(selection.get('extension_attributes',[]))
    return {
       'forbidden_extension_roots':sorted(locked),
       'safe_extension_keywords':selected_keywords[:8],
       'safe_extension_attributes':selected_attributes[:16],
       'note':'Forbidden roots apply to EVERY extension word and attribute, not just marked keyword slots.'}


def _prompt_write(cfg,evidence,selection,feedback,previous,others,golden=None):
    """Produce a mobile-first title with a hard extension character budget."""
    compact_facts={
        'category':evidence.get('product_type',''),
        'visual':evidence.get('verified_visual_observations',{}),
        'documented':evidence.get('documented_attributes',{}),
        'uncertainty':evidence.get('visual_uncertainties',[])[:5],
        'locale':evidence.get('locale','en_GB')}
    locale=evidence.get('locale','en_GB')
    compact_selection={k:selection.get(k) for k in ('title_longtails','hero_feature','uncertainties')}
    compact_selection.update(_prepare_keyword_budget(selection,locale))
    examples=[{'title':x.get('title',''),'reason':x.get('rationale','')[:160]}
              for x in (golden or []) if 180<=len(x.get('title',''))<=195][:2]
    return _json_call(cfg,"""Write ONE outstanding natural Amazon product TITLE, not separate
Title + Highlight. Count ALL characters including spaces and punctuation.
HARD LIMITS: complete title 180–195 characters, NEVER above 195.
Prefer 183–188 characters so counting differences do not overshoot.
Budget BEFORE writing: mobile_title 65–75 characters (70–75 for German),
extension length = (185 - len(mobile_title) - 1), usually 109–119.
Treat both parts as ONE title joined by exactly ONE space.
Before output, RECOUNT the joined title character by character and rewrite
internally until it is in range. A short, natural title is better than a
long title over 195; never add irrelevant filler to meet the minimum.
No meaningful word root may be repeated even inside mobile_title: DO NOT
place "Women" + "Womens" or "Sweatshirt" twice, even if both chosen longtails
would conventionally include those words. The two longtails are chosen to be
independent: each must appear exactly once and in full before char 75.
Avoid repeating generic category nouns, and do not force extra keywords by
appending loose nouns to the end. Allocate extension space to verified distinct
features instead of verbose connecting prose.
The extension is a compact keyword-rich PHRASE, not a full extra paragraph.
NO REUSE AT ALL: after the mobile_title, no word root from its keywords,
product noun, feature, attributes or person/demographic may appear anywhere
in the extension. Example: if mobile includes "Quarter Zip", extension CANNOT
include "Quarter Zip", "Quarter-Zip Top", "Zipped", or "Zip". If front
includes "Sweatshirt" or "Women", extension may NOT reuse these words in
singular/plural or related variants. Also avoid repeating any meaningful
root twice inside extension. Follow forbidden_extension_roots STRICTLY.
Use only safe_extension_keywords/attributes from the supplied selection when
relevant and genuinely supported; never manufacture properties to fill space.
It has TWO complementary writing zones, but forms ONE continuous natural title:
MOBILE_TITLE: 65–75 characters (German 70–75), must show two precisely selected COMPLETE
longtails and the most distinctive true Hero Feature; place search-critical
information within the very first 75 characters. Do not pad to 75 with generic
words. EXTENSION: integrate previous highlight's strongest remaining product
attributes, search terms and realistic use contexts in flowing grammar, WITHOUT
repeating key roots from the mobile section. At least two successive groups of
[attribute1, attribute2, keyword] must appear in that order in the extension,
and each six chosen slots must have disjoint content roots,
but use natural connectors rather than mechanically pasted fragments. No bullet
points, fake facts, unverified fabric, colours or sizes, awkward SEO stuffing,
or new facts borrowed from style examples. Use precise locale spelling.
The final full title is MOBILE_TITLE + one space + EXTENSION. Count character
length programmatically if possible; don't claim certainty if unable.
Return ONLY JSON {mobile_title:string, extension:string,
extension_groups:[{attribute1:string,attribute2:string,keyword:string},...],
uncertainties:[string]}. No separate highlight or bullets.""",{
        'evidence':compact_facts,'chosen':compact_selection,
        'golden_style_examples_not_facts':examples,
        'feedback_on_previous_draft':feedback[:5],
        'previous_draft':previous,
        'anti_template_sample':[(x.get('title') or '')[:100] for x in others[:3]],
        'length':{'mobile_title':[70 if locale=='de_DE' else 65,75], 'complete_title':[180,195], 'preferred_total':[183,188], 'extension_budget':'185 - len(mobile_title) - 1'},'instruction':'Return only a candidate whose complete title passes the word-root exclusion and length checks.'},
        max_tokens=1250,stage='大标题生成')


def _repair_length(cfg,evidence,selection,draft,violations):
    """One focused model repair for a grossly out-of-range first draft.

    Never locally slice text: shortening it may drop a selected longtail,
    unsupported claims can be introduced, and all normal validations still run.
    """
    mobile=tidy(draft.get('mobile_title',''))
    extension=tidy(draft.get('extension',''))
    current=len(merge(mobile,extension))
    front_min=70 if evidence.get('locale')=='de_DE' else 65
    if (180<=current<=195 and front_min<=len(mobile)<=75) or not mobile or not extension:
        return draft
    result=_json_call(cfg, """You are a precision ecommerce TITLE EDITOR, not a fresh
copywriter. The previous attempt was rejected ONLY because it did not meet
hard length requirements. Rewrite the TWO fields to a fluent single title
that is 180–195 characters INCLUDING ALL spaces. Aim for 183–188.
MOBILE_TITLE must be 65–75 characters (70–75 for de_DE); it MUST retain
BOTH chosen complete longtails AND verified Hero Feature in the first 75.
The extension MUST fit a precise budget of 185 - len(mobile_title) - 1
characters after whitespace normalization. BEFORE responding, count each
field and revise until 180 <= len(mobile_title + ' ' + extension) <= 195.
Do not echo the previous verbose extension without shortening it.
Remove repeated product names, generic filler and low-value claims FIRST.
Keep two ordered attribute1/attribute2/keyword groups in the extension.
NO repetition of ANY mobile-title keyword or attribute root in ANY extension
word. Also do not reuse attribute or keyword roots within extension.
Do not repeat "Quarter Zip", "Sweatshirt", "Women" or any corresponding
plurals/derived forms when they were used in mobile_title.
Do not invent material, functionality, colour, size or age attributes.
Output ONLY JSON: {mobile_title:string,extension:string,
extension_groups:[{attribute1:string,attribute2:string,keyword:string},...],
uncertainties:[string]}. Count both parts carefully.""",{
        'locale':evidence.get('locale','en_GB'),
        'product_category':evidence.get('product_type',''),
        'visual_features':evidence.get('verified_visual_observations',{}),
        'trusted_attributes':evidence.get('documented_attributes',{}),
        'required_longtails':[x.get('phrase') for x in selection.get('title_longtails',[])],
        'required_hero_feature':selection.get('hero_feature',''),
        'previous':{'mobile_title':mobile,'extension':extension,
                    'extension_groups':draft.get('extension_groups',[])},
        'previous_total_chars':current,
        'required_total_chars':[180,195],
        'previous_rule_errors':violations[:5],
        'target_total_chars':185,
        'required_extension_chars':185-len(mobile)-1,
        'excess_or_short_chars':current-185,
        'forbidden_extension_roots':sorted(locked_front_roots(merge(mobile,extension),evidence.get('locale','en_GB'),mobile,extension))},max_tokens=1100,stage='大标题长度专项修正')
    if not isinstance(result,dict) or not result.get('mobile_title') or not result.get('extension'):
        raise AIError('长度专项修正未返回完整标题结构')
    return result


def _repair_repetition(cfg,evidence,selection,draft,issues):
    """Focused repair before a costly full regeneration.

    Reuses already verified facts and selected longtails, but never assumes
    that the model's rewrite passes code validation.
    """
    mobile=tidy(draft.get('mobile_title',''))
    extension=tidy(draft.get('extension',''))
    locale=evidence.get('locale','en_GB')
    result=_json_call(cfg,"""You are a STRICT ecommerce title copy editor.
Rewrite an invalid title so the very NEXT draft respects ALL constraints.
The EXACT two chosen longtail phrases must be COMPLETE within the first
75 characters. Start must be 65–75 chars (German: 70–75). Full joined title
must be 180–195 characters, ideally 183–188. Count spaces.
EXTENSION: NO roots appearing in mobile section may appear even ONCE in
extension. This includes ALL product-category, feature, attribute, gender and
keyword roots, not merely numbered keyword slots. For example, if front says
Quarter Zip Sweatshirt Women, the extension MUST NEVER contain any of
Quarter, Zip, Zipped, Sweatshirt, Women, Womens, or related inflections.
Each of the extension's meaningful roots must appear at most once. Keep
exactly two groups of attribute1,attribute2,keyword in the extension in
that order, with distinct and verified true features. No awkward SEO stuffing.
Never insert unverified fabrics or properties. Preserve the correct features
in front but restructure to avoid overlap and meet the 75-char limit.
After drafting, explicitly check every banned root and both lengths,
then silently fix again before returning JSON.
JSON {mobile_title:string,extension:string,
extension_groups:[{attribute1:string,attribute2:string,keyword:string},...],
uncertainties:[string]}.""",{
        'locale':locale,'category':evidence.get('product_type',''),
        'visual':evidence.get('verified_visual_observations',{}),
        'documented':evidence.get('documented_attributes',{}),
        'longtails':[x.get('phrase') for x in selection.get('title_longtails',[])],
        'hero_feature':selection.get('hero_feature',''),
        'forbidden_extension_roots':sorted(locked_front_roots(merge(mobile,extension),locale,mobile,extension)),
        'valid_extension_terms':_prepare_keyword_budget(selection,locale),
        'draft':{'mobile_title':mobile,'extension':extension,'extension_groups':draft.get('extension_groups',[])},
        'hard_errors':issues[:12],
        'target_characters':[183,188],'absolute_maximum':195},max_tokens=1200,stage='关键词禁复用专项修正')
    if not isinstance(result,dict) or not result.get('mobile_title') or not result.get('extension'):
        raise AIError('禁复用专项修正未返回完整结构')
    return result


def _quality_review(cfg,evidence,chosen,draft):
    """One semantic review after local hard-rule checks, not on every retry."""
    review_facts={'locale':evidence.get('locale','en_GB'),
        'observed':evidence.get('verified_visual_observations',{}),
        'documented':evidence.get('documented_attributes',{}),
        'uncertainties':evidence.get('visual_uncertainties',[])[:4]}
    result=_json_call(cfg,"""Independently review one 180–195 character Amazon
product title. Evaluate the first 75 characters for two accurate complementary
longtails, a visually supported distinctive feature, mobile readability,
then evaluate full title for native locale fluency, meaningful searchable terms,
unsupported claims, repeated content roots, and anti-template style. Reject
claims not supported by observations or trusted fields. Do not treat old ERP
titles as product truth. Code already checked length and keyword positioning:
focus on semantic accuracy and naturalness. Return JSON {pass:boolean,
problems:[short Chinese issues],unsupported_claims:[strings],confidence:0..100}.""",
        {'facts':review_facts,'longtails':chosen.get('title_longtails',[]),
         'full_title':draft['title'],'mobile_title':draft['mobile_title']},
        max_tokens=650,stage='AI 语义审校')
    if not isinstance(result,dict):raise AIError('AI 语义审校未返回对象')
    return result


def generate_listing(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    """One parent group -> one merged title; reuse independent cached stages."""
    if cfg.demo:raise AIError('严格文案模式不允许演示文本冒充合规标题，请配置真实模型')
    evidence=collect_evidence(cfg,product,store)
    if not (evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('缺少可信属性或视觉证据，不能只依靠旧标题推断卖点')
    selection=None
    selection_feedback=''
    for attempt in range(3):
        selection=select_terms(cfg,product,keyword_rows,evidence,store,
                     feedback=selection_feedback)
        tails=[x['phrase'] for x in selection['title_longtails']]
        locale=evidence.get('locale','en_GB')
        total_tail_chars=len(tails[0])+len(tails[1])+1
        common=roots(tails[0],locale)&roots(tails[1],locale)
        if common:
            selection_feedback='两条长尾复用了词根 '+', '.join(sorted(common))+ '。必须改选两条各自有独立信息且无词根重叠的精准长尾。'
            continue
        if total_tail_chars>69:
            selection_feedback=f'双长尾合计 {total_tail_chars} 字符，前 75 放不下商品视觉卖点。选用较短但更精准的候选。'
            continue
        break
    else:
        raise AIError('三轮选词仍不能选出互不重复、适合移动端 75 字符窗口的双长尾；需要更精准的词库候选')
    example_titles=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    previous=None;feedback=[];best=None
    for attempt in range(3):
        draft=_prompt_write(cfg,evidence,selection,feedback,previous,example_titles,golden)
        if not isinstance(draft,dict):raise AIError('模型未返回大标题 JSON 对象')
        before_repair_length=len(merge(draft.get('mobile_title',''),draft.get('extension','')))
        repair_details=[]
        front_min=70 if evidence.get('locale')=='de_DE' else 65
        mobile_raw=tidy(draft.get('mobile_title',''))
        ext_raw=tidy(draft.get('extension',''))
        if not (180<=before_repair_length<=195 and front_min<=len(mobile_raw)<=75):
            # First, save API calls when a short length gap can be fixed without
            # touching two full longtails or protected attribute/keyword slots.
            local_assign={**selection,'extension_groups':draft.get('extension_groups',[])}
            if front_min<=len(mobile_raw)<=75:
                local_title,local_ext,local_changes=balance_long_title(
                    merge(mobile_raw,ext_raw),product,local_assign,example_titles,mobile_raw,ext_raw)
                if local_changes:
                    draft={**draft,'extension':local_ext}
                    repair_details+=local_changes
            current_len=len(merge(draft.get('mobile_title',''),draft.get('extension','')))
            if not (180<=current_len<=195 and front_min<=len(tidy(draft.get('mobile_title','')))<=75):
                try:
                    fixed=_repair_length(cfg,evidence,selection,draft,
                               [f'当前大标题 {current_len} 字符，不符合 180–195'])
                    fixed_length=len(merge(fixed.get('mobile_title',''),fixed.get('extension','')))
                    fixed_front=len(tidy(fixed.get('mobile_title','')))
                    if ((180<=fixed_length<=195 and front_min<=fixed_front<=75) or
                        (abs(fixed_length-185)<abs(current_len-185) and
                         front_min<=fixed_front<=75)):
                        draft=fixed
                        repair_details.append(f'初稿 {before_repair_length} 字符，专项修正后 {fixed_length} 字符')
                except AIError as exc:
                    repair_details.append(f'长度专项修正失败：{exc}')
        mobile=tidy(draft.get('mobile_title',''));ext=tidy(draft.get('extension',''))
        title=merge(mobile,ext)
        groups=draft.get('extension_groups') or []
        assigned={**selection,'copy_mode':'single_long_title_v045',
                  'mobile_title':mobile,'extension':ext,'extension_groups':groups,
                  'evidence':evidence,'family_skus':product.get('member_skus',[product['sku']]),
                  'length_repair_log':repair_details,
                  'uncertainties':list(dict.fromkeys((selection.get('uncertainties') or [])+
                                  (draft.get('uncertainties') or [])))}
        issues=validate_long_title(product,title,assigned,example_titles,mobile,ext)
        if any('字符' in x for x in issues):
            new_title,new_ext,changes=balance_long_title(title,product,assigned,example_titles,mobile,ext)
            if changes:
                title=new_title;ext=new_ext;assigned['extension']=ext
                assigned['local_character_adjustments']=changes
                issues=validate_long_title(product,title,assigned,example_titles,mobile,ext)
        # One focused correctness pass when a first draft breaks the
        # no-reuse / phrase-position contract. The user only sees the outcome
        # after deterministic verification; the invalid first draft is never
        # considered a success.
        hard=[x for x in issues if x.startswith('错误：')]
        if hard and attempt == 0 and any(
            marker in x for x in hard for marker in
            ('复用词根','重复','长尾','前段','扩展组','前 75 字符')
        ):
            try:
                revised=_repair_repetition(cfg,evidence,selection,draft,hard)
                rm=tidy(revised.get('mobile_title',''));re=tidy(revised.get('extension',''))
                replacement_title=merge(rm,re)
                replacement_assign={**assigned,'mobile_title':rm,'extension':re,
                                    'extension_groups':revised.get('extension_groups') or []}
                replacement_issues=validate_long_title(
                    product,replacement_title,replacement_assign,example_titles,rm,re)
                # Only accept a focused rewrite that passes *all* hard rules;
                # otherwise keep prior candidate and use full feedback retry.
                if not [x for x in replacement_issues if x.startswith('错误：')]:
                    draft=revised; mobile=rm;ext=re;title=replacement_title
                    assigned=replacement_assign
                    assigned.setdefault('length_repair_log',[]).append('禁复用专项重写通过全部硬规则')
                    issues=replacement_issues
            except AIError as exc:
                assigned.setdefault('length_repair_log',[]).append(str(exc))
        previous={'mobile_title':mobile,'extension':ext,'title':title}
        hard=[x for x in issues if x.startswith('错误：')]
        if hard:
            feedback=hard[:5]
        else:
            critic=_quality_review(cfg,evidence,selection,previous)
            assigned['semantic_review']=critic
            if critic.get('pass') is True and not critic.get('unsupported_claims'):
                return title,'',assigned,issues
            feedback=['AI 语义审校：'+str(x) for x in
                      ((critic.get('problems') or [])+(critic.get('unsupported_claims') or []))[:5]]
            if not feedback:feedback=['AI 没有确认文案准确自然']
            issues+=['错误：AI 语义审校未通过：'+x for x in feedback]
        score=(sum(x.startswith('错误：') for x in issues), abs(len(title)-185))
        if best is None or score<best[0]:best=(score,title,assigned,list(dict.fromkeys(issues)))
    if best is None:raise AIError('AI 未返回任何候选大标题')
    _,title,assigned,issues=best
    return title,'',assigned,issues  # rejected result remains BLOCKED


# Legacy function name for callers that use the previous title/highlight API.
def validate_listing(product,title,highlight,assign,existing=None):
    if assign.get('copy_mode') in ('single_long_title_v045','single_long_title_v058_cycle','single_long_title_v059_evidence_slots','single_long_title_v060_flexible_cycle','single_long_title_v062_natural_recovery'):
        return validate_long_title(product,title,assign,existing)
    return ['错误：旧版标题/亮点不符合当前单条大标题规则，必须重新生成']

# v0.5.8 is the only generator used by the Windows UI. The older generator
# above stays solely for migration/legacy unit tests and previously saved work.
def _prompt_cycle_v058(cfg,evidence,selection,feedback='',previous=None,golden=None):
    locale=evidence.get('locale','en_GB')
    return _json_call(cfg,"""You write ONE Amazon listing TITLE with rigorously
structured SEO slots. Output DATA for the local deterministic title compiler;
do NOT output free-form prose that might bypass slot ordering.
MOBILE_HEAD: Write a short, natural front phrase of AT MOST 75 characters.
Both chosen complete, mutually independent longtail phrases and the single
strongest visibly verified distinguishing feature must be within the first
75 characters. There is NO MINIMUM front-phrase length. Do not duplicate
Women/Womens, sweatshirt/sweatshirts, quarter/zip etc. Do not invent facts.
Then supply BETWEEN SIX AND TEN OPTIONAL CANDIDATE GROUPS, ordered by value.
Every candidate group has EXACTLY 3 TEXT SLOTS:
  attribute1, attribute2, keyword.
Each slot must be a natural locale-appropriate phrase; every property must be
supported by photo observations or trustworthy data. The final title will use
TWO OR MORE complete groups in the mandatory repeating order
ATTRIBUTE1 ATTRIBUTE2 KEYWORD, ATTRIBUTE3 ATTRIBUTE4 KEYWORD2 ...,
and MUST END WITH THE LAST GROUP'S KEYWORD. Do not include loose prose outside
these slots. Avoid repetition of ANY meaningful word root across front and
ALL slots, and within each group. No irrelevant filler, unverified fabrics,
season, colour or claims. The program selects only valid groups to obtain
180–195 characters INCLUDING SPACES. Target ~187; 195 is ABSOLUTE MAX.
Provide diverse accurately supported attributes and distinct relevant keywords
so the program has enough choices to hit the interval, even if the initial
candidate title would have been 149 characters. For DE use natural German,
noun capitalization and local lexicon. UK and US spelling must match locale.
Return JSON ONLY: {mobile_title:string,
extension_groups:[{attribute1:string,attribute2:string,keyword:string},...],
uncertainties:[string]}. Do not concatenate extension, do not invent extra
longtail synonyms in extension. NEVER echo the two front longtails.""",{
        'locale':locale,'product_type':evidence.get('product_type',''),
        'verified_visual':evidence.get('verified_visual_observations',{}),
        'trusted_attributes':evidence.get('documented_attributes',{}),
        'required_longtails':[t['phrase'] for t in selection.get('title_longtails',[])],
        'hero':selection.get('hero_feature',''),
        'safe_slots':_prepare_keyword_budget(selection,locale),
        'last_failures':feedback,'previous_candidate':previous,
        'reference_styles_only':[{'title':g.get('title',''),'reason':g.get('rationale','')}
                                 for g in (golden or [])[:2]],
        'absolute_total_characters':[180,195],
        'front_must_not_exceed':75,'no_minimum_front_length':True,
        'requested_candidate_groups':[6,10],'cycle':'attribute1 attribute2 keyword repeated, title ends in keyword',
    },max_tokens=2200,stage='v0.5.8 结构化标题槽位生成')


def generate_listing_v058(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    """One click produces a fully checked title or explicit failure, never
    approves a too-short/too-long title and never pads unverifiable properties.
    """
    if cfg.demo:raise AIError('严格标题模式必须配置真实 AI，演示文本不能当作成品')
    from .title_cycle import compile_cycle, COPY_MODE
    evidence=collect_evidence(cfg,product,store)
    if not (evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('缺少可靠商品属性/图片证据，不能凭旧标题补写属性')
    locale=evidence.get('locale','en_GB')
    choice=None;reason=''
    for _ in range(3):
        choice=select_terms(cfg,product,keyword_rows,evidence,store,feedback=reason)
        tails=[x['phrase'] for x in choice['title_longtails']]
        shared=roots(tails[0],locale)&roots(tails[1],locale)
        if shared:
            reason='两条精准长尾含相同词根：'+', '.join(sorted(shared))
        elif len(tails[0])+len(tails[1])+1>73:
            reason='两条长尾相加过长，无法在前 75 字符展示两个完整短语'
        else:break
    else:raise AIError('无法选出适合首屏的两条互补精准长尾，请调整所选品类词库')
    others=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    feedback='';previous=None
    for attempt in range(4):
        draft=_prompt_cycle_v058(cfg,evidence,choice,feedback,previous,golden)
        if not isinstance(draft,dict):
            feedback='返回内容不是 JSON 对象';continue
        front=tidy(draft.get('mobile_title',''))
        groups=draft.get('extension_groups')
        if not isinstance(groups,list):groups=[]
        compiled=compile_cycle(front,groups,locale)
        if compiled is None:
            # This is not a 149-char title to publish: request more *factual*
            # groups/varied supported synonyms instead of length padding.
            preview=merge(front,' '.join(str(g.get('attribute1',''))+' '+str(g.get('attribute2',''))+' '+str(g.get('keyword',''))
                                         for g in groups[:2] if isinstance(g,dict)))
            feedback=(f'第 {attempt+1} 次槽位无法合法组合成 180–195 字符。'
                      f'两组预览 {len(preview)} 字符。需要更多互不复用的真实属性和独立关键词；'
                      '提供至少 6–10 组备选槽位。不要放宽字符上限，不允许填充泛词。')
            previous={'mobile_title':front,'first_groups':groups[:3]}
            continue
        title=compiled['title']
        assigned={**choice,'copy_mode':COPY_MODE,
                  'mobile_title':compiled['mobile_title'],
                  'extension':compiled['extension'],
                  'extension_groups':compiled['extension_groups'],
                  'evidence':evidence,
                  'family_skus':product.get('member_skus',[product['sku']]),
                  'uncertainties':list(dict.fromkeys((choice.get('uncertainties') or [])+
                                                            (draft.get('uncertainties') or []))),
                  'structured_cycle_v058':True}
        problems=validate_long_title(product,title,assigned,others,
                                     compiled['mobile_title'],compiled['extension'])
        hard=[p for p in problems if p.startswith('错误：')]
        if hard:
            feedback='；'.join(hard[:5]);previous=compiled
            continue
        semantic=_quality_review(cfg,evidence,choice,{'title':title,
                'mobile_title':compiled['mobile_title']})
        assigned['semantic_review']=semantic
        if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
            return title,'',assigned,problems
        feedback='AI 语义审稿不通过：'+ '；'.join(
            (semantic.get('problems') or [])+(semantic.get('unsupported_claims') or []))[:450]
        previous=compiled
    # Do not persist a misleading 'almost finished' draft as though it is usable.
    raise AIError('标题生成未能达到严格规则（180–195 字符＋双精准长尾＋属性属性关键词循环＋关键词结尾＋词根不复用）：'
                  +str(feedback)[:500]+'。请核实商品属性和当前品类词库后重试。')


# v0.5.9: Evidence-bound slots, separately validated against the active bank.
def _prompt_cycle_v059(cfg,evidence,selection,contract,feedback='',previous=None,golden=None):
    """The LLM chooses EXACT existing entries, not free-form pseudo-slots."""
    return _json_call(cfg,"""Write ONE SEO-aware Amazon TITLE from VERIFIED slots only.
The FIRST 75 characters must contain both chosen complete longtails and the
most distinctive visibly supported design feature. The front may be shorter
than 65; do not pad it. Every subsequent character MUST come from full slots:
ATTRIBUTE_1 ATTRIBUTE_2 KEYWORD_1 ATTRIBUTE_3 ATTRIBUTE_4 KEYWORD_2 ...
There must be at least 2 complete groups; the ENTIRE 180–195-character title
MUST END in the last group's keyword. Each ATTRIBUTE slot is ONE attribute
concept, not three or four loosely connected descriptors. Each KEYWORD slot
must be a word-for-word exact item from ALLOWED_KEYWORDS, NEVER a lifestyle
sentence such as 'Relaxed Weekends' or a made-up synonym. Each attribute slot
must exactly equal an ALLOWED_ATTRIBUTES item based on documented evidence or
visible garment construction. Two attributes before EVERY keyword. Do NOT
invent softness, composition, comfortable/breathable, outdoor suitability,
season, clothing colour, zip fraction, exact neck depth or other features.
When clear, use precise visually observed placket/closure/neck/cuff/hem
construction. If zip length is unclear, do not name it a quarter/half zip.
No token stem appearing in front may be reused in ANY later slot, and no stem
may repeat among later slots. Select 6–10 candidate COMPLETE groups ordered by
precision and relevance; local code will choose compatible groups to reach
180–195 characters. Do not write the whole title yourself: return ONLY JSON:
{"mobile_title":"...","extension_groups":[{"attribute1":"EXACT allowed attribute",
"attribute2":"EXACT allowed attribute","keyword":"EXACT allowed keyword"}],
"uncertainties":["Only material uncertainties affecting factual claims"]}.
The local compiler will reject extra attributes within a slot, fabricated
keywords, all repeats, <180 or >195, and unverified details. If not enough
factual options exist, return fewer groups rather than inventing filler.
UK/DE/US spelling follows the supplied locale.""",{
        'locale':evidence.get('locale','en_GB'),
        'trusted_visual':evidence.get('verified_visual_observations',{}),
        'documented_fields':evidence.get('documented_attributes',{}),
        'longtails':[x.get('phrase','') for x in selection.get('title_longtails',[])],
        'hero':selection.get('hero_feature',''),
        'ALLOWED_ATTRIBUTES':[x['phrase'] for x in contract['allowed_attributes']],
        'ALLOWED_KEYWORDS':[x['phrase'] for x in contract['allowed_keywords'][:50]],
        'last_failures':feedback,'previous':previous,
        'examples_are_style_only':[{'title':x.get('title','')} for x in (golden or [])[:1]],
        'total_length':[180,195], 'first_75_priority':True,
    },max_tokens=1900,stage='v0.5.9 真实证据与词库锁定标题')


def generate_listing_v059(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    """Generate only fully verified structural titles; never publish padded prose.

    AI still performs lexical/semantic selection; this gate proves provenance,
    character count, group order, no reuse, and last-word is a real keyword.
    """
    if cfg.demo:raise AIError('真实标题模式必须连接 AI，演示生成不允许导出')
    from .title_cycle import compile_cycle, COPY_MODE_V059, candidate_groups_from_banks
    from .title_contract import make_contract
    evidence=collect_evidence(cfg,product,store)
    if not (evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('缺少已核实的商品图片特征或属性，禁止依赖旧标题凑文案')
    locale=evidence.get('locale','en_GB')
    choice=None;reason=''
    for _ in range(3):
        choice=select_terms(cfg,product,keyword_rows,evidence,store,feedback=reason)
        tails=[x['phrase'] for x in choice['title_longtails']]
        shared=roots(tails[0],locale)&roots(tails[1],locale)
        if shared:reason='双长尾词根重叠：'+', '.join(sorted(shared))
        elif len(tails[0])+len(tails[1])+1>73:
            reason='双长尾总长度过长，无法在前 75 字符完整展示'
        else:break
    else:raise AIError('未找到两个互补精准长尾；请检查当前选定品类词库')
    contract=make_contract(product,keyword_rows,evidence,choice)
    attrs=contract['allowed_attributes']; kws=contract['allowed_keywords']
    if len(attrs)<4 or len(kws)<2:
        raise AIError(f'无法按“2属性＋1词”写到 180–195：只有 {len(attrs)} 条未重复的已核实属性、'
                      f'{len(kws)} 条相关且未冲突的真实词库关键词。请补商品细节图片/可信属性或当前品类词库；不能靠空泛场景凑字数。')
    others=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    feedback='';previous=None
    for attempt in range(3):
        response=_prompt_cycle_v059(cfg,evidence,choice,contract,feedback,previous,golden)
        front=tidy(response.get('mobile_title','')) if isinstance(response,dict) else ''
        groups=response.get('extension_groups',[]) if isinstance(response,dict) else []
        if not isinstance(groups,list):groups=[]
        composed=compile_cycle(front,groups,locale,
            allowed_attributes=attrs,allowed_keywords=kws)
        if composed is None:
            # One-request local fallback: use only pre-approved entries (no
            # language-model invention), then still require semantic review.
            fallback=candidate_groups_from_banks(front,attrs,kws,locale)
            composed=compile_cycle(front,fallback,locale,
                allowed_attributes=attrs,allowed_keywords=kws)
        if composed is None:
            feedback=(f'第{attempt+1}次：结构化素材无法组出 180–195 字符。'
                      '必须逐字段从 ALLOWED_ATTRIBUTES 和 ALLOWED_KEYWORDS 精确选择，'
                      '每组严格2属性1关键词且词根全局不重复；需要更多不同来源的实际素材。')
            previous={'mobile_title':front,'extension_groups':groups[:4]}
            continue
        title=composed['title']
        assigned={**choice,'copy_mode':COPY_MODE_V059,
            'mobile_title':composed['mobile_title'],'extension':composed['extension'],
            'extension_groups':composed['extension_groups'],
            'allowed_attributes':attrs,'allowed_keywords':kws,
            'evidence':evidence,'family_skus':product.get('member_skus',[product['sku']]),
            'uncertainties':list(dict.fromkeys((choice.get('uncertainties') or [])+
                                                  (response.get('uncertainties') or []))),
            'structured_evidence_slots_v059':True}
        problems=validate_long_title(product,title,assigned,others,
                             composed['mobile_title'],composed['extension'])
        if any(p.startswith('错误：') for p in problems):
            feedback='；'.join(p for p in problems if p.startswith('错误：'))[:500]
            previous=composed
            continue
        semantic=_quality_review(cfg,evidence,choice,{
            'title':title,'mobile_title':composed['mobile_title']})
        assigned['semantic_review']=semantic
        if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
            return title,'',assigned,problems
        feedback='AI 审稿未通过：'+'；'.join(
            (semantic.get('problems') or [])+(semantic.get('unsupported_claims') or []))[:450]
        previous=composed
    raise AIError('当前主体没有得到符合规范的标题：'+feedback[:500]+
                  '。只允许真实属性 + 当前品类真实关键词；不再用泛型场景或多属性伪装一个关键词。')


# v0.6.2: keep titles writable even when root filtering consumes all category nouns.
RESCUE_COPY_MODE = 'single_long_title_v062_natural_recovery'

def _rescue_write_v062(cfg,evidence,selection,bank,feedback='',previous=None,golden=None):
    """Use verified facts and actual category bank, not artificial N-core slots."""
    return _json_call(cfg,"""You are an expert UK/US/DE Amazon product title writer.
Create ONE readable listing title. HARD length 180-195 total characters
including all spaces; aim for 186-189. The first 75 chars contain BOTH
complete supplied precise longtails plus the strongest visible hero feature.
No fabricated fibre composition, colour shared across variants, special
neckline, functions, claims or season. All concrete attributes must be
supported by TRUSTED_FACTS or VERIFIED_VISUAL. Write a natural continuation
using only confirmed attributes, typically 2-4 attributes per group,
then a relevant genuine category-bank keyword. End with ONE exact bank
keyword. Do not force a second or third independent product noun: the front
longtails may have consumed the entire product category vocabulary.
Never repeat a distinctive attribute (Quarter Zip, Ribbed Cuffs, Pocket etc.)
or complete longtail. Minimise repetition of generic garment nouns too;
when no synonym exists you may repeat one product noun once, but do not
repeat the full keyword phrase. Avoid generic padding like Relaxed Weekends.
RETURN exactly JSON: {\"mobile_title\":\"...\",\"extension\":\"...\",\"ending_keyword\":\"EXACT entry from KEYWORD_BANK\"}.
The client counts characters, not you. On repair, directly address the
provided measured errors and previous output.""",{
       'locale':evidence.get('locale','en_GB'),
       'TRUSTED_FACTS':evidence.get('documented_attributes') or {},
       'VERIFIED_VISUAL':evidence.get('verified_visual_observations') or {},
       'TWO_LONGTAILS':[x.get('phrase','') for x in selection.get('title_longtails',[])],
       'HERO_FEATURE':selection.get('hero_feature',''),
       'KEYWORD_BANK':[x.get('phrase','') for x in bank[:45]],
       'hard_total_length':[180,195], 'target_length':188,
       'previous_errors':feedback, 'previous_draft':previous,
       'style_examples':[x.get('title','') for x in (golden or [])[:1]]
       }, max_tokens=1150,stage='v0.6.2 保底自然标题生成')

def _rescue_generate_v062(cfg,product,keyword_rows,evidence,selection,existing,golden,reason=''):
    """Attempt a sourced full title; never pretend an invalid draft passed."""
    from .title_rescue import source_keywords
    from .title_contract import keyword_inventory
    bank=keyword_inventory(product,keyword_rows,evidence,selection)
    # A complete keyword bank remains available even if two title longtails
    # already used its garment nouns. The old algorithm discarded these here.
    if not bank:
        raise AIError('当前品类词库没有任何可核实的相关商品词；请检查品类映射')
    locale=evidence.get('locale','en_GB')
    feedback=reason;previous=None;best=None;best_score=10**10
    for attempt in range(3):
        try:
            obj=_rescue_write_v062(cfg,evidence,selection,bank,feedback,previous,golden)
        except AIError:
            if best:break
            raise
        if not isinstance(obj,dict):continue
        mobile=tidy(obj.get('mobile_title'));ext=tidy(obj.get('extension'))
        title=merge(mobile,ext);ending=tidy(obj.get('ending_keyword'))
        assigned={**selection,'copy_mode':RESCUE_COPY_MODE,
             'mobile_title':mobile,'extension':ext,'ending_keyword':ending,
             'source_keywords':bank,'evidence':evidence,
             'family_skus':product.get('member_skus',[product['sku']]),
             'rule_exception_review_required':False,
             'generation_note':'类别核心词已被前段占用，使用自然标题兜底'}
        issues=validate_long_title(product,title,assigned,existing,mobile,ext)
        hard=[x for x in issues if x.startswith('错误：')]
        score=abs(188-len(title))+len(hard)*70
        if title and score<best_score:
            best=(title,assigned,issues);best_score=score
        if not hard:
            semantic=_quality_review(cfg,evidence,selection,{'title':title,'mobile_title':mobile})
            assigned['semantic_review']=semantic
            if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
                assigned['rule_exception_review_required']=True
                issues=list(dict.fromkeys(issues+['提醒：已使用自然标题备用模式，属性/关键词节奏需要逐 SKU 人工确认']))
                return title,'',assigned,issues
            feedback='语义审核不通过：'+'；'.join((semantic.get('problems') or [])+(semantic.get('unsupported_claims') or []))[:400]
        else:
            feedback='；'.join(hard)[:650]
        previous={'mobile_title':mobile,'extension':ext,'ending_keyword':ending,
                  'actual_length':len(title)}
    # Save nonconforming text for transparent manual diagnosis. It remains BLOCKED.
    if best:
        title,assigned,issues=best
        issues=list(dict.fromkeys(issues+['错误：自动修正次数耗尽，保留草稿供查看，禁止作为合格文案导出']))
        assigned['generation_note']='生成草稿；未通过完整规则，禁止导出'
        return title,'',assigned,issues
    raise AIError('保底写作未产生任何可解析的大标题，请检查模型响应')

# v0.6.0: 3-attribute preferred; allowed 1..4 per keyword for length balancing.
def _prompt_cycle_v060(cfg,evidence,selection,contract,feedback='',previous=None,golden=None):
    """The AI chooses SOURCE-EXACT phrases; the local compiler chooses counts."""
    return _json_call(cfg,"""You select VERIFIED phrase SLOTS for ONE Amazon TITLE.
The first visible 75 characters should contain TWO complete, independent
precise longtails, followed by the most distinctive visible product feature.
Do not invent or duplicate the longtails. Do not use a child-only colour/size
in a parent-shared title.

AFTER the two longtails, supply ordered, distinct candidate cycles:
  ATTR1 ATTR2 ATTR3 CORE_KEYWORD1
  ATTR4 ATTR5 ATTR6 CORE_KEYWORD2 ...
Each proposed cycle has preferably THREE separate attributes. You may offer
FOUR verified attributes in a group; the LOCAL compiler is allowed to remove
up to two whole attributes to reach 180-195 total characters. Every single
attribute MUST be one EXACT independent item from ALLOWED_ATTRIBUTES, and
EVERY keyword MUST be ONE EXACT item from ALLOWED_KEYWORDS. No invented phrases,
no combined attributes disguised as one slot, no generic filler. Each word root
used in the first 75 chars or earlier cycle is LOCKED and must never repeat,
including synonyms with the same root (Women/Womens, Zip/Zipped, etc).

The FINAL title must end in a REAL core keyword. Local code, not you, checks
length 180–195 incl spaces and selects valid combinations with default 3
attributes per core word; 1–4 attributes are permitted only if needed.
Prioritize true item-specific visible details and natural British/American/German
product-search language. The material COMPOSITION cannot be guessed from photo.
If you cannot find enough factual independent attributes, return fewer candidates
rather than inventing details. Do NOT write a free-text completed title.

Return JSON ONLY in this schema:
{"mobile_title":"first two complete longtails plus hero (<76 chars)",
 "extension_groups":[{"attributes":["EXACT attribute A","EXACT attribute B",
 "EXACT attribute C","optional EXACT attribute D"],"keyword":"EXACT core keyword"},...],
 "uncertainties":[]}
Return 6–12 diverse candidates IF the evidence permits.
""",{
        'locale':evidence.get('locale','en_GB'),
        'verified_visual':evidence.get('verified_visual_observations',{}),
        'trusted_attributes':evidence.get('documented_attributes',{}),
        'precise_longtails':[x.get('phrase','') for x in selection.get('title_longtails',[])],
        'hero_feature':selection.get('hero_feature',''),
        'ALLOWED_ATTRIBUTES':[x['phrase'] for x in contract['allowed_attributes']],
        'ALLOWED_KEYWORDS':[x['phrase'] for x in contract['allowed_keywords'][:65]],
        'previous_issues':feedback,'previous_response':previous,
        'good_examples_for_style_only':[{'title':x.get('title','')} for x in (golden or [])[:1]],
        'hard_total_characters':[180,195],'preferred_chars':187,
        'preferred_attributes_per_cycle':3,'allowed_attributes_per_cycle':[1,4],
        'must_end_with':'real keyword from current category'
    },max_tokens=2100,stage='v0.6.1 真实类目词与灵活属性标题')


def generate_listing_v060(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    """Preserve full evidence/semantic gates while permitting variable attr count."""
    if cfg.demo:raise AIError('真实大标题必须连接 AI；演示模式不可生成上架文案')
    from .title_flexible import (COPY_MODE_V060,compile_flexible,
                                 candidate_flexible_from_banks)
    from .title_contract import make_contract
    evidence=collect_evidence(cfg,product,store)
    if not(evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('缺少已核实商品图片特征或商品属性，不允许用原旧标题编造新标题')
    locale=evidence.get('locale','en_GB')
    reason='';selection=None
    for _ in range(3):
        selection=select_terms(cfg,product,keyword_rows,evidence,store,feedback=reason)
        tails=[x['phrase'] for x in selection.get('title_longtails',[]) if isinstance(x,dict)]
        if len(tails)!=2:
            reason='必须选择两个完整且互补的精准长尾词'
        elif roots(tails[0],locale)&roots(tails[1],locale):
            reason='两条精准长尾含重复词根'
        elif len(tails[0])+len(tails[1])+1>73:
            reason='两个长尾过长，前75字符不能完整展示'
        else:break
    else:raise AIError('当前品类没有找到前75字符内互不复用的两条精准长尾')
    # A frequent v0.6.0 failure: first lock every root in both longtails,
    # then discover that the chosen pair consumed ALL category core words.
    # Choose a different front phrase *before* asking the title model to write.
    contract=None
    for selection_attempt in range(2):
        contract=make_contract(product,keyword_rows,evidence,selection)
        attrs=contract['allowed_attributes'];kws=contract['allowed_keywords']
        if len(attrs)>=2 and len(kws)>=2:
            break
        if selection_attempt<1:
            constraint=(f'当前选出的两条长尾已锁住后段大多数词根，只剩 {len(kws)} 个不同的类目核心词、'
                f'{len(attrs)} 个具体属性。请更换标题前段长尾组合，给后段保留不同的词根；'
                '不要指定不存在的领口、拉链或材质。')
            selection=select_terms(cfg,product,keyword_rows,evidence,store,feedback=constraint)
    if len(attrs)<2 or len(kws)<2:
        return _rescue_generate_v062(cfg,product,keyword_rows,evidence,selection,
            [x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])],
            golden,reason='严格组合因真实词库的类目词根与前段重叠而不可用；请以实际商品为先')
    others=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    feedback='';previous=None
    for attempt in range(3):
        resp=_prompt_cycle_v060(cfg,evidence,selection,contract,feedback,previous,golden)
        front=tidy(resp.get('mobile_title')) if isinstance(resp,dict) else ''
        proposed=resp.get('extension_groups',[]) if isinstance(resp,dict) else []
        if not isinstance(proposed,list):proposed=[]
        composed=compile_flexible(front,proposed,locale,
                                  allowed_attributes=attrs,allowed_keywords=kws)
        if composed is None and front:
            # Same product fact and keyword pools; no new API call and no guesswork.
            fallback=candidate_flexible_from_banks(front,attrs,kws,locale)
            composed=compile_flexible(front,proposed+fallback,locale,
                                      allowed_attributes=attrs,allowed_keywords=kws)
        if composed is None:
            feedback=('第'+str(attempt+1)+'轮没有找到 180–195 字符且不重复的合法组合。'
                      '请重新选择不同核心关键词和具体属性。每组默认3属性，允许1–4属性，'
                      '末尾必须是词库关键词；不得用空泛属性填充。')
            previous={'mobile_title':front,'extension_groups':proposed[:4]}
            continue
        title=composed['title']
        assigned={**selection,'copy_mode':COPY_MODE_V060,
            'mobile_title':composed['mobile_title'],'extension':composed['extension'],
            'extension_groups':composed['extension_groups'],
            'attribute_count':composed['attribute_count'],
            'allowed_attributes':attrs,'allowed_keywords':kws,
            'evidence':evidence,'family_skus':product.get('member_skus',[product['sku']]),
            'uncertainties':list(dict.fromkeys((selection.get('uncertainties') or [])+
                                              (resp.get('uncertainties') or []))),
            'structured_flexible_slots_v060':True}
        issues=validate_long_title(product,title,assigned,others,
                                   composed['mobile_title'],composed['extension'])
        hard=[x for x in issues if x.startswith('错误：')]
        if hard:
            feedback='；'.join(hard)[:500];previous=composed;continue
        semantic=_quality_review(cfg,evidence,selection,{
            'title':title,'mobile_title':composed['mobile_title']})
        assigned['semantic_review']=semantic
        if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
            return title,'',assigned,issues
        feedback='语义审稿失败：'+'；'.join((semantic.get('problems') or [])+
                                    (semantic.get('unsupported_claims') or []))[:450]
        previous=composed
    return _rescue_generate_v062(cfg,product,keyword_rows,evidence,selection,
        others,golden,reason=feedback)

# v0.6.4: verified custom ATTRIBUTE fallback when the keyword bank is too narrow.
def _prompt_custom_attributes_v064(cfg, evidence, attrs, feedback=''):
    """Ask for concise *evidence-anchored* alternatives, never invented claims."""
    from .custom_attributes import evidence_anchors
    anchors=evidence_anchors(evidence)
    if not anchors:
        return []
    response=_json_call(cfg, """You are an evidence-bound Amazon attribute editor.
The seller allows CUSTOM ATTRIBUTES when its keyword attribute list does not
match the product. You must rewrite or split ONLY factual observations and
trusted product fields. You may paraphrase an observed feature, but MUST NOT
introduce any material, function, fabric claim, age, season, color, zip type,
neck type, pockets or construction not explicitly stated in your cited source.
Make natural concise 1-5 word English or German attribute phrases. Do NOT
create product-class CORE terms or longtails. Avoid vague filler like 'casual
weekend looks'. Each candidate must quote ONE EXACT full evidence phrase from
EVIDENCE_ANCHORS, using its exact field and source. Examples of valid edits:
'Ribbed cuffs and hem' -> 'Ribbed cuffs'; 'Ribbed cuffs and hem' ->
'Ribbed hem' (when both are in that exact quote). No unsupported synonyms.
Return JSON ONLY: {"attributes":[{"phrase":"...",
"evidence_quote":"EXACT supplied phrase", "evidence_field":"EXACT field",
"evidence_source":"EXACT source"}],"uncertainties":[]}.
Provide up to 24 distinct candidates, but never manufacture facts to hit a count.
""", {'locale':evidence.get('locale','en_GB'),
       'EVIDENCE_ANCHORS':anchors[:45],
       'existing_attribute_phrases':[x.get('phrase','') for x in attrs][:60],
       'past_failure':feedback}, max_tokens=1600,
       stage='自拟属性补充')
    if not isinstance(response,dict):
        return []
    return response.get('attributes',[]) if isinstance(response.get('attributes'),list) else []


def _extend_attributes_from_evidence_v064(cfg, evidence, attrs, store=None, feedback=''):
    """Cache accepted, anchored rewrites; never promote them to core keywords."""
    from .custom_attributes import approve_custom_attributes, evidence_anchors
    anchors=evidence_anchors(evidence)
    if not anchors:
        return list(attrs), []
    cache_key={'sku':evidence.get('sku'), 'locale':evidence.get('locale'),
               'anchors':anchors, 'model':cfg.model, 'base':cfg.base_url,
               'rule_version':'v064_source_anchored_custom_attributes'}
    cached=cache_load(store,'custom_attributes',cache_key)
    if cached is None:
        proposals=_prompt_custom_attributes_v064(cfg,evidence,attrs,feedback)
        cache_save(store,'custom_attributes',cache_key,proposals)
    else:
        proposals=cached
    additions=approve_custom_attributes(proposals,evidence,evidence.get('locale','en_GB'),attrs)
    return list(attrs)+additions, additions

# v0.6.3: the separate core-item column, not all search keywords, owns core slots.
def _prompt_cycle_v063(cfg,evidence,selection,attrs,cores,feedback='',previous=None,golden=None):
    """Model proposes strictly typed, sourced slots, never a free-text paragraph."""
    return _json_call(cfg, """You are a strict Amazon listing slot selector.
Write ONE title using precisely this order:
LONGTAIL_1 LONGTAIL_2 then [ATTRIBUTE_1 ATTRIBUTE_2 CORE_WORD_1] repeated.
Every repeated group has EXACTLY TWO distinct attributes and ONE distinct
CORE PRODUCT TERM. The result ends at its last CORE PRODUCT TERM. Do not
insert any other text, conjunctions, punctuation, or commas between slots.
LONGTAILS are only search tail terms (longtail/hot/traffic); CORE terms are
ONLY from the seller's '词根属性 / 关键词' core product column;
ATTRIBUTES are supported by real visual observations/documented features,
preferably taken from '词根属性 / 属性' columns. Never promote a traffic word
or lengthy '核心关键词' sample paragraph into a CORE slot.
Never reuse any meaningful keyword or property root from the first 75 visible
characters or any previous group. No colour unique to a child variation.
No fake materials, necklines, seasons, pockets, hood, style or functions.
The local program WILL compute a full title of 180–195 characters, targeting
188, and choose between your proposed groups. Supply as many accurately sourced
alternative 2+1 groups as possible (up to 16), distinct and natural; no filler.
If unable to find sufficient truthful source phrases, give fewer valid groups.
JSON ONLY: {"mobile_title":"two exact longtails, plus brief genuine hero feature if space",
"extension_groups":[{"attribute1":"EXACT allowed attribute","attribute2":"EXACT allowed attribute","keyword":"EXACT CORE item"}],
"uncertainties":[]}""", {
        'locale':evidence.get('locale','en_GB'),
        'visual_facts':evidence.get('verified_visual_observations') or {},
        'documented_facts':evidence.get('documented_attributes') or {},
        'precise_longtails':[x.get('phrase') for x in selection.get('title_longtails',[])],
        'hero_feature':selection.get('hero_feature',''),
        'ALLOWED_ATTRIBUTES':[x['phrase'] for x in attrs][:60],
        'ALLOWED_CORE_WORDS':[x['phrase'] for x in cores][:30],
        'forbidden_reuse':'all front and prior substantive roots',
        'required_title_characters':[180,195], 'preferred':188,
        'previous_errors':feedback,'previous':previous,
        'good_style_examples':[x.get('title','') for x in (golden or [])[:1]]
    },max_tokens=1600,stage='v0.6.3 双属性核心词选择')


def generate_listing_v063(cfg,product,keyword_rows,existing=None,golden=None,store=None):
    """Only successful 180–195-character 2+1 titles are considered generated."""
    from .title_v063 import (COPY_MODE_V063, banks_by_role,
        get_verified_attribute_pool, get_core_pool, compile_title,
        generate_local_candidates, validate_title)
    from .longtitle import TITLE_MIN,TITLE_MAX
    if cfg.demo:raise AIError('正式标题请连接 AI 模型；演示模式不允许生成')
    evidence=collect_evidence(cfg,product,store)
    if not (evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('缺少真实商品属性或图片特征，请先核对图片，不根据原 ERP 标题猜测')
    locale=evidence.get('locale','en_GB')
    bank=banks_by_role(keyword_rows)
    if not bank['core']:
        raise AIError('当前品类未读到「词根属性→关键词」核心商品词，请检查词库导入分类')
    if len(bank['longtails'])<2:
        raise AIError('当前品类长尾/流量/热搜类词不足两条，请检查词库分类')
    attrs=get_verified_attribute_pool(keyword_rows,evidence,locale)
    cores=get_core_pool(keyword_rows,product,evidence)
    custom_additions=[]
    custom_tried=False
    # The bank is a preference, NOT an exclusive dictionary of attributes.
    # With too few attribute choices, request safely paraphrased attributes
    # anchored to concrete visual/documented evidence before refusing.
    if len(attrs)<5:
        try:
            attrs, custom_additions=_extend_attributes_from_evidence_v064(
                cfg,evidence,attrs,store,'词库属性候选太少，请从已确认的图像及字段提炼属性')
        except AIError:
            pass  # A supplementary stage must not block an otherwise usable bank.
        custom_tried=True
    if len(attrs)<2 or not cores:
        raise AIError(f'已尝试实物属性与自拟属性补充：可用 {len(attrs)} 条属性、{len(cores)} 条相关核心词。'
                      '无法确认的材质/功能不会自拟；核心商品词仅来自本品类词根属性 A 列。')
    others=[x for x in (existing or []) if x.get('sku') not in product.get('member_skus',[])]
    reason=''
    for select_attempt in range(2):
        selection=select_terms(cfg,product,keyword_rows,evidence,store,feedback=reason)
        tails=[tidy(x.get('phrase')) for x in selection.get('title_longtails',[]) if isinstance(x,dict)]
        if len(tails)!=2 or len(' '.join(tails))>75 or roots(tails[0],locale)&roots(tails[1],locale):
            reason='双精准长尾必须完整容纳于前75字符，且不能复用词根。请选择另一组。';continue
        plain_front=' '.join(tails)
        front_roots=roots(plain_front,locale)
        available_core=[c for c in cores if not roots(c['phrase'],locale)&front_roots]
        available_attrs=[a for a in attrs if not roots(a['phrase'],locale)&front_roots]
        # The front-tail selection matters; avoid exhausting all real CORE slots.
        if not available_core:
            reason='选中的双长尾耗尽全部不重复的词表核心商品词；换一组同样精准但给后段保留核心词的长尾';continue
        feedback='';previous=None
        for attempt in range(2):
            resp=_prompt_cycle_v063(cfg,evidence,selection,available_attrs,available_core,feedback,previous,golden)
            raw_front=tidy(resp.get('mobile_title')) if isinstance(resp,dict) else ''
            if raw_front and len(raw_front)<=75 and all(normalized(t) in normalized(raw_front) for t in tails) and not repeated_mobile_roots(raw_front,locale) and not re.search(r'[,;]',raw_front):
                front=raw_front
            else:front=plain_front
            if len(front)>75:front=plain_front
            hero=tidy(selection.get('hero_feature',''))
            if front==plain_front and hero and not roots(hero,locale)&roots(front,locale) and len(front)+1+len(hero)<=75:
                front=front+' '+hero
            proposal=resp.get('extension_groups',[]) if isinstance(resp,dict) else []
            if not isinstance(proposal,list):proposal=[]
            # First value the AI's proposed order. Then widen the *local* search
            # across approved, verifiable individual slots without new API calls.
            composed=compile_title(front,proposal,attrs,cores,locale)
            if composed is None:
                local=generate_local_candidates(front,attrs,cores,locale,limit=300)
                composed=compile_title(front,[x for x in proposal if isinstance(x,dict)]+local,attrs,cores,locale)
            if composed is None and not custom_tried:
                try:
                    attrs, custom_additions=_extend_attributes_from_evidence_v064(
                        cfg,evidence,attrs,store,
                        '原词表属性或短属性不够填满180–195字符；只可自拟已有图片/字段事实的精确属性')
                except AIError:
                    pass
                custom_tried=True
                # Rebuild after expanding verified candidate inventory; the AI
                # does not need to be called again just to pick extra slots.
                expanded=generate_local_candidates(front,attrs,cores,locale,limit=450)
                composed=compile_title(front,proposal+expanded,attrs,cores,locale)
            if composed is None:
                feedback=('本次词库属性与已核实自拟属性仍无法组成180–195字符。'
                          '继续选不同的双长尾和相关核心词，属性不必与词表字面完全相同。')
                previous={'mobile_title':front,'extension_groups':proposal[:6]}
                continue
            title=composed['title']
            assigned={**selection,'copy_mode':COPY_MODE_V063,
                'mobile_title':composed['mobile_title'],'extension':composed['extension'],
                'extension_groups':composed['extension_groups'],
                'allowed_attributes':attrs,'allowed_keywords':cores,
                'source_core_words':cores,'evidence':evidence,
                'custom_attributes':custom_additions,
                'custom_attribute_policy':'仅基于图片可见特征/可信属性列自拟，证据可追溯',
                'family_skus':product.get('member_skus',[product['sku']]),
                'category_word_roles':'core=词根属性关键词列; attribute=属性列; tails=长尾热搜流量',
                'uncertainties':list(dict.fromkeys((selection.get('uncertainties') or [])+
                                                   (resp.get('uncertainties') or [])))}
            issues=validate_long_title(product,title,assigned,others,composed['mobile_title'],composed['extension'])
            hard=[x for x in issues if x.startswith('错误：')]
            if hard:
                feedback='；'.join(hard)[:550]
                previous={'mobile_title':front,'extension_groups':proposal[:6]}
                continue
            semantic=_quality_review(cfg,evidence,selection,{'title':title,'mobile_title':front})
            assigned['semantic_review']=semantic
            if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
                return title,'',assigned,issues
            feedback='AI 事实/自然度审稿未通过：'+'；'.join(
                (semantic.get('problems') or [])+(semantic.get('unsupported_claims') or []))[:350]
            previous=composed
        reason='当前双长尾组合无法在真实词库中拼出合格且自然的标题，请更换长尾组合并为末尾核心词保留词根'
    raise AIError('未生成可导出的完整标题：已先检索词库属性，并尝试根据图片/可信字段自拟有证据属性，'
                  '仍无法同时满足180–195字符、双长尾及属性属性核心词循环。'
                  f'目前可用属性{len(attrs)}条（新增自拟{len(custom_additions)}条）、真实核心词{len(cores)}条。'
                  '请检查具体的双长尾与核心词冲突；系统没有编造材质或商品功能。')
