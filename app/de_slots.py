"""German verified queries, tiered composition and evidence-backed details."""
import re
from itertools import combinations, product
from . import de_search, de_shoes, de_suggestions, de_season, slot_writer
from .keywords import normalized
from .pair_contract import precise_tail

# Title slot, inflected plural adjective (if possible), noun detail for a group.
WORDS = {
    'mesh': ('Mesh', 'Netzartige', 'Mesh-Struktur'),
    'slip': ('Ohne Schnürung', 'Schnürsenkellose', 'Schlupfeinstieg'),
    'high': ('High-Top', 'Hoch Geschnittene', 'Hohem Schaft'),
    'low': ('Low-Top', 'Niedrig Geschnittene', 'Niedrigem Schaft'),
    'laces': ('Schnürung', 'Geschnürte', 'Schnürsenkeln'),
    'zip': ('Reißverschluss', '', 'Reißverschluss'),
    'chunky': ('Dicke Sohle', '', 'Dicker Sohle'),
    'tread': ('Profilsohle', '', 'Profilierter Laufsohle'),
    'flat': ('Flache Sohle', 'Flache', 'Flacher Sohle'),
    'perforations': ('Lochmuster', 'Perforierte', 'Perforiertem Obermaterial'),
    'padded': ('Gepolsterter Schaftrand', 'Am Einstieg Gepolsterte', 'Gepolstertem Schaftrand'),
    'textile': ('Textiloptik', '', 'Textiler Struktur'),
    'heel_contrast': ('Kontrastferse', '', 'Farblich Abgesetzter Fersenpartie'),
    'heel_loop': ('Fersenschlaufe', '', 'Zuglasche An Der Ferse'),
    'elastic_inserts': ('Elastische Einsätze', '', 'Seitlichen Elastikeinsätzen'),
    'side_panels': ('Seitliche Einsätze', '', 'Seitlichen Einsätzen'),
    'toe_cap': ('Zehenkappe', '', 'Aufgesetzter Zehenkappe'),
    'round': ('', 'Vorn Abgerundete', 'Abgerundeter Schuhspitze'),
    'smooth': ('', 'Glatte', 'Glatter Oberfläche'),
    'grooves': ('', '', 'Seitlich Gerillter Sohle'),
    'eyelets': ('', '', 'Ringösen'),
    'heel_panel': ('', '', 'Abgesetzter Fersenpartie'),
    'tongue': ('', '', 'Separater Schuhzunge'),
    'stitching': ('', '', 'Sichtbaren Nähten'),
    'light': ('Leicht', 'Leichte', ''),
    'summer': ('Sommer', 'Sommerliche', ''),
    'spring': ('Frühling', '', ''),
    'winter': ('Winter', '', ''),
    'lined': ('Gefüttert', 'Gefütterte', ''),
    'warm': ('Warm', '', ''),
    'casual': ('Freizeit', '', ''),
    'hiking': ('Wandern', '', ''),
    'running': ('Laufen', '', ''),
    'lift': ('Mit Erhöhung', '', ''),
    'breathable': ('Atmungsaktiv', 'Atmungsaktive', ''),
    'canvas': ('Canvas', '', ''),
    'autumn': ('Herbst', 'Herbstliche', ''),
    'elastic_laces': ('Elastische Schnürsenkel', '', ''),
}

# Product name evidence must come from the current supplier name. The old
# German title is only a tie-breaker among independently attested queries.
NAMED = {
    'light': '轻便|轻盈|轻量',
    'running': '跑步鞋|跑鞋', 'casual': '休闲', 'hiking': '徒步|登山', 'mesh': '网面|网布|网眼',
    'breathable': '透气', 'canvas': '帆布', 'lined': '加绒|绒里|绒内衬',
}

# Only features useful for choosing a shoe belong in the title. Decorative
# seams, eyelets, toe shape etc. remain available for the highlight.
TITLE_FORMS = {
    'mesh': ('Mesh', 'Mesh-Obermaterial'), 'canvas': ('Canvas',),
    'slip': ('Ohne Schnürsenkel', 'Ohne Schnürung'),
    'elastic_laces': ('Elastische Schnürsenkel', 'Elastische Senkel'),
    'breathable': ('Atmungsaktiv',), 'light': ('Leicht',),
    'laces': ('Schnürung', 'Schnürsenkel'), 'zip': ('Reißverschluss',),
    'high': ('High-Top',), 'low': ('Low-Top',),
    'lift': ('Mit Erhöhung',), 'chunky': ('Dicke Sohle',), 'flat': ('Flache Sohle',),
    'tread': ('Profilsohle', 'Profilierte Sohle'),
    'perforations': ('Lochmuster',), 'elastic_inserts': ('Elastische Einsätze',),
    'padded': ('Gepolsterter Schaftrand',),
    'lined': ('Gefüttert',),
    'summer': ('Sommer',), 'autumn': ('Herbst',),
    'spring': ('Frühling',), 'winter': ('Winter',),
    'hiking': ('Wandern',), 'casual': ('Freizeit',),
}


# Dative forms for details attached to a single highlight noun. These
# consume the same evidence keys as the existing compact forms.
LONG_DETAILS = {
    'elastic_laces': 'elastischen Schnürsenkeln',
    'flat': 'einer flachen Sohle', 'tread': 'einer profilierten Laufsohle',
    'round': 'einer abgerundeten Schuhspitze', 'heel_loop': 'einer Zuglasche an der Ferse',
    'padded': 'einem gepolsterten Schaftrand', 'tongue': 'einer separaten Schuhzunge',
    'heel_panel': 'einer abgesetzten Fersenpartie', 'smooth': 'einer glatten Oberfläche',
    'textile': 'einer textilen Struktur', 'toe_cap': 'einer aufgesetzten Zehenkappe',
    'side_panels': 'seitlichen Einsätzen', 'stitching': 'sichtbaren Nähten',
    'grooves': 'seitlichen Rillen an der Sohle', 'eyelets': 'ringförmigen Ösen',
}


def single_group(spec, row):
    """Keep one attested head when all other shoe nouns are used or excluded."""
    if row['attrs']:
        return
    details = spec['extended_details']
    if spec.get('tier'):
        # When the title already covers all selling points, a single remaining
        # noun can carry three other observed details without repeating a claim.
        for attrs in combinations(details, 3):
            if slot_writer.claims(spec, attrs, row['head']) is None:
                continue
            a, b, c = (details[k] for k in attrs)
            text = f"{row['phrase']} mit {a} und {b} sowie {c}"
            if 110 <= len(text) <= 125:
                yield text, attrs, row
    if not row['phrase'].startswith('Herren '):
        return
    # Prefer functional features to decorative trim in a one-group highlight.
    compact = {
        'flat': 'flacher Sohle', 'tread': 'profilierter Laufsohle',
        'elastic_laces': 'elastischen Schnürsenkeln', 'padded': 'gepolstertem Schaftrand',
        'heel_loop': 'einer Zuglasche an der Ferse', 'toe_cap': 'aufgesetzter Zehenkappe',
        'round': 'abgerundeter Schuhspitze', 'tongue': 'separater Schuhzunge',
    }
    choices = [k for k in compact if k in details]
    for key in spec['selling_points']:
        for word in spec['modifiers'].get(key, ()):
            for size in (2, 3):
                for attrs in combinations(choices, size):
                    if slot_writer.claims(spec, (key, *attrs), row['head']) is None:
                        continue
                    forms = compact if size == 3 else details
                    a, b, *rest = [forms[k] for k in attrs]
                    text = f"{word} {row['phrase']} mit {a} und {b}"
                    if rest:
                        text += ' sowie ' + rest[0]
                    if 110 <= len(text) <= 125:
                        yield text, (key, *attrs), row


def point_locations(spec, leads, keys, groups=()):
    """Credit the specific fact, not another claim in its exclusion family."""
    locations = {}

    def record(head, attrs, label):
        for key in (*attrs, spec['implicit'].get(head)):
            if key in spec['selling_points']:
                locations.setdefault(key, label)

    for i, lead in enumerate(leads):
        record(lead['head'], lead['attrs'], '副长尾' if i else '主长尾')
    record(None, keys, '标题属性')
    for i, (_, head, _, attrs, _) in enumerate(groups, 1):
        record(head, attrs, f'亮点 {i}')
    return locations


def repeated_terms(first, second):
    # Compound head aliases alone miss the shared word in Outdoor Schuhe + Schuhe.
    return (set(normalized(first['phrase']).split()) &
            set(normalized(second['phrase']).split())) - {'herren'}


def tail_points(spec, hit):
    """Only count facts expressed by the exact query, never the suffix or highlight."""
    expressed = set(hit['attrs']) | {spec['implicit'].get(hit['head'])}
    return [NEEDS.get(k, k) for k in spec.get('selling_points', ())[:3] if k in expressed]


def precision_issue(spec, hit):
    if not tail_points(spec, hit):
        return '原词未命中本款前三卖点'
    broad = {'breathable', 'light', 'casual'} | de_season.MONTHS.keys()
    if hit['head'] == 'Schuhe' and set(hit['attrs']) <= broad:
        return 'Schuhe 只限定季节、轻便、透气或休闲，缺具体鞋型或结构'
    return ''


def distinct_points(spec, first, second):
    a, b = (_topics(tail_points(spec, q)) for q in (first, second))
    return bool(a - b and b - a)


STRATEGIES = {'strict': '精准双长尾', 'support': '互补双长尾', 'short': '四词以上主长尾＋三词副长尾', 'sample': '范本单长尾＋属性'}


def compatible_pair(spec, first, second):
    return (all(de_suggestions.verified(q) for q in (first, second))
            and matching_needs(spec, first, second))


def matching_needs(spec, first, second):
    """Structural fit only, for ranking lookups. This never authorizes a title."""
    # A real slip-on query may introduce an outdoor shoe only when the
    # following three-word query supplies the confirmed outdoor category.
    if first.get('secondary_only') and not (
            spec.get('tier') == 'short' and first['head'] == 'Schuhe' and 'slip' in first['attrs']
            and second['head'] in ('Wanderschuhe', 'Outdoorschuhe', 'Trekkingschuhe')):
        return False
    if first['phrase'].split()[-1].casefold() == second['phrase'].split()[0].casefold():
        return False
    if first['head'] == second['head'] or any(h['head'] not in spec['nouns'] for h in (first, second)):
        return False
    short = spec.get('tier') == 'short'
    if short:
        if (spec.get('type_conflict') or not precise_tail(first['phrase'])
                or not de_search.short_tail(second['phrase'])
                or de_search.parse_query(second['phrase'], slots=True) != (second['head'], second['attrs'])):
            return False
    elif not all(precise_tail(q['phrase']) for q in (first, second)):
        return False
    families = []
    for hit in (first, second):
        keys = slot_writer.claims(spec, hit['attrs'], hit['head'])
        if not keys:
            return False
        families.append(keys)
    if not families[0].isdisjoint(families[1]) or repeated_terms(first, second):
        return False
    if spec.get('tier') in ('support', 'short'):
        # One query may describe another verified shopping need outside the top three.
        # The suffix still cannot supply the only direct selling point.
        a, b = (_topics(query_profile(spec, q)['needs']) for q in (first, second))
        return bool(a - b and b - a and (tail_points(spec, first) or tail_points(spec, second)))
    return (not precision_issue(spec, first) and not precision_issue(spec, second)
            and distinct_points(spec, first, second))


def pair_diagnosis(spec):
    """Explain what survives each unordered pair check, counting two orders once."""
    queries = spec['queries']
    heads = sorted({q['head'] for q in queries})
    counts = dict(terms=len(queries), heads=heads, pairs=0, distinct_heads=0, short=0,
                  independent=0, matched=0, strict=0, support=0, repeated=[])
    if spec.get('type_conflict'):
        return dict(counts, reason='鞋型待核对，只允许中性单长尾')
    if not any(precise_tail(q['phrase']) for q in queries):
        return dict(counts, reason='缺少已核验的四词以上主长尾')
    if len(queries) < 2:
        return dict(counts, reason='可用原词不足两条')
    levels = [dict(spec, tier=tier) for tier in ('strict', 'support', 'short')]
    collisions = set()
    for a, b in combinations(queries, 2):
        if not any(precise_tail(q['phrase']) for q in (a, b)):
            continue
        counts['pairs'] += 1
        if a['head'] == b['head']:
            continue
        counts['distinct_heads'] += 1
        repeated = repeated_terms(a, b)
        if repeated:
            collisions.update(repeated)
            continue
        counts['independent'] += 1
        for check in levels:
            if any(compatible_pair(check, first, second)
                   for first, second in ((a, b), (b, a))):
                counts[check['tier']] += 1
                counts['matched'] += 1
                break
    counts['repeated'] = sorted(collisions)
    if not counts['distinct_heads']:
        reason = '全部原词都使用 ' + heads[0] + '，缺少另一鞋类词'
    elif not counts['independent']:
        reason = '不同鞋类的原词仍重复用词，涉及 ' + ' / '.join(counts['repeated'])
    elif not counts['matched']:
        reason = '没有同时满足主副位置、独立需求和核心卖点的组合'
    else:
        reason = '有独立的原词组合，仍须核对标题长度、亮点与跨款去重'
    return dict(counts, reason=reason)


def attempts(facts):
    """Retry only composition. Never change product facts, source queries or vision usage."""
    spec = facts['slots']
    yield facts
    if spec.get('tier') != 'strict':
        return
    # Keep the original tail(s) and their direct matches intact. A named
    # season may supply missing length even when outside the top three.
    extra = {k: v for k, v in spec['sample_forms'].items()
             if k in facts.get('named_evidence', {}) and k not in spec['title_forms']
             and k not in ('casual', 'low')}
    expanded = dict(spec, title_forms={k: v for k, v in spec['sample_forms'].items()
                                       if k in spec['title_forms'] or k in extra})
    for key, sources in spec.get('short_attributes', {}).items():
        if key in expanded['title_forms']:
            expanded['title_forms'][key] = tuple(dict.fromkeys(
                [*expanded['title_forms'][key], *sources]))
    if not spec.get('type_conflict'):
        retry = expanded['title_forms'] != spec['title_forms']
        if retry:
            yield dict(facts, slots=expanded)
        yield dict(facts, slots=dict(spec, tier='support'))
        if retry:
            yield dict(facts, slots=dict(expanded, tier='support'))
        if any(de_search.short_tail(q['phrase']) for q in spec['queries']):
            yield dict(facts, slots=dict(expanded, tier='short'))
    # The reference titles often use a single full opening followed by evidence.
    # Permit a wider range of confirmed details for this final pass.
    forms = {}
    for key, values in spec['sample_forms'].items():
        if key in NEEDS and key != 'casual' and (key != 'low' or spec.get('low_detail')):
            forms.setdefault(key, values)
    # Put additional structural features ahead of season/occasion. These
    # can complete a short single-query title but never qualify a query.
    for k, text in {'heel_loop': 'Fersenschlaufe', 'toe_cap': 'Zehenkappe',
                    'side_panels': 'Seitliche Einsätze', 'round': 'Runde Schuhspitze',
                    'textile': 'Textiloptik'}.items():
        if k in facts['features']:
            forms[k] = (text,)
    forms = dict(sorted(forms.items(), key=lambda p: p[0] in ENDINGS))
    yield dict(facts, slots=dict(spec, tier='sample', title_forms=forms))


def rejection_reason(spec, had_pair_title):
    if spec.get('type_conflict'):
        return '品名与识图鞋型不一致，无法组成双长尾，请核对鞋型'
    hits = [q for q in spec['queries'] if precise_tail(q['phrase']) and not precision_issue(spec, q)]
    points = '、'.join(NEEDS.get(k, k) for k in spec.get('selling_points', ())[:3])
    if not hits:
        return f"需补词，{sum(precise_tail(q['phrase']) for q in spec['queries'])} 条四词以上已核验原词都未通过精准度检查。本款卖点为{points}，两条原词须各自命中不同卖点，泛词 Schuhe 不能只配季节或宽泛属性"
    if len(hits) < 2:
        return f'需补词，只有「{hits[0]["phrase"]}」通过精准度检查。本款卖点为{points}，缺另一品类词且命中不同卖点的四词长尾'
    if len({q['head'] for q in hits}) == 1:
        covered = set().union(*(tail_points(spec, q) for q in hits))
        missing = '、'.join(NEEDS.get(k, k) for k in spec['selling_points'] if NEEDS.get(k, k) not in covered)
        return (f'需补词，{len(hits)} 条通过精准度检查的长尾都使用 {hits[0]["head"]}，缺另一品类词的四词长尾'
                + (f'。尚未覆盖的卖点为{missing}' if missing else ''))
    if not any(not first.get('secondary_only') and compatible_pair(spec, first, second)
               for a, b in combinations(hits, 2) for first, second in ((a, b), (b, a))):
        repeated = sorted({w for a, b in combinations(hits, 2) if a['head'] != b['head']
                           for w in repeated_terms(a, b)})
        return f'需补词，{len(hits)} 条候选无法独立配对，存在重复用词或卖点' + ('（' + ' / '.join(repeated) + '）' if repeated else '')
    if not had_pair_title:
        return '双长尾无法同时满足首要卖点和标题长度要求'
    return '双长尾未能同时通过亮点长度、证据和跨款去重检查'


ENDINGS = set(de_season.MONTHS) | {'hiking', 'casual'}


def sample_layout(reference, features):
    """A parent title can order verified slots, never supply missing facts."""
    sample = ' ' + ' '.join(reference.lower().split()) + ' '
    variants = {'chunky': 'Mit Dicker Sohle', 'casual': 'Casual'}
    forms, preferred, positions = {}, {}, {}
    for k, choices in TITLE_FORMS.items():
        if k not in features:
            continue
        forms[k] = choices
        for part in (*choices, *([variants[k]] if k in variants else [])):
            pos = sample.find(' ' + part.lower() + ' ')
            if pos >= 0:
                preferred[k] = part
                positions[k] = pos
                forms[k] = (part, *(v for v in choices if v != part))
                break
    # Preserve the sample's relative order within the body. Place a factual
    # usage or season last even when the sample's own ending is unsupported.
    order = sorted(forms, key=lambda k: (k in ENDINGS, k in ('hiking', 'casual'),
                                         positions.get(k, len(sample))))
    ending = next((v for k, v in preferred.items() if k in ENDINGS and
                   sample.endswith(' ' + v.lower() + ' ')), '')
    return {k: forms[k] for k in order}, dict(preferred=preferred, ending=ending)


def rank_needs(eligible, weights, buyer, queries, families, layout):
    """Score each supported fact once using its best complete query, never mix rows."""
    from math import log10
    points = (buyer or {}).get('points') or []
    scores = {}
    for k in eligible:
        # Up to 25 points from evidence and 10 from the AI's buyer judgement.
        ai = (10, 8, 6)[points.index(k)] if k in points else 0
        fit = round(min(weights[k], 100) / 4, 1) + ai
        reference = 10 if k in layout['preferred'] else 0
        best = dict(fit=fit, traffic=0, dropdown=0, precision=0, reference=reference,
                    total=fit + reference, term='')
        for q in queries:
            if k not in q['attrs'] and de_shoes.IMPLIED.get(q['head']) != k:
                continue
            history = q.get('traffic') or {}
            if history.get('expired'):
                history = {}
            current = q.get('aba_board') or {}
            rank = current.get('rank') or history.get('rank') or history.get('median_rank')
            volume = current.get('volume') or history.get('volume') or history.get('median_volume')
            if not rank and not volume:
                rank = (q.get('external') or {}).get('rank')
                volume = (q.get('external') or {}).get('volume')
            # Log scales keep exceptionally large volumes from dominating fit.
            strength = max(0, 1 - log10(max(1, rank)) / 7) if rank else 0
            demand = min(1, log10(1 + max(0, volume or 0)) / 4)
            traffic = round(15 * strength + 10 * demand, 1)
            dropdown = max(5, 16 - q['suggestion']['rank'])
            precision = (10 if precise_tail(q['phrase']) else 5) + 3 * (q['head'] != 'Schuhe') + 2 * q['head_first']
            sample = 10 if q['reference'] else reference
            total = round(fit + traffic + dropdown + precision + sample, 1)
            if total > best['total']:
                best = dict(fit=fit, traffic=traffic, dropdown=dropdown, precision=precision,
                            reference=sample, total=total, term=q['original'])
        scores[k] = best
    chosen, seen = [], set()
    for key in sorted(scores, key=lambda k: (-scores[k]['total'], -weights[k], k)):
        topics = _topics([NEEDS[key]]) | {families.get(key, key)}
        if seen.isdisjoint(topics):
            chosen.append(key)
            seen.update(topics)
            if len(chosen) == 3:
                break
    return chosen, scores


def sample_fit(spec, title, keys):
    sample = spec['sample_layout']
    ending = sample['ending']
    same = bool(ending and keys and keys[-1] in ENDINGS and title.endswith(' ' + ending))
    count = sum(' ' + part + ' ' in ' ' + title + ' ' for k, part in sample['preferred'].items() if k in keys)
    return int(same), count


# Related facts may be true together, but do not earn two independent
# purchase needs. In particular, mesh never proves breathability.
NEEDS = {
    'mesh': '网面', 'breathable': '透气', 'perforations': '透孔',
    'low': '低帮', 'high': '高帮', 'slip': '免系带', 'laces': '系带',
    'elastic_laces': '松紧系带', 'zip': '拉链', 'light': '轻便',
    'summer': '夏季', 'autumn': '秋季', 'hiking': '徒步', 'canvas': '帆布',
    'spring': '春季', 'winter': '冬季', 'running': '跑步', 'casual': '休闲',
    'flat': '平底', 'lift': '增高', 'chunky': '厚底', 'tread': '鞋底纹路',
    'elastic_inserts': '弹性拼接', 'warm': '保暖', 'lined': '内衬', 'padded': '鞋口衬垫',
    'heel_loop': '后跟拉环', 'toe_cap': '鞋头包边', 'side_panels': '侧面拼接',
    'round': '圆头', 'textile': '织物外观',
}


def _topics(needs):
    return {'通风' if need in ('网面', '透气', '透孔') else need for need in needs}


def query_profile(spec, lead):
    attrs = list(lead['attrs'])
    implied = spec['implicit'].get(lead['head'])
    if implied and implied not in attrs:
        attrs.append(implied)
    history = lead.get('traffic') or {}
    demand = bool(lead.get('aba_board') or (
        not history.get('expired') and history.get('positive_weeks')))
    return dict(needs=list(dict.fromkeys(NEEDS[k] for k in attrs if k in NEEDS)),
                strong=any(spec['weights'].get(k, 0) >= 70 for k in attrs),
                selling=[k for k in spec['selling_points'] if k in attrs],
                demand=demand)


def search_rank(spec, first, second, repeats):
    """Keep demand and batch allocation ahead of wording within a composition tier."""
    from .de_aba import priority
    from .de_traffic import pair_priority, sparse
    leads = [first, second] if second else [first]
    board = priority(first, second)
    seasonal = de_season.priority(first, second) if second else de_season.strength(first.get('season'))
    demand = sum(q['profile']['demand'] for q in leads)
    solid = sum(q['profile']['demand'] and not sparse(q) for q in leads)
    # Protect attribute fit and ABA. Among comparable choices prefer recorded
    # demand on both tails, avoiding repeated exposure to a sparse term.
    stable = sum(bool(q.get('aba_board')) or (
        (q.get('traffic') or {}).get('weeks') == 52 and not q['traffic'].get('expired')
        and q['traffic'].get('positive_weeks', 0) >= 3) for q in leads)
    repeat_risk = sum(q.get('prior_exact', 0) for q in leads if sparse(q))
    distribution = (stable, -repeat_risk, -sum(sparse(q) for q in leads))
    usage = (-sum(q.get('prior_intent', 0) for q in leads),
             -sum(q.get('prior_exact', 0) for q in leads))
    # Conditions for comparing openings are kept separate from tie-breaks.
    # Opening usage is not the same as using the phrase anywhere in a title.
    if not second:
        # In a single-tail fallback the completed title must carry the first
        # selling point, even when it is expressed by a separate source slot.
        quality = (board, bool(tail_points(spec, first)), distribution, bool(seasonal), solid, demand,
                   first['reference'], first['head_first'], first['head'] != 'Schuhe')
        return (quality, -repeats), (bool(tail_points(spec, first)), usage, seasonal, pair_priority(first, None), first['relevance'])

    a, b = first['profile'], second['profile']
    needs = _topics(a['needs'] + b['needs'])
    selling = _topics(tail_points(spec, first) + tail_points(spec, second))
    current = (board[0], (), board[2]) if seasonal else board
    shared = first.get('prior_partners', {}).get(second['phrase'], 0)
    quality = (current, len(selling), distribution, len(seasonal), solid, demand,
               not sparse(first) and a['demand'], first['head_first'] and first['head'] != 'Schuhe',
               bool(tail_points(spec, first)), board, -shared, usage[0])
    detail = (int(a['strong']) + int(b['strong']), -shared, usage[0], seasonal, usage[1],
              len(needs), pair_priority(first, second), first['relevance'], second['relevance'])
    return (quality, -repeats), detail


def detail_rank(spec, first, second, keys):
    """Reward a new fact once, with the actual top selling points first."""
    leads = [first, second] if second else [first]
    covered = _topics(n for q in leads for n in q['profile']['needs'])
    added = _topics(NEEDS[k] for k in keys) - covered
    selling = spec['selling_points']
    points = point_locations(spec, leads, keys)
    # Never let two words from the same need outscore two different needs.
    # Keep form-only additions below an actual selling point or reference detail.
    useful = [k for k in keys if k in TITLE_FORMS]
    return (tuple(int(k in points) for k in selling[:2]), len(points),
            sum(k in spec['sample_layout']['preferred'] for k in useful),
            len(useful) - len(keys), len(added), -len(keys))


def _complete(spec, hit, start, prefix):
    available = [k for k in spec['title_forms'] if spec['families'].get(k, k) not in start]
    for size in range(min(5, len(available)) + 1):
        for keys in combinations(available, size):
            extra = slot_writer.claims(spec, keys)
            if extra is None or not set(spec['required']) <= start | extra:
                continue
            if ('low' in keys and not spec.get('low_detail')) or ('laces' in keys and 'elastic_laces' in spec['title_forms']):
                continue
            if not de_season.MONTHS.keys().isdisjoint(keys) and ('hiking' in keys or 'casual' in keys):
                continue
            for parts in product(*(spec['title_forms'][k] for k in keys)):
                title = ' '.join([prefix, *parts])
                if 65 <= len(title) <= 75:
                    if spec.get('lead_first'):
                        words = [w for w in normalized(title).split() if w != 'herren']
                        if len(set(words)) != len(words):
                            continue
                    yield title, hit, keys, start | extra


def _alternate_openings(spec, hit, start):
    """Move a reused single query intact behind a sourced shoe noun and one fact."""
    if not hit.get('prior_exact') or hit.get('reference') or spec.get('type_conflict'):
        return
    for row in spec['keywords']:
        head = row['head']
        if (head == hit['head'] or not row.get('head_audience') or row['attrs']
                or len(row['phrase'].split()) != 2 or not row.get('sources')
                or repeated_terms(row, hit)):
            continue
        for attr in spec['selling_points']:
            claims = slot_writer.claims(spec, [attr], head)
            if not claims or claims & start or attr in ENDINGS:
                continue
            for part in spec['title_forms'].get(attr, ()):
                front = dict(text=row['phrase'] + ' ' + part, keyword=row['phrase'],
                             head=head, attr=attr, sources=row['sources'])
                prefix = front['text'] + ' ' + hit['phrase']
                if len(prefix) <= 75:
                    yield from _complete(spec, dict(hit, front=front), start | claims, prefix)


def secondary_core(spec, hit, start):
    """An unpaired workbook phrase in the sample tier cannot count as a second tail."""
    if spec.get('type_conflict'):
        return
    for row in spec['keywords']:
        h = row['head']
        if (h == hit['head'] or not row.get('head_audience') or not row.get('sources')
                or len(row['phrase'].split()) not in (2, 3) or repeated_terms(hit, row)
                or row['phrase'].split()[0].lower() == hit['phrase'].split()[-1].lower()):
            continue
        if hit.get('secondary_only') and h not in ('Wanderschuhe', 'Outdoorschuhe', 'Trekkingschuhe'):
            continue
        attrs = row['attrs']
        used = slot_writer.claims(spec, attrs, h)
        if used is None or used & start:
            continue
        prefix = hit['phrase'] + ' ' + row['phrase']
        if len(prefix) > 75:
            continue
        for title, lead, keys, taken in _complete(spec, dict(hit, complement=row), start | used, prefix):
            # No generic noun for length alone. The slot must carry a
            # different benefit, directly or through a verified attribute.
            if not used and not any(k in spec['selling_points'] for k in keys):
                continue
            yield title, lead, keys, taken


def keyword_titles(spec, hit, start):
    if not de_suggestions.verified(hit):
        return
    if spec.get('tier') == 'sample':
        if hit.get('secondary_only') and (hit['head'] == 'Sneaker' or 'slip' not in hit['attrs']):
            return
        if spec.get('neutral'):
            if hit['head'] != 'Schuhe' or not tail_points(spec, hit):
                return
        elif spec.get('type_conflict') and (hit['head'] != 'Schuhe' or set(hit['attrs']) != {'slip'}):
            return
        if hit['attrs']:
            yield from _complete(spec, hit, start, hit['phrase'])
            if spec.get('lead_first'):
                yield from secondary_core(spec, hit, start)
            else:
                yield from _alternate_openings(spec, hit, start)
        return
    if spec.get('type_conflict'):
        return
    comparison = spec.get('comparison')
    if comparison and hit['phrase'] != comparison['primary']:
        return
    for other in spec['queries']:
        if comparison and other['phrase'] != comparison['replacement']:
            continue
        if not compatible_pair(spec, hit, other):
            continue
        prefix = hit['phrase'] + ' ' + other['phrase']
        if len(prefix) > 75:
            continue
        occupied = start | slot_writer.claims(spec, other['attrs'], other['head'])
        for row in _complete(spec, dict(hit, secondary=other), occupied, prefix):
            if not comparison or set(comparison['retain']).issubset(row[2]):
                yield row


def title_forms(spec, hit, start):
    if spec.get('verified_keywords'):
        yield from keyword_titles(spec, hit, start)
        return
    # Reconstruct v0.10.61 drafts from their original snapshots for edit/export.
    available = [k for k in spec['title_forms'] if spec['families'].get(k, k) not in start]
    for size in range(1, min(5, len(available)) + 1):
        for keys in combinations(available, size):
            used = slot_writer.claims(spec, [*hit['attrs'], *keys], hit['head'])
            if used is None or not set(spec['required']) <= used:
                continue
            if 'summer' in keys and ('hiking' in keys or 'casual' in keys):
                continue
            if 'low' in keys and len(available) > 4:
                continue
            for parts in product(*(spec['title_forms'][k] for k in keys)):
                material, benefits, construction, scene = [], [], [], []
                for key, part in zip(keys, parts):
                    if key in ('summer', 'casual', 'hiking'):
                        scene.append(part)
                    elif key in ('breathable', 'light'):
                        benefits.append(part)
                    elif part.startswith('mit '):
                        construction.append(part[4:])
                    else:
                        material.append(part)
                if len(construction) > 2 or len(material) > 2:
                    continue
                suffix = material + (['Atmungsaktiv und leicht'] if len(benefits) == 2 else benefits)
                if construction:
                    suffix.append('mit ' + ' und '.join(construction))
                title = ' '.join([hit['phrase'], *suffix, *scene])
                if 65 <= len(title) <= 75:
                    yield title, hit, keys, used


def named_features(name, obs):
    blocked = set(obs.get('absent', ()))
    found = de_season.evidence(name, blocked)
    for key, pattern in NAMED.items():
        if key == 'running' and obs['category'] != 'sneaker':
            continue
        if key in blocked or (key == 'hiking' and obs['category'] != 'outdoor'):
            continue
        if re.search(r'(?:不|非|无|没有|并非|不是|仿|不含|不带)(?:' + pattern + ')', name):
            continue
        if match := re.search(pattern, name):
            found[key] = match.group()
    return found


LOW_SHOE_DETAILS = {'laces', 'slip', 'zip', 'mesh', 'flat', 'tread', 'chunky', 'lined', 'canvas'}


def prepare(product, rows, obs, *, config=None):
    name = product.get('name') or ''
    ref = product.get('search_reference') or ''
    no_laces = re.search('无鞋带|免系带|无系带|一脚蹬|一脚登', name)
    bands = bool(obs.get('fixed_bands', {}).get('accepted') and de_shoes.check_bands(product, obs))
    if bands:
        # Fixed bands support a pull-on opening, never a claim that the upper
        # has no cords. Preserve the first model's raw evidence in vision_tags.
        keep = set(obs['visible']) - {'laces', 'tongue', 'eyelets', 'elastic_inserts'}
        obs = dict(obs, visible=sorted(keep | {'slip'}))
    explicit_laces = re.search('系带|鞋带', name) and not no_laces
    # Conflicting evidence rules out both closure claims, including implied
    # shoe nouns. Filter before ranking so another supported fact can take over.
    ref_slip = re.search(r'\b(slip[ -]?on|ohne schnürsenkel|schnürsenkellos)\b', ref, re.I)
    closure_conflict = bool(('slip' in obs['visible'] and explicit_laces) or
                            ('laces' in obs['visible'] and (no_laces or (not explicit_laces and ref_slip))))
    if closure_conflict:
        disputed = {'slip', 'laces', 'elastic_inserts', 'tongue', 'eyelets'}
        obs = dict(obs, visible=[k for k in obs['visible'] if k not in disputed])
    elif 'slip' in obs['visible']:
        # The model can tag a continuous vamp as a separate tongue. Exclude
        # lace-specific details before ranking, including on cached observations.
        obs = dict(obs, visible=[k for k in obs['visible'] if k not in ('tongue', 'eyelets')])
    facts = de_shoes.facts_for(product, rows, obs, min_heads=2)
    extra_style = bool(obs.get('silhouette_review', {}).get('accepted') and 'Sneaker' in facts['core_heads'])
    if extra_style:
        facts['reviewed_sneaker'] = True
        facts['review_notes'].insert(0, '低帮运动鞋外形已独立复核，仅增加 Sneaker 长尾，不推断跑步等专项用途。')
    if bands:
        facts['review_notes'].insert(0, '品名明确一脚蹬，穿脱复核确认固定横带。只使用套脚描述，不承诺无鞋带。')
    if closure_conflict:
        facts['closure_warning'] = '鞋带识别与品名或同款范本冲突，已排除系带与免系带相关词，请核图。'
        facts['review_notes'].insert(0, facts['closure_warning'])
    conflict = obs['category'] != 'outdoor' and bool(re.search(r'登山鞋|徒步鞋|wanderschuh', name, re.I))
    neutral = obs['category'] == 'neutral'
    if neutral:
        conflict = True
        facts['review_notes'].insert(0, '鞋型未确认，只使用两组图共同确认的结构及供货品名明确的属性。')
    elif conflict:
        facts['review_notes'].insert(0, '需复核：品名指向登山或徒步鞋，识图未确认户外鞋型。请核对主图和品名。')
        for head in ('Sneaker', 'Sportschuhe', 'Turnschuhe'):
            if head in facts['core_heads']:
                facts['core_heads'].remove(head)
                facts['head_grades'][head].update(grade='C', reason='鞋型待核实，不使用运动款称呼')
    features = facts['features']
    # These are explicit words in the supplier's product name, never inferred
    # from appearance or harvested from a previous German title.
    named = named_features(name, obs)
    seasons = de_season.period(named)
    facts['season_window'] = dict(label=de_season.label(seasons),
                                  evidence=list(dict.fromkeys(named[k] for k in seasons)))
    if 'laces' in features and '松紧系带' in name and '非松紧系带' not in name:
        named['elastic_laces'] = '松紧系带'
    # A side view alone can make a flat shoe look raised. Omit disputed
    # sole claims instead of replacing one visual inference with another.
    thin = re.search('薄底|平底', name)
    if thin and '厚底' not in name and not re.search('(?:非|不|不是|并非)(?:平底|薄底)', name):
        if 'chunky' in features:
            features.pop('chunky')
            facts['attribute_grades'].pop('chunky', None)
            facts['review_notes'].append(f'品名为{thin.group()}，识图提示厚底，已排除有争议的鞋底厚度。')
        elif 'flat' in features and thin.group() == '平底':
            named['flat'] = '平底'
    if 'chunky' in features and '厚底' in name and not re.search('(?:非|不|无|并非|不是|没有)厚底', name):
        named['chunky'] = '厚底'
    # Height gain cannot be inferred from sole thickness alone.
    if ('chunky' in features and '增高' in name
            and not re.search(r'(?:非|不|无|没有|不含|不带|不是|并非|不支持)\s*增高|增高(?:鞋)?垫|平底|薄底', name)):
        named['lift'] = '增高'
    if ('winter' in seasons and 'lined' in named and '保暖' in name
            and 'warm' not in obs.get('absent', ())
            and not re.search(r'(?:不|非|无|没有|不含|并非|不是|不具备)\s*保暖', name)):
        named['warm'] = '保暖'
    for k in named:
        features.setdefault(k, WORDS[k][0])
    facts['named_evidence'] = named
    grades = facts['head_grades']
    # Permit the generic noun only inside a complete query backed by these facts.
    shoe_sets = [{k} for k in ('laces', 'chunky', 'lift', 'flat', 'tread', 'zip', 'elastic_laces') if k in features]
    if 'running' in named:
        shoe_sets.append({'running'})
    if 'hiking' in named:
        shoe_sets.append({'hiking'})
    if 'mesh' in features:
        shoe_sets.append({'mesh'})
        shoe_sets.extend([{'mesh', 'light'}, {'summer', 'breathable'}])
    if 'canvas' in named:
        shoe_sets.append({'canvas'})
    if 'light' in named:
        shoe_sets.extend({season, 'light'} for season in seasons)
    if {'breathable', 'light'} <= named.keys() and 'mesh' in features:
        shoe_sets.append({'breathable', 'light'})
    if 'slip' in features and not {'laces', 'elastic_laces', 'zip'} & features.keys():
        shoe_sets.append({'slip'})
        shoe_sets.extend({season, 'slip'} for season in seasons)
    if 'winter' in seasons:
        shoe_sets.extend({'winter', k} for k in ('lined', 'zip', 'warm') if k in features)
    if shoe_sets and 'Schuhe' in grades:
        grades['Schuhe'].update(grade='B', reason='仅用于有结构或适用条件依据的完整长尾')
        if 'Schuhe' not in facts['core_heads']:
            facts['core_heads'].append('Schuhe')
    if ('Trekkingschuhe' in grades and obs['category'] == 'outdoor'
            and 'hiking' in named and 'tread' in features):
        grades['Trekkingschuhe'].update(grade='A', reason='徒步或登山品名、户外鞋型及纹路底同时确认')
        facts['core_heads'].append('Trekkingschuhe')
    # Compound seasonal nouns are usable only inside an authorized long tail.
    # Never add an invented standalone word to the user's highlight bank.
    if not conflict:
        for head, season in de_search.SEASON_HEADS.items():
            if season in seasons and head not in facts['core_heads']:
                grades[head] = dict(grade='B', reason='仅限季节有品名依据的核验原词', phrase=head)
                facts['core_heads'].append(head)
    hits = de_search.anchors(rows, facts, ref, slots=True)
    weights = {k: v['score'] for k, v in facts['attribute_grades'].items()}
    weights.update({k: max(weights.get(k, 0), v) for k, v in {
        'lift': 100, 'canvas': 101, 'mesh': 95, 'breathable': 87, 'light': 81,
        'running': 70, 'summer': 74, 'casual': 56, 'hiking': 90, 'autumn': 68, 'elastic_laces': 93, 'chunky': 96,
        'flat': 80, 'spring': 68, 'winter': 68, 'lined': 92, 'warm': 88,
    }.items() if k in named})
    queries, keywords, pending = [], [], []
    uploaded = de_suggestions.uploaded(rows)
    for q in hits:
        h = q['head']
        if extra_style and h == 'Sneaker' and not precise_tail(q['phrase']):
            continue
        if bands and re.search(r'\bohne\b|schnürsenkellos', q['phrase'], re.I):
            continue
        if h in de_search.SEASON_HEADS and (not de_search.candidate(q['phrase']) or len(q['attrs']) < 2):
            continue
        # "Gepolstert" must refer to confirmed collar padding and an explicit
        # casual style. A padded collar does not imply a cushioned sole.
        if 'padded' in q['attrs'] and not {'casual', 'padded'} <= set(q['attrs']):
            continue
        if h == 'Schuhe' and set(q['attrs']) not in shoe_sets:
            continue
        if de_search.candidate(q['phrase']):
            if not precise_tail(q['phrase']):
                q['secondary_only'] = True
                if conflict:
                    continue
            if h == 'Halbschuhe' and (conflict or 'low' not in features
                                      or not set(q['attrs']).intersection(LOW_SHOE_DETAILS)):
                continue
            if obs['category'] == 'outdoor' and h not in ('Wanderschuhe', 'Outdoorschuhe', 'Trekkingschuhe'):
                if h != 'Schuhe' and h not in de_search.SEASON_HEADS and not (h == 'Sneaker' and extra_style):
                    continue
                q['secondary_only'] = True
            if {'luftig', 'luftige'} & set(normalized(q['phrase']).split()) and 'mesh' not in features:
                continue
            term = de_suggestions.key(q['original'])
            if not q['attrs']:
                continue
            if term in uploaded:
                q['sources'] = q['uploaded_sources'] = uploaded[term]
            elif product.get('allow_xiyou') and term in product.get('de_external', {}):
                q['external'] = product['de_external'][term]
                q['sources'] = [q['external']['source']]
            else:
                continue
            q['suggestion'] = product.get('de_suggestions', {}).get(term)
            if product.get('allow_xiyou') and term in product.get('de_competitors', {}):
                q['competitors'] = product['de_competitors'][term]
            if not de_suggestions.verified(q):
                pending.append(q['original'])
                continue
            board = product.get('de_aba', {}).get(term)
            if board and board['phrase'] == term:
                q['aba_board'] = board
            traffic = product.get('de_traffic', {}).get(term)
            if traffic and traffic['country'] == 'DE' and traffic['phrase'] == term:
                # Store only the relevant summary in the draft. The 52 weekly
                # samples stay in the local evidence store, once per query.
                q['traffic'] = {k: v for k, v in traffic.items() if k != 'weekly'}
                if seasons:
                    q['season'] = de_season.summarize(traffic, seasons)
            queries.append(q)
        elif h not in ('Schuhe', 'Trekkingschuhe') or (neutral and h == 'Schuhe' and not q['attrs']):
            if q.get('head_audience') or (neutral and h == 'Schuhe'):
                q['sources'] = [p['source'] for r in rows if r.get('phrase') == q['original']
                                for p in r.get('source_file_placements', ())
                                if p.get('source') and p['source'] != 'xiyou_system']
            keywords.append(q)
    # Credit a named fact once, just like one standalone bank match.
    # Only fully verified queries can supply this additional evidence.
    promoted = {}
    for q in queries:
        if q.get('aba_board'):
            for k in q['attrs']:
                if k in named and k in weights and k not in promoted:
                    promoted[k] = q['original']
                    weights[k] += 4
    facts['ranked_attributes'] = promoted
    # Preserve the evidence score of a confirmed low cut. Never promote an
    # ambiguous silhouette, or force a neutral style to use a sneaker term.
    if 'low' in weights and (conflict or 'high' in features):
        weights['low'] = 0
    if 'tread' in weights and obs['category'] != 'outdoor':
        weights['tread'] = min(weights['tread'], 60)
    families = {**de_shoes.FAMILY, 'warm': 'lined', 'lift': 'tread', 'canvas': 'mesh', 'casual': 'occasion', 'running': 'occasion', 'hiking': 'occasion',
                'elastic_laces': 'laces', 'autumn': 'summer', 'spring': 'summer', 'winter': 'summer'}
    selling, seen = [], set()
    for k in sorted(weights, key=lambda key: -weights[key]):
        score = weights[k]
        info = facts['attribute_grades'].setdefault(k, {'keywords': []})
        info.update(score=score, grade='S' if score >= 85 else 'A' if score >= 70 else 'B' if score >= 40 else 'C')
        if k in named:
            info['supplier'] = named[k]
        if k not in TITLE_FORMS or families.get(k, k) in seen or len(selling) == 3:
            continue
        if score >= 40:
            selling.append(k)
            seen.add(families.get(k, k))
    # Rank only factual needs. A repeat pass with the expanded bank must
    # never ask the model to change its answer to fit the new vocabulary.
    eligible = {}
    for k in sorted(weights, key=weights.get, reverse=True):
        if k not in TITLE_FORMS or k not in features or weights[k] < 40:
            continue
        eligible[k] = dict(need=NEEDS[k], source='品名' if k in named else '图片')
    buyer = product.get('buyer_order')
    if buyer is None and config:
        from .de_choice import buyer_order
        buyer = buyer_order(config, facts['category'], eligible)
    if buyer:
        facts['buyer_order'] = buyer
        if buyer.get('warning'):
            facts['review_notes'].append(buyer['warning'])
    sample_forms, layout = sample_layout(ref or '', features)
    ranked, scores = rank_needs(eligible, weights, buyer, queries, families, layout)
    facts['need_scores'] = scores
    selling = ranked or selling
    facts['selling_points'] = selling
    required = [families.get(k, k) for k in selling[:1]]
    for q in queries:
        h = q['head']
        fit = sum(3 - i for i, k in enumerate(selling) if k in q['attrs'])
        q['relevance'] = (int(q['head_first']), int(q['head_audience']),
                          int(h != 'Schuhe'), int(q['reference']), fit, int(grades[h]['grade'] == 'S'),
                          int(bool(q['position'])), len(q['phrase'].split()))
        for k in q['attrs']:
            info = facts['attribute_grades'][k]
            if len(info['keywords']) < 3:
                info['keywords'].append(dict(phrase=q['original'], sources=q['sources'][:3]))
    if not any(precise_tail(q['phrase']) and (not q.get('secondary_only') or
               (q['head'] != 'Sneaker' and 'slip' in q['attrs'])) for q in queries):
        facts['missing_main'] = ('需查验 Amazon.de 下拉原词 ' + ' / '.join(pending[:6]) if pending
                                 else '缺少与商品证据匹配、已核验的四词以上主长尾')
    facts['pending_suggestions'] = pending
    facts['search_anchors'] = queries
    if bands:
        sample_forms['slip'] = ('Zum Reinschlüpfen',)
        layout['preferred'].pop('slip', None)
    # Only specific, supported product details may complete a new title.
    # Older drafts keep their own stored forms for edit/export checks.
    forms = {k: v for k, v in sample_forms.items() if k in NEEDS and
             (k in selling or weights.get(k, 0) >= 70)}
    facts['slots'] = dict(
        allow_xiyou=bool(product.get('allow_xiyou')),
        low_detail='low' in selling and not conflict and 'high' not in features,
        nouns={h: h for h in facts['core_heads']}, implicit=de_shoes.IMPLIED,
        families=families, locale='DE', verified_keywords=True, dual_first=True, joint_highlight=True, type_conflict=conflict, neutral=neutral,
        extended_details={k: v for k, v in LONG_DETAILS.items() if k in features},
        title_forms=forms, sample_layout=layout, sample_forms=sample_forms, tier='strict', single_group_details=True,
        qualifiers={'Schnürschuhe': 'elastic_laces'} if 'elastic_laces' in features else {},
        details={k: WORDS[k][0] for k in features if k in WORDS},
        modifiers={k: [v[1]] for k, v in WORDS.items() if k in features and v[1]},
        postfix={k: 'mit ' + v[2][0].lower() + v[2][1:] if ' ' in v[2] and k != 'heel_loop'
                 else 'mit ' + v[2].replace(' An Der ', ' an der ')
                 for k, v in WORDS.items() if k in features and v[2]},
        queries=queries, keywords=keywords, weights=weights, required=required, lead_first=True,
        title_only=['Schuhe', 'Trekkingschuhe', *de_search.SEASON_HEADS],
        check_shared_words=True, selling_points=selling)
    # Keep the same evidence gate as the query parser. Never harvest a
    # modifier from other titles or from an unrelated long-tail keyword.
    if 'breathable' in named and 'mesh' in features:
        sources = sorted({p['source'] for row in rows
                          if row.get('kind') == 'attribute' and not row.get('matched_alias')
                          and normalized(row['phrase']) == 'luftig'
                          for p in row.get('source_file_placements', ())
                          if p.get('role') == 'attribute' and p.get('source')
                          and p['source'] != 'xiyou_system'})
        if sources:
            facts['slots']['short_attributes'] = {'breathable': {'Luftig': sources}}
    if 'hiking' in named:
        # A verified hiking noun already expresses the activity, including
        # inside a short supplementary slot. Do not append Wandern again.
        facts['slots']['implicit'] = dict(de_shoes.IMPLIED, Wanderschuhe='hiking', Trekkingschuhe='hiking')
    if extra_style:
        facts['slots']['title_only'].append('Sneaker')
    if bands:
        facts['features']['slip'] = 'Schlupfeinstieg'
        facts['slots']['details']['slip'] = 'Zum Reinschlüpfen'
        facts['slots']['modifiers'].pop('slip', None)
    for query in queries:
        query['profile'] = query_profile(facts['slots'], query)
    return facts


def compose(product, rows, obs, meta, reserved, highlights, backend='deepseek'):
    facts = prepare(product, rows, obs)
    return slot_writer.compose(product, rows, obs, meta, reserved, highlights, backend, facts)
