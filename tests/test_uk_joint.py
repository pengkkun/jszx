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
    assert 'Yoga Pants' in r['title'] and 'Fleece-Lined' in r['title']
    assert set(a['source_notes'][0]['sources']) == {'xiyou_system','personal'}
    assert not pair_contract.errors(r['title'], [r['highlight']], a)
    assert len(a['selected_composition']['cycle_groups']) == 2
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
