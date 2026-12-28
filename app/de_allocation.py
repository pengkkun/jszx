"""Allocate verified German shoe queries after the parallel vision requests."""
from collections import Counter
from dataclasses import dataclass

from . import de_shoes, de_slots, de_suggestions, slot_writer
from .keywords import normalized


def batch_summary(drafts, total):
    """Count exact query use separately from the displayed opening."""
    modes, terms = Counter(), Counter()
    single_choice = 0
    for draft in drafts:
        data = (draft or {}).get('assigned') or {}
        modes[data.get('composition_tier', 'previous')] += 1
        anchors = (data.get('fact_evidence') or {}).get('search_anchors') or []
        single_choice += len(anchors) == 1
        terms.update(q['phrase'] for q in data.get('search_queries', ()))
    lines = [f"德国男鞋共 {total} 款 · 精准双长尾 {modes['strict']} · 互补双长尾 {modes['support']} · "
             f"范本单长尾 {modes['sample']} · 其他已确认稿 {modes['previous']} · 未完成 {total - sum(modes.values())}",
             f"出稿中仅一条合格候选的有 {single_choice} 款。实际采用原词共 {len(terms)} 条。"]
    if terms:
        word, count = terms.most_common(1)[0]
        lines.append(f"使用最多的原词「{word}」共 {count} 款，包含原词出现在标题中段的款式。")
    return ' '.join(lines)


def intent(query):
    # The parser already resolves noun aliases and adjective inflections.
    # Preserve distinct benefits, but ignore permutations of the same query.
    return query['head'], tuple(sorted(query['attrs']))


def record_usage(facts, drafts, sku, prior_titles):
    exact, related = Counter(), Counter()
    for draft in drafts:
        data = draft.get('assigned') or {}
        if (draft['sku'] == sku or data.get('selected_keyword_category') != de_shoes.CATEGORY
                or normalized(draft['title']) not in prior_titles):
            continue
        leads = data.get('search_queries') or []
        if len(leads) != (1 if data.get('composition_tier') == 'sample' else 2) or not all(de_suggestions.verified(q) and q.get('head')
                                      and q.get('attrs') for q in leads):
            continue
        opening = ' '.join(q['phrase'] for q in leads)
        front = (data.get('selected_composition') or {}).get('opening')
        if front:
            opening = front['text'] + ' ' + opening
        if not (de_suggestions.key(draft['title']) + ' ').startswith(de_suggestions.key(opening) + ' '):
            continue
        for q in leads:
            exact[de_suggestions.key(q['phrase'])] += 1
            related[intent(q)] += 1
    for q in facts['slots']['queries']:
        q['prior_exact'] = exact[de_suggestions.key(q['phrase'])]
        q['prior_intent'] = related[intent(q)]


@dataclass
class Plan:
    facts: dict
    obs: dict
    meta: dict
    bank_count: int
    pair_count: int

    @classmethod
    def prepare(cls, group, rows, obs, meta, review=None):
        facts = de_slots.prepare(group, rows, obs)
        if review is not None:
            review(facts)
        spec = facts['slots']
        # Count actual title options, not the number of tail permutations,
        # suffix spellings, colours, sizes or images of this parent.
        pairs = {frozenset((intent(hit), intent(hit['secondary'])))
                 for _, hit, _, _ in slot_writer.titles(spec)}
        return cls(facts, obs, meta, len(rows), len(pairs))

    def compose(self, drafts, sku, reserved, highlights, backend):
        record_usage(self.facts, drafts, sku, reserved[0])
        rep = slot_writer.compose_prepared(de_shoes.CATEGORY, self.bank_count, self.obs,
                                           self.meta, reserved, highlights, backend, self.facts)
        rep['assigned']['selected_composition']['intent_pair_count'] = self.pair_count
        return rep
