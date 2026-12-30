"""Allocate verified German shoe queries after the parallel vision requests."""
from collections import Counter
from dataclasses import dataclass

from . import de_choice, de_shoes, de_slots, de_suggestions, slot_writer
from .keywords import normalized


def batch_summary(drafts, total):
    """Count exact query use separately from the displayed opening."""
    modes, terms, openings = Counter(), Counter(), Counter()
    single_choice = 0
    inspected = eligible_pairs = used_pairs = 0
    for draft in drafts:
        data = (draft or {}).get('assigned') or {}
        modes[data.get('composition_tier', 'previous')] += 1
        anchors = (data.get('fact_evidence') or {}).get('search_anchors') or []
        single_choice += len(anchors) == 1 and not data.get('reference_only')
        leads = data.get('search_queries', ())
        info = (data.get('fact_evidence') or {}).get('pair_diagnosis')
        if info and data.get('composition_tier') in ('strict', 'support', 'short', 'sample'):
            inspected += 1
            eligible_pairs += bool(info['matched'])
            used_pairs += len(leads) == 2
        terms.update(q['phrase'] for q in leads)
        if leads and not (data.get('selected_composition') or {}).get('opening'):
            openings[leads[0]['phrase']] += 1
    lines = [f"德国男鞋共 {total} 款 · 精准双长尾 {modes['strict']} · 互补双长尾 {modes['support']} · "
             f"三词副长尾 {modes['short']} · 范本单长尾 {modes['sample']} · 商品事实稿 {modes['facts']} · 待核词参考稿 {modes['reference']} · 其他已确认稿 {modes['previous']} · 未完成 {total - sum(modes.values())}",
             f"出稿中仅一条合格候选的有 {single_choice} 款。实际采用原词共 {len(terms)} 条。"]
    if inspected:
        lines.append(f"已核对的 {inspected} 款核验长尾稿中，{eligible_pairs} 款有独立词对，"
                     f"{used_pairs} 款采用双长尾。另有 {inspected - eligible_pairs} 款在核验词中找不到独立词对。")
    if terms:
        word, count = terms.most_common(1)[0]
        lines.append(f"使用最多的原词「{word}」共 {count} 款，其中 {openings[word]} 款以该原词开头。")
    return ' '.join(lines)


def intent(query):
    # The parser already resolves noun aliases and adjective inflections.
    # Preserve distinct benefits, but ignore permutations of the same query.
    return query['head'], tuple(sorted(query['attrs']))


def record_usage(facts, drafts, sku, prior_titles):
    exact, related, pairs = Counter(), Counter(), Counter()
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
        if len(leads) == 2:
            pairs[frozenset(map(intent, leads))] += 1
        for q in leads:
            exact[de_suggestions.key(q['phrase'])] += 1
            related[intent(q)] += 1
    queries = facts['slots']['queries']
    for q in queries:
        q['prior_partners'] = {other['phrase']: n for other in queries
                               if (n := pairs[frozenset((intent(q), intent(other)))])}
        q['prior_exact'] = exact[de_suggestions.key(q['phrase'])]
        q['prior_intent'] = related[intent(q)]


@dataclass
class Plan:
    facts: dict
    obs: dict
    meta: dict
    bank_count: int
    pair_count: int
    group: dict
    reports: dict = None
    sources: dict = None

    def allocation_order(self):
        # Give scarce pairs their first choice before singles consume them.
        if self.pair_count:
            return 0, self.pair_count
        if not self.facts.get('missing_main') and not self.facts['slots'].get('type_conflict'):
            support = dict(self.facts['slots'], tier='support')
            pairs = {frozenset((intent(hit), intent(hit['secondary'])))
                     for _, hit, _, _ in slot_writer.titles(support)}
            if pairs:
                return 1, len(pairs)
            if self.facts['pair_diagnosis'].get('short'):
                return 2, self.facts['pair_diagnosis']['short']
        return 3, len(self.facts['search_anchors'])

    @classmethod
    def prepare(cls, group, rows, obs, meta, review=None, config=None):
        facts = de_slots.prepare(group, rows, obs, config=config)
        check = meta.get('shoe_review')
        if check:
            second = check.get('second', {})
            label = {'outdoor': '户外鞋', 'sneaker': '运动鞋', 'casual': '休闲鞋', 'boot': '靴款',
                     'neutral': '仅共同结构', 'other': '其他'}
            decision = label[obs['category']] if check['accepted'] else '未采纳，保留原判断'
            facts['review_notes'].insert(0, f"换图复核　{check['reason']}，首组为{label[check['first']['category']]}，"
                                         f"第二组为{label.get(second.get('category'), check.get('error', '图片不足'))}，结果为{decision}。")
        if review is not None:
            review(facts)
        spec = facts['slots']
        facts['pair_diagnosis'] = de_slots.pair_diagnosis(spec)
        # Count actual title options, not the number of tail permutations,
        # suffix spellings, colours, sizes or images of this parent.
        pairs = {frozenset((intent(hit), intent(hit['secondary'])))
                 for _, hit, _, _ in slot_writer.titles(spec)}
        # Keep only the series usable by this SKU until allocation finishes.
        available = group.get('de_traffic') or {}
        reports = {term: available[term] for q in spec['queries']
                   if (term := de_suggestions.key(q['original'])) in available}
        return cls(facts, obs, meta, len(rows), len(pairs),
                   dict(name=group.get('name', ''), search_reference=group.get('search_reference', ''),
                        buyer_order=facts.get('buyer_order', {}), allow_xiyou=group.get('allow_xiyou')),
                   reports, de_shoes.source_heads(rows))

    def compose(self, drafts, sku, reserved, highlights, backend, config=None):
        def vote(tier, candidates):
            return de_choice.choose(config, self.group, self.facts, tier, candidates)

        record_usage(self.facts, drafts, sku, reserved[0])
        def complete(reason):
            from .de_footwear import FactPlan
            from .llm import AIError, AIBalanceError
            plan = FactPlan(self.group, self.obs, self.meta, self.sources or {}, reason,
                            dict(buyer_order=self.facts.get('buyer_order')))
            try:
                rep = plan.compose(drafts, sku, reserved, highlights, backend, config)
            except AIBalanceError:
                raise
            except AIError:
                return self.reference(reason, backend, vote)
            self.facts = plan.facts
            return rep

        if self.obs.get('boot_disputed'):
            return complete('两组图对鞋型判断不一致，只采用共同结构')
        if self.facts.get('missing_main'):
            return complete(self.facts['missing_main'])
        try:
            rep = slot_writer.compose_prepared(de_shoes.CATEGORY, self.bank_count, self.obs,
                                               self.meta, reserved, highlights, backend, self.facts, vote=vote, reports=self.reports)
        except slot_writer.NoCombination as exc:
            return complete(str(exc))
        if self.facts.get('ai_choice'):
            rep['assigned']['fact_evidence']['ai_choice'] = self.facts['ai_choice']
        picks = self.facts.get('ai_choice', {}).get('titles', [])
        if picks:
            self.facts['ai_choice']['selected'] = (picks.index(rep['result']['title']) + 1
                                                    if rep['result']['title'] in picks else 0)
        rep['assigned']['selected_composition']['intent_pair_count'] = self.pair_count
        return rep

    def reference(self, reason, backend, vote):
        from .llm import AIError
        options = de_choice.reference_options(self.facts)
        if not options:
            raise AIError(reason)
        vote('reference', options)
        picks = self.facts.get('ai_choice', {}).get('titles', [])
        option = next((c for c in options if picks and c['title'] == picks[0]), options[0])
        query = next((q for q in self.facts['slots']['queries'] if q['phrase'] == option['core']), None)
        assigned = dict(writer_rule_version=slot_writer.REVISION, selected_keyword_category=de_shoes.CATEGORY,
                        backend=backend, vision_tags=self.obs, fact_evidence=self.facts, reference_only=True,
                        composition_tier='reference', strategy='待核词参考稿', fallback_reason=reason,
                        allow_xiyou=self.facts['slots'].get('allow_xiyou', False),
                        reference_query=query, source_notes=[dict(phrase=option['core'], sources=option['sources'],
                            operation='参考原词' if query else '参考核心词')],
                        search_queries=[], needs_human_review=True, **self.meta)
        return dict(result=dict(title=option['title'], highlight='', issues=[reason]), assigned=assigned)
