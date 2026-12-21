"""Shared active-writer prompt, final result gate and conservative evidence aliases."""
from .title_global_v093 import TITLE_MIN, TITLE_MAX, MOBILE_WINDOW, length_issues
import re

COMMON_PROMPT = f'''CURRENT SHARED CONTRACT (takes priority over older writing guidance):
For vision-only requests, return only the requested evidence JSON, not a title or keyword selection. The following writing instructions apply when a keyword bank is supplied.
The program alone assembles and counts the title: {TITLE_MIN}-{TITLE_MAX} characters INCLUDING spaces.
Exactly two sourced opening search phrases within the first {MOBILE_WINDOW} characters; the first MUST contain the correct gender. For a verified festive product, the FIRST sourced longtail MUST contain its specific holiday name (Christmas, Halloween, etc.) as well as gender. Never infer a holiday solely from Fair Isle, winter or colour.
Then repeat exactly TWO distinct attributes followed by ONE genuine product core. N is dynamic. Finish with a core; no trailing attributes.
Never use an entire longtail/hot query as a core merely because it is short. Select exact source rows in their proper roles.
For title matching, recall ALL relevant terms, not only the first or most generic matches. Prioritise the actual distinguishing features.
The software may remove redundant audience words from the second tail and extract affirmative contiguous attribute fragments from donor phrases. Do not reject a usable fragment because another part of its donor phrase is irrelevant; do not copy the irrelevant part.
Prefer original Excel attributes, then extracted source phrases, then concise synonyms of observed details. Accept natural synonyms, British spelling and ordinary compatible styling/occasions; do not require verbatim pixel descriptions. Do not claim unseen construction, composition, measured performance, incompatible fit or a variant-only fact. Avoid generic padding such as Opaque Appearance or Smooth Fabric Surface.
The same distinctive feature or complete search phrase must not recur; each word at most three times. Do not add a core by changing gender, spelling or singular/plural alone.
If an exact title is impossible, report the missing evidence/slots. Never force length by invented facts, duplicate words, punctuation or arbitrary text. A failed bounded search does not prove core shortage.'''

BRANCH_PROMPTS = {
    'sleepwear': 'Inspect the actual outfit, including all available views of the SAME SKU. Report visible top and bottom separately, even if photographed separately. Do not infer set quantity from a single top. Distinguish garment sleeve, neckline, waist/elastic waistband, drawstring, trouser shape and hem, cuffs, pocket, print/motif, fit and visible pile. Record separate affirmative details in separate fields, not a combined sentence containing uncertainty. Compatible home/lounge styling is acceptable; do not invent exact season performance, fibre or pack quantity. If sleepwear type is uncertain, say so rather than reporting an unrelated garment.',
    'outerwear': 'Distinguish outer shell and inner lining, hood versus collar, rib-knit versus elastic gathering, closure and pocket positions, fit, actual hem level, quilting, texture, panel details. Treat casual/outdoor styling as compatibility, not waterproof or windproof performance. Gilet is sleeveless, jacket versus coat depends on silhouette and length. Top is a UK outerwear-only final fallback and never a normal core.',
    'bottoms': 'Distinguish footed tights, leggings, joggers, straight or flared trousers and pyjama bottoms. Include rise, waistband construction, drawstring, pockets, leg shape, hem, actual inner pile and print separately. Leggings may suit yoga/gym style; casual sports-compatible shapes may use ordinary workout style. Do not infer compression, waterproofing or tested warmth. Clearly visible fluffy inner lining may support Fleece Lined under seller policy.',
    'sweatshirt': 'Distinguish hoodie, crew-neck sweatshirt, quarter/half zip pullover and full-front opening. Report sleeve, cuff, hem, neckline, shoulder, pocket and surface details separately. Do not promote outerwear/cardigan into a sweatshirt or conflate ribbed with gathered elastic. Report style suggestions separately from objective facts.'
}

def prompt_for(branch):
    return '\n\n'+COMMON_PROMPT+'\nCATEGORY DETAILS: '+BRANCH_PROMPTS[branch]


def final_result_issues(title, assigned, issues=()):
    """Check exact text at the common worker boundary, irrespective of writer."""
    from .universal_title_contract import validate_universal_title
    raw=str(title or '')
    errors=list(issues or [])+length_issues(raw)
    if raw != ' '.join(raw.split()):
        errors.append('错误：最终标题必须使用单个普通空格，不得依靠空白填充字符')
    errors.extend(validate_universal_title(raw, assigned or {}))
    return list(dict.fromkeys(errors))


def positive_text(value):
    """Conservative affirmative field; retain no/unknown only for explicit absence rules."""
    value=str(value or '').strip().casefold()
    negative=r'\b(?:no|not|without|uncertain|unknown|unclear|absent|maybe|possibly|unverified|cannot)\b|没有|未见|不确定|无帽|无口袋|不带|疑似'
    # Do not discard a separate affirmative clause merely because another detail is absent.
    return '; '.join(part.strip() for part in re.split(r'[;。；]|(?<=[a-z]),\s+(?=(?:no|not|without)\b)',value) if part.strip() and not re.search(negative,part,re.I))
