"""Reviewable pairs for real footwear outside the verified search templates."""
from dataclasses import dataclass
from itertools import combinations
import re

from . import de_choice, de_shoes
from .keywords import normalized
from .llm import AIError

REVISION = 'v150_de_footwear_facts_1'
# The title uses compact terms. The highlight follows "mit" and uses the dative.
FORMS = {
    'zip': ('Reißverschluss', 'einem Reißverschluss am Schuh'),
    'slip': ('Schlupfeinstieg', 'einem Einstieg ohne Schnürung'),
    'laces': ('Schnürung', 'einer Schnürung über dem Spann'),
    'high': ('Hoher Schaft', 'einem hohen Schaft über dem Knöchel'),
    'low': ('Niedriger Schaft', 'einem niedrig geschnittenen Schaft'),
    'mesh': ('Mesh-Struktur', 'einer sichtbaren Netzstruktur am Obermaterial'),
    'chunky': ('Dicke Sohle', 'einer deutlich abgesetzten dicken Sohle'),
    'tread': ('Profilsohle', 'einer profilierten Laufsohle'),
    'flat': ('Flache Sohle', 'einer flachen Sohlenform'),
    'perforations': ('Lochmuster', 'einem Lochmuster im Obermaterial'),
    'padded': ('Gepolsterter Schaftrand', 'einer Polsterung am Schaftrand'),
    'elastic_inserts': ('Elastikeinsätze', 'elastischen Einsätzen an den Seiten'),
    'heel_loop': ('Fersenschlaufe', 'einer Zuglasche hinten an der Ferse'),
    'toe_cap': ('Abgesetzte Zehenkappe', 'einer aufgesetzten Kappe im Zehenbereich'),
    'textile': ('Textiloptik', 'einer textilen Oberflächenstruktur'),
    'round': ('Runde Schuhspitze', 'einer vorn abgerundeten Schuhspitze'),
    'side_panels': ('Seitliche Einsätze', 'seitlich aufgesetzten Partien'),
    'heel_panel': ('Abgesetzte Ferse', 'einer optisch abgesetzten Fersenpartie'),
    'smooth': ('Glatte Oberfläche', 'einer glatten Oberfläche am Schuh'),
    'tongue': ('Separate Schuhzunge', 'einer separaten Zunge unter der Schnürung'),
    'eyelets': ('Ringösen', 'sichtbaren Ringösen für die Schnürsenkel'),
    'grooves': ('Seitliche Sohlenrillen', 'seitlichen Rillen entlang der Sohle'),
    'stitching': ('Sichtbare Nähte', 'deutlich sichtbaren Nahtlinien'),
}
FAMILIES = dict(de_shoes.FAMILY, tongue='laces', eyelets='laces', grooves='tread',
                perforations='mesh', smooth='mesh')


def eligible(name, obs):
    return bool(re.search(r'鞋|靴|schuhe|stiefel|sneaker', name, re.I)
                and not re.search(r'童鞋|儿童|幼儿|女童|男童|鞋垫|鞋架|鞋刷|鞋套清洗|\b(?:damen|kinder)\b', name, re.I)
                and ('女' not in name or '男' in name)
                and obs.get('category') in ('sneaker', 'casual', 'outdoor', 'boot', 'neutral')
                and obs.get('confidence') in ('high', 'medium'))


def visible(name, obs):
    tags = set(obs['visible']) - set(obs.get('absent', []))
    if 'laces' not in tags or re.search('免系带|无鞋带|一脚蹬|套脚', name):
        tags -= {'laces', 'eyelets', 'tongue'}
    if re.search('薄底', name):
        tags.discard('chunky')
    if re.search('厚底', name):
        tags.discard('flat')
    if re.search('低帮', name):
        tags.discard('high')
    if re.search('高帮|中帮|靴', name):
        tags.discard('low')
    if '中帮' in name:
        tags.discard('high')
    if re.search('系带|鞋带', name) and not re.search('免系带|无鞋带', name):
        tags.discard('slip')
    return [k for k in FORMS if k in tags]


def confirmed_views(name, obs, review):
    # A confirmed boot is excluded from the trainer classifier. Use the
    # second set of same-SKU images only if both sets agree on the category.
    second = (review or {}).get('second') or {}
    if ('靴' not in name or obs.get('category') != 'boot' or second.get('category') != 'boot'
            or obs.get('confidence') != 'high' or second.get('confidence') != 'high'):
        return obs
    tags = (set(obs['visible']) | set(second['visible'])) - set(obs['absent']) - set(second['absent'])
    for family in ({'low', 'high'}, {'slip', 'laces', 'zip'}, {'flat', 'chunky'}):
        if len(tags & family) > 1:
            tags -= family
    return dict(obs, visible=sorted(tags))


def heads(name, obs):
    if not obs.get('boot_disputed'):
        if '靴' in name and obs['category'] == 'boot':
            yield 'Stiefel'
        elif '靴' not in name and obs['category'] != 'boot':
            if '高尔夫' in name:
                yield 'Golfschuhe'
            if '户外' in name:
                yield 'Outdoorschuhe'
            if '休闲' in name:
                yield 'Freizeitschuhe'
            if '运动鞋' in name:
                yield 'Sportschuhe'
    yield 'Schuhe'


def render(head, keys, extra):
    if not 2 <= len(keys) <= 5 or not 2 <= len(extra) <= 4:
        return None
    ids = [FAMILIES.get(k, k) for k in (*keys, *extra)]
    if len(set(ids)) != len(ids):
        return None
    title = ' '.join([head, 'Herren', *(FORMS[k][0] for k in keys)])
    parts = [FORMS[k][1] for k in extra]
    body = ', '.join(parts[:-1]) + ' und ' + parts[-1]
    text = next((s + body for s in ('Modell mit ', 'Ausführung mit ', 'Das Modell zeigt sich mit ',
                                     'Die Ausführung dieses Modells mit ') if 110 <= len(s + body) <= 125), '')
    if 65 <= len(title) <= 75 and 110 <= len(text) <= 125:
        return dict(title=title, highlight=text, title_keys=list(keys), details=list(extra))


def options(head, tags, reserved, highlights):
    choices = {}
    for n in range(2, 6):
        for keys in combinations(tags, n):
            if len({FAMILIES.get(k, k) for k in keys}) != n:
                continue
            length = len(head) + 7 + sum(len(FORMS[k][0]) + 1 for k in keys)
            if not 65 <= length <= 75:
                continue
            remaining = [k for k in tags if FAMILIES.get(k, k) not in {FAMILIES.get(t, t) for t in keys}]
            for m in (3, 4, 2):
                for extra in combinations(remaining, m):
                    row = render(head, keys, extra)
                    if not row or normalized(row['title']) in reserved or normalized(row['highlight']) in highlights:
                        continue
                    score = (len(set(keys) & set(tags[:3])), len(set(keys+extra) & set(tags[:5])),
                             -sum(tags.index(k) for k in keys), -abs(len(row['highlight'])-116))
                    if row['title'] not in choices or score > choices[row['title']][0]:
                        choices[row['title']] = score, row
    return [row for _, row in sorted(choices.values(), key=lambda x: x[0], reverse=True)[:10]]


@dataclass
class FactPlan:
    group: dict
    obs: dict
    meta: dict
    sources: dict
    reason: str
    facts: dict
    pair_count = 0

    def allocation_order(self):
        return 4, 0

    def compose(self, drafts, sku, reserved, highlights, backend, config=None):
        name = self.group.get('name', '')
        if not eligible(name, self.obs):
            raise AIError(self.reason)
        tags = visible(name, self.obs)
        head = next((k for k in heads(name, self.obs) if self.sources.get(k, {}).get('sources')), None)
        if not head:
            raise AIError('未找到与商品一致的词表核心词')
        facts = self.facts
        buyer = facts.get('buyer_order') or de_choice.buyer_order(config, head, {
            k: dict(feature=FORMS[k][0], source='商品图') for k in tags})
        order = [k for k in buyer.get('points', []) if k in tags]
        tags = list(dict.fromkeys([*order, *tags]))
        candidates = options(head, tags, reserved[0], highlights)
        if not candidates:
            views = confirmed_views(name, self.obs, self.meta.get('shoe_review'))
            if views is not self.obs:
                tags = list(dict.fromkeys([*order, *visible(name, views)]))
                tags = [k for k in tags if k in visible(name, views)]
                candidates = options(head, tags, reserved[0], highlights)
                facts['combined_views'] = True
        if not candidates:
            raise AIError('无法用已确认的独立结构写齐标题及亮点，请补充商品细节')
        facts.update(category=head, buyer_order=buyer, selling_points=tags[:3],
                     features={k: FORMS[k][0] for k in tags}, review_notes=[self.reason])
        de_choice.choose(config, self.group, facts, 'facts', candidates)
        picks = facts.get('ai_choice', {}).get('titles', [])
        chosen = next((r for r in candidates if picks and r['title'] == picks[0]), candidates[0])
        source = self.sources[head]
        note = '仅核心词有上传词表依据，其他内容来自图片。请人工核对鞋型及适用人群后确认。'
        assigned = dict(writer_rule_version=REVISION, selected_keyword_category=de_shoes.CATEGORY,
                        strategy='商品事实稿', composition_tier='facts', fallback_reason=self.reason,
                        backend=backend, vision_tags=self.obs, fact_evidence=facts, needs_human_review=True,
                        product_name=name, selected_composition=chosen, search_queries=[],
                        allow_xiyou=bool(self.group.get('allow_xiyou')),
                        source_notes=[dict(phrase=source['phrase'], sources=source['sources'], operation=note)],
                        **self.meta)
        return dict(result=dict(title=chosen['title'], highlight=chosen['highlight'], issues=[note],
                                mechanical_pass=True), assigned=assigned)


def audit(title, text, assigned):
    obs = assigned.get('vision_tags') or {}
    name = assigned.get('product_name', '')
    head = (assigned.get('fact_evidence') or {}).get('category')
    notes = assigned.get('source_notes') or []
    if (not eligible(name, obs) or head not in heads(name, obs) or assigned.get('search_queries')
            or assigned.get('composition_tier') != 'facts' or not assigned.get('needs_human_review')
            or not notes or head not in de_shoes.source_heads([notes[0]]) or not notes[0].get('sources')):
        return ['错误：商品事实稿缺少可核实的鞋型或词表依据']
    row = assigned.get('selected_composition') or {}
    keys, extra = row.get('title_keys', []), row.get('details', [])
    if assigned['fact_evidence'].get('combined_views'):
        obs = confirmed_views(name, obs, assigned.get('shoe_review'))
    if (not set(keys + extra) <= set(visible(name, obs)) or not (pair := render(head, keys, extra))
            or pair['title'] != title or pair['highlight'] != text):
        return ['错误：商品事实稿与已核实的标题及亮点属性不一致']
    return []
