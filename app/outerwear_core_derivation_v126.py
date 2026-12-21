"""Strict longtail -> derived core *subphrase*, never raw longtail promotion.

The longtail's original role must remain visible in the selected slot.  A derived
core is a shorter contiguous noun phrase supported by the original Excel cell;
it is not classified as a source-declared core or counted as a new core entry.
"""
from __future__ import annotations
import re

NOUNS = frozenset({
    'jackets','jacket','coats','coat','gilets','gilet','waistcoat','waistcoats',
    'vest','vests','bodywarmer','bodywarmers','cardigan','cardigans',
    'blazer','blazers','parka','parkas','puffer','puffers',
})
# Closed vocabulary prevents arbitrary leading words from a longtail being
# reclassified as an independent product keyword.
MODIFIERS = frozenset({
    'fleece','teddy','sherpa','quilted','padded','winter','autumn','casual',
    'outdoor','hooded','cropped','longline','fluffy','knitted','knit',
    'sleeveless','bomber','puffer','zip','full','up','button','front',
})
WORD = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)?")


def extract_core_subphrases(raw):
    """Return (subphrase, char_span) pairs from original spelling, not whole raw.

    Examples:
      'womens fleece gilet with pockets' -> 'fleece gilet'
      'ladies puffer jacket with hood' -> 'puffer jacket'
      'coats for women uk' -> []
    """
    source=' '.join(str(raw or '').split())
    words=list(WORD.finditer(source))
    found=[]
    for idx,word in enumerate(words):
        noun=word.group().casefold()
        if noun not in NOUNS:continue
        candidates=[]
        # Up to two immediately preceding recognised modifiers; no audiences,
        # scene filler, prepositions, extra product nouns, or loose fragments.
        for n in (1,2):
            if idx<n:continue
            before=words[idx-n:idx]
            if any(w.group().casefold() not in MODIFIERS for w in before):continue
            start,end=before[0].start(),word.end()
            piece=source[start:end]
            if piece.casefold()==source.casefold():continue
            if len(piece)>36:continue
            candidates.append((piece,[start,end]))
        if candidates:
            # Keep the most detailed bounded *single* core per noun position.
            found.append(candidates[-1])
    # unique case-insensitively; same original character span means same phrase.
    dedup={}
    for phrase,span in found:dedup.setdefault(phrase.casefold(),(phrase,span))
    return list(dedup.values())


def verify_derived_core(row):
    if row.get('origin_kind')!='excel_derived_core':return False
    if row.get('source_role') not in ('longtail',):return False
    source=str(row.get('source') or '')
    if not source or source not in (row.get('sources') or []):return False
    if not re.search(r'!(?:[^!]*长尾[^!]*)![A-Z]+[0-9]+$',source):return False
    raw=row.get('derived_from') or ''
    phrase=row.get('phrase') or ''
    span=row.get('span')
    if not isinstance(span,list) or len(span)!=2:return False
    a,b=span
    if not isinstance(a,int) or not isinstance(b,int) or not 0<=a<b<=len(raw):return False
    if raw[a:b]!=phrase:return False
    return any(p==phrase and sp==span for p,sp in extract_core_subphrases(raw))
