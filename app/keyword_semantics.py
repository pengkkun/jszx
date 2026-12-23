"""English use contexts, exclusions and evidence from the selected libraries only."""

import json
import re
from collections import defaultdict

from .keywords import normalized

# Seasons, garment cuts and fabrics remain attributes. Match phrases before
# individual words, e.g. "everyday wear", not "everyday" plus a stray noun.
_ACTIVITIES = (
    'hiking walking cycling running gym yoga workout skiing ski travel commuting '
    'camping climbing trekking jogging fishing riding dancing training sports tennis '
    'golf swimming outdoor outdoors wedding weddings party beach holiday festivals '
    'festival office school work pilates fitness snowboarding evening'
)
SCENES = frozenset(_ACTIVITIES.split()) | {
    'everyday wear',
    'daily wear',
    'day to day wear',
    'outdoor activities',
    'horse riding',
    'dog walking',
    'work out',
    'working out',
    'gym training',
    'running errands',
    'going out',
    'night out',
    'casual wear',
    'cold weather',
    'wet weather',
    'wedding guest',
    'winter sports',
    'layering',
    'yoga class',
    'work wear',
}


# A garment followed by the name of a storage accessory is a search
# for the accessory. Never use a substring match ("tracksuit", "stand collar").
UNRELATED = (
    (
        re.compile(
            r'\b(?:coats?|jackets?|trousers?|pants?|clothes|garments?|skirts?|suits?|boots?|shoes?) (?:hangers?|racks?|hooks?|stands?(?! collar)|trees?|organisers?|organizers?)\b|\bhangers? for (?:trousers|pants|coats|jackets|skirts)\b'
        ),
        '衣架或收纳用品',
    ),
    (
        re.compile(
            r'\b(?:car boot (?:liners?|mats?|storage|organisers?|organizers?|cargo)|coating (?:spray|for (?:wood|glass|metal|concrete)))\b'
        ),
        '汽车用品或涂料',
    ),
)


def unrelated(text):
    return next((reason for pattern, reason in UNRELATED if pattern.search(text)), '')


class SelectionRules:
    """Take one snapshot per view/batch so a workbook replacement never leaves stale bans."""

    def __init__(self, store, ids):
        from .policy_v080 import _brand_pattern, blocked_brands

        # Reuse the application's word boundaries, including punctuation and H&M.
        self.brands = [(b, p) for b in blocked_brands() if (p := _brand_pattern(b))]
        self.scenes = set()
        self.attributes = set()
        self.blocked = defaultdict(set)
        ids = sorted(set(map(int, ids)))
        scope = ' AND li.library_id IN (' + ','.join('?' for _ in ids) + ')' if ids else ''
        with store.conn() as c:
            for row in c.execute(
                """SELECT DISTINCT k.normalized,li.subcategory FROM keyword_library_items li
                JOIN keywords k ON k.id=li.keyword_id
                WHERE li.subcategory IN ('场景词','禁用词')"""
                + scope,
                ids,
            ):
                term = row['normalized']
                if row['subcategory'] == '场景词':
                    self.scenes.add(term)
                else:
                    self.blocked[term.split()[0]].add(term)
            for r in c.execute('SELECT term,payload FROM keyword_decisions'):
                decision = json.loads(r['payload'])
                if decision['state'] == 'confirmed':
                    if decision['role'] == 'scene':
                        self.scenes.add(r['term'])
                    elif decision['role'] == 'attribute':
                        self.attributes.add(r['term'])
        self.scene_width = max((len(s.split()) for s in self.scenes), default=0)

    def exclusions(self, phrase):
        hits = [brand for brand, pattern in self.brands if pattern.search(phrase)]
        if self.blocked:
            text = normalized(phrase)
            for word in dict.fromkeys(text.split()):
                hits.extend(t for t in sorted(self.blocked.get(word, ())) if f' {t} ' in f' {text} ')
        return list(dict.fromkeys(hits))

    def filter_bank(self, rows):
        return [
            row
            for row in rows
            if not self.exclusions(row['phrase'])
            and not (row.get('matched_alias') and self.exclusions(row['matched_alias']))
            and (term := normalized(row['phrase'])) not in self.scenes
            and term not in SCENES
            and not unrelated(term)
        ]


def annotate(rows):
    """Infer possible roles by independent contexts. Never create a keyword or a decision."""
    evidence = defaultdict(set)
    examples = defaultdict(set)
    modifiers = defaultdict(set)
    uses = defaultdict(set)
    for row in rows:
        if row['role'] in ('blocked', 'unrelated'):
            continue
        term = row['candidate']
        # Require distinct phrases, not two adjectives in one query.
        if term and row['state'] != 'confirmed' and (row['attributes'] or row['scenes']):
            examples[term].add(row['phrase'])
            evidence[term].update(row['attributes'] + row['scenes'])
        unknown = row['unparsed']
        if len(row['heads']) == 1 and len(unknown) == 1 and not row['candidate']:
            token = unknown[0]
            words = normalized(row['phrase']).split()
            if words[0] == token:
                modifiers[token].update(row['heads'])
            if words[-2:] == ['for', token]:
                uses[token].update(row['heads'])
    for row in rows:
        row['hint'] = ''
        row['reason'] = ''
        t = row['candidate']
        if row['role'] == 'blocked':
            row['reason'] = '命中禁用词或品牌'
        elif row['role'] == 'unrelated':
            row['reason'] = row['unrelated']
        elif row['state'] == 'confirmed':
            row['reason'] = '人工确认'
        elif t:
            signals = [
                ('core', evidence[t], '与不同属性或场景搭配'),
                ('attribute', modifiers[t], '用在不同大词前'),
                ('scene', uses[t], '在不同大词后以 for 引出'),
            ]
            strong = [
                (role, words, why)
                for role, words, why in signals
                if len(words) >= 2 and (role != 'core' or len(examples[t]) >= 2)
            ]
            if len(strong) == 1:
                role, words, why = strong[0]
                row['hint'] = role
                row['reason'] = why + ' · ' + ' / '.join(sorted(words)[:4])
            else:
                row['reason'] = '搭配证据冲突' if strong else '搭配证据不足'
    return rows
