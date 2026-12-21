"""Selection-time complementary-longtail check.

Match meaningful *features*, not singular/plural morphology. The same garment
and audience nouns are often in two valid search phrases, and repeating them
is not by itself a reason to discard a complementary longtail.
"""
import re
from .keywords import normalized

# Audience, generic garment taxonomy and connecting words do not provide
# independent product information by themselves.
GENERIC = frozenset(['women', 'woman', 'womens', 'ladies', 'lady', 'men', 'man', 'mens', 'dams', 'damen', 'herren', 'unisex', 'uk', 'sweatshirt', 'sweatshirts', 'sweater', 'sweaters', 'jumper', 'jumpers', 'hoodie', 'hoodies', 'pullover', 'pullovers', 'top', 'tops', 'shirt', 'shirts', 'garment', 'clothing', 'clothes', 'wear', 'for', 'with', 'and', 'the', 'a', 'an', 'of', 'in', 'on', 'to', 'by', 'from'])
FEATURE_EQUIVALENTS = {
    'zipper':'zip','zipped':'zip','zipping':'zip',
    'ribbed':'rib','ribbing':'rib','collared':'collar',
    'hooded':'hood',
}


def feature_terms(phrase):
    # Do not run Porter stemming: user explicitly allows singular/plural forms.
    tokens=re.findall(r'[a-zäöüß0-9]+',str(phrase or '').casefold())
    return {FEATURE_EQUIVALENTS.get(x,x) for x in tokens if len(x)>1 and x not in GENERIC}


def longtail_pair_errors(first,second,strict=False,allow_audience_repeat=False):
    """Check that BOTH longtails contribute a different feature.

    Never reject merely because two phrases both contain 'women', 'womens',
    'sweatshirt' etc.; singular and plural are not an independent hard rule.
    """
    a=normalized(first);b=normalized(second)
    if not a or not b:return ['两条精准长尾均不能为空']
    if a==b:return ['两条精准长尾不能完全相同']
    # Plural/singular differences are fine, but consecutive audience tokens
    # in the rendered opening are always bad English: 'Women Womens'.
    joined=str(first).casefold()+' '+str(second).casefold()
    if re.search(r'\b(?:women|womens|woman|ladies|lady|men|mens|man)\s+'
                 r'(?:women|womens|woman|ladies|lady|men|mens|man)\b',joined):
        return ['两条长尾连接后出现连续重复人群词（Women Womens）']
    # A longtail can be a real search term and still make a poor *pair*.
    # User explicitly rejected titles repeating Women/Womens and
    # Sweatshirt/Sweaters in their first 75 characters.
    from .title_v073 import _canonical_roots
    from .policy_v077 import AUDIENCE, CATEGORY_ROOTS
    ra=_canonical_roots(first);rb=_canonical_roots(second)
    repeated_category=(ra & rb)&(AUDIENCE|CATEGORY_ROOTS)
    if allow_audience_repeat:
        # Gender words (Woman/Women/Womens/Lady/Ladies) are normal across two
        # legitimate UK search terms. Product-class overlap still merits a
        # source-backed category replacement rather than blanket permission.
        repeated_category-=set(AUDIENCE)
    if repeated_category and strict:
        return ['双长尾重复同类目商品名词（优先用词库核心词替换）：'+', '.join(sorted(repeated_category))]
    fa=feature_terms(first);fb=feature_terms(second)
    common=fa&fb
    if common:return ['两条精准长尾重复辨识特征：'+', '.join(sorted(common))]
    # A broad noun phrase may complement a precise feature phrase, provided
    # the second truly adds search information. Do not require every phrase to
    # contain a unique feature term, or we recreate the old false-negative.
    if not (fa or fb):return ['双长尾没有新增辨识信息']
    return []
