"""v0.7.3 title contract: AI matches exact bank terms; Python composes and verifies."""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from .keywords import normalized
from .locales import roots
from .longtitle import tidy, TITLE_MIN, TITLE_MAX
from .title_v070 import title_case_en

COPY_MODE_V073 = 'single_long_title_v073_ai_match_local_compose'
VERSION = 'v078_full_bank_local_retrieval_capped_ai_and_task_diagnostics'
VERSION_V079 = 'v079_gender_repeat_warmth_and_verified_core_swaps'
VERSION_V080 = 'v080_audience_trim_dynamic_core_brand_safe_completion'
VERSION_V081 = 'v081_visual_evidence_terms_category_gate_review_repair'
VERSION_V082 = 'v082_budgeted_evidence_attribute_refill'
VERSION_V083 = 'v083_dynamic_verified_core_count'
VERSION_V084 = 'v084_whole_title_refill_vision_attributes_diagnostics'
VERSION_V085 = 'v085_unified_fact_gate_joint_core_refill'
VERSION_V086 = 'v086_source_truth_review_recovery_auth_diagnostics'
VERSION_V087 = 'v087_visual_zh_evidence_image_sheet_manual_review'

# Repeated garment/audience nouns are sometimes unavoidable in two genuine
# search phrases. Distinctive construction/features must not be repeated.
GENERIC_ROOTS = frozenset({
    'woman','women','lady','ladies','man','men','mens','uk',
    'sweatshirt','sweater','sweaters','jumper','jumpers','top','tops',
    'pullover','hoodie','hoodies','shirt','shirts','wear','clothing','apparel'
})
CONNECTORS = frozenset({'','with','and'})
BAD_TITLE_NOTES = (
    'visible extent','smooth knit jersey face','topstitching along','photo evidence',
    'image evidence','unverified','uncertain','observed','inferred','corduroy-like',
    'cannot be confirmed','not determinable','short visible'
)
COLOR_ROOTS = frozenset('black white red blue green pink yellow purple orange beige grey gray navy brown cream wine'.split())


def _canonical_roots(text, locale='en_GB'):
    out=set()
    for r in roots(tidy(text),locale):
        x=r.casefold()
        if x in ('zipper','zipped','zipping'):x='zip'
        if x in ('sleeved','sleeves'):x='sleeve'
        if x in ('ribbed','ribs'):x='rib'
        if x in ('pockets',):x='pocket'
        if x in ('women','womens','lady','ladies'):x='woman'
        if x in ('sweatshirts',):x='sweatshirt'
        if x in ('sweaters','sweater','jumpers','jumper'):x='sweatshirt'
        if x in ('hoodies','hood','hoody','hooded'):x='hoodie'
        out.add(x)
    return out


def same_title(a,b):
    return normalized(a)==normalized(b)


def too_similar(a,b,threshold=0.965):
    return bool(a and b and SequenceMatcher(None,normalized(a),normalized(b)).ratio()>=threshold)


def _phrase(row):
    if isinstance(row,dict):return tidy(row.get('phrase',''))
    return tidy(row)


def _source_refs(row):
    if not isinstance(row,dict):return []
    value=row.get('source') or row.get('sources') or row.get('source_ref') or []
    if isinstance(value,str):value=[value]
    if not isinstance(value,(list,tuple,set)):return []
    return [str(x).strip() for x in value if str(x).strip()]


def _exact_phrase_key(value):
    return re.sub(r"\s+",' ',tidy(value)).casefold()


def validate_source_provenance(assigned):
    # Every used phrase must resolve to an imported bank row with source metadata.
    errors=[]
    banks={
        '属性':assigned.get('bank_attribute_terms') or [],
        '长尾':assigned.get('bank_longtail_terms') or [],
        '核心商品词':assigned.get('bank_core_terms') or [],
    }
    maps={label:{_exact_phrase_key(_phrase(row)):row for row in rows if _phrase(row)}
          for label,rows in banks.items()}

    required=[]
    required.extend(('长尾',_phrase(x)) for x in (assigned.get('title_longtails') or []))
    required.extend(('属性',_phrase(x)) for x in (assigned.get('used_bank_attributes') or []))
    required.extend(('长尾',_phrase(x)) for x in (assigned.get('used_supporting_longtails') or []))
    required.extend(('核心商品词',_phrase(x)) for x in (assigned.get('used_core_terms') or []))
    ending=_phrase(assigned.get('ending_core',''))
    if ending:required.append(('核心商品词',ending))
    # Also audit every actual phrase in the rendered sequence. This prevents
    # an unlisted phrase from being hidden inside composition_parts.
    part_roles={'primary_longtail':'长尾','longtail':'长尾',
                'attribute':'属性','hero':'属性','core':'核心商品词',
                'ending_core':'核心商品词'}
    for part in (assigned.get('composition_parts') or []):
        role=part_roles.get(part.get('type'))
        if role:required.append((role,_phrase(part)))
        else:errors.append(f'来源校验失败：组合序列含未知槽位类型 {part.get("type")}')

    # Explicitly verify that variant-safe phrases are pure colour/size
    # deletions of genuine imported rows. Self-authored longtails are allowed
    # only on v0.7.7+ and only when their main-photo evidence survives audit.
    from .policy_v077 import strip_variant_markers, approve_custom_longtails
    original={_exact_phrase_key(_phrase(x)):_source_refs(x)
              for x in (assigned.get('original_longtail_terms') or banks['长尾'])}
    for row in banks['长尾']:
        if not isinstance(row,dict):continue
        if row.get('derived_from'):
            if row.get('origin_kind')=='v080_source_backed_tail_edit':
                from .policy_v080 import audit_derived_tail
                ev=assigned.get('evidence') or {}
                from .policy_v080 import compatible_core_bank
                compatible=compatible_core_bank(assigned.get('bank_core_terms') or [],
                     {'category':ev.get('product_type','')},ev)
                if not audit_derived_tail(row,assigned.get('original_longtail_terms') or [],
                       compatible,ev.get('product_type',''),
                       ' '.join(str(x) for x in (ev.get('verified_visual_observations') or {}).values())):
                    errors.append('词库长尾删性别词或商品词替换不具备可追溯来源：'+_phrase(row))
                continue
            if row.get('category_replacement'):
                from .policy_v079 import audit_replaced_tail
                ev=assigned.get('evidence') or {}
                category=ev.get('product_type','')
                if not audit_replaced_tail(row,assigned.get('original_longtail_terms') or [],
                                           assigned.get('bank_core_terms') or [],category):
                    errors.append('词库类目词替换来源不可追溯或核心词不在当前品类：'+_phrase(row))
                continue
            source=_exact_phrase_key(row['derived_from'])
            cleaned,_=strip_variant_markers(row['derived_from'])
            if source not in original or not original.get(source) or _exact_phrase_key(cleaned)!=_exact_phrase_key(row['phrase']):
                errors.append('变体删词来源不可追溯或修改了非颜色尺码内容：'+_phrase(row))
    custom_rows=assigned.get('custom_longtails') or []
    if custom_rows:
        if not (assigned.get('writer_rule_version') in (VERSION,VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087) and
                assigned.get('allow_custom_longtail_v077')):
            errors.append('未经批准的AI自拟长尾')
        else:
            ev=assigned.get('evidence') or {}
            category=ev.get('product_type','')
            approved=approve_custom_longtails(custom_rows,ev,category,
                                               assigned.get('variant_count',1))
            allowed={_exact_phrase_key(x['phrase']) for x in approved}
            if any(_exact_phrase_key(_phrase(x)) not in allowed for x in custom_rows):
                errors.append('自拟长尾不能由单张主图或可信商品字段核实')
    from .longtail_attribute_v093 import validate_used_extractions
    errors.extend(validate_used_extractions(assigned))
    seen=set()
    for label,phrase in required:
        key=(label,_exact_phrase_key(phrase))
        if not phrase or key in seen:continue
        seen.add(key)
        row=maps.get(label,{}).get(key[1])
        if row is None:
            errors.append(f'{label}来源校验失败：{phrase} 不存在于本次导入词库快照')
            continue
        if not _source_refs(row):
            errors.append(f'{label}来源校验失败：{phrase} 没有可追溯的文件/工作表/单元格来源')

    if assigned.get('writer_rule_version') in (VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087):
        if assigned.get('writer_rule_version')==VERSION_V087:
            from .policy_v087 import approve_visual_terms
        else:
            from .policy_v081 import approve_visual_terms
        ev=assigned.get('evidence') or {}
        product={'category':ev.get('product_type',''),
                 'selected_keyword_category':ev.get('product_type',''),
                 'variant_count':assigned.get('variant_count',1)}
        for role,field,bank_label in [('attribute','custom_attributes','属性'),
                                      ('core','custom_keywords','核心商品词')]:
            all_visual=[r for r in (assigned.get('bank_attribute_terms') if role=='attribute'
                            else assigned.get('bank_core_terms')) or []
                        if isinstance(r,dict) and r.get('custom_provenance')=='v081_main_image_evidence_term']
            approved=approve_visual_terms(all_visual,ev,product,role,limit=100)
            verified={_exact_phrase_key(x['phrase']) for x in approved}
            for row in all_visual:
                if _exact_phrase_key(row['phrase']) not in verified:
                    errors.append(f'{bank_label}AI主图证据未核实：{row["phrase"]}')
            for row in assigned.get(field) or []:
                if _exact_phrase_key(_phrase(row)) not in verified:
                    errors.append(f'{bank_label}AI自拟词来源不可核实：{_phrase(row)}')
    else:
        if assigned.get('custom_attributes'):
            errors.append('来源校验失败：发现自拟属性，正式标题不允许自拟属性')
        if assigned.get('custom_keywords'):
            errors.append('来源校验失败：发现自拟关键词，正式标题不允许自拟关键词')
    if assigned.get('writer_rule_version')  not in (VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087) and assigned.get('no_custom_attributes_or_keywords') is not True and not (
        assigned.get('writer_rule_version') in (VERSION,VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087) and custom_rows and
        assigned.get('allow_custom_longtail_v077')):
        errors.append('来源校验失败：缺少“仅使用词库原词”的确认标记')
    return list(dict.fromkeys(errors))


def _render_parts(parts, locale='en_GB'):
    out=[]
    for item in parts or []:
        phrase=tidy(item.get('phrase',''))
        connector=tidy(item.get('connector_before','')).casefold()
        if connector not in CONNECTORS or not phrase:return ''
        if connector:
            out.append(title_case_en(connector) if locale.startswith('en') else connector)
        out.append(title_case_en(phrase) if locale.startswith('en') else phrase)
    return tidy(' '.join(out))


def validate_v073_title(title, assigned, locale='en_GB', other_titles=None):
    """Validate the exact bank phrase composition, not an AI-authored sentence."""
    errors=[]; warnings=[]
    from .policy_v077 import is_material_forbidden, AUDIENCE, CATEGORY_ROOTS, is_core_exception
    title=tidy(title)
    if not TITLE_MIN<=len(title)<=TITLE_MAX:
        errors.append(f'完整标题实际 {len(title)} 字符，必须 {TITLE_MIN}–{TITLE_MAX}')
    if re.search(r'[,;，；|\n\r.!?]',title):
        errors.append('标题不得使用逗号或句子标点，只用空格连接')
    if any(x in title.casefold() for x in BAD_TITLE_NOTES):
        errors.append('标题混入图片观察笔记或审核说明')
    if locale.startswith('en') and title!=title_case_en(title):
        errors.append('英文标题大小写不统一')

    tails=assigned.get('title_longtails') or []
    if len(tails)!=2:
        errors.append('必须有两条原词库精准长尾')
    else:
        phrases=[_phrase(x) for x in tails]
        opening=' '.join(phrases)
        if not all(phrases) or not title.casefold().startswith(opening.casefold()+' '):
            errors.append('标题必须以两条完整词库精准长尾开头')
        if len(opening)>75:
            errors.append('双精准长尾必须完整放入前75字符')
        from .longtail_selection import longtail_pair_errors
        errors.extend(longtail_pair_errors(phrases[0],phrases[1],
            strict=(assigned.get('writer_rule_version') in (VERSION,VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087)),
            allow_audience_repeat=(assigned.get('writer_rule_version') in (VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087))))

    allowed_attrs={normalized(_phrase(x)) for x in assigned.get('bank_attribute_terms',[]) if _phrase(x)}
    allowed_tails={normalized(_phrase(x)) for x in assigned.get('bank_longtail_terms',[]) if _phrase(x)}
    allowed_cores={normalized(_phrase(x)) for x in assigned.get('bank_core_terms',[]) if _phrase(x)}
    used_attrs=[_phrase(x) for x in assigned.get('used_bank_attributes',[]) if _phrase(x)]
    used_tails=[_phrase(x) for x in assigned.get('used_supporting_longtails',[]) if _phrase(x)]
    used_cores=[_phrase(x) for x in assigned.get('used_core_terms',[]) if _phrase(x)]
    ending=_phrase(assigned.get('ending_core',''))
    hero=_phrase(assigned.get('hero_feature',''))

    for p in (_phrase(x) for x in tails):
        if normalized(p) not in allowed_tails:errors.append(f'精准长尾不是当前品类词库原词：{p}')
    if hero and normalized(hero) not in allowed_attrs:
        errors.append(f'Hero不是当前品类词库属性原词：{hero}')
    if len(set(map(normalized,used_attrs)))!=len(used_attrs):errors.append('属性词库短语重复')
    for p in used_attrs:
        if normalized(p) not in allowed_attrs:errors.append(f'属性不是当前品类词库原词：{p}')
        if p.casefold() not in title.casefold():errors.append(f'已选属性没有完整出现在标题：{p}')
    for p in used_tails:
        if normalized(p) not in allowed_tails:errors.append(f'补充长尾不是当前品类词库原词：{p}')
        if p.casefold() not in title.casefold():errors.append(f'已选补充长尾没有完整出现在标题：{p}')
    for p in used_cores:
        if normalized(p) not in allowed_cores:errors.append(f'核心商品词不是词根属性A列原词：{p}')
        if p.casefold() not in title.casefold():errors.append(f'核心商品词没有完整出现在标题：{p}')
    if not ending or normalized(ending) not in allowed_cores:
        errors.append('结尾核心商品词必须来自词根属性A列')
    elif not title.casefold().endswith(ending.casefold()):
        errors.append('标题最后必须以完整词库核心商品词结尾')

    # Provenance is an independent hard gate: the selected exact phrase must
    # resolve to a source-backed row in the bank snapshot saved with this draft.
    errors.extend(validate_source_provenance(assigned))

    # Validate the exact sequence that Python assembled. This prevents manual
    # edits or an old model-authored phrase from sneaking into a v0.7.3 draft.
    parts=assigned.get('composition_parts') or []
    rebuilt=_render_parts(parts,locale)
    if not parts or rebuilt!=title:
        errors.append('标题与软件保存的词库组合序列不一致；禁止确认或导出')
    for part in parts:
        p=_phrase(part)
        if is_material_forbidden(p,(assigned.get('evidence') or {}).get('verified_visual_observations'),
                                  (assigned.get('evidence') or {}).get('product_type','')):
            errors.append('标题包含材质成分或无主图证据的抓绒/内里描述：'+p)

    # No fixed number of intermediate core slots: each verified, independent
    # category concept is allowed provided it follows the same evidence/root
    # rules and is separated by genuine attributes.
    # Every intermediate core follows two attributes, and the final core also
    # has two attributes since the last core. Extra matched attributes are
    # allowed before the final core when the relevant core bank is small.
    attr_since_core=0
    for item in parts:
        kind=item.get('type')
        if kind=='attribute':attr_since_core+=1
        elif kind=='core':
            if attr_since_core<2:errors.append('核心词槽位前必须先有两个属性词')
            attr_since_core=0
    if attr_since_core<2:errors.append('结尾核心商品词前必须有至少两个属性词')
    # New drafts enforce exact two-attribute/core cycle. Historical verified
    # drafts keep their original provenance checks to avoid altering past titles.
    if assigned.get('v094_strict_cycle'):
        attribute_count=0
        used_prefix=set()
        for part in parts:
            if part.get('type') in ('longtail','supporting_longtail'):
                errors.append('新版硬规则：双长尾之后只允许属性词与核心词循环，不允许插入第三条长尾')
        from .compose_v076 import phrase_roots
        core_rows=assigned.get('bank_core_terms') or []
        all_cores=[_phrase(x) for x in core_rows]
        for part in parts:
            kind=part.get('type');word=_phrase(part)
            if kind=='attribute':attribute_count+=1
            elif kind in ('core','ending_core'):
                if attribute_count<2:
                    errors.append('新版硬规则：核心商品词前至少两个属性')
                if attribute_count>2:
                    # Extra attributes are allowed only when no further
                    # independent intermediate core can be chosen.
                    available=any(normalized(q) not in {normalized(_phrase(p)) for p in parts if p.get('type') in ('core','ending_core')}
                        and not (phrase_roots(q,locale)&used_prefix)
                        for q in all_cores if q and normalized(q)!=normalized(ending))
                    if available:
                        errors.append('新版硬规则：仍有可用核心词时不得连续插入多余属性')
                attribute_count=0
            if kind!='primary_longtail':used_prefix.update(phrase_roots(word,locale))
    # A legal character count cannot justify an unreadable adjective chain.
    run=0;single_run=0;single_total=0
    for part in parts:
        kind=part.get('type')
        if kind=='attribute':
            run+=1
            single_total+=int(len(_phrase(part).split())==1)
            if run>8 and single_total>5 and assigned.get('writer_rule_version')not in (VERSION_V085,VERSION_V086,VERSION_V087):errors.append('同一核心词前孤立属性过多，疑似机械堆砌')
            single_run=single_run+1 if len(_phrase(part).split())==1 else 0
            if single_run>=4 and assigned.get('writer_rule_version')not in (VERSION_V085,VERSION_V086,VERSION_V087):errors.append('连续4个独立单词属性，不是自然商品标题')
        elif kind in ('core','ending_core'):
            run=0;single_run=0;single_total=0
        else:
            single_run=0

    # Root ledger: no repeated distinctive feature.  An authentic CORE
    # category noun may be repeated only on the final slot and ONLY with an
    # auditable, narrow exception (front class noun or separated identical core).
    from .compose_v076 import phrase_roots
    opening_roots=set(phrase_roots(' '.join(_phrase(x) for x in tails),locale))
    seen=set(opening_roots)
    mid_cores=[];last_core_position=-999;attribute_roots=set()
    for idx,part in enumerate(parts):
        kind=part.get('type')
        if kind=='primary_longtail':continue
        value=_phrase(part)
        r=set(phrase_roots(value,locale));overlap=seen&r
        if kind=='attribute':attribute_roots.update(r)
        exception=False
        if kind=='ending_core' and part.get('reuse_exception') and overlap:
            category_only=all(is_core_exception(x,value) for x in overlap)
            core_phrase=normalized(value)
            if (part.get('repeat_kind')=='front_category' and category_only and
                overlap<=opening_roots and not (overlap&attribute_roots)):
                exception=True
            elif (part.get('repeat_kind')=='separated_core' and category_only and
                  not (r&opening_roots) and mid_cores.count(core_phrase)==1 and
                  not (overlap&attribute_roots)):
                # Apart from punctuation, a substantive attribute span must
                # separate the two instances of a reused bank CORE noun.
                between=' '.join(_phrase(x) for x in parts[last_core_position+1:idx]
                                  if x.get('type')=='attribute')
                exception=len(between)>=38 and len(between.split())>=2
            if exception:
                warnings.append('核心商品词有限复用（词库不足，需人工确认）：'+value)
        if assigned.get('writer_rule_version') in (VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087) and kind=='longtail':
            overlap=overlap-{'woman','man'}
        if overlap and not exception:
            errors.append(f'重复属性/人群/类目词根：{", ".join(sorted(overlap))}（{value}）')
        if kind=='core':
            mid_cores.append(normalized(value));last_core_position=idx
        seen.update(r)
    if assigned.get('writer_rule_version') in (VERSION_V082,VERSION_V083) and assigned.get('attribute_refill'):
        fill=assigned['attribute_refill'];added=fill.get('added') or []
        if added and ([normalized(x) for x in added] !=
            [normalized(_phrase(x)) for x in parts[-1-len(added):-1]]):
            errors.append('智能补足属性与最终组合序列不一致')
        if any(normalized(x) not in {normalized(p) for p in used_attrs} for x in added):
            errors.append('智能补足含有未核实的属性来源')
    if assigned.get('writer_rule_version') in (VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087) and assigned.get('attribute_refill'):
        from collections import Counter
        fill=assigned['attribute_refill']
        if fill.get('added') or fill.get('removed'):
            original=Counter(normalized(x) for x in fill.get('original_attribute_phrases',[]))
            current=Counter(normalized(_phrase(p)) for p in parts if p.get('type')=='attribute')
            declared_added=Counter(normalized(x) for x in fill.get('added',[]))
            declared_removed=Counter(normalized(x) for x in fill.get('removed',[]))
            if original+declared_added != current+declared_removed:
                errors.append('智能补足插入/替换记录与最终标题的属性增减不一致')
        from_parts=Counter(normalized(_phrase(p)) for p in parts if p.get('type')=='attribute')
        if from_parts != Counter(normalized(x) for x in used_attrs):
            errors.append('智能补足后实际属性与已核实属性清单不一致')
        allowed= {normalized(_phrase(x)) for x in assigned.get('bank_attribute_terms',[])}
        for p in fill.get('added') or []:
            if normalized(p) not in allowed:
                errors.append('智能补足中发现没有来源的新增属性：'+str(p))
        if fill.get('result_characters')!=len(title) and fill.get('added'):
            errors.append('智能补足长度记录与最终标题不一致')
    if assigned.get('writer_rule_version')not in (VERSION_V085,VERSION_V086,VERSION_V087) and any(
            p.get('connector_before') for p in parts):
        errors.append('旧版标题不允许新增无词库来源的连接词')
    # Front: women/womens and sweatshirt/sweater/jumper must not appear twice
    # even when they come from imported source phrases.
    words=re.findall(r'[A-Za-zÄÖÜäöüß]+', ' '.join(_phrase(x) for x in tails))
    counts={}
    for word in words:
        for root in phrase_roots(word,locale):
            if root in AUDIENCE or root in CATEGORY_ROOTS:
                counts[root]=counts.get(root,0)+1
    duplicates=[k for k,v in counts.items() if v>1]
    if assigned.get('writer_rule_version') in (VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087):
        duplicates=[x for x in duplicates if x not in AUDIENCE]
    if duplicates:errors.append('双长尾内部重复人群或类目词根：'+', '.join(sorted(duplicates)))
    # Exception metadata is part of the source-backed plan; no manual edit
    # may fake an exception when there is no final repeated core.
    metadata=bool(assigned.get('core_reuse_exception'))
    actual=bool(parts and parts[-1].get('reuse_exception'))
    if assigned.get('writer_rule_version') in (VERSION,VERSION_V079,VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087) and metadata!=actual:
        errors.append('核心词复用标记和最终组合记录不一致')
    if assigned.get('writer_rule_version') in (VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087):
        from .policy_v080 import AUDIENCE as _GENDER, violating_brands
        count_gender=len(_GENDER.findall(title))
        if count_gender>1:
            errors.append('最终标题人群性别词出现多次：必须只保留一个 Women/Womens/Ladies 等词')
        if ('女' in str((assigned.get('evidence') or {}).get('product_type','')) and count_gender==0):
            errors.append('UK女卫衣标题缺少一个准确的人群性别词')
        brands=violating_brands(title)
        if brands:errors.append('标题包含禁止的品牌/商标词：'+', '.join(brands))
    if re.search(r"\b(?:women|womens|woman|ladies|lady)\s+(?:women|womens|woman|ladies|lady)\b",title,re.I):
        errors.append('相邻人群词重复（Women Womens 等）')
    if assigned.get('variant_count',1)>1:
        colours=set(re.findall(r'[a-z]+',title.casefold()))&COLOR_ROOTS
        if colours:errors.append('父体共用标题不得包含特定子体颜色：'+', '.join(sorted(colours)))
    if assigned.get('writer_rule_version') in (VERSION_V080,VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087):
        from .policy_v080 import compatible_core_bank, _noun_conflict
        ev=assigned.get('evidence') or {}
        cat=ev.get('product_type','')
        verified={normalized(x.get('phrase','')) for x in compatible_core_bank(
            assigned.get('bank_core_terms') or [],{'category':cat},ev)}
        all_used=used_cores+[ending]
        for word in all_used:
            if normalized(word) not in verified:
                errors.append('核心商品词与当前商品事实或类目冲突：'+word)
        positive=' '.join(str(v) for v in (ev.get('verified_visual_observations') or {}).values())
        if _noun_conflict(title,cat,positive):
            errors.append('标题存在商品结构自相矛盾（如无帽却写 Hoodies，或无口袋却写 Pockets）')
    if assigned.get('writer_rule_version') in (VERSION_V081,VERSION_V082,VERSION_V083,VERSION_V084,VERSION_V085,VERSION_V086,VERSION_V087):
        from .policy_v081 import combination_conflict, evidence_conflict, sweatshirt_core_ok
        ev=assigned.get('evidence') or {}
        for problem in combination_conflict([p.get('phrase','') for p in parts if p.get('type') in
                                              ('attribute','hero')],ev):errors.append(problem)
        for item in parts:
            if item.get('type') in ('core','ending_core'):
                if not sweatshirt_core_ok(item.get('phrase',''),
                     {'category':ev.get('product_type','')},ev):
                    errors.append('组合商品词与实际商品类别冲突：'+item.get('phrase',''))
            elif item.get('type') in ('primary_longtail','longtail'):
                if evidence_conflict(item.get('phrase',''),ev):
                    errors.append('长尾商品特征与图片/字段矛盾：'+item.get('phrase',''))
    if assigned.get('writer_rule_version')in (VERSION_V085,VERSION_V086,VERSION_V087):
        for part in parts:
            connector=part.get('connector_before','')
            if connector and (part.get('type')!='attribute' or connector not in {'with','and'}):
                errors.append('连接词只能放在经过核实的属性之前')
            if connector=='with' and ' with ' in ' '+str(part.get('phrase','')).casefold()+' ':
                errors.append('连续两个 With 连接词不是自然英文')
        if assigned.get('writer_rule_version')==VERSION_V087:
            from .policy_v087 import tail_issues
            from .policy_v086 import attribute_issues
        elif assigned.get('writer_rule_version')==VERSION_V086:
            from .policy_v086 import tail_issues, attribute_issues
        else:
            from .policy_v085 import tail_issues, attribute_issues
        for part in parts:
            if part.get('type')=='attribute':
                reasons=attribute_issues(part.get('phrase',''),assigned.get('evidence') or {})
                if reasons:errors.append('属性来源事实或可读性检查未通过：'+part.get('phrase','')+' ('+', '.join(reasons)+')')
        e=assigned.get('evidence') or {}
        for part in parts:
            if part.get('type') in ('primary_longtail','longtail'):
                problems=tail_issues(part.get('phrase',''),e)
                if problems:errors.append('长尾前置事实审查未通过：'+part.get('phrase','')+' ('+', '.join(problems)+')')
    if any(same_title(title,x) for x in (other_titles or []) if x):
        errors.append('与其他主体商品标题完全相同')
    elif any(too_similar(title,x) for x in (other_titles or []) if x):
        errors.append('与其他主体商品标题高度相似，缺少商品差异')
    from .universal_title_contract import validate_universal_title
    errors.extend(validate_universal_title(title,assigned))
    return list(dict.fromkeys(errors)),list(dict.fromkeys(warnings))
