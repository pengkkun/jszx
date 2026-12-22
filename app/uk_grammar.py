"""Finite phrase grammar shared by the UK writer and the review parser."""
from itertools import combinations
from .uk_facts import LEXICON, HOLIDAYS, PATTERNS, compatible, nouns

# Prefer English modifier order (shape, design, construction, purpose).
ORDER = ('high_waist wide_band elastic_waist full ankle cropped footless footed stirrup '
         'skinny regular loose wide flared tapered pull_on thick plain smooth '
         'christmas halloween faux_sheer ribbed fleece plush knit thermal yoga').split()


def title_parts(facts, first):
    keys = set(facts['features']) & LEXICON.keys()
    primary = facts['category']
    heads = [primary] if first else sorted(nouns(facts))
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
                if head == 'bottoms' and not selected & {'thermal','fleece','plush','knit'}:
                    continue
                used = selected | ({'yoga'} if head == 'yoga pants' else set())
                suffixes = [' for Women'] if first else ['']
                if not first and 'thermal' in keys and 'thermal' not in used and n == 1:
                    suffixes.extend([' for Winter',' for Cold Weather'])
                if not first and 'thermal' in used and n == 1:
                    suffixes.extend([' for Everyday Wear',' for Winter Layering'])
                if not first and n == 1 and selected & {'fleece','plush'} and 'thermal' in keys:
                    suffixes.append(' for Winter Layering')
                for phrase in phrases:
                    for suffix in suffixes:
                        if phrase == 'Winter' and 'Winter' in suffix:
                            continue
                        yield f'{phrase} {head.title()}{suffix}', used, head


def endings(facts):
    """Only generic wearing contexts can be added without a specific fact."""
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


def render(group):
    return ' and '.join(group['attributes']) + ' on ' + group['keyword']


def display_title(text):
    for modifier in ('Fleece Lined','Plush Lined','Faux Sheer','High Waisted','Full Length',
                     'Pull On','Ankle Length','Wide Leg','Slim Fit','Loose Fit'):
        text = text.replace(modifier,modifier.replace(' ','-'))
    return text
