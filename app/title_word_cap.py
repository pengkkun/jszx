"""Universal, deterministic exact-word frequency cap for generated titles.

Case-insensitive, independent of punctuation or hyphen separators. The cap is
for *the same English word* (Pants != Trousers); it is not a semantic-family
cap and cannot be bypassed by switching a word between slot types.
"""
from __future__ import annotations
from collections import Counter
import re

MAX_IDENTICAL_WORD_OCCURRENCES = 3
WORD = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)?", re.I)




# Shared marketplace/audience phrase guard. A full "for women uk" search
# marker must not be repeated simply because it occurs in multiple sourced
# longtails/cores. Select different bank phrases rather than rewrite sources.
AUDIENCE_TERMS = frozenset(('women','womens','woman','womans','ladies','lady'))
PRODUCT_NOUN_SINGULAR = {'coats':'coat','coat':'coat', 'jackets':'jacket',
                         'jacket':'jacket','cardigans':'cardigan','cardigan':'cardigan',
                         'gilets':'gilet','gilet':'gilet'}

def repeated_search_marker_issues(title):
    raw=str(title or '').casefold().replace('’', chr(39))
    words=[word.replace(chr(39),'') for word in WORD.findall(raw)]
    women_forms={'women','womens','woman'}
    marker_count=sum(words[i]=='for' and words[i+1] in women_forms and words[i+2]=='uk'
                     for i in range(len(words)-2))
    audience_phrase_count=sum(words[i]=='for' and words[i+1] in women_forms
                              for i in range(len(words)-1))
    errors=[]
    if marker_count>1:
        errors.append(f'完整搜索短语 for women uk 重复{marker_count}次，最多一次')
    if audience_phrase_count>1:
        errors.append(f'受众短语 for women 重复{audience_phrase_count}次，最多一次')
    if words.count('uk')>1:
        errors.append(f'站点标记 UK 重复{words.count("uk")}次，最多一次')
    audience_count=sum(word in AUDIENCE_TERMS for word in words)
    if audience_count>4:
        errors.append(f'Women/Womens/Ladies 等同受众表达合计{audience_count}次，最多四次')
    nouns=Counter(PRODUCT_NOUN_SINGULAR[word] for word in words if word in PRODUCT_NOUN_SINGULAR)
    return errors


def word_counts(title):
    return Counter(part.casefold() for part in WORD.findall(str(title or '')))


def overused_words(title, maximum=MAX_IDENTICAL_WORD_OCCURRENCES):
    return {word: count for word, count in word_counts(title).items() if count > maximum}


def word_cap_issues(title, maximum=MAX_IDENTICAL_WORD_OCCURRENCES):
    errors=[f"单词 {word!r} 出现 {count} 次，超过每词最多 {maximum} 次的统一限制"
            for word, count in sorted(overused_words(title, maximum).items())]
    if maximum == MAX_IDENTICAL_WORD_OCCURRENCES:
        errors.extend(repeated_search_marker_issues(title))
    return errors


def outerwear_noun_form_issues(title,maximum=MAX_IDENTICAL_WORD_OCCURRENCES):
    """UK outerwear-specific singular/plural cap, not a product-agnostic stemmer."""
    words=[part.casefold() for part in WORD.findall(str(title or ''))]
    nouns=Counter(PRODUCT_NOUN_SINGULAR[w] for w in words if w in PRODUCT_NOUN_SINGULAR)
    problems=[f"外套品类词 {noun}/{noun}s 合计 {count} 次，最多 {maximum} 次"
              for noun,count in sorted(nouns.items()) if count>maximum]
    # Each category noun may individually obey the 3x cap while the title
    # still reads as nothing but 'coat/jacket/coat/jacket' SEO stuffing.
    total=nouns.get('coat',0)+nouns.get('jacket',0)
    if total>6:
        problems.append(f'Coat/Jacket 两类泛品类词合计 {total} 次，最多六次')
    return problems
