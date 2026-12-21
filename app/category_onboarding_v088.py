"""v0.8.8 phase 1 onboarding preflight: category + bank + factual evidence.

This preflight is deliberately independent of v0.8.7's production writer:
we do not auto-activate a new category without user-confirmed rules.
"""
from __future__ import annotations
from .category_profiles_v088 import validate_profile
from .category_bank_v088 import adapt_keyword_rows, readiness_issues
from .category_facts_v088 import validate_facts


def preflight_category(profile, keyword_rows, facts=None):
    issues=validate_profile(profile, require_ready=True)
    category=profile.get('profile_id') if isinstance(profile,dict) else ''
    try:
        pools, bank=adapt_keyword_rows(keyword_rows,category_id=category,strict=False)
    except (ValueError,TypeError) as error:
        pools={};bank={'error':str(error)}
        issues.append('关键词接入失败：'+str(error))
    issues.extend(readiness_issues(pools))
    issues.extend(validate_facts(facts or [],profile if isinstance(profile,dict) else {}))
    return {'profile_id':category,'ready_for_engine_integration':not issues,
            'issues':list(dict.fromkeys(issues)),'bank_diagnostics':bank,
            'source_role_counts':{key:len(val) for key,val in pools.items()},
            'note':'通过此检查不等于真实 AI 识图、英文审稿或 Excel 导出已完成验收'}
