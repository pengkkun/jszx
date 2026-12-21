"""v0.6.5 production writer: AI selects exact seller-bank slots; local code audits.

No AI-created attributes are admitted. This is intentionally separate from the
legacy v0.6.4 generator, so old drafts are not silently marked compliant.
"""
import re
from .copywriter import collect_evidence, select_terms, _json_call, _quality_review
from .llm import AIError
from .title_v063 import banks_by_role, validate_title, compile_title, canonical, get_verified_attribute_pool, generate_local_candidates
from .longtitle import tidy, merge, validate_long_title, TITLE_MIN, TITLE_MAX
from .keywords import normalized
from .locales import roots

COPY_MODE_V065 = 'single_long_title_v065_ai_bank_slots'
# v0.6.6 keeps the compatible database/export contract; only writing changes.
WRITER_RULE_VERSION = 'v066_reserve_core_words_before_writing'


class TitleDraftError(AIError):
    """Model attempted writing, but returned only an unapproved candidate."""
    def __init__(self, message, candidate=None):
        super().__init__(message)
        self.candidate = candidate




def _source_budget(front, attrs, cores, locale='en_GB'):
    """Conservative *optimistic* upper bound before calling the writing model.

    Real models must use disjoint roots and supported product facts, so the
    actual possible title is at most this upper bound.  This diagnostic never
    grants approval or licenses an unrelated garment noun.
    """
    locked = roots(front, locale)
    eligible_cores = [r for r in cores if roots(r['phrase'], locale) and
                      not (roots(r['phrase'], locale) & locked)]
    eligible_attrs = [r for r in attrs if roots(r['phrase'], locale) and
                      not (roots(r['phrase'], locale) & locked)]
    group_count = min(6, len(eligible_cores), len(eligible_attrs)//2)
    a_lengths = sorted((len(x['phrase']) for x in eligible_attrs), reverse=True)
    k_lengths = sorted((len(x['phrase']) for x in eligible_cores), reverse=True)
    upper = len(front) + sum(a_lengths[:2*group_count]) + \
            sum(k_lengths[:group_count]) + 3*group_count
    return {'eligible_cores':eligible_cores,'eligible_attrs':eligible_attrs,
            'max_groups':group_count,'optimistic_max_chars':upper,
            'blocked_core_words':[x['phrase'] for x in cores if x not in eligible_cores]}


def _bank_only_verified_attributes(attrs, evidence, locale='en_GB'):
    """Use exact original seller-bank attributes supported by confirmed facts.

    This deterministic helper NEVER takes words from the old ERP title, model
    uncertainty notes, or longtail suggestions. It does not invent synonyms.
    """
    evidence_texts=[]
    for group in ('verified_visual_observations','documented_attributes'):
        for key,value in (evidence.get(group) or {}).items():
            if any(x in str(key).casefold() for x in ('uncertain','unverified','original','原标题')):
                continue
            if isinstance(value, (list,tuple)):
                evidence_texts.extend(str(x) for x in value if x)
            elif isinstance(value,(str,int,float)) and value:
                evidence_texts.append(str(value))
    norm_facts=[' '+normalized(text)+' ' for text in evidence_texts]
    approved=[]
    for attr in attrs:
        key=normalized(attr['phrase'])
        if not key:continue
        for fact in norm_facts:
            location=fact.find(' '+key+' ')
            if location<0:continue
            # Do not transform a negated, unknown or speculative claim into a
            # positive attribute just because the same words appear.
            before=fact[max(0,location-28):location].split()[-4:]
            if any(x in ('not','no','unverified','uncertain','unknown','maybe','possibly') for x in before):
                continue
            approved.append(dict(attr,provenance='词表原词＋可信图片或属性字段'))
            break
    return approved


def _augment_from_verified_bank(candidate, selection, evidence, attrs, cores,
                                product, others):
    """Fill a short title from real bank slots without inventing any text.

    AI remains responsible for confirming factual support via semantic review.
    """
    if candidate is None:
        return None
    locale = evidence.get('locale','en_GB')
    front = candidate['front']
    eligible = _source_budget(front, attrs, cores, locale)
    verified = _bank_only_verified_attributes(attrs, evidence, locale)
    extra = generate_local_candidates(front, verified, eligible['eligible_cores'],
                                       locale=locale, limit=360)
    all_groups = (candidate['assigned'].get('extension_groups') or []) + extra
    compiled = compile_title(front, all_groups, attrs, cores, locale)
    if not compiled:
        return candidate
    repaired_response = {'mobile_title':compiled['mobile_title'],
                         'extension_groups':compiled['extension_groups'],
                         'uncertainties':candidate['assigned'].get('uncertainties') or []}
    updated, _ = _candidate_from_response(repaired_response,selection,evidence,
                                           attrs,cores,product,others)
    if updated is not None and len([x for x in updated['issues'] if x.startswith('错误：')]) < \
            len([x for x in candidate['issues'] if x.startswith('错误：')]):
        updated['assigned']['local_bank_completion'] = '词库原词＋已确认商品证据'
        return updated
    return candidate

def _flatten_facts(evidence):
    return {
        'images_visible': evidence.get('verified_visual_observations') or {},
        'documented': evidence.get('documented_attributes') or {},
        'uncertainties': (evidence.get('visual_uncertainties') or [])[:6],
        'category': evidence.get('product_type', ''),
    }


def _exact_allowed(groups, attributes, cores):
    """Validate actual seller-bank membership; never invent or relabel a slot."""
    attrs = {normalized(x['phrase']) for x in attributes}
    core = {normalized(x['phrase']) for x in cores}
    errors = []
    if not groups:
        return ['缺少属性 属性 核心词循环']
    for index, group in enumerate(groups, 1):
        if not isinstance(group, dict):
            errors.append(f'第{index}轮未提供结构化槽位')
            continue
        for field, values, label in (
            ('attribute1', attrs, '属性1'), ('attribute2', attrs, '属性2'),
            ('keyword', core, '核心商品词')
        ):
            p = tidy(group.get(field, ''))
            if not p or normalized(p) not in values:
                errors.append(f'第{index}轮{label}必须原样选自当前品类词库：{p[:45]}')
    return errors


def _prompt_v065(cfg, evidence, selection, attrs, cores, feedback='', previous=None, golden=None):
    """Ask the model to WRITE, not just classify, in exact bank-owned slots."""
    role = '''You are a senior UK/DE/US Amazon product-title writer. YOU must
WRITE a ready-to-publish SINGLE title on the first attempt. The seller's
priority is factual correctness and a clean, search-useful title.

NON-NEGOTIABLE FORMAT:
- First TWO precise complementary longtails, both wholly visible in the first
  75 characters. The first 75 chars should show the important true features.
- Then repeat EXACTLY: [ATTRIBUTE_1] [ATTRIBUTE_2] [CORE_PRODUCT_WORD].
- Every ATTRIBUTE slot is ONE EXACT entry from ALLOWED_ATTRIBUTES (seller's
  词根属性 attribute columns); every CORE slot is ONE EXACT entry from
  ALLOWED_CORE_WORDS (seller's 词根属性 column 关键词).
- You MUST NOT invent, paraphrase, concatenate or extend an attribute term.
- CORE words must be product-relevant; never take them from hot/traffic/tail lists.
- Use spaces ONLY as separators; no commas, semicolons, punctuation filler.
- Finish the entire title on its final COMPLETE CORE PRODUCT WORD.
- Product features, phrases and distinctive SEO roots should not recur across
  slots. Avoid circular repetition such as Quarter Zip ... Quarter Zip.
- Never infer cotton, fabric fibre, waterproofing, neckline, pockets, colours
  or closures without evidence. Never put a child-only colour into a shared title.
- The ENTIRE joined title including spaces MUST be between 180 and 195
  characters. AIM 186-190. It is your job to plan the total length BEFORE
  choosing the groups. Prefer long, precise and truthful phrases from the
  EXISTING seller bank instead of filler, duplicated terms or fake attributes.
- PLAN before writing: form as many complete groups as evidence and distinct
  core words genuinely support. Two groups are rarely enough to reach 180.
  The final response should generally contain 4-6 source-backed groups if
  4-6 distinct, genuinely appropriate core words exist. NEVER compensate
  by calling the same core word 'different' or by adding unrelated garments.
- If a draft is short, return additional legitimate complete groups where
  possible. Do not return only 2 groups and hope the system fills 90 chars.
- If conflicting longtails use all available CORE nouns, do NOT recycle them
  in the extension; the application will reselect both longtails.
- If too long, choose shorter bank attributes or remove whole groups.
- Do not add natural filler between structured slots: the final title must be
  constructed exactly from the returned phrases and spaces.

Return JSON ONLY:
{"mobile_title":"two chosen full longtails and optionally a genuine hero feature",
 "extension_groups":[{"attribute1":"EXACT bank attribute",
                      "attribute2":"EXACT bank attribute",
                      "keyword":"EXACT bank core"}],
 "uncertainties":[]}.
Ensure mobile_title plus all groups is 180-195 characters. The application
will calculate the REAL count and reject source violations. Do not write an
essay or produce alternative fields.'''
    return _json_call(cfg, role, {
        'locale': evidence.get('locale', 'en_GB'),
        'real_product_evidence': _flatten_facts(evidence),
        'required_exact_longtails': [x.get('phrase') for x in selection.get('title_longtails', [])],
        'hero_feature_hint': selection.get('hero_feature', ''),
        'ALLOWED_ATTRIBUTES': [x['phrase'] for x in attrs],
        'ALLOWED_CORE_WORDS': [x['phrase'] for x in cores],
        'FORBIDDEN_MOBILE_ROOTS':sorted(roots(' '.join(x['phrase'] for x in selection.get('title_longtails',[])), evidence.get('locale','en_GB'))),
        'source_budget':_source_budget(' '.join(x['phrase'] for x in selection.get('title_longtails',[])), attrs, cores, evidence.get('locale','en_GB'))['optimistic_max_chars'],
        'seller_approved_examples': [x.get('title', '') for x in (golden or [])[:2]],
        'target_characters': [180, 195], 'ideal_chars': 188,
        'specific_previous_violations': feedback,
        'previous_draft': previous,
        'ban_custom_attribute_generation': True,
    }, max_tokens=2000, stage='v0.6.5 词库原词 AI 正式写作')


def _candidate_from_response(response, selection, evidence, attrs, cores, product, others):
    """Validate model-supplied groups and calculate length with Python."""
    locale = evidence.get('locale', 'en_GB')
    tails = [tidy(x['phrase']) for x in selection.get('title_longtails', [])]
    if len(tails) != 2:
        return None, ['需要两条精准长尾词']
    exact_front = ' '.join(tails)
    front = tidy(response.get('mobile_title', ''))
    hero = tidy(selection.get('hero_feature', ''))
    # Do not let the writing model append a new, unverified visual claim to the
    # mobile section. Only the selection stage's already documented hero is legal.
    if not (front.casefold() == exact_front.casefold() or
            (hero and front.casefold() == (exact_front + ' ' + hero).casefold())):
        front = exact_front
    if len(front) > 75 or re.search(r'[,;]', front):
        front = exact_front
    if len(front) > 75:
        return None, ['两条长尾总长度超过前75字符']
    groups = response.get('extension_groups') or []
    if not isinstance(groups, list):
        return None, ['模型没有返回标题结构数组']
    # Never use a model-reported character count; create the title from slots.
    valid_groups = [g for g in groups if isinstance(g, dict)]
    back = canonical(valid_groups)
    title = merge(front, back)
    assigned = {
        **selection, 'copy_mode': COPY_MODE_V065,
        'mobile_title': front, 'extension': back,
        'extension_groups': valid_groups,
        'allowed_attributes': attrs, 'allowed_keywords': cores,
        'source_core_words': cores, 'evidence': evidence,
        'custom_attributes': [], 'attribute_policy': '只能使用当前品类词库属性原词；禁止自拟',
        'family_skus': product.get('member_skus', [product['sku']]),
        'category_word_roles': '属性=词根属性属性列; 核心=词根属性关键词A列; 长尾=长尾/热搜/流量',
        'uncertainties': list(dict.fromkeys((selection.get('uncertainties') or []) +
                                             (response.get('uncertainties') or []))),
    }
    issues = validate_long_title(product, title, assigned, others, front, back)
    for x in _exact_allowed(valid_groups, attrs, cores):
        issues.append('错误：' + x)
    return {'title': title, 'assigned': assigned, 'issues': list(dict.fromkeys(issues)),
            'front': front, 'back': back}, []


def _feedback_for(candidate, other_errors):
    if candidate is None:
        return '; '.join(other_errors)[:400]
    title = candidate['title']
    issues = [x for x in candidate['issues'] if x.startswith('错误：')]
    n = len(title)
    delta = (180 - n) if n < 180 else (195 - n) if n > 195 else 0
    length_hint = (f'实际标题长度 {n} 字符；' +
        (f'需要增加至少 {delta} 字符，只能选择已有更长属性或完整循环；' if delta > 0
         else f'需要缩短至少 {-delta} 字符，只能替换已有较短属性或删完整循环；' if delta < 0
         else '长度已经合格；'))
    return (length_hint + '已用的长尾词根不得进入后段；不能重用 Sweatshirt/Top 等核心词凑字数。每轮两个词库属性原词接一个词库核心词，末尾必须是核心词。'
            + '修复以下具体问题：' + '；'.join(issues[:7]))[:1200]


def generate_listing_v065(cfg, product, keyword_rows, existing=None, golden=None, store=None):
    """AI-first, source-controlled titles. Never suppress model writing via a combinatorial gate."""
    if cfg.demo:
        raise AIError('正式标题需要真实 AI 模型，不能把演示输出当成审核合格文案')
    evidence = collect_evidence(cfg, product, store)
    if not (evidence.get('documented_attributes') or evidence.get('verified_visual_observations')):
        raise AIError('没有可信商品图片或属性，无法确认标题描述是否真实')
    role_bank = banks_by_role(keyword_rows)
    if not role_bank['core']:
        raise AIError('当前品类词库没有「词根属性→关键词」核心商品词')
    if not role_bank['attribute']:
        raise AIError('当前品类词库没有属性词，不会擅自创建属性')
    if len(role_bank['longtails']) < 2:
        raise AIError('当前品类词库没有足够的长尾候选')
    attrs = role_bank['attribute']  # No derived / self-authored attributes.
    from .title_v063 import get_core_pool
    cores = get_core_pool(keyword_rows, product, evidence)
    # Do not abort before giving the model a chance to select real CORE terms.
    # On unknown category data, expose exact bank terms and independently audit.
    if not cores:
        cores = role_bank['core']
    others = [x for x in (existing or []) if x.get('sku') not in product.get('member_skus', [])]
    selection_feedback = 'v0.6.5：保留后段可用核心商品词；属性只准使用词库原词，不得自拟。'
    best = None
    best_score = None
    diagnostics = []
    plan_warnings = []
    for select_pass in range(2):
        try:
            selection = select_terms(cfg, product, keyword_rows, evidence, store,
                                     feedback=selection_feedback)
        except AIError as exc:
            diagnostics.append(str(exc))
            continue
        tails = [tidy(x.get('phrase', '')) for x in selection.get('title_longtails', [])]
        if len(tails) != 2 or len(' '.join(tails)) > 75:
            selection_feedback = '两条精准长尾必须完整放进前75字符，请选择更短的真实相关长尾。'
            diagnostics.append(selection_feedback)
            continue
        if roots(tails[0], evidence.get('locale', 'en_GB')) & roots(tails[1], evidence.get('locale', 'en_GB')):
            selection_feedback = '两条长尾重复使用有意义词根，请换成信息互补的两条长尾。'
            diagnostics.append(selection_feedback)
            continue
        locale = evidence.get('locale','en_GB')
        budget = _source_budget(' '.join(tails), attrs, cores, locale)
        cannot_fill = budget['max_groups'] < 2 or budget['optimistic_max_chars'] < TITLE_MIN
        if cannot_fill and select_pass == 0:
            # DO NOT spend three writing requests on mathematically impossible
            # double-longtails. Change tails while preserving true product type.
            selection_feedback = (
                f'当前双长尾锁掉了核心词 {budget["blocked_core_words"]}；'
                f'不重复的核心词剩 {len(budget["eligible_cores"])} 条，'
                f'即使乐观估计最多 {budget["optimistic_max_chars"]} 字符。'
                '必须重选不占用核心词的两条真实精准长尾。'
                '不许用 Raincoat、Vest 等不相关类目补足。'
            )[:900]
            plan_warnings.append('双长尾规划失败：' + selection_feedback)
            diagnostics.append(plan_warnings[-1])
            continue
        if cannot_fill:
            plan_warnings.append(
                f'词库硬约束冲突：剩余{len(budget["eligible_cores"])}条独立核心商品词；'
                f'即使用全部最长候选，乐观上限{budget["optimistic_max_chars"]}字符。'
                '必须换更合适的双长尾，或补充真实词库核心词；禁止以外套等不相关商品词凑长。')
            diagnostics.append(plan_warnings[-1])
        # Only send bank terms which do not reuse any of the first 75-char roots.
        # Avoid a failed cycle in which the AI is repeatedly asked to choose
        # Sweatshirt or Top after those words already appeared in longtails.
        prompt_cores = budget['eligible_cores']
        prompt_attrs = budget['eligible_attrs']
        feedback = ''
        previous = None
        for write_pass in range(1 if cannot_fill else 3):
            try:
                response = _prompt_v065(cfg, evidence, selection, prompt_attrs, prompt_cores,
                                        feedback, previous, golden)
            except AIError as exc:
                diagnostics.append(str(exc))
                feedback = str(exc)
                continue
            if not isinstance(response, dict):
                feedback = 'AI 必须返回 JSON 对象和 extension_groups 结构。'
                diagnostics.append(feedback)
                continue
            candidate, errors = _candidate_from_response(response, selection, evidence,
                                                          attrs, cores, product, others)
            # Deterministic length repair can select a SUBSET of the AI's exact
            # bank-owned groups; it may never invent or paraphrase an attribute.
            # This is particularly useful when the model provides 4-6 truthful
            # groups but its own concatenation exceeds 195 characters.
            if candidate is not None and (len(candidate['title']) < TITLE_MIN or
                                          len(candidate['title']) > TITLE_MAX):
                source_errors = _exact_allowed(candidate['assigned']['extension_groups'], attrs, cores)
                if not source_errors:
                    subset = compile_title(candidate['front'],
                        candidate['assigned']['extension_groups'], attrs, cores,
                        evidence.get('locale', 'en_GB'))
                    if subset:
                        trimmed_response = dict(response,
                            mobile_title=subset['mobile_title'],
                            extension_groups=subset['extension_groups'])
                        repaired, _ = _candidate_from_response(trimmed_response,
                            selection, evidence, attrs, cores, product, others)
                        if repaired is not None:
                            candidate = repaired
            if candidate is not None and (len(candidate['title']) < TITLE_MIN or
                                          len(candidate['title']) > TITLE_MAX):
                candidate = _augment_from_verified_bank(candidate, selection,
                    evidence, attrs, cores, product, others)
            feedback = _feedback_for(candidate, errors)
            previous = {'mobile_title': response.get('mobile_title'),
                        'extension_groups': (response.get('extension_groups') or [])[:7]}
            if candidate is None:
                diagnostics.append(feedback)
                continue
            count = len(candidate['title'])
            hard = [x for x in candidate['issues'] if x.startswith('错误：')]
            score = (len(hard), abs(188 - count), abs(188 - count) > 7)
            if best_score is None or score < best_score:
                best, best_score = candidate, score
            if hard:
                diagnostics.append(feedback)
                continue
            try:
                semantic = _quality_review(cfg, evidence, selection, {
                    'title': candidate['title'], 'mobile_title': candidate['front']})
            except AIError as exc:
                diagnostics.append('审稿失败：' + str(exc))
                feedback = '语义审稿错误，仍需核实标题事实。' + str(exc)
                continue
            candidate['assigned']['semantic_review'] = semantic
            if best is candidate:
                best['assigned']['semantic_review'] = semantic
            if semantic.get('pass') is True and not semantic.get('unsupported_claims'):
                return candidate['title'], '', candidate['assigned'], candidate['issues']
            feedback = ('事实或自然度审稿未通过：' + '；'.join((semantic.get('problems') or []) +
                (semantic.get('unsupported_claims') or [])))[:1100]
            diagnostics.append(feedback)
        selection_feedback = ('上一轮双长尾与核心词/属性组合未通过。请优先重选两条长尾，'
                              '保留后段非重复的核心商品词。' + diagnostics[-1])[:900] if diagnostics else ''
    if best:
        issue = ('错误：AI 语义审校未通过或标题硬规则未达标；本次仅保存草稿，不得直接确认或导出。')
        best['issues'] = list(dict.fromkeys(best['issues'] + [issue] +
                       ['提醒：' + x for x in (plan_warnings[-2:] + diagnostics[-2:])]))
        raise TitleDraftError('已经保存 AI 草稿供检查；未达到全部规则，不允许导出', best)
    raise AIError('模型没有返回可识别的合规标题槽位。' +
          ('；'.join(plan_warnings[-2:]) if plan_warnings else '') +
          ('；'.join(diagnostics[-2:]) if diagnostics else '请检查模型 JSON 输出。'))
