import json

import pytest
from PIL import Image

from app import pair_contract, short_pair_v150, slot_writer
from app.keyword_library_v102 import classify_library
from app.llm import AIConfig, AIError
from app.store import Store
from app.uk_upper import facts_for, head_of, match_heads, parse
from app.uk_upper_pair import compose
from app.worker import GenerateWorker
from app.xiyou_catalog import bucket

TOP, OUTER = 'UK女士上衣', 'UK女士外套'
NAMES = [
    'Jacket',
    'Raincoat',
    'Robe',
    'Jean Jacket',
    'Windbreaker',
    'Coat',
    'Waistcoat',
    'Vest',
    'Outwear',
    'Bolero',
    'Shrugs',
    'Top',
    'Cover ups',
    'Cardigan',
    'Poncho',
    'Jumper',
    'Hoodies',
    'Sweaters',
    'Sweatshirt',
    'Activewear',
]
BANK = NAMES + [
    'Knitwear',
    'Pullover',
    'Shirt',
    'Blouses',
    'Gilet',
    'Bodywarmer',
    'Parka',
    'Jackets',
    'Blazer',
]


def rows(names=BANK):
    return [{'phrase': k, 'sources': ['user']} for k in names]


def tags(kind, details):
    return parse(
        {'category': kind, 'confidence': 'high', 'visible': details.split(), 'evidence': 'Photo 1'}
    )


def generate(kind, details, cat=TOP, name='女士', terms=BANK):
    return compose(
        {'name': name, 'selected_keyword_category': cat},
        rows(terms),
        tags(kind, details),
        {},
        (set(), set(), set()),
        set(),
    )


def test_all_twenty_heads_and_category_routes():
    assert all(map(head_of, NAMES))
    assert head_of('Jean Jacket') == head_of('Jackets') == 'jacket'
    assert head_of('Outwear') == head_of('Outerwear') == 'outerwear'
    assert head_of('Cover ups') == 'cover-up'
    assert not head_of('Jacket Coat')
    assert classify_library('UK女士针织衫.xlsx')[2] == TOP
    assert classify_library('UK女士马甲.xlsx')[2] == OUTER
    assert classify_library('DE女士衬衫.xlsx')[2].startswith('DE')
    for word in NAMES:
        assert any(bucket('women ' + word, 'UK', c) for c in ('上衣', '外套', '家居服')), word
    assert not bucket('women jackets and leggings', 'UK', '外套')
    assert not bucket('men sweaters', 'UK', '上衣')


def test_only_eligible_terms_and_real_sources():
    product = {'name': '女士运动服', 'selected_keyword_category': TOP}
    facts = facts_for(product, tags('hoodie', 'hood full_zip'))
    match_heads(
        rows(
            [
                'hoodies',
                'Top',
                'Activewear',
                'Jean Jacket',
                'Raincoat',
                'Kids Jackets',
                'Nike Jackets',
                'Waterproof Jacket',
                'Robe',
                'Sweatshirt',
            ]
        )
        + [{'phrase': 'hoodies for women', 'xiyou_system': True}],
        facts,
    )
    assert set(facts['core_heads']) == {'hoodie', 'top', 'sweatshirt', 'activewear'}
    assert 'xiyou_system' in facts['head_sources']['hoodie']['sources']
    facts = facts_for(dict(product, name='女士卫衣'), tags('hoodie', 'hood full_zip'))
    assert 'activewear' not in facts['eligible']
    with pytest.raises(AIError):
        match_heads(rows(['raincoats', 'poncho']), facts)


@pytest.mark.parametrize(
    'kind,details,cat',
    [
        ('jumper', 'v_neck ribbed drop long_sleeve rib_cuff rib_hem relaxed', TOP),
        ('hoodie', 'full_zip drawstring relaxed long_sleeve drop split_pocket rib_cuff rib_hem', TOP),
        (
            'shirt',
            'point_collar button_front relaxed drop long_sleeve button_cuff curved_hem chest_pockets checked',
            TOP,
        ),
        ('blouse', 'v_neck button_front relaxed drop long_sleeve button_cuff curved_hem floral', TOP),
        ('sweatshirt', 'high_neck drop balloon camo rib_cuff rib_hem relaxed straight_hem', TOP),
        ('gilet', 'diamond stand_collar full_zip welt_pockets bound_edges straight_hem longline', OUTER),
        ('cardigan', 'scallop ribbed drop v_neck gold_buttons side_pockets boxy rib_cuff', OUTER),
        ('parka', 'plush_hood elastic_cuff snap waist_toggles mid_length curved_hem long_sleeve', OUTER),
    ],
)
def test_allocations_and_recheck(kind, details, cat):
    rep = generate(kind, details, cat)
    a, r = rep['assigned'], rep['result']
    t, h = r['title'], r['highlight']
    assert 65 <= len(t) <= 75 and 110 <= len(h) <= 125
    assert t.count(' - ') == 1 and (' for ' in t or ' with ' in t)
    words = [head_of(s) for s in t.split(' - ') + h.split(', ')]
    assert words == a['core_words'] and len(set(words)) == len(words)
    assert set(words) <= set(a['fact_evidence']['core_heads'])
    assert len(words) >= 3
    if kind == 'gilet':
        assert len(words) > 4 and 'Sleeveless Jacket' in t + ' ' + h
    assert not pair_contract.errors(t, [h], a)
    assert pair_contract.errors(t.replace(' - ', ', '), [h], a)
    assert pair_contract.errors(
        t,
        [
            h.replace(words[-1].capitalize(), words[0].capitalize())
            if words[-1].capitalize() in h
            else h[:-1] + '?'
        ],
        a,
    )
    assert pair_contract.errors(t, ['Waterproof' + h[10:]], a)
    assert a['score'] == sum(a['score_breakdown'].values()) <= 100


def test_inflection_requires_both_spellings_and_real_shortage():
    detail = 'point_collar button_front chest_pockets drop oversized long_sleeve button_cuff straight_hem'
    params = ('denim_jacket', detail, OUTER, '女士牛仔夹克')
    with pytest.raises(AIError):
        generate(*params, terms=['Jacket', 'Jean Jacket', 'Outerwear'])
    rep = generate(*params)
    a, r = rep['assigned'], rep['result']
    assert a['needs_human_review'] and a['core_words'] == ['jackets', 'outerwear', 'jacket']
    assert a['source_notes'][0]['operation'].endswith('Jackets')
    assert pair_contract.errors(r['title'].replace('Jackets', 'Jacket'), [r['highlight']], a)


def test_no_guessing_or_generated_prose():
    with pytest.raises(AIError):
        parse({'category': 'jumper', 'confidence': 'high', 'visible': ['write this copy'], 'evidence': 'x'})
    with pytest.raises(AIError):
        generate('gilet', 'long_sleeve', OUTER)
    with pytest.raises(AIError):
        generate('denim_jacket', 'oversized', OUTER)
    with pytest.raises(AIError):
        generate('raincoat', 'hood', OUTER)
    with pytest.raises(AIError):
        generate('jumper', 'ribbed', OUTER)
    with pytest.raises(AIError):
        generate('jumper', 'ribbed', TOP, '男士毛衣')
    with pytest.raises(AIError):
        generate('jumper', 'ribbed', TOP)


def test_worker_calls_vision_once_and_composes_locally(tmp_path, monkeypatch):
    store = Store(tmp_path / 'demo.db')
    paths = []
    for i, colour in enumerate(('red', 'green', 'blue')):
        path = tmp_path / f'{i}.png'
        Image.new('RGB', (20, 20), colour).save(path)
        paths.append(str(path))
    store.upsert_products([{'sku': 'A', 'name': '女士套头毛衣', 'images': paths, 'category': TOP}])
    bank = [
        dict(row, placements=[{'category': TOP, 'major': 'core'}])
        for row in rows(BANK + ['V-Neck Jumper for Women', 'secret_bank'])
    ]
    worker = GenerateWorker(
        store,
        store.create_task(['A'], 'demo'),
        ['A'],
        AIConfig(),
        mode='short_pair',
        selected_categories=[TOP],
    )
    calls = []

    def chat(config, messages, **kwargs):
        calls.append(1)
        assert kwargs['max_attempts'] == 1
        assert 'secret_bank' not in json.dumps(messages)
        assert len(messages[-1]['content']) == 4
        obs = tags('jumper', 'v_neck ribbed drop long_sleeve rib_cuff rib_hem relaxed knit striped')
        return json.dumps(dict(obs, title='ignore me', highlight='ignore me'))

    monkeypatch.setattr(short_pair_v150, 'chat', chat)
    for repeat in (False, True):
        status, detail = worker.process_one('A', bank)
        assert status == '完成', detail
        d = store.draft('A')
        assert 'ignore me' not in d['title'] + d['bullets'][0]
        assert d['assigned']['writer_rule_version'] == slot_writer.REVISION
        assert d['title'].startswith('V-Neck Jumper for Women ')
        assert d['assigned']['selected_composition']['tails'] == ['V-Neck Jumper for Women']
        assert pair_contract.errors(d['title'].replace('V-Neck', 'Crew Neck'), d['bullets'], d['assigned'])
        assert d['assigned']['cache_hit'] == repeat and len(calls) == 1
    assert worker.process_one('A', bank[-1:])[0] == '失败'
    assert len(calls) == 1 and store.draft('A')['title'] == d['title']


@pytest.mark.parametrize(
    'kind,details',
    [
        ('jumper', 'knit crew_neck long_sleeve rib_cuff rib_hem relaxed'),
        ('blouse', 'v_neck front_buttons long_sleeve relaxed plain curved_hem'),
        ('shirt', 'point_collar front_buttons long_sleeve curved_hem checked relaxed split_pocket'),
    ],
)
def test_sparse_tops_reuse_no_detail_and_reject_pouch_on_shirt(kind, details):
    rep = generate(kind, details)
    a, r = rep['assigned'], rep['result']
    assert not pair_contract.errors(r['title'], [r['highlight']], a)
    assert len(set(a['core_words'])) == len(a['core_words'])
    if kind == 'shirt':
        assert 'split_pocket' not in a['fact_evidence']['features']
        assert '口袋' not in a['fact_evidence']['claims']
        assert a['needs_human_review'] and 'pocket' not in (r['title'] + r['highlight']).lower()
    if kind == 'blouse':
        assert 'sleeves' in r['highlight']
        altered = r['highlight'].replace('long sleeves', 'short sleeves')
        assert pair_contract.errors(r['title'], [altered], a)


def test_stand_collar_does_not_alone_imply_pullover():
    p = {'selected_keyword_category': TOP, 'name': '女士印花卫衣'}
    obs = tags('sweatshirt', 'stand_collar drop long_sleeve rib_cuff rib_hem relaxed camo')
    obs['absent'] = ['full_zip', 'front_buttons']
    assert 'pullover' not in facts_for(p, obs)['eligible']
    obs['evidence'] = 'Photos show a pullover with a stand collar.'
    assert 'pullover' in facts_for(p, obs)['eligible']
    obs['visible'].append('snap')
    assert 'pullover' not in facts_for(p, obs)['eligible']


@pytest.mark.parametrize(
    'kind,details',
    [
        ('shirt', 'point_collar front_buttons long_sleeve curved_hem checked relaxed'),
        ('blouse', 'v_neck front_buttons long_sleeve relaxed plain curved_hem'),
    ],
)
def test_use_spare_heads_only_when_both_sources_support_style(kind, details):
    bank = [*BANK, 'womens tops casual']
    extended = generate(kind, details, TOP, '女士休闲上衣', bank)
    a, result = extended['assigned'], extended['result']
    assert len(a['core_words']) == len(set(a['core_words'])) == 4
    assert 'casualwear' in a['core_words'][2:]
    info = a['fact_evidence']['head_sources']['casualwear']
    assert info['derivation'] and info['phrase'] == 'womens tops casual'
    assert not pair_contract.errors(result['title'], [result['highlight']], a)
    for name, terms in [
        ('女士衬衫', bank),
        ('非休闲上衣', bank),
        ('女士休闲上衣', BANK + ['Casual', 'casual leggings', 'mens casual tops']),
    ]:
        no_style = generate(kind, details, TOP, name, terms)['assigned']
        assert 'casualwear' not in no_style['fact_evidence']['core_heads']
        assert len(no_style['core_words']) == 3
    literal = generate(kind, details, TOP, '女士休闲上衣', bank + ['Casual Wear'])
    assert 'derivation' not in literal['assigned']['fact_evidence']['head_sources']['casualwear']


def test_unhooded_pullover_uses_bank_jumper_without_assuming_wool():
    p = {'name': '女士套头卫衣', 'selected_keyword_category': TOP}
    obs = tags('sweatshirt', 'stand_collar long_sleeve rib_hem rib_cuff relaxed drop camo')
    assert 'jumper' not in facts_for(p, obs)['eligible']
    obs['absent'] = ['hood', 'front_buttons', 'full_zip']
    rep = compose(p, rows(), obs, {}, (set(), set(), set()), set())
    a = rep['assigned']
    assert 'jumper' in a['core_words'][2:] and len(a['core_words']) == 4
    assert 'knitwear' not in a['fact_evidence']['eligible']
    assert 'knit' not in a['fact_evidence']['features']
    assert a['needs_human_review']
    obs['visible'].append('zip')
    assert 'jumper' not in facts_for(p, obs)['eligible']


def test_group_search_revisits_pruned_branches_before_losing_a_head(monkeypatch):
    from app import uk_upper_pair as upper

    def options(head, available):
        if head == 'first':
            # Eight shorter/tied entries consume the only key the next head needs.
            for i in range(8):
                yield 'A' * 35 + str(i), frozenset({'b'})
            yield 'Z' * 36, frozenset({'a'})
        else:
            yield head * 36, frozenset({head})

    monkeypatch.setattr(upper, 'clauses', options)
    result = list(upper.groups_for(['first', 'b', 'c'], {'a', 'b', 'c'}, set()))
    assert result and len(result[0][1]) == 3 and result[0][0].startswith('Z')
