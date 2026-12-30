"""Local whole-pair ranking. Hard eligibility and coverage precede quality points."""

from dataclasses import dataclass

from . import pair_contract
from .keywords import normalized

CAPS = {'facts': 25, 'search': 25, 'distinctive': 20, 'natural': 15, 'novelty': 10, 'length': 5}
LABELS = {
    'facts': '商品依据与覆盖',
    'search': '词库匹配',
    'distinctive': '核心卖点',
    'natural': '自然度',
    'novelty': '跨款差异',
    'length': '长度',
}


def _spans(words):
    return zip(words, words[1:], words[2:], words[3:])


class History:
    """Index the other parents once, without saving any other SKU's text in this draft."""

    def __init__(self, titles, highlights):
        self.title_edges = set()
        self.starts = set()
        self.ends = set()
        self.spans = set()
        for title in titles:
            words = normalized(title).removeprefix('women s ').split()
            self.title_edges.update((tuple(words[:5]), tuple(words[-5:])))
        for highlight in highlights:
            words = normalized(highlight).split()
            self.starts.add(tuple(words[:3]))
            self.ends.add(tuple(words[-4:]))
            self.spans.update(_spans(words))

    def title_penalty(self, title):
        words = normalized(title).removeprefix('women s ').split()
        return 2 * (tuple(words[:5]) in self.title_edges) + 2 * (tuple(words[-5:]) in self.title_edges)

    def highlight_penalty(self, text):
        if not self.starts:
            return 0
        words = normalized(text).split()
        overlap = sum(chunk in self.spans for chunk in _spans(words))
        return 4 * (tuple(words[:3]) in self.starts) + (tuple(words[-4:]) in self.ends) + 2 * overlap


LINKS = (
    ' mit ',
    ' zum ',
    ' in mesh-optik',
    ' with ',
    ' featuring ',
    ' cut ',
    ' finished ',
    ' has ',
    ' combining ',
    ' features ',
    ' that ',
    ' in a ',
    ' pairing ',
)


def bare_group(part):
    return not any(link in part for link in LINKS)


def _flow(text):
    """Return the naturalness deduction and the structural warnings separately."""
    body = text.casefold()
    penalty = 0
    issues = []
    last_bare = False
    for part in body.split(', '):
        bare = bare_group(part)
        if bare and last_bare:
            penalty += 3
            if not issues:
                issues.append('连续短名词组')
        last_bare = bare
    for sentence in body.split('. '):
        for link in (' with ', ' featuring ', ' for ', ' and '):
            penalty += (4 if link == ' featuring ' else 2) * max(0, sentence.count(link) - 1)
    if body.count(' with ') >= 3 or body.count(' finished with ') > 1 or body.count(' mit ') >= 3:
        issues.append('重复使用相同连接结构')
    for word in (' design', ' style', ' finish'):
        if body.count(word) > 1:
            words = body.replace(',', ' ').split()
            penalty += 3 * max(0, words.count(word.strip()) - 1)
    penalty += body.count(' pairing ')
    penalty += 2 * int('footless base layers' in body)
    penalty += 3 * int(
        any(
            x in body
            for x in ('footless bottoms', 'footless thermals', 'footed thermals', 'cropped tights')
        )
    )
    if ' for layering' in body and 'base layers' in body:
        penalty += 2
        issues.append('重复强调叠穿')
    penalty += int('plain finish' in body) + int('plain base layers' in body)
    if 'everyday wear' in body and 'layering' in body:
        penalty += 2
        issues.append('叠加泛用场景')
    return penalty, issues


def flow_penalty(text):
    return _flow(text)[0]


@dataclass
class Choice:
    rank: tuple
    title: str
    highlight: str
    scores: dict
    payload: tuple
    issues: list

    def summary(self):
        return {
            'title': self.title,
            'highlight': self.highlight,
            'score': sum(self.scores.values()),
            'breakdown': self.scores,
            'distinct_heads': self.rank[0],
            'priority': list(self.rank[:5]),
            'flow_issues': self.issues,
            'highlight_reuse': -self.rank[8],
        }


class Selection:
    """Keep the best three distinct passing pairs, including a reproducible comparison."""

    def __init__(self, facts, obs, revision, titles, highlights):
        self.history = History(titles, highlights)
        self.context = {'writer_rule_version': revision, 'fact_evidence': facts, 'vision_tags': obs}
        self.confidence = 15 if obs['confidence'] == 'high' else 10
        self.total_heads = sum(v['grade'] != 'C' for v in facts['head_grades'].values())
        self.choices = []
        self.count = 0
        self._variants = {}
        self._pending_title = None

    def competitive(self, bound):
        # The first four tuple elements are coverage, direct-source preference,
        # A-grade second title noun and A-grade coverage. Both writers supply
        # an optional score ceiling before the highlight is known.
        if len(bound) == 5:
            bound = (*bound[:4], 1, bound[4])
        return len(self.choices) < 3 or bound >= self.choices[-1].rank[: len(bound)]

    def offer(self, priority, title, text, base, tie, payload):
        self.count += 1
        if not self.competitive(priority):
            return
        scores = dict(base)
        scores['facts'] = self.confidence + 10 * priority[0] // self.total_heads
        slots = self.context['fact_evidence'].get('slots')
        penalty, issues = _flow(text) if not slots or 'descriptions' in slots else (0, [])
        scores['natural'] -= penalty
        reuse = self.history.highlight_penalty(text)
        scores['novelty'] -= reuse
        scores['length'] = (3 if 67 <= len(title) <= 73 else 2) + (2 if len(text) <= 120 else 0)
        scores = {k: max(0, min(cap, scores[k])) for k, cap in CAPS.items()}
        distance = abs(len(title) - 70) + abs(len(text) - 115)
        rank = (
            *priority,
            int(not issues),
            sum(scores.values()),
            scores['natural'],
            scores['novelty'],
            -reuse,
            -distance,
            tie,
            title,
            text,
        )
        # Retain a small set of alternate phrasings for shortlisted titles.
        # Only validated title winners participate in pruning and selection.
        current = next((c for c in self.choices if c.title == title), None)
        contender = self.competitive(rank) and (not current or rank > current.rank)
        # Writers enumerate highlights by title. A useful alternative can
        # precede the highlight that first puts this title in the top three.
        # Buffer at most one such title, within four points of the cut-off.
        if self._pending_title is not None and title != self._pending_title:
            self._variants.pop(self._pending_title, None)
            self._pending_title = None
        choice = Choice(rank, title, text, scores, payload, issues)
        if contender:
            if pair_contract.errors(title, [text], self.context, candidate=True):
                return
            self._pending_title = None
            if current:
                self.choices.remove(current)
            self.choices.append(choice)
            self.choices.sort(key=lambda c: c.rank, reverse=True)
            if len(self.choices) > 3:
                self._variants.pop(self.choices.pop().title, None)
        elif not self._comparable(choice, current or self.choices[-1]):
            return
        elif not current:
            self._pending_title = title
        variants = self._variants.setdefault(title, {})
        if len(variants) >= 3 and rank <= min(c.rank for c in variants.values()):
            return
        key = normalized(text)
        if key not in variants or variants[key].rank < rank:
            variants[key] = choice
            if len(variants) > 3:
                del variants[min(variants, key=lambda k: variants[k].rank)]

    @staticmethod
    def _comparable(candidate, best):
        # A replacement may cost at most four points, never coverage or fluency.
        return candidate.rank[:5] == best.rank[:5] and candidate.rank[5] >= best.rank[5] - 4

    def _shortlist(self):
        used = set()
        selected = []
        for best in self.choices:
            chosen = best
            if normalized(best.highlight) in used:
                for option in sorted(
                    self._variants[best.title].values(), key=lambda c: c.rank, reverse=True
                ):
                    if not self._comparable(option, best) or normalized(option.highlight) in used:
                        continue
                    if not pair_contract.errors(option.title, [option.highlight], self.context, candidate=True):
                        chosen = option
                        break
            used.add(normalized(chosen.highlight))
            selected.append(chosen)
        return sorted(selected, key=lambda c: c.rank, reverse=True)

    def result(self):
        best = self.choices[0]
        return {
            'score': sum(best.scores.values()),
            'score_breakdown': best.scores,
            'pair_count': self.count,
            'quality_review': {
                'version': 2,
                'coverage': [best.rank[0], self.total_heads],
                'shortlist': [c.summary() for c in self._shortlist()],
            },
        }


def explanation(review):
    options = review['shortlist']
    if len(options) < 2:
        return '仅保留一套通过复核的候选。'
    best, other = options[:2]
    for i, label in enumerate(
        ('覆盖更多不同大词', '优先直接词源', '优先在标题使用 A 级大词', '覆盖更多 A 级大词')
    ):
        if best['priority'][i] != other['priority'][i]:
            return label + '。'
    if review.get('version', 1) >= 2 and best['priority'][4] != other['priority'][4]:
        return '大词优先级相同，推荐稿避开了' + '、'.join(other['flow_issues']) + '。'
    diff = best['score'] - other['score']
    if diff:
        gains = [
            f'{LABELS[k]} +{v - other["breakdown"][k]}'
            for k, v in best['breakdown'].items()
            if v > other['breakdown'][k]
        ]
        return f'同等大词优先级下领先 {diff} 分，优势项为' + '、'.join(gains) + '。'
    for k in ('natural', 'novelty'):
        if best['breakdown'][k] > other['breakdown'][k]:
            return f'总分相同，{LABELS[k]}得分更高。'

    if best['highlight_reuse'] < other['highlight_reuse']:
        return '同分且自然度和差异分相同，亮点与其他款式重复的措辞更少。'

    def distance(candidate):
        return abs(len(candidate['title']) - 70) + abs(len(candidate['highlight']) - 115)

    if distance(best) < distance(other):
        return '同分且自然度和差异分相同，标题与亮点更接近 70 和 115 字符。'
    return '同分且主要指标相同，按类目措辞偏好和稳定顺序选定。'


def review_lines(assigned):
    lines = _review_lines(assigned)
    if check := assigned.get('silhouette_review'):
        views = '、'.join(str(v) for v in check.get('views', ()))
        status = f'第 {views} 张确认低帮运动鞋外形' if check.get('accepted') else '未确认运动鞋外形，保留原鞋型'
        lines.append('鞋型轮廓复核　' + status)
    facts = assigned.get('fact_evidence') or {}
    if plan := (assigned.get('selected_composition') or {}).get('highlight_plan'):
        label = '原稿亮点（已手改，以下为原选稿依据）' if assigned.get('highlight_edited') else '亮点新增需求'
        lines.append(f'标题与亮点联合选稿 · {label}　' + (' / '.join(plan['needs']) or '其他已核实细节'))
        if plan['phrase']:
            q = next((q for q in facts['slots']['queries'] if q['phrase'] == plan['phrase']), None)
            if q:
                check = q['suggestion']
                lines.append(f"亮点保留完整原词「{plan['phrase']}」 · " + ' / '.join(q['sources'][:2]))
                lines.append(f"Amazon.de {check['observed']} {check['delivery']} · 输入「{check['prefix']}」第 {check['rank']} 条")
        elif plan['source']:
            lines.append(f"亮点采用词表基础短语「{plan['source']}」加商品属性，未计作核验长尾。")
        else:
            lines.append('亮点采用商品属性和品类词，未计作核验长尾。')
    if scores := facts.get('need_scores'):
        from .de_slots import NEEDS
        lines.append('购买需求评分　商品 35（含 AI 判断 10） / 西柚排名与搜索量 25 / 下拉 15 / 精准度 15 / 范本 10')
        for key in facts['selling_points']:
            row = scores[key]
            lines.append(f"{NEEDS[key]}　{row['total']:g} 分 · {row['fit']:g} / {row['traffic']:g} / "
                         f"{row['dropdown']} / {row['precision']} / {row['reference']} · "
                         + (row['term'] or '仅商品及范本依据'))
    elif (facts.get('buyer_order') or {}).get('points'):
        from .de_slots import NEEDS
        lines.append('配词前选出的购买需求　' + ' / '.join(
            NEEDS.get(k, k) for k in facts['selling_points']) + '（AI 排序，同类合并）')
    if match := (facts.get('slots') or {}).get('comparison'):
        from .de_slots import NEEDS
        lines.append(f"副长尾比较　德国站周报共同覆盖 {match['weeks']} 周，周末日期 {match['start']} 至 {match['end']}")
        for field, term in (('before', 'previous'), ('after', 'replacement')):
            data = match[field]
            lines.append(f"「{match[term]}」有数值 {data['observed']} 周，正搜索量 {data['positive']} 周，"
                         f"已记录搜索量合计 {data['total']}，缺失周不按零计算。")
        if match['retain']:
            lines.append('换词后须在标题后段保留　' + ' / '.join(NEEDS[k] for k in match['retain']))
    if core := (assigned.get('selected_composition') or {}).get('supplementary_core'):
        lines.append(f"后段补充词「{core['phrase']}」来自 {core['sources'][0]}，未计作第二条长尾。")
    if info := facts.get('pair_diagnosis'):
        if info['pairs']:
            lines.append(f"双长尾筛选　{info['terms']} 条原词共 {info['pairs']} 对，"
                         f"不同鞋类词 {info['distinct_heads']} 对，排除重复用词后 {info['independent']} 对，"
                         f"通过需求检查 {info['matched']} 对。调换主副只计一次。")
        if assigned.get('composition_tier') in ('sample', 'reference'):
            lines.append('双长尾缺口　' + info['reason'])
    if check := assigned.get('bands_review'):
        views = '、'.join(str(v) for v in check.get('views', ()))
        status = f'第 {views} 张确认固定横带，仅保留套脚说法' if check.get('accepted') else '未确认固定横带，保留穿脱冲突限制'
        lines.append('穿脱复核　' + status)
    return lines


def _review_lines(assigned):
    if assigned.get('reference_only'):
        facts = assigned.get('fact_evidence') or {}
        choice = facts.get('ai_choice') or {}
        if q := assigned.get('reference_query'):
            check = q['suggestion']
            lines = ['待核词参考稿，原词已核验。整稿不能确认或导出。', assigned['fallback_reason'],
                     f"原词「{q['phrase']}」　{' / '.join(q['sources'][:2])}",
                     f"Amazon.de {check['delivery']}　{check['observed']} 输入「{check['prefix']}」第 {check['rank']} 条"]
        else:
            lines = ['待核词参考稿，核心词加已证实属性，不计作长尾。不能确认或导出。', assigned['fallback_reason']]
        if choice.get('titles'):
            lines.append(f"AI 从 {choice['count']} 条参考组合中首选　{choice['titles'][0]}")
        return lines + facts.get('review_notes', [])
    review = assigned.get('quality_review')
    if not review:
        return []
    used, total = review['coverage']
    labels = dict(LABELS, natural='亮点自然度') if (assigned.get('search_query') or {}).get('suggestion') else LABELS
    lines = [
        f'原稿整套评分 {assigned["score"]}/100　不同大词 {used}/{total}',
        ' / '.join(f'{labels[k]} {assigned["score_breakdown"][k]}/{cap}' for k, cap in CAPS.items()),
        '选稿依据　' + explanation(review),
    ]
    query = assigned.get('search_query')
    if query:
        leads = assigned.get('search_queries') or [query]
        opening = (assigned.get('selected_composition') or {}).get('opening')
        if opening:
            lines.append(f"开头「{opening['text']}」由词表核心词和商品属性组成，未计作长尾。来源　{opening['sources'][0]}")
        lines.append(assigned['strategy'] + '　' + ' / '.join(q['phrase'] for q in leads))
        if assigned.get('fallback_reason'):
            lines.append('回退原因　' + assigned['fallback_reason'])
        matched = (assigned.get('selected_composition') or {}).get('sample_matches')
        if matched is not None:
            lines.append('后半段与同款范本一致的属性　' + (' / '.join(matched) or '无'))
        anchors = (assigned.get('fact_evidence') or {}).get('search_anchors', [])
        available = [a['phrase'] for a in anchors if pair_contract.precise_tail(a['phrase'])]
        lines.append(f'通过商品证据筛选的四词以上搜索词　{len(available)} 条')
        if short_count := len(anchors) - len(available):
            lines.append(f'另有 {short_count} 条三词候选，仅可作为副长尾。')
        if query.get('reference'):
            lines.append('与本款自建标题开头一致')
        if query.get('suggestion'):
            from . import de_aba, de_season, de_slots, de_traffic
            spec = assigned['fact_evidence'].get('slots') or {}
            lines.append('本批词源　' + ('上传词表＋西柚核验补词' if assigned.get('allow_xiyou') else '仅上传词表'))
            choice = assigned['fact_evidence'].get('ai_choice', {})
            if choice.get('titles'):
                rank = choice.get('selected')
                lines.append(f"AI 从 {choice['count']} 条中首选　{choice['titles'][0]}")
                points = assigned['fact_evidence']['features']
                if not assigned['fact_evidence'].get('buyer_order'):
                    lines.append('AI 推荐卖点顺序　' + ' / '.join(points.get(k, k) for k in choice['points']))
                lines.append(f'采用 AI 第 {rank} 选' if rank else '经搜索排序、跨款去重和亮点校验，另选合规组合。')
            elif choice.get('warning'):
                lines.append(choice['warning'])
            window = (assigned.get('fact_evidence') or {}).get('season_window', {})
            if window.get('evidence'):
                lines.append(f"商品适用季节　{window['label']} · 供货品名「{' / '.join(window['evidence'])}」")
            elif window:
                lines.append('品名未限定适用季节，未按季节排序')
            count = (assigned.get('selected_composition') or {}).get('intent_pair_count')
            if count is not None:
                lines.append(f'首轮可用的双长尾需求组合　{count} 种，已合并同义词序和属性后缀')
            allocation = (assigned.get('selected_composition') or {}).get('allocation_review')
            if allocation:
                lines.append(f"同档通过标题长度和去重的原词组合 {allocation['title_sets']} 组，调序与后缀变化不重复计数。")
                if len(leads) == 2:
                    lines.append(f"同一组搜索需求在其他款已用 {allocation['prior_pair']} 次。")
                if allocation.get('title_openings'):
                    lines.append(f"同档通过标题筛选的开头 {len(allocation['title_openings'])} 个。"
                                 f"结合卖点、搜索证据、开头使用次数与亮点后，交给 AI 的开头为 "
                                 + ' / '.join(choice.get('openings', ())))
                if allocation['required']:
                    lines.append('同档所有可组标题都含有　' + ' / '.join(allocation['required']))
                if allocation['sparse']:
                    alt = allocation.get('stronger_option')
                    lines.append('同档另有搜索记录更充分的完整选项　' + alt if alt else
                                 '在本批同档候选中，未找到全部原词都有较持续搜索记录的替代稿。')
            for k, term in assigned['fact_evidence'].get('ranked_attributes', {}).items():
                lines.append(f"品名与周榜原词均支持 {de_slots.NEEDS.get(k,k)}　{term} · 属性基础分加 4 分")
            for i, lead in enumerate(leads, 1):
                check = lead['suggestion']
                lines.append(f"长尾 {i} 来源　" + ' / '.join(lead['sources']))
                for hit in lead.get('competitors', ()):
                    lines.append(f"西柚德国竞品 {hit['asin']} · {hit['source']} · {hit['observed']} 查得"
                                 f"自然流量 {hit['organic']}，自然排名 {hit['rank'] or '未返回'}（非周搜索量）")
                if lead.get('external'):
                    proof = lead['external']
                    if proof.get('related_seeds'):
                        lines.append('西柚关联查询大词　' + ' / '.join(proof['related_seeds']))
                    volume = proof['volume'] if proof['volume'] is not None else '未返回'
                    lines.append(f"西柚入选依据　{proof['end']} · ABA {proof['rank'] or '无'} · 周搜索量 {volume}")
                if spec.get('verified_keywords'):
                    points = ' / '.join(de_slots.tail_points(spec, lead)) or '无'
                    issue = de_slots.precision_issue(spec, lead)
                    lines.append(f"长尾 {i}「{lead['phrase']}」原词直接命中卖点　{points}"
                                 + (f' · 精准档未通过　{issue}' if issue else ''))
                profile = lead.get('profile')
                if profile:
                    demand = ('命中 ABA 周榜' if lead.get('aba_board') else
                              '有历史搜索量' if profile['demand'] else '仅有词表和下拉依据，未确认搜索量')
                    lines.append(f"长尾 {i} · {' / '.join(profile['needs'])} · {demand}")
                if 'prior_intent' in lead:
                    lines.append(f"选词时其他款已用　同一原词 {lead['prior_exact']} 款，"
                                 f"相同鞋类和需求共 {lead['prior_intent']} 款")
                lines.append(f"长尾 {i} · Amazon.de 下拉查验 {check['observed']} · 配送地 {check['delivery']} · "
                             f"输入「{check['prefix']}」第 {check['rank']} 条「{check['phrase']}」")
                lines.append(f"长尾 {i} · 西柚 " + de_aba.describe(lead.get('aba_board')))
                if window.get('evidence'):
                    lines.append('同季周报 · ' + de_season.describe(lead.get('season')))
                if lead.get('traffic'):
                    lines.append('原词周报 · ' + de_traffic.describe(lead['traffic']))
                    if de_traffic.sparse(lead):
                        lines.append(f"搜索证据较少 · 52 周中仅 {lead['traffic']['positive_weeks']} 周有正搜索量记录，未返回的周不能视作零。")
            lines.append('下拉位置仅对应此次输入，不代表搜索量。标题按关键词组合，语序评分仅用于亮点。')
            if spec.get('check_shared_words'):
                from .de_slots import repeated_terms
                for other in anchors:
                    if other in leads:
                        continue
                    check = other['suggestion']
                    reason = '仅可作副长尾' if other.get('secondary_only') else '其他候选'
                    reason = de_slots.precision_issue(spec, other) or reason
                    if len(leads) == 1:
                        shared = repeated_terms(query, other)
                        if query['head'] == other['head']:
                            reason = '与主长尾品类相同'
                        elif shared:
                            reason = '与主长尾重复 ' + ' / '.join(sorted(shared))
                    lines.append(f"{reason}　{other['phrase']} · 输入「{check['prefix']}」第 {check['rank']} 条"
                                 f" · {check['delivery']} · {check['observed']} · {other['sources'][0]}")
                    if other.get('aba_board'):
                        lines.append('西柚 ' + de_aba.describe(other['aba_board']))
                    if window.get('evidence'):
                        lines.append('同季周报 · ' + de_season.describe(other.get('season')))
                    if other.get('prior_intent'):
                        lines.append(f"该鞋类和需求已用于其他 {other['prior_intent']} 款")
            pending = assigned['fact_evidence'].get('pending_suggestions', [])
            if pending:
                lines.append('其他待查下拉的原词（未采用）　' + ' / '.join(pending))
        if 'head_first' in query:
            if query['head_first']:
                lines.append('核心词开头 · 词库原序')
            elif query.get('aba_board') and query.get('reference'):
                lines.append('保留同款自建标题的榜单原词开头')
            else:
                lines.append('其他词序 · 保留原词词序，请复核')
        if query.get('position'):
            lines.append(f"西柚同类词库顺序　{query['position']}（非搜索量）")
    facts = assigned.get('fact_evidence') or {}
    locations = (assigned.get('selected_composition') or {}).get('point_locations')
    for i, key in enumerate(facts.get('selling_points', ()), 1):
        grade = facts['attribute_grades'][key]
        terms = ' / '.join(hit['phrase'] for hit in grade['keywords'])
        source = '品名依据「' + grade['supplier'] + '」　' if grade.get('supplier') else '图片依据　'
        where = '' if locations is None else '原稿位置　' + locations.get(key, '未采用') + '　'
        lines.append(f"卖点 {i}　{facts['features'][key]}（{grade['grade']}）　"
                     + where + source + ('匹配词　' + terms if terms else '词库无直接匹配'))
    slots = facts.get('slots')
    show_flow = review.get('version', 1) >= 2 and (not slots or 'descriptions' in slots)
    if show_flow:
        choices = review['shortlist']
        count = len({normalized(c['highlight']) for c in choices})
        warning = '、'.join(choices[0]['flow_issues']) or '未发现短名词组连用、重复场景或连接结构堆叠'
        lines.append(f'亮点检查　{warning}。{len(choices)} 套候选共 {count} 条不同亮点。')
    for i, option in enumerate(review['shortlist'][1:], 1):
        lines.extend(
            [
                f'备选 {i}　{option["score"]}/100　不同大词 {option["distinct_heads"]}',
                option['title'],
                option['highlight'],
            ]
        )
        if show_flow and option['flow_issues']:
            lines.append('亮点检查　' + '、'.join(option['flow_issues']))
    return lines
