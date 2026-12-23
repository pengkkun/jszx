import json

import pytest
from PIL import Image

from app import pair_contract, short_pair_v150 as engine
from app.llm import AIConfig, AIError
from app.store import Store
from app.uk_vision import observe, parse_observation
from app.uk_facts import facts_for
from app.uk_pair import compose
from app.worker import GenerateWorker

CAT = 'UK女士保暖裤'
PRODUCT = dict(sku='A', name='女士加绒高腰瑜伽裤', selected_keyword_category=CAT, attributes={})
TAGS = dict(category='leggings', holiday='none', fit='skinny', length='full',
            material='fleece', pattern='plain', confidence='high',
            visible=['footless', 'logo_patch', 'pull_on', 'smooth', 'tapered'])
BANK = [{'phrase': t, 'sources': ['personal']} for t in (
    'leggings','yoga pants','fleece lined leggings for women','bottoms','thermal leggings',
    'high waisted','thermal leggings for women')]
BAD = [{'phrase': t, 'sources': ['xiyou_system']} for t in (
    'Nike Leggings', 'Mens Leggings', 'Kids Leggings', 'XL Leggings', 'Black Leggings',
    'Lace Leggings', 'Lululemon Leggings', 'X-Small Leggings','Waterproof Leggings',
    'Tummy Control Leggings', 'Joggers', 'Gym Leggings')]


def run(rows, **changes):
    obs = parse_observation({**TAGS, **changes})
    return compose(PRODUCT, rows, obs, {}, (set(),set(),set()), set())


def test_safe_pool_and_score():
    with pytest.raises(AIError, match='复核'):
        run(BAD)
    xy = {'phrase':'Fleece-Lined Leggings for Women UK','sources':['xiyou_system']}
    rep = run(BANK+BAD+[xy])
    a, r = rep['assigned'], rep['result']
    assert a['candidate_count'] == run(BANK)['assigned']['candidate_count']
    assert a['score'] == sum(a['score_breakdown'].values()) <= 100
    assert a['pair_count'] > 1
    assert {'for', 'with'} & set(r['title'].lower().split())
    assert 'Yoga Pants' in r['title'] and 'Fleece-Lined' in r['title']
    assert set(a['source_notes'][0]['sources']) == {'xiyou_system','personal'}
    assert not pair_contract.errors(r['title'], [r['highlight']], a)
    assert len(a['selected_composition']['cycle_groups']) == len(r['highlight'].split(', '))
    assert 110 <= len(r['highlight']) <= 120
    for phrase in ('Nike', 'Boys', 'XXXL', 'Blue', 'Lace'):
        assert pair_contract.errors(r['title'].replace('Women', phrase), [r['highlight']], a)
    assert pair_contract.errors(r['title'], ['Fake'+r['highlight'][4:]], a)
    assert run(BANK+BAD+[xy]) == rep


def test_holiday_both_fields():
    r = run(BANK, holiday='christmas')['result']
    assert 'Christmas' in r['title'] and 'Christmas' in r['highlight']


@pytest.mark.parametrize('changes', [
    {'confidence':'low'}, {'category':'other'}, {'length':'footed'}])
def test_insufficient_or_conflicting_evidence(changes):
    with pytest.raises(AIError):
        run(BANK, **changes)


def test_evidence_and_conservative_parsing():
    obs = parse_observation(dict(enums={**TAGS,'category':{'value':'leggings'}},
                                 visible=['foo','faux_sheer','pockets','high_waist'],
                                 absent=['high_waist']))
    f = facts_for(dict(PRODUCT, name='女士大码不加绒高腰裤'), obs)
    assert not set(f['features']) & {'high_waist','pockets','foo','faux_sheer','fleece','loose','yoga'}
    with pytest.raises(AIError):
        facts_for(dict(PRODUCT, name='男士裤子'), obs)
    with pytest.raises(AIError):
        parse_observation({'text':'no valid observation'})


def test_three_distinct_images_one_sku_cache_and_no_bank(tmp_path,monkeypatch):
    db = Store(tmp_path/'demo.db')
    images = [str(tmp_path/f'{i}.png') for i in range(5)]
    for n, path in enumerate(images):
        Image.new('RGB',(12,12),('blue','blue','cyan','red','green')[n]).save(path)
    members = [dict(sku='A',images=['other.jpg']), dict(sku='A1',images=images)]
    calls = []
    def chat(cfg,messages,**kwargs):
        calls.append(messages)
        assert kwargs['max_attempts'] == 1
        content = messages[-1]['content']
        assert 'secret_bank' not in json.dumps(messages)
        assert len(content) == 4 and len({x['image_url']['url'] for x in content[1:]}) == 3
        return json.dumps(TAGS)
    monkeypatch.setattr(engine,'chat',chat)
    p = dict(PRODUCT,attributes={'keyword':'secret_bank'})
    cfg = AIConfig()
    obs,meta = observe(cfg,p,members,db)
    assert meta['image_sku']=='A1' and not meta['cache_hit']
    assert observe(cfg,p,members,Store(tmp_path/'demo.db'))[1]['cache_hit']
    assert len(calls)==1
    Image.new('RGB',(12,12),'purple').save(images[0])
    assert not observe(cfg,p,members,db)[1]['cache_hit']
    assert not observe(cfg,dict(p,name='新商品名'),members,db)[1]['cache_hit']
    assert not observe(AIConfig(vision_model='other'),p,members,db)[1]['cache_hit']
    assert len(calls)==4


def test_unusable_response_no_retry_no_overwrite(tmp_path,monkeypatch):
    db=Store(tmp_path/'demo.db')
    db.upsert_products([dict(PRODUCT,images=['photo'],category=CAT)])
    db.save_draft('A','previous',[],{},[],approved=False)
    worker=GenerateWorker(db,db.create_task(['A'],'demo'),['A'],AIConfig(),force=True,mode='short_pair')
    calls=[]
    monkeypatch.setattr(engine,'prepare_images_for_vision',lambda *a,**kw:([{}],['img'],[]))
    def chat(*args,**kwargs):
        calls.append(kwargs)
        return '{}'
    monkeypatch.setattr(engine,'chat',chat)
    assert worker._process_short_pair('A',db.products(),PRODUCT,BANK)[0]=='失败'
    assert db.draft('A')['title']=='previous' and len(calls)==1
    db.save_draft('A','approved',[],{},[],approved=True)
    assert worker._process_short_pair('A',db.products(),PRODUCT,BANK)[0]=='完成'
    assert db.draft('A')['title']=='approved' and len(calls)==1


def test_review_reparses_templates_and_legacy_without_trusting_slots():
    from app.uk_audit import keyword_combo
    from app.keywords import normalized
    from app.uk_grammar import group_forms, parse_group
    rep = run(BANK)
    a, result = rep['assigned'], rep['result']
    text = result['highlight']
    assert ' on ' not in text and any(link in text for link in (' with ', ' featuring '))
    caps = dict(facts=25, search=25, distinctive=20, natural=15, novelty=10, length=5)
    assert a['score_breakdown'].keys() == caps.keys()
    assert all(0 <= value <= caps[key] for key, value in a['score_breakdown'].items())
    terms = [g['keyword'] for g in a['selected_composition']['cycle_groups']]
    assert keyword_combo(text) == frozenset(map(normalized, terms))
    for form in group_forms('Leggings for Layering', 'skinny', 'pull_on'):
        kw, attrs = parse_group(form)
        assert kw == 'leggings for layering' and set(attrs) == {'skinny','pull_on'}
    old = dict(a, writer_rule_version='v150_uk_joint_1')
    title = 'Fleece-Lined Leggings for Women, High-Waisted Full-Length Yoga Pants'
    highlight = ('Footless Design and Decorative Patch on Everyday Leggings, '
                 'Pull-On Style and Smooth Outer Finish on Winter Leggings')
    assert not pair_contract.errors(title, [highlight], old)
    assert pair_contract.errors(title, [highlight.replace('Decorative Patch','Waterproof Lining')], old)
    assert keyword_combo(highlight) == {'everyday leggings','winter leggings'}


def test_confirmed_size_range_only_and_conflicting_weight_or_footwear():
    from app.uk_facts import family_sizes
    members = [dict(sku='A'), dict(sku='B',attributes={'size':'XXL'}),
               dict(sku='C',attributes={'size_name':'3XL'})]
    p = dict(PRODUCT, name='女士大码高腰加绒裤', family_sizes=family_sizes(members,'A'))
    assert p['family_sizes'] == ['XXL','3XL']
    a = compose(p, BANK, TAGS, {}, (set(),set(),set()), set())
    assert 'Plus Size' in a['result']['title']
    for sizes in (['M','XXL'], ['3XL',''], [], ['XL']):
        f = facts_for(dict(p, family_sizes=sizes), TAGS)
        assert 'plus_size' not in f['features'] and f['review_notes']
    assert 'plus_size' not in facts_for(dict(p,name='非大码女士加绒裤'), TAGS)['features']
    with pytest.raises(AIError, match='克重'):
        facts_for(dict(p,name='加绒裤200G'), dict(TAGS,evidence='300 grams'))
    with pytest.raises(AIError, match='包脚'):
        facts_for(dict(p,name='加绒连裤袜'), TAGS)


def test_batch_reservations_and_market_signals():
    from app.uk_pair import _index, _history, _intent, _market_value
    from app.keywords import normalized
    from app.uk_audit import keyword_combo
    first = run(BANK)['result']
    title = normalized(first['title'])
    before = keyword_combo(first['highlight'])
    second = compose(PRODUCT, BANK, TAGS, {}, ({title}, set(), {before}),
                     {normalized(first['highlight'])})['result']
    assert first['title'].split(' - ')[0] != second['title'].split(' - ')[0]
    assert keyword_combo(second['highlight']) != before
    starts, ends, intents = _history({title})
    assert starts and ends and intents[_intent(first['title'])] == 1
    assert _intent('Winter Leggings for Women, High-Waisted Bottoms') == _intent(
        'High Waisted Leggings for Women, Thermal Bottoms for Everyday Wear')
    pool, signals = _index([dict(phrase='leggings', volume=1200),
                            dict(phrase='leggings', volume=1),
                            dict(phrase='tights', xiyou_subcategory='tights'),
                            dict(phrase='bottoms')], facts_for(PRODUCT,TAGS), [])
    assert 'tights' not in pool
    assert _market_value('leggings',pool,signals) > _market_value('bottoms',pool,signals)


def test_sparse_and_footed_products_keep_enough_attributes():
    product = dict(PRODUCT,name='女士秋冬加绒加厚高腰打底裤')
    tags = parse_observation(dict(category='leggings', pattern='plain', material='fleece',
                                  confidence='medium', visible=['footless','pull_on','thick']))
    r = compose(product, BANK, tags, {}, (set(),set(),set()), set())['result']
    assert 'Fleece' in r['title']
    tags = parse_observation(dict(category='tights', fit='skinny', length='footed', pattern='plain',
                                  confidence='medium', visible=['wide_band','pull_on','smooth','faux_sheer']))
    r = compose(dict(PRODUCT,name='假透肉打底袜200G中厚款'), [{'phrase':'tights'}],
                tags, {}, (set(),set(),set()), set())['result']
    assert 'Faux-Sheer' in r['title'] or 'Sheer Look' in r['title']
    assert 'Thermal' not in r['title'] and 'Leggings' not in r['title']


def test_joint_head_allocation_rechecks_edits_and_exact_separator():
    from app.uk_heads import head_of, family
    rep = run(BANK + [{'phrase':'legging'}])
    a, r = rep['assigned'], rep['result']
    title, highlight = r['title'], r['highlight']
    assert title.count(' - ') == 1 and ',' not in title
    assert 'Fleece-Lined' in title and highlight.count(', ') >= 1
    terms = [head_of(t) for t in title.split(' - ') + highlight.split(', ')]
    assert terms == a['core_words'] and len({family(t) for t in terms}) == len(terms)
    assert 'legging' not in terms
    for sep in (', ', ' – ', '-', '  -  '):
        assert pair_contract.errors(title.replace(' - ',sep), [highlight], a)
    # Changing modifiers must not conceal the same category noun.
    changed = highlight.lower().replace(terms[2], 'leggings', 1)
    assert any('大词' in err for err in pair_contract.errors(title, [changed], a))
    duplicate = title.replace('Yoga Pants', 'Yoga Leggings')
    assert any('大词' in err for err in pair_contract.errors(duplicate, [highlight], a))
    assert pair_contract.errors(title, [highlight.replace(', ', ' - ')], a)


def test_singular_only_for_shortage_and_only_from_standalone_word():
    p = dict(PRODUCT, name='女士高腰打底裤')
    tags = dict(TAGS, material='other')
    def write(extra):
        return compose(p, BANK + extra, tags, {}, (set(),set(),set()), set())
    with pytest.raises(AIError, match='不足'):
        write([dict(phrase='kids legging')])
    rep = write([dict(phrase='legging', kind='core')])
    a,r = rep['assigned'],rep['result']
    heads = a['core_words']
    assert len(set(heads)) == 4 and 'leggings' in heads[:2] and 'legging' in heads[2:]
    assert '单复数' in a['fact_evidence']['review_notes'][0]
    assert not pair_contract.errors(r['title'], [r['highlight']], a)
    assert pair_contract.errors(r['title'],[r['highlight'].lower().replace('legging style','leggings')],a)
    a['fact_evidence']['core_heads'].append('trousers')
    assert any('单复数' in err for err in pair_contract.errors(r['title'], [r['highlight']], a))


def test_footed_tights_no_wrong_category_and_legacy_grandfathered():
    tags = dict(category='tights', fit='skinny', length='footed', material='fleece',
                pattern='plain', visible=['wide_band','pull_on','smooth'], confidence='high')
    rep = compose(dict(PRODUCT,name='高腰加绒连裤袜'),BANK+[dict(phrase='tights')],
                  tags, {}, (set(),set(),set()), set())
    heads = rep['assigned']['core_words']
    assert heads[0]=='tights' and len(set(heads))==len(heads)
    assert not {'leggings','joggers','trousers','bottoms','pants'} & set(heads)
    legacy = dict(run(BANK)['assigned'], writer_rule_version='v150_uk_joint_2')
    title = 'Fleece-Lined Leggings for Women, High-Waisted Full-Length Yoga Pants'
    text = ('Smooth leggings with a close fit for everyday wear, thermal leggings '
            'with a footless design and a decorative patch')
    assert not pair_contract.errors(title,[text],legacy)
    assert pair_contract.errors(title,[text.replace('a close fit','a loose fit')],legacy)


def test_garment_family_identity_and_thermal_overlap():
    from app.uk_heads import family, head_of, thermal_overlap, validate_heads
    assert head_of('HIGH-WAISTED Yoga Pants') == 'pants'
    assert head_of('Everyday Base Layers for Women') == 'base layers'
    assert head_of('Fleece-Lined Leggings for Women') == 'leggings'
    assert family(head_of('Legging Style')) == 'leggings'
    assert not head_of('tights and leggings')
    assert thermal_overlap('Thermals, thermal tights')
    assert not thermal_overlap('Thermal tights and a plain finish')
    assert validate_heads(['leggings','bottoms','pants','leggings'],
                          ['leggings','bottoms','yoga pants','thermals'])


def test_bank_can_use_both_short_and_audience_last_queries():
    from app.uk_pair import _anchor, _index
    from app.uk_grammar import title_parts
    from app.uk_heads import select_heads
    f = facts_for(PRODUCT, TAGS)
    rows = [dict(phrase=t) for t in ('warm leggings', 'thermal leggings women',
                                    'kids thermal leggings women')]
    f['core_heads'] = select_heads(f, rows)
    parts = [list(title_parts(f, first)) for first in (True, False)]
    pool, _ = _index(rows, f, parts)
    assert set(pool) == {'warm leggings','thermal leggings women'}
    assert _anchor('Thermal Leggings for Women',pool) == 'thermal leggings women'
    assert _anchor('Warm Leggings for Women',pool) == 'warm leggings'


def test_dynamic_four_clauses_reparse_and_block_same_head_with_new_modifier():
    from app.uk_grammar import parse_group
    from app.uk_facts import REVISION, FIXED_HEADS_REVISION
    from app.uk_heads import select_heads
    obs = dict(TAGS, visible=['wide_band','pull_on','smooth','faux_sheer','footless'])
    facts = facts_for(dict(PRODUCT, name='高腰假透肉加绒打底裤'), obs)
    facts['core_heads'] = select_heads(facts, BANK)
    a = dict(writer_rule_version=REVISION, fact_evidence=facts, vision_tags=obs)
    title = "Women's Faux-Sheer Fleece-Lined Leggings - Warm Pants for Everyday Wear"
    text = ('Base layers with a footless design, bottoms with a pull-on style, '
            'full-length thermals, tights with a smooth outer finish')
    no_link = "Women's Faux-Sheer Fleece-Lined Leggings - High-Waisted Slim-Fit Pants"
    assert any('for' in message and 'with' in message
               for message in pair_contract.errors(no_link, [text], a))
    too_short = 'Faux-Sheer Fleece-Lined Leggings for Women - High-Waisted Slim-Fit Pants'
    assert any('至少四个词' in e for e in pair_contract.errors(too_short, [text], a))
    assert not pair_contract.errors("Women's Faux-Sheer Fleece-Lined Leggings - Slim-Fit Pants with a High Waist", [text], a)
    assert pair_contract.errors("Women's Faux-Sheer Fleece-Lined Leggings - Slim-Fit Pants with Pockets", [text], a)
    assert all(len(parse_group(x)[1]) == 1 for x in text.split(', '))
    assert not pair_contract.errors(title, [text], a)
    assert pair_contract.errors(title, [text.replace('tights', 'leggings')], a)
    assert pair_contract.errors(title, [text.replace('tights', 'bottoms')], a)
    assert pair_contract.errors(title, [text], dict(a, writer_rule_version=FIXED_HEADS_REVISION))


def test_dynamic_head_count_and_shared_context_do_not_trigger_singular():
    from app.uk_heads import shared_core_phrase
    assert shared_core_phrase('Base Layers for Everyday Wear')
    assert not shared_core_phrase('High Waisted Thermal Leggings')
    assert not shared_core_phrase('Christmas Base Layers')
    # Four distinct, compatible heads suffice for this sparse product.
    tags = dict(category='leggings', pattern='plain', material='fleece', fit='other',
                length='other', confidence='medium', visible=['footless','pull_on','thick'])
    rows = BANK + [dict(phrase='legging'),dict(phrase='high waisted leggings for women')]
    sparse = compose(dict(PRODUCT,name='加绒加厚高腰女裤'), rows, tags, {},
                     (set(),set(),set()), set())['assigned']
    assert len(sparse['selected_composition']['cycle_groups']) == 2
    assert 'legging' not in sparse['core_words']
    rich = run(BANK+[dict(phrase='legging')])['assigned']
    assert len(rich['selected_composition']['cycle_groups']) >= 3
    assert 'legging' not in rich['core_words']


def test_distinct_verification_pass_runs_before_inflecting(monkeypatch):
    import app.uk_pair as joint
    real = joint._cycles
    def truncated(*args, **kwargs):
        if kwargs['exhaustive']:
            yield from real(*args, **kwargs)
    monkeypatch.setattr(joint, '_cycles', truncated)
    rep = run(BANK+[dict(phrase='legging')], visible=['footless', 'pull_on'])
    assert 'legging' not in rep['assigned']['core_words']


def test_audience_variants_and_legacy_dash_drafts():
    from app.uk_pair import _history
    from app.uk_facts import FIXED_HEADS_REVISION
    starts, ends, _ = _history({"Women's Fleece-Lined Leggings - High-Waisted Yoga Pants",
                                'Fleece-Lined Leggings for Women - High-Waisted Yoga Pants'})
    assert starts['fleece lined leggings'] == ends['high waisted yoga pants'] == 2
    rep = run(BANK)
    old = dict(rep['assigned'], writer_rule_version=FIXED_HEADS_REVISION)
    old['fact_evidence'] = dict(old['fact_evidence'], revision=FIXED_HEADS_REVISION)
    title = 'Fleece-Lined Leggings for Women - Slim-Fit Yoga Pants with a High Waist'
    hl = ('Bottoms with a decorative patch and a smooth outer finish, '
          'full-length thermals with a footless design for layering')
    assert not pair_contract.errors(title, [hl], old)
