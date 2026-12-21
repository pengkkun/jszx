"""Generic evidence ledger for a single main photo and documented fields.

No physical property is inferred from category alone. A conflict group is an
explicit per-category configuration, never a global sweatshirt-only regex.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    name: str
    value: str
    source: str               # main_image / seller_document / trusted_field
    evidence: str             # literal observation or seller-field quote
    confidence: str = 'observed'  # observed / documented / uncertain


def validate_facts(facts, profile):
    allowed=set(profile.get('vision_fields') or [])
    issues=[];observed={}
    for i,f in enumerate(facts or []):
        if not isinstance(f,Fact):
            issues.append(f'第{i+1}条事实格式错误');continue
        if f.name not in allowed:
            issues.append(f'未知类目特征字段：{f.name}')
        if f.source not in ('main_image','seller_document','trusted_field'):
            issues.append(f'未知证据来源：{f.source}')
        if f.confidence not in ('observed','documented','uncertain'):
            issues.append(f'证据置信类型错误：{f.confidence}')
        if not f.evidence.strip():
            issues.append(f'特征 {f.name} 缺少原文证据')
        if f.confidence!='uncertain':
            observed.setdefault(f.name,set()).add(f.value.strip().casefold())
    for field,values in observed.items():
        if len(values)>1:
            issues.append('同一特征出现矛盾的肯定描述：'+field)
    return list(dict.fromkeys(issues))


def evidenced_values(facts):
    """Uncertain claims never become approved attributes."""
    return {(f.name,f.value):f.evidence for f in facts
            if isinstance(f,Fact) and f.confidence in ('observed','documented')
            and f.value.strip() and f.evidence.strip()}
