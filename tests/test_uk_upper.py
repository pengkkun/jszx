import json

import pytest
from PIL import Image

from app import pair_contract, short_pair_v150
from app.keyword_library_v102 import classify_library
from app.llm import AIConfig, AIError
from app.store import Store
from app.uk_upper import REVISION, facts_for, head_of, match_heads, parse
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
        dict(row, placements=[{'category': TOP, 'major': 'core'}]) for row in rows(BANK + ['secret_bank'])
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
        obs = tags('jumper', 'v_neck ribbed drop long_sleeve rib_cuff rib_hem relaxed')
        return json.dumps(dict(obs, title='ignore me', highlight='ignore me'))

    monkeypatch.setattr(short_pair_v150, 'chat', chat)
    for repeat in (False, True):
        status, detail = worker.process_one('A', bank)
        assert status == '完成', detail
        d = store.draft('A')
        assert 'ignore me' not in d['title'] + d['bullets'][0]
        assert d['assigned']['writer_rule_version'] == REVISION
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
