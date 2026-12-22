"""Allocate garment nouns across a title and its variable-length highlight."""
import re
from functools import lru_cache

TITLE_SEPARATOR = ' - '

# Inflections of garment nouns only. "Tight" and "thermal" are also adjectives,
# so they must not turn a descriptive phrase into a new product type.
SINGULARS = {'legging': 'leggings', 'trouser': 'trousers', 'jogger': 'joggers',
             'pant': 'pants', 'bottom': 'bottoms', 'sweatpant': 'sweatpants'}
DESIGNS = {'legging': 'legging style', 'trouser': 'trouser cut', 'jogger': 'jogger style'}
HEADS = set(SINGULARS.values()) | {'thermals', 'tights', 'hosiery', 'pantyhose', 'legwear', 'base layers'}
_PATTERN = re.compile(r'\b(?:' + '|'.join(sorted(HEADS | SINGULARS.keys())) + r')\b')


@lru_cache(maxsize=4096)
def head_of(phrase):
    matches = _PATTERN.findall(phrase.casefold().replace('-', ' '))
    return matches[0] if len(matches) == 1 else ''


def family(head):
    return SINGULARS.get(head, head)


def select_heads(facts, rows, *, fallback=False):
    """Use compatible names only. No sports, denim or hosiery inferred from search terms."""
    category = facts['category']
    keys = facts['features']
    heads = {category}
    if category == 'tights':
        heads.add('hosiery')
        if 'footed' in keys:
            heads.add('pantyhose')
        if 'footless' in keys and 'faux_sheer' in keys:
            heads.add('leggings')
        heads.add('legwear')
    else:
        heads.update({'bottoms', 'pants'})
        if category == 'joggers' or (category == 'leggings' and facts.get('named_trousers')):
            heads.add('trousers')
        if category == 'leggings' and {'footless', 'faux_sheer'} <= keys.keys():
            heads.add('tights')
        if 'yoga' in keys and category in ('leggings','trousers'):
            heads.add('yoga pants')
    if 'thermal' in keys:
        heads.add('thermals')
        if category in ('leggings', 'tights') and ('skinny' in keys or 'footed' in keys):
            heads.add('base layers')

    # Never manufacture singular search terms by stripping an "s". Only an
    # independently listed singular may supply a missing position, as a modifier.
    if fallback:
        entries = {str(r.get('phrase', '')).casefold().strip() for r in rows
                   if r.get('kind') != 'attribute'}
        for term, design in DESIGNS.items():
            if term in entries and family(term) == category:
                heads.add(design)
                break
    return sorted(heads)


def validate_heads(heads, available):
    """Check actual output, not stored slot selections. Each spelling is unique."""
    if len(heads) < 3 or not all(heads) or len(set(heads)) != len(heads):
        return '每段标题和每组亮点各需一个大词，同一写法不能复用'
    roots = [family(h) for h in heads]
    available_roots = {family(head_of(h)) for h in available}
    if not set(heads) <= {head_of(h) for h in available}:
        return '大词未通过本款商品的适用性或单复数检查'
    if len(set(roots)) < min(len(heads), len(available_roots)):
        return '仍有其他适用大词，不能用单复数重复占位'
    if roots[0] == roots[1] or len(set(roots[2:])) != len(roots[2:]):
        return '同一字段不可重复使用大词的单复数'
    return ''


def thermal_overlap(text):
    words = set(re.findall('[a-z]+', text.casefold()))
    return 'thermal' in words and 'thermals' in words


def shared_core_phrase(phrase):
    """Generic contexts on a garment noun do not reserve an entire theme.

    The older cross-category stemmer reads 'base layers' as two modifiers,
    which can incorrectly reserve every layering phrase for one parent.
    """
    head = head_of(phrase)
    return bool(head) and phrase.casefold() in {
        head, 'everyday ' + head, head + ' for everyday wear', head + ' for layering'}
