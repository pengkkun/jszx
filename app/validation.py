"""LEGACY 75-character title + five bullet checks (not used by v0.5 UI).

The active single long-title checker is app.longtitle.validate_long_title.
"""
import re
from difflib import SequenceMatcher
from .keywords import content_roots, normalized, tokens

TITLE_LIMIT=75
BULLET_LIMIT=125
BULLET_COUNT=5


def compose(parts):
    return re.sub(r'\s+',' ',' '.join(str(p or '').strip() for p in parts if p and str(p).strip())).strip()


def validate(product,title,bullets,assigned,existing=None):
    """Return human-readable errors and warnings. No claim of total policy compliance."""
    issues=[]
    if not title: issues.append('错误：标题为空')
    if len(title)>TITLE_LIMIT: issues.append(f'错误：标题 {len(title)} 字符，超过 {TITLE_LIMIT}')
    if len(bullets)!=BULLET_COUNT: issues.append(f'错误：亮点需 {BULLET_COUNT} 条，当前 {len(bullets)} 条')
    for i,bullet in enumerate(bullets,1):
        if not bullet:issues.append(f'错误：亮点 {i} 为空')
        if len(bullet)>BULLET_LIMIT:issues.append(f'错误：亮点 {i} 为 {len(bullet)} 字符，超过 {BULLET_LIMIT}')
    selected=[]
    main=assigned.get('title') if isinstance(assigned,dict) else None
    if not main:
        issues.append('错误：没有为标题匹配到精准长尾词')
    else:
        phrase=main['phrase'] if isinstance(main,dict) else str(main)
        selected.append(phrase)
        if not normalized(title).startswith(normalized(phrase)):
            issues.append('错误：标题未以指定的精准长尾词开头')
    used_b=assigned.get('bullets',[]) if isinstance(assigned,dict) else []
    for i in range(BULLET_COUNT):
        if i>=len(used_b):
            issues.append(f'错误：亮点 {i+1} 缺少独立长尾词')
            continue
        kw=used_b[i]
        phrase=kw['phrase'] if isinstance(kw,dict) else str(kw)
        selected.append(phrase)
        if i<len(bullets) and not normalized(bullets[i]).startswith(normalized(phrase)):
            issues.append(f'错误：亮点 {i+1} 未以指定长尾词开头')
    norm=[normalized(x) for x in selected]
    if len(norm)!=len(set(norm)):
        issues.append('错误：标题与亮点分配了重复的精准长尾词')
    if main:
        title_roots=content_roots(selected[0])
        for i,other in enumerate(selected[1:],1):
            overlap=title_roots & content_roots(other)
            if overlap:
                issues.append(f'提醒：亮点 {i} 与标题长尾词存在相同词根：{", ".join(sorted(overlap))}（可能为不可避免的类目词）')
    # Informative warnings: known colors/materials. Lack of evidence is not proof.
    known=' '.join([product.get('name',''),product.get('description','')] + [str(v) for v in product.get('attributes',{}).values()]).lower()
    generated=' '.join([title]+bullets).lower()
    for group in (('red','blue','black','white','green','pink','purple','brown','gray','grey','yellow'),
                  ('cotton','linen','leather','silk','wool','polyester','steel','wood')):
        present=[s for s in group if re.search(r'\b'+s+r'\b',generated)]
        if present and any(re.search(r'\b'+s+r'\b',known) for s in group):
            unsupported=[s for s in present if not re.search(r'\b'+s+r'\b',known)]
            if unsupported:issues.append('提醒：商品资料未证明以下属性：'+', '.join(unsupported))
    if not product.get('name') and not product.get('attributes'):
        issues.append('提醒：原始商品信息不足，真实性需要人工核验')
    if existing:
        for other in existing:
            if other.get('sku')!=product.get('sku') and title and SequenceMatcher(None,title.lower(),other.get('title','').lower()).ratio()>=0.90:
                issues.append(f'提醒：标题与 SKU {other["sku"]} 相似度超过 90%')
                break
    # One or more unsupported English claims require human inspection. No false certainty.
    return list(dict.fromkeys(issues))


def blocking(issues):
    return any(str(x).startswith('错误：') for x in issues)
