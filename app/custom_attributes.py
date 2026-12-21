"""Source-anchored fallback for user-authored / model-paraphrased product attributes.

Only ATTRIBUTE slots can be synthesized; the CORE word bank is unchanged.
A generated attribute needs an exact reference to a verified visual observation
or a trusted product field, and its meaningful roots must be supported by the
cited observation. This is deliberately stricter than model self-attestation.
"""
import re
from .keywords import normalized
from .locales import roots
from .longtitle import tidy, repeated_extension_roots
from .title_contract import observed_attribute_inventory, GENERIC_PHRASES

# A small set of non-claim grammar words; no materials, seasons, or functions.
GRAMMAR_ROOTS = {'detail', 'finish', 'style', 'design'}
SENSITIVE = {'cotton', 'polyester', 'wool', 'linen', 'silk', 'leather',
             'waterproof', 'breathable', 'thermal', 'fleece', 'winter',
             'cashmere', 'insulated'}


def evidence_anchors(evidence):
    """Stable exact quotes made available to the LLM with provenance."""
    return observed_attribute_inventory(evidence)


def _find_anchor(item, anchors):
    quote = normalized(tidy(item.get('evidence_quote', '')))
    field = str(item.get('evidence_field', '')).strip().casefold()
    src = str(item.get('evidence_source', '')).strip()
    if not quote or not field:
        return None
    for a in anchors:
        if str(a.get('field', '')).casefold() != field:
            continue
        if src and src != a.get('source'):
            continue
        original = normalized(a.get('phrase', ''))
        if quote == original:  # exact quote, not merely a word appearing somewhere
            return a
    return None


def approve_custom_attributes(proposals, evidence, locale='en_GB', existing=None):
    """Return sourced attribute rows; reject unsupported paraphrases.

    A custom rewrite cannot introduce a new claim, only rearrange or shorten
    the cited supported fact. In particular a picture cannot establish fibre
    composition even if the LLM guesses it.
    """
    anchors = evidence_anchors(evidence)
    existing_keys = {normalized(x.get('phrase', '') if isinstance(x, dict) else x)
                     for x in (existing or [])}
    accepted = []
    for item in (proposals or []):
        if not isinstance(item, dict):
            continue
        phrase = tidy(item.get('phrase', '')).strip(' ,;|-')
        if not phrase or len(phrase) > 44 or not 1 <= len(phrase.split()) <= 5:
            continue
        if re.search(r'[,;:|/\n\r]|\d{5,}|https?://', phrase, re.I):
            continue
        if phrase.casefold() in GENERIC_PHRASES or normalized(phrase) in existing_keys:
            continue
        anchor = _find_anchor(item, anchors)
        if not anchor:
            continue
        pr, ar = roots(phrase, locale), roots(anchor['phrase'], locale)
        # Require at least one lexical anchor and no new unverified facts.
        if not pr or not ar or not (pr & ar) or pr - ar - GRAMMAR_ROOTS:
            continue
        if repeated_extension_roots(phrase, locale):
            continue
        if anchor['source'] == '图片可见特征' and (pr & SENSITIVE):
            # An image cannot prove material composition or performance claims.
            continue
        key = normalized(phrase)
        existing_keys.add(key)
        accepted.append({
            'phrase': phrase,
            'kind': 'attribute',
            'provenance': '自拟属性（已核实证据改写）',
            'sources': [f"{anchor['source']}:{anchor['field']}"],
            'evidence_quote': anchor['phrase'],
            'evidence_field': anchor['field'],
            'evidence_source': anchor['source'],
            'custom': True,
        })
    return accepted
