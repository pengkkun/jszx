"""Site/language detection and conservative multilingual root normalization.

German compounds are handled with an auditable morpheme lexicon rather than
pretending a small dictionary can perfectly segment every compound.
"""
import re

SUPPORTED={'en_GB','en_US','de_DE'}
GERMAN_PARTS={
 'winter','sommer','leggings','legging','rollkragen','pullover','strick','jacke',
 'kleid','damen','herren','kapuze','hoodie','ärmel','langarm','kurzarm',
 'sweatshirt','sweat','hose','hosen','shirt','oberteil','oberteile',
 'baumwolle','wolle','rippen','rippe','muster','druck','blumen','blume',
 'tunika','kragen','reissverschluss','reißverschluss','verschluss',
 'tasche','taschen','schwarz','weiss','weiß','rot','blau','grün','beige',
 'stretch','highwaist','bauch','bund','sport','freizeit','fit','hemd',
}
DE_STOP={'und','mit','für','fur','ein','eine','der','die','das','den','von','zum','zur','in','aus','bei','oder'}
EN_STOP={'the','and','with','for','of','in','on','to','or','a','an','by','as','at','is','it','from','&'}

# Avoid hiding repetitions behind grammatical forms such as sleeve/sleeved,
# zip/zipper and women/womens. This is a seller-style keyword root map, not
# a claim to be a complete morphological language analyzer.
EN_ROOT_ALIASES={
 'woman':'woman','women':'woman','womens':'woman',
 'lady':'woman','ladies':'woman',
 'men':'man','mens':'man','man':'man',
 'sleeve':'sleeve','sleeved':'sleeve','sleeves':'sleeve','sleeveless':'sleeveless',
 'zip':'zip','zipper':'zip','zipped':'zip','zipping':'zip',
 'rib':'rib','ribbed':'rib','ribbing':'rib',
 'print':'print','printed':'print','printing':'print',
 'hood':'hood','hooded':'hood','hoodie':'hood',
 'pocket':'pocket','pockets':'pocket','pocketed':'pocket',
 'collar':'collar','collared':'collar',
 'knit':'knit','knitted':'knit','knitting':'knit',
 'layer':'layer','layers':'layer','layered':'layer','layering':'layer',
 'roll':'roll','rolled':'roll',
}

def english_root(word):
    from .keywords import stem
    w=word.casefold()
    return EN_ROOT_ALIASES.get(w, EN_ROOT_ALIASES.get(stem(w), stem(w)))



def detect_locale(row_values):
    for value in row_values:
        if not value:continue
        s=str(value)
        m=re.search(r'(?:contentLanguageTag|language_tag|headerLanguageTag)\s*[=:]\s*([a-z]{2}_[A-Z]{2})',s)
        if m and m.group(1) in SUPPORTED:return m.group(1)
        m=re.search(r'(?<![\w])(?:en_GB|en_US|de_DE)(?![\w])',s)
        if m:return m.group()
    return 'en_GB'  # default only; caller can explicitly override


def german_roots(word):
    """Recognize known subroots with bounded segmentation and no arbitrary substrings.

    Whole tokens are always retained; substrings require length >= 4, a full
    compound decomposition into >=2 parts (allows German linking 's'/'n'),
    or a known clear unambiguous embedded compound.
    """
    w=word.casefold().replace('ß','ss')
    lex={x.replace('ß','ss') for x in GERMAN_PARTS}
    out={w}
    def segment(s,depth=0):
        if not s:return []
        if depth>5:return None
        if s in lex:return [s]
        for candidate in sorted(lex,key=len,reverse=True):
            if len(candidate)<4 or not s.startswith(candidate):continue
            rest=s[len(candidate):]
            for suffix in (rest,rest[1:] if rest.startswith(('s','n')) else ''):
                if suffix:
                    tail=segment(suffix,depth+1)
                    if tail:return [candidate]+tail
        return None
    pieces=segment(w)
    if pieces and len(pieces)>1:out.update(pieces)
    # Also recognize explicit compounds where one part is a standalone word.
    # This is intentionally conservative: no match for arbitrary partial strings.
    for base in ('winter','leggings','rollkragen','pullover','kapuze'):
        if base in w and (w==base or (len(w)>len(base)+3 and (w.startswith(base) or w.endswith(base)))):
            out.add(base)
    return out


def roots(text,locale='en_GB'):
    words=re.findall(r'[a-zäöüß0-9]+',str(text).casefold())
    if locale!='de_DE':
        return {english_root(w) for w in words if len(w)>2 and w not in EN_STOP}
    result=set()
    for word in words:
        if len(word)<3 or word in DE_STOP:continue
        result.update(german_roots(word))
    return result


def writing_profile(locale):
    if locale=='de_DE':
        return {'language':'natural German for Amazon.de','min_title':70,'max_title':75,
                'local_rules':'Use idiomatic German syntax, capitalise nouns, respect compound words. Do not translate English phrases mechanically.'}
    if locale=='en_US':
        return {'language':'natural American English for Amazon.com','min_title':65,'max_title':75,
                'local_rules':'Prefer US spelling and local search phrases (color, sweater, pants).'}
    return {'language':'natural British English for Amazon.co.uk','min_title':65,'max_title':75,
            'local_rules':'Prefer UK spelling and local search phrases (colour, jumper, trousers).'}
