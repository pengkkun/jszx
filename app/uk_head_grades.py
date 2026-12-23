"""Per-product relevance of UK garment names, independent of source popularity."""

from .uk_heads import family, head_of

# Some image labels describe a subtype, or have different surface spellings.
PRIMARY = {'denim_jacket': 'jacket', 'trench': 'coat', 'cover_up': 'cover-up', 'tshirt': 't-shirt'}
CONDITIONAL = {
    ('hoodie', 'jacket'): '全拉链连帽衫可兼用 Jacket',
    ('gilet', 'jacket'): '马甲仅可使用 Sleeveless Jacket',
    ('sweatshirt', 'jumper'): '无帽套头且有长袖、罗纹袖口和下摆，仅限亮点',
    ('jacket', 'coat'): '衣长与品名支持的补充称呼',
    ('parka', 'jacket'): '派克大衣可兼用较宽泛的 Jacket',
    ('raincoat', 'jacket'): '雨衣可兼用较宽泛的 Jacket',
}
BROAD_REASONS = {
    'activewear': '品名支持运动场景',
    'workwear': '品名支持通勤或工作场景',
    'streetwear': '品名支持街头风格，仅限亮点',
    'casualwear': '品名支持休闲风格，仅限亮点',
    'knitwear': '针织类泛称',
    'top': '上衣泛称',
    'outerwear': '外套泛称',
}
BROAD = frozenset(BROAD_REASONS)
BOTTOM_REASONS = {
    'bottoms': '下装泛称',
    'hosiery': '袜类泛称',
    'legwear': '腿部服饰泛称',
    'base layers': '保暖和贴身结构支持叠穿用途',
    'thermals': '有保暖依据的用途词',
}


def upper(facts, seen):
    """Use only complete, already validated matches. Other seen names are review-only."""
    kind = facts.get('category', '当前商品')
    grades = {}
    for head, info in facts['head_sources'].items():
        if head == PRIMARY.get(kind, kind):
            grade, reason = 'S', f'本款主品名（{kind}）'
        elif info.get('derivation'):
            grade, reason = 'B', info['derivation']
        elif (kind, head) in CONDITIONAL:
            grade, reason = 'B', CONDITIONAL[kind, head]
        elif head in BROAD:
            grade, reason = 'B', BROAD_REASONS[head]
        else:
            grade, reason = 'A', f'与 {kind} 款式相符的同类称呼'
        grades[head] = {'grade': grade, 'reason': reason, 'phrase': info['phrase']}
    for head in sorted(seen - grades.keys()):
        reason = (
            '原词未通过人群或修饰词核验' if head in facts['eligible'] else f'{kind} 款式或商品资料不支持'
        )
        grades[head] = {'grade': 'C', 'reason': reason}
    return grades


def bottoms(facts, seen, sources):
    """Collapse Yoga Pants and Pants, and keep singular fallback in the same family."""
    kind = facts['category']
    grades = {}
    for name in facts['core_heads']:
        head = family(head_of(name))
        if head in grades:
            continue
        phrase = sources.get(head, '')
        if head == kind:
            grade, reason = 'S', f'本款主品名（{kind}）'
        elif head in BOTTOM_REASONS:
            grade, reason = 'B', BOTTOM_REASONS[head]
        elif not phrase:
            grade, reason = 'B', '商品属性支持的补充称呼'
        elif head == 'pants' and 'yoga' in facts['features']:
            grade, reason = 'A', '商品资料支持瑜伽裤用途'
        elif head in {'leggings', 'tights'}:
            grade, reason = 'A', '不包脚和假透肉外观支持的同类称呼'
        elif head == 'pantyhose':
            grade, reason = 'A', '包脚结构支持的同类称呼'
        else:
            grade, reason = 'A', f'与 {kind} 裤型相符的同类称呼'
        grades[head] = {'grade': grade, 'reason': reason, 'phrase': phrase}
    for head in sorted(seen - grades.keys()):
        grades[head] = {'grade': 'C', 'reason': f'{kind} 裤型或商品资料不支持'}
    return grades


def check_used(facts, heads):
    """Recheck the generated or edited text. Legacy drafts lack a grade snapshot."""
    grades = facts.get('head_grades')
    if grades is not None and any(
        grades.get(family(h), {}).get('grade') not in ('S', 'A', 'B') for h in heads
    ):
        return ['错误：存在本款分级已排除或未经分级的大词']
    return []


def grade_lines(grades, heads, title_count=2):
    """Render positions from the currently displayed draft, including manual edits."""
    if not grades:
        return []
    positions = {}
    for i, spelling in enumerate(heads):
        root = spelling if spelling in grades else family(spelling)
        if root not in grades and root.endswith('s'):
            root = root[:-1]
        label = f'标题 {i + 1}' if i < title_count else f'亮点 {i + 1 - title_count}'
        if spelling != root:
            label += f'（{spelling}）'
        positions.setdefault(root, []).append(label)
    lines = ['本款大词分级（S 主品名 / A 同类 / B 补充 / C 排除）']
    excluded = {}
    for word, info in sorted(grades.items(), key=lambda x: 'SABC'.index(x[1]['grade'])):
        if info['grade'] == 'C':
            excluded.setdefault(info['reason'], []).append(word)
            continue
        where = '、'.join(positions.get(word, ['未采用']))
        origin = info.get('phrase') or '商品事实扩展'
        lines.append(f'{info["grade"]} · {word} · {where}　{info["reason"]}　← {origin}')
    for reason, words in excluded.items():
        lines.append(f'C · 排除　{" / ".join(words)}　{reason}')
    return lines
