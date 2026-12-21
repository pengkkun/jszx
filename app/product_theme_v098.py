"""Evidence-gated holiday, sports and national-flag graphic themes.

Original seller titles only improve ranking, never create a verified motif.
Countries in this module mean depicted country *graphics*, not manufacture,
shipping origin, or a UK marketplace keyword.
"""
from __future__ import annotations
import re
from .holiday_theme_v095 import holidays_in, holiday_signal

SPORTS={
 'football':r'\b(?:football|soccer)\b',
 'basketball':r'\bbasketball\b',
 'tennis':r'\btennis\b',
 'rugby':r'\brugby\b',
 'cricket':r'\bcricket\b',
 'racing':r'\b(?:motor\s?racing|race\s?car|formula\s?racing)\b',
}
FLAGS={
 'uk':r'\b(?:union\s?jack|british\s+flag|uk\s+flag|united\s+kingdom\s+flag)\b',
 'england':r'\b(?:england\s+flag|english\s+flag|st\.?\s?george\s+cross)\b',
 'usa':r'\b(?:american\s+flag|usa\s+flag|us\s+flag|stars\s+and\s+stripes)\b',
 'france':r'\b(?:french\s+flag|france\s+flag)\b',
 'germany':r'\b(?:german\s+flag|germany\s+flag)\b',
}
NEGATIVE=re.compile(r'\b(?:no|not|without|unclear|unverified|unknown|possibly|maybe|not\s+visible|possibly)\b',re.I)
FIELDS=('theme','holiday','festival','pattern','print','motif','sports','sport','event','occasion','flag','national_flag','country_theme','graphic')

def themes_in(text):
    text=str(text or '')
    out=set(holidays_in(text))
    out.update('sport:'+key for key,pat in SPORTS.items() if re.search(pat,text,re.I))
    out.update('flag:'+key for key,pat in FLAGS.items() if re.search(pat,text,re.I))
    return out


def theme_signal(vision, original_titles=()):
    original_titles=[str(x) for x in (original_titles or ()) if x]
    hinted=set().union(*(themes_in(x) for x in original_titles)) if original_titles else set()
    holidays=holiday_signal(vision,original_titles)
    verified=set(holidays['verified'])
    detail={k:list(v) for k,v in (holidays.get('image_details') or {}).items()}
    for field in FIELDS:
        item=(vision or {}).get(field) or {}
        if not isinstance(item,dict):continue
        val=str(item.get('value') or '').strip()
        conf=str(item.get('confidence') or '').casefold().strip()
        # Missing confidence is allowed only for a caller's already filtered facts
        # (generation supplies _evidence() results without confidence).
        if not val or (conf and conf not in ('high','observed','verified','documented')):continue
        if NEGATIVE.search(val):continue
        for k in themes_in(val):
            if k.startswith(('sport:','flag:')):
                # Only visual graphic/theme fields, never product category, origin,
                # location, background, seller description, or fabric colour.
                verified.add(k);detail.setdefault(k,[]).append({'field':field,'visual':val})
    return {'verified':sorted(verified),'seller_hints':sorted(hinted),
            'corroborated':sorted(verified&hinted),'image_details':detail,
            'original_title_is_evidence':False}


def theme_words(theme):
    if theme.startswith('sport:'):
        return theme.partition(':')[2].title()
    if theme.startswith('flag:'):
        return {'uk':'Union Jack','england':'England Flag','usa':'USA Flag',
                'france':'France Flag','germany':'Germany Flag'}.get(theme.partition(':')[2],'')
    return {'christmas':'Christmas','halloween':'Halloween','easter':'Easter',
            'valentines':'Valentines','thanksgiving':'Thanksgiving',
            'new_year':'New Year','st_patricks':'St Patricks'}.get(theme,'')
