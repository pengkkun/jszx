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


def errors(title, bullets, assigned):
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
        if assigned.get('writer_rule_version') == slot_writer.REVISION:
            spec = facts.get('slots') or {}
            recorded = None
            if spec.get('verified_keywords') and 'selected_composition' in assigned:
                from .de_suggestions import verified
                hit = assigned.get('search_query')
                recorded = assigned.get('search_queries') if spec.get('dual_first') else [hit]
                if (not isinstance(recorded, list) or len(recorded) not in (1, 2) or recorded[0] != hit
                        or not all(verified(q) and q in spec['queries'] for q in recorded)
                        or assigned['selected_composition'].get('tails') != [q['phrase'] for q in recorded]):
                    result.append('错误：主副长尾与词表或下拉查验依据不一致，请重新匹配')
                    recorded = []
            result.extend(slot_writer.audit(title, text, facts, recorded))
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
