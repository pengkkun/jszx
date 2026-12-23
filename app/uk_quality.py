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


def flow_penalty(text):
    """Penalise chains of bare noun phrases, recycled links and generic padding."""
    body = text.casefold()
    penalty = 0
    consecutive = 0
    for part in body.split(', '):
        if any(
            link in part
            for link in (
                ' with ',
                ' featuring ',
                ' cut ',
                ' finished ',
                ' has ',
                ' combining ',
                ' features ',
                ' that ',
                ' in a ',
            )
        ):
            consecutive = 0
        else:
            consecutive += 1
            if consecutive > 1:
                penalty += 3
    for link in (' with ', ' featuring ', ' for ', ' and '):
        penalty += (4 if link == ' featuring ' else 2) * max(0, body.count(link) - 1)
    penalty += body.count(' pairing ')
    penalty += 2 * int('footless base layers' in body)
    penalty += 3 * int(
        any(
            x in body
            for x in ('footless bottoms', 'footless thermals', 'footed thermals', 'cropped tights')
        )
    )
    penalty += 2 * int(' for layering' in body and 'base layers' in body)
    penalty += int('plain finish' in body) + int('plain base layers' in body)
    penalty += 2 * int('everyday wear' in body and 'layering' in body)
    return penalty


@dataclass
class Choice:
    rank: tuple
    title: str
    highlight: str
    scores: dict
    payload: tuple

    def summary(self):
        return {
            'title': self.title,
            'highlight': self.highlight,
            'score': sum(self.scores.values()),
            'breakdown': self.scores,
            'distinct_heads': self.rank[0],
            'priority': list(self.rank[:4]),
            'highlight_reuse': -self.rank[7],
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

    def competitive(self, bound):
        # The first four tuple elements are coverage, direct-source preference,
        # A-grade second title noun and A-grade coverage. Scores break ties.
        return len(self.choices) < 3 or bound >= self.choices[-1].rank[: len(bound)]

    def offer(self, priority, title, text, base, tie, payload):
        self.count += 1
        if not self.competitive(priority):
            return
        scores = dict(base)
        scores['facts'] = self.confidence + 10 * priority[0] // self.total_heads
        scores['natural'] -= flow_penalty(text)
        reuse = self.history.highlight_penalty(text)
        scores['novelty'] -= reuse
        scores['length'] = (3 if 67 <= len(title) <= 73 else 2) + (2 if len(text) <= 120 else 0)
        scores = {k: max(0, min(cap, scores[k])) for k, cap in CAPS.items()}
        distance = abs(len(title) - 70) + abs(len(text) - 115)
        rank = (
            *priority,
            sum(scores.values()),
            scores['natural'],
            scores['novelty'],
            -reuse,
            -distance,
            tie,
            title,
            text,
        )
        if not self.competitive(rank):
            return
        # Keep the strongest highlight for each title so the runner-up is
        # more useful than another punctuation or modifier-order variant.
        duplicate = next((c for c in self.choices if c.title == title), None)
        if duplicate and duplicate.rank >= rank:
            return
        # Only a contender can displace a validated entry. A failure here must
        # leave the previous winner intact and allow subsequent alternatives.
        if pair_contract.errors(title, [text], self.context):
            return
        if duplicate:
            self.choices.remove(duplicate)
        self.choices.append(Choice(rank, title, text, scores, payload))
        self.choices.sort(key=lambda c: c.rank, reverse=True)
        del self.choices[3:]

    def result(self):
        best = self.choices[0]
        return {
            'score': sum(best.scores.values()),
            'score_breakdown': best.scores,
            'pair_count': self.count,
            'quality_review': {
                'version': 1,
                'coverage': [best.rank[0], self.total_heads],
                'shortlist': [c.summary() for c in self.choices],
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
    review = assigned.get('quality_review')
    if not review:
        return []
    used, total = review['coverage']
    lines = [
        f'原稿整套评分 {assigned["score"]}/100　不同大词 {used}/{total}',
        ' / '.join(f'{LABELS[k]} {assigned["score_breakdown"][k]}/{cap}' for k, cap in CAPS.items()),
        '选稿依据　' + explanation(review),
    ]
    for i, option in enumerate(review['shortlist'][1:], 1):
        lines.extend(
            [
                f'备选 {i}　{option["score"]}/100　不同大词 {option["distinct_heads"]}',
                option['title'],
                option['highlight'],
            ]
        )
    return lines
