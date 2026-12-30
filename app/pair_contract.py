"""Short title + Item Highlight policy shared by review, approval and export."""
import hashlib
import re


def precise_tail(part):
    # Count whitespace-delimited words. Hyphenated compounds count once.
    return sum(any(c.isalpha() for c in word) for word in part.split()) >= 4


def is_pair(assigned):
    return str((assigned or {}).get('writer_rule_version', '')).startswith(('v142', 'v150'))


def highlight_min(assigned):
    return 110 if str(assigned.get('writer_rule_version', '')).startswith('v150') else 120


def highlight_hash(bullets):
    return hashlib.sha256(((bullets or [''])[0] or '').encode('utf8')).hexdigest()


def errors(title, bullets, assigned, *, candidate=False):
    if (assigned or {}).get('reference_only'):
        return ['错误：待核词参考稿不能确认或导出，请补词后重新生成']
    title = (title or '').strip()
    text = ((bullets or [''])[0] or '').strip()
    low = highlight_min(assigned)
    result = []
    if not 65 <= len(title) <= 75:
        result.append('错误：短标题必须为 65–75 字符')
    if not low <= len(text) <= 125:
        result.append(f'错误：亮点必须为 {low}–125 字符')
    if not re.fullmatch(r'[^,，\n]+(?:, [^,，\n]+)*', text):
        result.append('错误：亮点组间使用英文逗号加空格，末尾不加逗号')
    if low == 110:
        from .short_pair_v150 import unsupported_claims, holiday_present
        facts = assigned.get('fact_evidence') or {}
        unsupported = unsupported_claims(title + ' ' + text, facts.get('claims') or {})
        if unsupported:
            result.append('错误：缺少商品证据：' + '、'.join(unsupported))
        tags = assigned.get('vision_tags') or {}
        if tags.get('holiday') in ('christmas', 'halloween') and not all(
                holiday_present(s, tags) for s in (title, text)):
            result.append('错误：节日款标题和亮点均须包含对应节日词')
        from . import de_shoes, uk_upper, slot_writer
        spec = facts.get('slots') or {}
        german = (spec.get('locale') == 'DE' or assigned.get('selected_keyword_category') == de_shoes.CATEGORY
                  or assigned.get('writer_rule_version') == de_shoes.REVISION)
        # The selection engine checks candidate text against the permitted
        # pairs before it records the winner. Saved drafts must prove both.
        recorded = None
        from . import de_footwear
        if assigned.get('writer_rule_version') == de_footwear.REVISION:
            result.extend(de_footwear.audit(title, text, assigned))
        elif german and not candidate:
            from .de_suggestions import verified
            from . import de_slots
            recorded = assigned.get('search_queries')
            tier = spec.get('tier', 'strict')
            if (tier not in de_slots.STRATEGIES or tier != assigned.get('composition_tier', 'strict')
                    or (tier != 'strict' and not assigned.get('fallback_reason'))
                    or (tier in ('support', 'short') and spec.get('type_conflict'))):
                return result + ['错误：德国男鞋组合等级与复核依据不一致，请重新生成']
            if (assigned.get('writer_rule_version') != slot_writer.REVISION
                    or not spec.get('verified_keywords') or spec.get('locale') != 'DE'
                    or not isinstance(recorded, list) or len(recorded) != (1 if tier == 'sample' else 2)):
                return result + ['错误：德国男鞋原词数量或组合依据不符合当前模式，请重新生成']
            if any('external' in q for q in recorded if isinstance(q, dict)) and not (
                    spec.get('allow_xiyou') is True and assigned.get('allow_xiyou') is True):
                return result + ['错误：本批未授权西柚补词']
            if (recorded[0] != assigned.get('search_query')
                    or not all(verified(q) and q in spec.get('queries', ()) for q in recorded)
                    or (assigned.get('selected_composition') or {}).get('tails') != [q['phrase'] for q in recorded]):
                return result + ['错误：主副长尾与词表或下拉查验依据不一致，请重新匹配']
            if (not precise_tail(recorded[0]['phrase'])
                    or (tier == 'short' and not de_slots.compatible_pair(spec, *recorded))
                    or (tier != 'short' and any(not precise_tail(q['phrase']) for q in recorded))):
                return result + ['错误：主长尾至少四词，三词原词仅可用于独立的短副长尾']
            if spec.get('joint_highlight'):
                plan = (assigned.get('selected_composition') or {}).get('highlight_plan') or {}
                if not plan or (not assigned.get('highlight_edited') and plan.get('text') != text):
                    return result + ['错误：亮点与联合选稿记录不符，请重新核对']
                if spec.get('allow_xiyou') and assigned.get('allow_xiyou') is not True:
                    return result + ['错误：亮点补词授权与本批设置不一致']
                if plan.get('phrase') and not assigned.get('highlight_edited'):
                    anchor = next((q for q in spec['queries'] if q['phrase'] == plan['phrase']), None)
                    if not verified(anchor) or not (text + ' ').startswith(plan['phrase'] + ' '):
                        return result + ['错误：亮点原词与已核实来源不一致']
                    if 'external' in anchor and not (spec.get('allow_xiyou') and assigned.get('allow_xiyou')):
                        return result + ['错误：本批未授权西柚亮点补词']
            opening = (assigned.get('selected_composition') or {}).get('opening')
            prefix = (opening['text'] + ' ' if opening else '') + ' '.join(q['phrase'] for q in recorded)
            core = (assigned.get('selected_composition') or {}).get('supplementary_core')
            if spec.get('lead_first'):
                if opening or (core is not None and (tier != 'sample' or not isinstance(core, dict)
                        or core not in spec['keywords'] or not core.get('sources'))):
                    return result + ['错误：德国男鞋须以核验原词开头，补充词须来自本批上传词表']
                if core:
                    prefix += ' ' + core['phrase']
            if (opening and tier != 'sample') or not (title + ' ').startswith(prefix + ' '):
                return result + ['错误：标题与已核验的原词或开头不一致，请重新匹配']
            if tier == 'strict':
                issues = [f"错误：长尾 {i}「{lead['phrase']}」{issue}，请重新匹配"
                          for i, lead in enumerate(recorded, 1)
                          if (issue := de_slots.precision_issue(spec, lead))]
                if issues:
                    return result + issues
                if not de_slots.distinct_points(spec, *recorded):
                    return result + ['错误：两条长尾未分别命中不同的核心购买需求，请重新匹配']
        if assigned.get('writer_rule_version') == slot_writer.REVISION:
            recorded_core = (assigned.get('selected_composition') or {}).get('supplementary_core')
            result.extend(slot_writer.audit(title, text, facts, recorded, recorded_core))
        if assigned.get('writer_rule_version') == de_shoes.REVISION:
            result.extend(de_shoes.audit(title, text, facts))
        if assigned.get('writer_rule_version') == uk_upper.REVISION:
            from .uk_upper_pair import audit
            result.extend(audit(title, text, facts))
        from .uk_facts import REVISIONS
        if assigned.get('writer_rule_version') in REVISIONS:
            from .uk_audit import audit
            result.extend(audit(title, text, facts, assigned['writer_rule_version']))
    human = assigned.get('human_review') or {}
    if human.get('approved') and human.get('highlight_sha256') != highlight_hash(bullets):
        result.append('错误：亮点与确认版本不一致，请保存并重新确认')
    return result
