"""Allocate verified German shoe queries after the parallel vision requests."""
from collections import Counter
from dataclasses import dataclass

from . import de_shoes, de_slots, de_suggestions, slot_writer
from .keywords import normalized
from .llm import AIError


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
        if len(leads) != 2 or not all(de_suggestions.verified(q) and q.get('head')
                                      and q.get('attrs') for q in leads):
            continue
        opening = ' '.join(q['phrase'] for q in leads)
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
        if not pairs:
            raise AIError('未出稿，德国男鞋必须有两条独立长尾。' + de_slots.rejection_reason(spec, False))
        return cls(facts, obs, meta, len(rows), len(pairs))

    def compose(self, drafts, sku, reserved, highlights, backend):
        record_usage(self.facts, drafts, sku, reserved[0])
        rep = slot_writer.compose_prepared(de_shoes.CATEGORY, self.bank_count, self.obs,
                                           self.meta, reserved, highlights, backend, self.facts)
        rep['assigned']['selected_composition']['intent_pair_count'] = self.pair_count
        return rep
