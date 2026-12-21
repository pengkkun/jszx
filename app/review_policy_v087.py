"""Narrow manual-review override: model language opinion only.

Call only AFTER the current title independently passes the local length,
source provenance, image facts, gender, duplicate and family checks.  Neither
this module nor a human-review flag makes invalid source phrases admissible.
"""
from __future__ import annotations

_ONLY_MODEL_REJECTION_PREFIXES = (
    '错误：AI指出商品类别/特征语义错误；备选标题也未通过审核',
    '错误：词库原词组合后的标题未通过英文自然度审稿',
    '错误：AI 语义审查尚未通过',
    '错误：AI 语义审校未通过',
    '错误：AI 英文自然度审稿未通过',
)


def retain_hard_issues_after_human_approval(issues):
    """Clear just known model-review-only error flags after fresh hard checks.

    Leave unsupported source, false facts, length, colour variants and all
    unknown errors untouched. No wildcard 'AI' or '语义' matching is allowed.
    """
    return [issue for issue in (issues or []) if not any(
        str(issue).startswith(prefix) for prefix in _ONLY_MODEL_REJECTION_PREFIXES)]
