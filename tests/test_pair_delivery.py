import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook

from app import pair_contract, short_pair_v150 as engine
from app.excel_io import export_template
from app.sleepwear_v089 import manual_override_valid
from app.store import Store
from app.worker import GenerateWorker

CAT = 'UK女士保暖裤'
TITLE = 'Women High Waisted Thermal Leggings Fleece Lined Winter Stretch Pants'
PRODUCT = dict(name='女士加绒高腰修身打底裤', category=CAT, selected_keyword_category=CAT,
               attributes={}, images=['https://example.invalid/1.png'])


@pytest.mark.parametrize('rev,low', [(engine.V150_REVISION,110), ('v142_short_pair_comma_groups',120)])
def test_pair_approval_and_template(tmp_path, rev, low):
    store = Store(tmp_path/'test.db')
    store.upsert_products([dict(PRODUCT,sku='P')])
    assigned = {'writer_rule_version':rev}
    for length in (low-1,126):
        store.save_draft('P',TITLE,['x'*length],assigned,[])
        with pytest.raises(ValueError,match='亮点'):
            store.manual_approve_draft('P')
    for length in (low,125):
        hl = 'x'*length
        store.save_draft('P',TITLE,[hl],assigned,[])
        with pytest.raises(ValueError,match='亮点'):
            store.manual_approve_draft('P',expected_bullets=['changed'])
        store.manual_approve_draft('P',expected_title=TITLE,expected_bullets=[hl])
        d=store.draft('P')
        assert manual_override_valid(d)
        assert not manual_override_valid(dict(d,bullets=['y'*length]))
    book=Workbook()
    sh=book.active
    sh.title='Template'
    sh.append(['Instructions'])
    sh.append([])
    sh.append([])
    sh.append(['SKU','Parentage Level','Parent SKU','Item Highlight','Item Name','Bullet Point'])
    sh.append(['contribution_sku#1.value','parentage_level#1.value','child_parent_sku_relationship#1.parent_sku',
               'item_highlight#1.value','item_name#1.value','bullet_point#1.value'])
    sh.append(['EXAMPLE','Parent','','Example highlight','Example title'])
    sh.append(['P','Parent','','old','old','keep'])
    sh.append(['C','Child','P','old','old','=1+2'])
    src,dest=tmp_path/'in.xlsx',tmp_path/'out.xlsx'
    book.save(src)
    report=export_template(src,dest,store.drafts(),copy_mode='long_title',sync_variations=True,clear_item_highlight=True)
    assert report['rows']==2 and report['families_written']==1 and not report['unmatched_skus']
    saved=load_workbook(dest).active
    for i in (7,8):
        assert saved[f'D{i}'].value==hl and saved[f'E{i}'].value==TITLE
    assert saved['F8'].value=='=1+2' and load_workbook(src).active['D7'].value=='old'
    sh['D4']='unrelated'
    sh['D5']='unrelated'
    book.save(src)
    with pytest.raises(ValueError, match='Item Highlight'):
        export_template(src,tmp_path/'bad.xlsx',store.drafts(),copy_mode='long_title')
    assert not (tmp_path/'bad.xlsx').exists()


def test_parallel_allocation_and_restart(tmp_path, monkeypatch):
    store=Store(tmp_path/'parallel.db')
    products=[dict(PRODUCT,sku=sku) for sku in ('P01','P02')]
    store.upsert_products(products)
    rows=[]
    for kind, terms in [('attribute','High Waisted|Side Pockets|Fleece Lined|Stretch Fit|Elastic Waist|Full Length|Soft Touch|Tummy Control|Waterproof|Lace Trim'),
                        ('longtail',TITLE+'|Women Thermal High Waist Leggings Fleece Lined Stretch Winter Tights|High Waist Yoga Leggings|Thermal Tights|Warm Leggings|Gym Leggings|Workout Leggings|Tummy Control Leggings|Soft Winter Leggings|Running Leggings Women')]:
        rows.extend({'phrase':t,'kind':kind,'sources':['demo']} for t in terms.split('|'))
    ready=Barrier(2)
    def chat(*args,**kwargs):
        ready.wait(timeout=8)
        return json.dumps(dict(category='leggings',fit='skinny',material='fleece',pattern='plain',
                               length='full',holiday='none',confidence='high'))
    monkeypatch.setattr(engine, 'prepare_images_for_vision',lambda *a,**k:([{}],['image'],[]))
    monkeypatch.setattr(engine, 'chat',chat)
    skus=[p['sku'] for p in products]
    cfg=SimpleNamespace(vision_model='mock',model='mock')
    worker=GenerateWorker(store,store.create_task(skus,'demo'),skus,cfg,mode='short_pair')
    with ThreadPoolExecutor(2) as pool:
        outcomes=list(pool.map(lambda p:worker._process_short_pair(p['sku'],[p],p,rows),products))
    assert all(x[0]=='完成' for x in outcomes),outcomes
    drafts=store.drafts()
    assert len({d['title'] for d in drafts})==2
    assert len({d['bullets'][0] for d in drafts})==2
    for d in drafts:
        assert not pair_contract.errors(d['title'],d['bullets'],d['assigned'])
        assert 'lace' not in d['bullets'][0].lower()
        store.manual_approve_draft(d['sku'])
    new=GenerateWorker(store,2,[],cfg,mode='short_pair')
    titles, _, combos = new._allocations(CAT,'other')
    assert len(titles)==len(combos)==2
    assert len(new._allocations(CAT,'P01')[0])==1
    assert not new._allocations('DE女士保暖裤','other')[0]


def test_claim_evidence_survives_allocation_and_review():
    tags = engine.parse_tags({'category': 'leggings'})
    rows = [{'phrase': 'Water Resistant Leggings', 'kind': 'longtail'}]
    for name, supported in [('女士打底裤', False), ('女士防泼水抽绳打底裤', True)]:
        slots, _, info = engine.build_slots(rows, {'name': name}, tags, CAT)
        assert any(r['phrase'] == rows[0]['phrase'] for r in slots['tails']) == supported
        assigned = {'writer_rule_version': engine.V150_REVISION,
                    'fact_evidence': info['facts']['evidence']}
        text = 'Water Resistant Drawstring ' + 'x' * 85
        assert bool(pair_contract.errors(TITLE, [text], assigned)) != supported
