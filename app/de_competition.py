"""Compare verified German secondary queries on the same product and opening."""
from . import de_search, de_season, de_slots, de_suggestions, de_traffic

# A season, a general comfort adjective or a common low cut alone cannot
# displace a longer query. Compound nouns may express a specific use.
DETAILS = {'mesh', 'canvas', 'laces', 'elastic_laces', 'zip', 'slip', 'lined',
           'chunky', 'flat', 'tread', 'lift', 'high', 'hiking', 'running'}
PURPOSE = {'Wanderschuhe', 'Trekkingschuhe', 'Laufschuhe'}


def compare(incumbent, challenger, reports):
    """Only credit observed volumes. A missing week is not a zero."""
    if not de_search.short_tail(challenger['phrase']):
        return None
    if incumbent['head'] not in ('Schuhe', challenger['head']):
        return None
    if incumbent.get('aba_board'):
        current = challenger.get('aba_board') or {}
        if not current.get('rank') or current['rank'] >= incumbent['aba_board']['rank']:
            return None
    if de_season.strength(incumbent.get('season')) > de_season.strength(challenger.get('season')):
        return None

    series = []
    for query in (incumbent, challenger):
        term = de_suggestions.key(query['phrase'])
        record = reports.get(term) or {}
        if (record.get('expired', True) or record.get('source') != de_traffic.TOOL
                or record.get('phrase') != term or record.get('country') != 'DE'
                or record.get('weeks') != 52):
            return None
        series.append({end: volume for end, volume, _ in record['weekly']})
    dates = sorted(series[0].keys() & series[1].keys())
    if len(dates) < 48:
        return None
    stats = []
    for values in series:
        known = [values[day] for day in dates if values[day] is not None]
        stats.append(dict(observed=len(known), positive=sum(v > 0 for v in known), total=sum(known)))
    old, new = stats
    if (not old['observed'] or new['positive'] < 3 or new['positive'] <= old['positive']
            or new['total'] <= old['total']):
        return None
    return dict(start=dates[0], end=dates[-1], weeks=len(dates), before=old, after=new)


def replacements(spec, options, has_highlight, reports):
    """Challenge the best viable long pair before the single paid AI vote."""
    if not reports or spec['tier'] not in ('strict', 'support'):
        return
    base = next((row for row in options if has_highlight(row[2], row[4])), None)
    if not base:
        return
    _, title, first, keys, _ = base
    second = first['secondary']
    # Preserve the old secondary's explicit and implied facts, plus every
    # top benefit already present in the old title's attribute slots.
    required = set(second['attrs']) | set(keys).intersection(spec['selling_points'])
    if implied := spec['implicit'].get(second['head']):
        required.add(implied)
    candidates = []
    short = dict(spec, tier='short')
    for q in spec['queries']:
        if not de_search.short_tail(q['phrase']):
            continue
        attributes = set(q['attrs']) | {spec['implicit'].get(q['head'])}
        if not DETAILS.intersection(attributes) and q['head'] not in PURPOSE:
            continue
        if not de_slots.compatible_pair(short, first, q):
            continue
        if spec['tier'] == 'strict' and (de_slots.precision_issue(short, q)
                                         or not de_slots.distinct_points(short, first, q)):
            # An equally verified structural feature can stand in for the
            # same purchase need (e.g. mesh for ventilation).
            topics = de_slots._topics(de_slots.NEEDS[k] for k in spec['selling_points'])
            uncovered = topics - de_slots._topics(first['profile']['needs'])
            if uncovered.isdisjoint(de_slots._topics(q['profile']['needs'])):
                # A scarce secondary may move into a factual title slot.
                # The replacement still needs a distinct, specific use and
                # all lost details must fit in the title, never just the highlight.
                if (not de_traffic.sparse(second) or not q['profile']['demand']
                        or de_slots.precision_issue(short, first)):
                    continue
        retain = sorted(required - attributes)
        if not set(retain) <= spec['title_forms'].keys():
            continue
        evidence = compare(second, q, reports)
        if not evidence:
            continue
        evidence.update(primary=first['phrase'], previous=second['phrase'], previous_title=title,
                        previous_tier=spec['tier'], replacement=q['phrase'], retain=retain)
        evidence['prior_uses'] = q.get('prior_exact', 0)
        candidates.append(evidence)
    for evidence in sorted(candidates, key=lambda x: (
            x['after']['positive'], x['after']['total'], -x['prior_uses']), reverse=True):
        # A retained sole claim may be spelled out as a German attribute.
        # Keep both original queries verbatim. Never count this as a new query.
        forms = dict(short['title_forms'])
        if 'chunky' in evidence['retain']:
            forms['chunky'] = tuple(dict.fromkeys((*forms['chunky'], 'Mit Dicker Sohle',
                                                    'Mit Dicker Schuhsohle')))
        yield dict(short, comparison=evidence, title_forms=forms)
