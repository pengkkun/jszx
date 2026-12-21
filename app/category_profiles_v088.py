"""v0.8.8 phase 1: UK apparel category profile registry (non-invasive).

The existing v0.8.7 UK sweatshirt generator is deliberately unchanged.
New categories are never silently activated. A profile must be explicitly
selected and marked ready after real keyword, product and policy validation.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

SCHEMA_VERSION = 1
PROFILE_ROOT = Path(__file__).resolve().parent.parent / 'config' / 'category_profiles'
VALID_ROLES = frozenset({'core', 'attribute', 'longtail', 'hot', 'traffic', 'amazon_suggest'})
ROLE_ALIASES = {'核心词': 'core', '商品核心词': 'core', '属性词': 'attribute',
                '精准长尾': 'longtail', '长尾词': 'longtail', '热搜词': 'hot',
                '流量词': 'traffic', '亚马逊下拉词': 'amazon_suggest',
                'core': 'core', 'attribute': 'attribute', 'longtail': 'longtail',
                'hot': 'hot', 'traffic': 'traffic', 'amazon_suggest': 'amazon_suggest'}


class CategoryProfileError(ValueError):
    """A profile is ambiguous, incomplete or unsupported."""


def validate_profile(data: dict, require_ready=False) -> list[str]:
    """Return all configuration errors instead of guessing missing rules."""
    if not isinstance(data, dict):
        return ['类目配置必须是 JSON 对象']
    errors = []
    if data.get('schema_version') != SCHEMA_VERSION:
        errors.append('schema_version 只支持 1')
    identifier = data.get('profile_id', '')
    if not isinstance(identifier, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{2,79}', identifier):
        errors.append('profile_id 仅能包含小写英文、数字、下划线及连字符')
    if data.get('marketplace') != 'UK' or data.get('locale') != 'en_GB':
        errors.append('当前阶段仅支持 UK / en_GB（不可自动回退到其他国家）')
    if not str(data.get('category_name_zh', '')).strip():
        errors.append('缺少类目名称')
    status = data.get('status')
    if status not in ('draft', 'ready', 'legacy_baseline'):
        errors.append('status 必须为 draft / ready / legacy_baseline')
    fields = data.get('vision_fields')
    if not isinstance(fields, list) or not all(isinstance(x, str) and x.strip() for x in fields):
        errors.append('vision_fields 必须是非空字符串列表')
    else:
        if len(set(fields)) != len(fields):
            errors.append('vision_fields 出现重复字段')
    policy = data.get('title_policy')
    if not isinstance(policy, dict):
        errors.append('缺少 title_policy 配置')
    else:
        lo, hi = policy.get('min_chars'), policy.get('max_chars')
        if lo is not None or hi is not None:
            if (type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi <= 200):
                errors.append('标题字符数必须是一对有效的整数，不可单独填写一端')
        if policy.get('front_longtails') is not None and (type(policy['front_longtails']) is not int or policy['front_longtails'] < 0):
            errors.append('front_longtails 必须为非负整数或 null')
        if policy.get('max_front_chars') is not None and (type(policy['max_front_chars']) is not int or policy['max_front_chars'] < 1):
            errors.append('max_front_chars 必须为正整数或 null')
        if policy.get('ending_role') not in (None, 'core'):
            errors.append('目前标题结尾只允许 core 或未配置')
    if data.get('keyword_roles') != ['core', 'attribute', 'longtail', 'hot', 'traffic', 'amazon_suggest']:
        errors.append('keyword_roles 角色集合和顺序不符合标准接口')
    if require_ready or status == 'ready':
        if status != 'ready':
            errors.append('新类目尚未完成验收，不能直接投入正式生成')
        required_keys=('min_chars', 'max_chars', 'front_longtails', 'max_front_chars')
        # A consciously configured flexible category may omit a forced ending word.
        if not isinstance(policy, dict) or any(policy.get(k) is None for k in
                 required_keys + (() if policy.get('flexible_title') is True else ('ending_role',))):
            errors.append('投入生成前必须确认完整标题结构，不能照搬女卫衣默认值')
        if not fields:
            errors.append('投入生成前必须确认主图识别字段')
        if not data.get('product_type_en'):
            errors.append('投入生成前必须确认英文商品类型')
    return list(dict.fromkeys(errors))


def load_profile(profile_id: str, *, root: Path | None = None, require_ready=False) -> dict:
    if not isinstance(profile_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{2,79}', profile_id):
        raise CategoryProfileError('非法类目编号')
    base = Path(root) if root is not None else PROFILE_ROOT
    target = base / (profile_id + '.json')
    if not target.is_file():
        raise CategoryProfileError(f'未登记类目配置：{profile_id}')
    try:
        data = json.loads(target.read_text(encoding='utf-8'))
    except (ValueError, OSError) as error:
        raise CategoryProfileError(f'无法读取类目配置：{error}') from error
    if data.get('profile_id') != profile_id:
        raise CategoryProfileError('配置内容与文件名中的类目编号不一致')
    issues = validate_profile(data, require_ready=require_ready)
    if issues:
        raise CategoryProfileError('；'.join(issues))
    return copy.deepcopy(data)


def registered_profiles(root: Path | None = None) -> list[dict]:
    base = Path(root) if root is not None else PROFILE_ROOT
    profiles = []
    if not base.is_dir():
        return profiles
    for path in sorted(base.glob('*.json')):
        try:
            data = load_profile(path.stem, root=base)
            profiles.append({'profile_id':data['profile_id'], 'category':data['category_name_zh'],
                             'marketplace':data['marketplace'], 'status':data['status']})
        except CategoryProfileError as error:
            profiles.append({'profile_id':path.stem, 'status':'invalid', 'error':str(error)})
    return profiles


def resolve_profile(explicit_profile_id: str | None, root: Path | None = None) -> dict:
    """No implicit matching based on SKU / title / filename. User must select."""
    if not explicit_profile_id:
        raise CategoryProfileError('请明确选择目标英国站类目；禁止将未分类商品混入女卫衣词库')
    profile=load_profile(explicit_profile_id, root=root, require_ready=True)
    # All active category policies inherit the ONE authoring-length standard.
    from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW
    profile['title_policy']['min_chars']=TITLE_MIN
    profile['title_policy']['max_chars']=TITLE_MAX
    profile['title_policy']['max_front_chars']=MOBILE_WINDOW
    profile['title_policy']['rule_source']='config/rules/title_global.json'
    return profile
