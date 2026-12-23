"""Finite phrase grammar shared by the UK writer and the review parser."""
from itertools import combinations
from .uk_heads import DESIGNS, head_of, family
from .uk_facts import REVISION, LEXICON, HOLIDAYS, PATTERNS, compatible, nouns

# Prefer English modifier order (shape, design, construction, purpose).
ORDER = ('plus_size high_waist wide_band elastic_waist full ankle cropped footless footed stirrup '
         'skinny regular loose wide flared tapered pull_on thick plain smooth '
         'christmas halloween faux_sheer ribbed fleece plush knit thermal yoga').split()


def has_title_connector(title):
    # The grammar below checks what follows each preposition against real facts.
    words = title.lower().split()
    return 'for' in words or 'with' in words


def title_parts(facts, first):
    keys = set(facts['features']) & LEXICON.keys()
    primary = facts['category']
    heads = [primary] if first else sorted(nouns(facts))
    if 'core_heads' in facts and not first:
        heads = [h for h in heads if family(head_of(h)) != primary
                 and h not in DESIGNS.values() and h not in ('base layers', 'legwear')]
    for n in (1, 2):
        for mods in combinations(sorted(keys, key=lambda k: (ORDER.index(k) if k in ORDER else 20, k)), n):
            selected = frozenset(mods)
            if not compatible(selected) or selected & {'pockets','logo_patch'}:
                continue
            if len(selected & {'thermal','fleece','plush','thick'}) > 1:
                continue
            if selected & {'yoga'} and primary not in ('leggings','trousers'):
                continue
            if 'plain' in selected and selected & PATTERNS:
                continue
            phrases = [' '.join(LEXICON[k][0] for k in mods)]
            if mods == ('thermal',):
                phrases.extend(['Warm','Winter'])
            for head in heads:
                if head == 'yoga pants' and 'yoga' in selected:
                    continue
                if head == 'tights' and primary != 'tights' and 'footless' not in selected:
                    continue
                if 'core_heads' in facts and 'footless' in selected and head in {'trousers','pants','yoga pants','joggers'}:
                    continue
                if facts.get('revision') == REVISION and head == 'thermals' and 'footed' in selected:
                    continue
                if head == 'thermals' and 'thermal' in selected:
                    continue
                if head == 'bottoms' and 'core_heads' not in facts and not selected & {'thermal','fleece','plush','knit'}:
                    continue
                used = selected | ({'yoga'} if head == 'yoga pants' else set())
                suffixes = [' for Women'] if first else ['']
                if not first and n == 1 and 'thermal' not in keys:
                    suffixes.extend([' for Everyday Wear', ' for Layering'])
                if not first and 'thermal' in keys and 'thermal' not in used and n == 1:
                    suffixes.extend([' for Winter',' for Cold Weather'])
                if not first and 'thermal' in used and n == 1:
                    suffixes.extend([' for Everyday Wear',' for Winter Layering'])
                if not first and n == 1 and selected & {'fleece','plush'} and 'thermal' in keys:
                    suffixes.append(' for Winter Layering')
                if not first and (head == primary or 'core_heads' in facts) and n == 1:
                    for key, detail in TITLE_DETAILS.items():
                        if key in keys and key not in used and compatible(used | {key}):
                            yield f'{phrases[0]} {head.title()} with {detail}', used | {key}, head
                for phrase in phrases:
                    for suffix in suffixes:
                        if phrase == 'Winter' and 'Winter' in suffix:
                            continue
                        if first and facts.get('revision') == REVISION:
                            yield f"Women's {phrase} {head.title()}", used, head
                        yield f'{phrase} {head.title()}{suffix}', used, head


TITLE_DETAILS = {
    'wide_band': 'a Wide Waistband', 'high_waist': 'a High Waist',
    'elastic_waist': 'an Elasticated Waist', 'fleece': 'a Fleece Lining',
    'plush': 'a Plush Lining', 'faux_sheer': 'a Sheer Look',
    'pockets': 'Pockets', 'ribbed': 'a Ribbed Finish',
}


def endings(facts):
    """Only generic wearing contexts can be added without a specific fact."""
    if 'core_heads' in facts:
        return alternate_endings(facts)
    main = facts['category'].title()
    result = {main: None, 'Everyday '+main: None, 'Casual '+main: None,
              main+' for Layering': None, main+' for Everyday Wear': None}
    keys = facts['features']
    if 'thermal' in keys:
        result.update({'Winter '+main: 'thermal', main+' for Cold Days': 'thermal',
                       'Thermal '+main: 'thermal'})
    if 'yoga pants' in nouns(facts):
        result['Yoga Pants'] = 'yoga'
    for key in sorted(set(keys) - HOLIDAYS - {'logo_patch','pockets','thermal','yoga'}):
        result[display_title(LEXICON[key][0])+' '+main] = key
    for key in sorted(HOLIDAYS.intersection(keys)):
        result[key.title()+' '+main] = key
    return result


def alternate_endings(facts):
    result = {}
    keys = set(facts['features'])
    for head in facts['core_heads']:
        if head == facts['category']:
            continue  # The first title tail already owns this head.
        main = head.title()
        if head == 'yoga pants':
            result[main] = 'yoga'
            continue
        if head in DESIGNS.values():
            result[main] = None
            continue
        result.update({main: None, 'Everyday '+main: None, main+' for Everyday Wear': None})
        if head != 'base layers':
            result[main+' for Layering'] = None
        if 'thermal' in keys and head != 'thermals':
            result.update({'Winter '+main: 'thermal', 'Thermal '+main: 'thermal'})
        for key in sorted(keys & (HOLIDAYS | {'high_waist','fleece','full','skinny','knit','ribbed'})):
            result[display_title(LEXICON[key][0])+' '+main] = key
    return result


def display_title(text):
    for modifier in ('Fleece Lined','Plush Lined','Faux Sheer','High Waisted','Full Length',
                     'Pull On','Ankle Length','Wide Leg','Slim Fit','Loose Fit'):
        text = text.replace(modifier,modifier.replace(' ','-'))
    return text


# Surface forms are reversible so edits can be checked without trusting saved slots.
DESCRIPTIONS = {
    'skinny': 'a close fit', 'smooth': 'a smooth outer finish',
    'pull_on': 'a pull-on style', 'footed': 'covered toes',
    'ankle': 'an ankle-length cut', 'full': 'a full-length cut',
    'faux_sheer': 'a sheer look',
    'logo_patch': 'a decorative patch', 'plain': 'a plain finish',
    'fleece': 'a fleece lining', 'thick': 'thick fabric',
    'wide': 'a wide leg', 'knit': 'a knitted texture',
    'elastic_waist': 'an elasticated waistband', 'printed': 'a printed design',
    'high_waist': 'a high waist', 'cropped': 'a cropped cut',
    'bow': 'a bow detail', 'denim': 'a denim finish',
}
for _key, (_, _label) in LEXICON.items():
    DESCRIPTIONS.setdefault(_key, ('' if _key in {'stirrup','pockets','tapered','flared'} else 'a ') + _label.lower())

MODIFIERS = {
    'skinny': 'close-fitting', 'loose': 'relaxed-fit', 'regular': 'regular-fit',
    'full': 'full-length', 'cropped': 'cropped', 'ankle': 'ankle-length',
    'footed': 'footed', 'footless': 'footless', 'pull_on': 'pull-on',
    'high_waist': 'high-waisted', 'plain': 'plain', 'ribbed': 'ribbed',
    'tapered': 'tapered', 'fleece': 'fleece-lined', 'knit': 'knitted',
    'thick': 'thick', 'smooth': 'smooth', 'flared': 'flared',
}
LEGACY_ATTRS = {v.lower(): k for k, (_, v) in LEXICON.items()}
BY_DESCRIPTION = {v: k for k, v in DESCRIPTIONS.items()}
BY_MODIFIER = {v: k for k, v in MODIFIERS.items()}


# Extra surface forms name only the recorded properties. Retain their
# inverse so a manual change must still pass the same evidence checks.
DETAIL_ENDINGS = {
    ('wide_band',): 'featuring a wide waistband',
    ('full',): 'cut to full length',
    ('tapered',): 'cut with tapered legs',
    ('footless',): 'in a footless style',
    ('plain',): 'in a plain design',
    ('smooth', 'wide_band'): 'with a smooth finish and a wide waistband',
    ('high_waist', 'skinny'): 'cut for a close fit with a high waist',
    ('skinny',): 'cut for a close fit',
    ('ankle',): 'cut to ankle length',
    ('smooth',): 'with a smooth finish',
    ('pull_on',): 'in a pull-on style',
    ('high_waist',): 'cut high at the waist',
    ('logo_patch',): 'finished with a decorative patch',
    ('footless', 'pull_on'): 'with a pull-on design that leaves the feet uncovered',
    ('high_waist', 'pull_on'): 'cut high at the waist with a pull-on design',
    ('footless', 'plain'): 'with a plain finish and a cut that leaves the feet uncovered',
    ('skinny', 'smooth'): 'cut for a close fit with a smooth outer finish',
    ('pull_on', 'wide_band'): 'in a pull-on style with a wide waistband',
    ('pull_on', 'skinny'): 'in a close-fitting pull-on design',
    ('plain', 'pull_on'): 'in a plain pull-on design',
    ('pull_on', 'smooth'): 'in a smooth pull-on design',
}


def group_forms(keyword, x, y=None):
    """Return a short menu of natural forms with the same two facts and search intent."""
    head, sep, context = keyword.lower().partition(' for ')
    suffix = sep + context
    attrs = (x,) if y is None else tuple(sorted((x, y)))
    if head == head_of(head) and attrs in DETAIL_ENDINGS and (not suffix or attrs == ('pull_on',)):
        yield head + ' ' + DETAIL_ENDINGS[attrs] + suffix
    if y is None:
        # The short form is unambiguous only for an unmodified garment head.
        if head == head_of(head) or head in DESIGNS.values() or head == 'yoga pants':
            yield f'{head} with {DESCRIPTIONS[x]}{suffix}'
            if x in MODIFIERS and head not in DESIGNS.values():
                yield f'{MODIFIERS[x]} {head}{suffix}'
        return
    a, b = DESCRIPTIONS[x], DESCRIPTIONS[y]
    yield f'{head} with {a} and {b}{suffix}'
    yield f'{head} featuring {a} and {b}{suffix}'
    if ' ' not in head:
        for first, second in ((x, y), (y, x)):
            if first in MODIFIERS:
                yield f'{MODIFIERS[first]} {head} with {DESCRIPTIONS[second]}{suffix}'


def parse_group(text):
    """Recover keyword and semantic IDs, including the original on-form for saved drafts."""
    raw = text.lower()
    for attrs, ending in DETAIL_ENDINGS.items():
        head, found, suffix = raw.partition(' ' + ending)
        if found and head and head == head_of(head) and (not suffix or suffix.startswith(' for ')):
            kw = head + suffix
            if raw in group_forms(kw, *attrs):
                return kw, list(attrs)
    if ' on ' in raw:
        desc, _, kw = raw.rpartition(' on ')
        return kw, [LEGACY_ATTRS.get(v) for v in desc.split(' and ')]
    body, sep, context = raw.partition(' for ')
    head, _, details = body.partition(' featuring ' if ' featuring ' in body else ' with ')
    a, join, b = details.partition(' and ')
    if join:
        keys = [BY_DESCRIPTION.get(a), BY_DESCRIPTION.get(b)]
    elif not details:
        modifier, _, head = head.partition(' ')
        keys = [BY_MODIFIER.get(modifier)]
    elif head == head_of(head) or head in DESIGNS.values() or head == 'yoga pants':
        keys = [BY_DESCRIPTION.get(a)]
    else:
        modifier, _, head = head.partition(' ')
        keys = [BY_MODIFIER.get(modifier), BY_DESCRIPTION.get(a)]
    kw = head + sep + context
    if not all(keys) or raw not in group_forms(kw, *keys):
        return '', []
    return kw, keys
