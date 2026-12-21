from app.source_tail_v132 import gender_variant, verify_gender_variant, first_tail_issues, order_gender_first, remove_gender
from app.outerwear_policy_v123 import verified_facts
from app.outerwear_attributes_v123 import extract_attributes, verify_attribute
from app.layout import recognize_layout
from app.excel_io import import_products, export_template
from app.llm import AIConfig
from openpyxl import Workbook, load_workbook


def test_gender_deletion_source_and_first_slot():
    row={'phrase':"Jackets for Women UK",'role':'longtail','sources':['bank.xlsx!Sheet!A1']}
    derived=gender_variant(row)
    assert derived['phrase']=='Jackets UK' and derived['sources']==row['sources']
    assert verify_gender_variant(derived)
    assert not verify_gender_variant(dict(derived,phrase='Coats UK'))
    assert remove_gender("Women's Warm Long Coats")=='Warm Long Coats'
    assert remove_gender('Jackets for Women')=='' # one-word remainder is not a longtail
    assert first_tail_issues([derived,row])
    assert not first_tail_issues(order_gender_first(derived,row))


def test_attribute_from_donor_with_unwanted_claim():
    f=verified_facts({k:{'value':v,'confidence':'high','evidence':v} for k,v in dict(garment_type='puffer jacket',sleeves='long sleeves',pockets='side pockets',length='hip length').items()})
    bank=[dict(phrase='Women Waterproof Jackets Long Sleeve Side Pockets',role='longtail',sources=['bank.xlsx!Sheet!A1'])]
    rows,_=extract_attributes(bank,f,'puffer')
    fragments=[r for r in rows if r['origin_kind']=='excel_longtail_fragment']
    assert {r['phrase'] for r in fragments}=={'Long Sleeve','Side Pockets'}
    assert all(verify_attribute(r,f,'puffer') for r in fragments)
    assert not verify_attribute(dict(fragments[0],span=[0,3]),f,'puffer')


def test_title_sheet_reordered_and_mislabeled_extension(tmp_path):
    p=tmp_path/'titles.xls'; w=Workbook(); s=w.active
    s.append(['代理链接 1','父SKU','产品名称','S3图片链接 2','SKU','商品链接','S3图片链接 1','图片缩略图 1'])
    s.append(['https://example.com/proxy.jpg','','Parent','https://example.com/b.jpg','P','https://example.com/product','https://example.com/a.jpg','thumbnail'])
    s.append(['','P','Child','','C','','https://example.com/c.jpg',''])
    w.save(p)
    rows,warnings=import_products(p)
    assert len(rows)==2
    assert rows[0]['sku']=='P' and rows[1]['parent_sku']=='P'
    assert rows[0]['source_url']=='https://example.com/product'
    assert rows[0]['attributes']['title_sheet_import']
    assert 'https://example.com/a.jpg' in rows[0]['images']
    assert 'https://example.com/proxy.jpg' in rows[0]['images']


def test_localized_highlights_not_bullets():
    r=recognize_layout([['Bullet Point 1','Artikel-Highlight','SKU','Artikelname']])
    assert r['columns']['item_highlight']==1 and r['columns']['name']==3
    assert 'item_highlight' not in recognize_layout([['SKU','Title','Item Highlight','Product Highlight']])['columns']
    assert 'item_highlight' not in recognize_layout([['SKU','Title','Bullet Point 1']])['columns']


def test_dynamic_clear_export_io(tmp_path,monkeypatch):
    # Isolate column writing, not title policy correctness.
    import app.universal_title_contract as contract
    monkeypatch.setattr(contract,'validate_universal_title',lambda *a,**k:[])
    import app.sleepwear_v089 as sleep
    monkeypatch.setattr(sleep,'manual_override_valid',lambda d:True)
    p=tmp_path/'back.xlsx'; out=tmp_path/'out.xlsx';w=Workbook();s=w.active
    s.append(['Artikel-Highlight','SKU','Artikelname','Bullet Point 1','x','y','z','H unchanged'])
    s.append(['clear','P','old','bullet','','','','preserve']);s.append(['keep','Q','other','bullet','','','','keep H'])
    w.save(p)
    title='A'*180
    export_template(p,out,[{'sku':'P','title':title,'approved':True,'assigned':{}}],copy_mode='long_title',clear_item_highlight=True)
    ws=load_workbook(out).active
    assert ws['A2'].value in (None,'') and ws['C2'].value==title and ws['D2'].value=='bullet' and ws['H2'].value=='preserve'
    assert ws['A3'].value=='keep'


def test_defaults():
    c=AIConfig()
    assert c.base_url=='https://api.deepseek.com'
    assert c.model=='deepseek-flash' and c.vision_model=='deepseek-flash'


def test_outerwear_tail_derived_and_role_preserved():
    from app.outerwear_v123 import all_candidates, _pair_pool
    f=verified_facts({k:{'value':v,'confidence':'high','evidence':v} for k,v in dict(garment_type='jacket',closure='full front zip',pockets='side pockets',length='hip length').items()})
    bank=[dict(phrase=p,role=r,sources=[f'bank.xlsx!Sheet!A{i}']) for i,(p,r) in enumerate([('Women Jackets Full Zip','longtail'),('Ladies Jackets With Pockets','hot'),('Jacket','core')],1)]
    tails,cores,_=all_candidates(bank,'jacket',f)
    assert any(t['phrase']=='Jackets With Pockets' and verify_gender_variant(t) for t in tails), tails
    assert not any(c['phrase']=='Ladies Jackets With Pockets' for c in cores)
    pairs,_=_pair_pool(tails)
    assert pairs and all(not first_tail_issues([a,b]) for _,a,b in pairs)
    assert any(b.get('audience_derivation_v132') for _,a,b in pairs)
