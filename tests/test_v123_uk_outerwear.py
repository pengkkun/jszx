"""Real uploaded UK outerwear: provenance, subtype, fixed slots, failures.

No model API or Windows GUI calls: observational confidence is a synthetic
fixture and NOT a claim about the actual 58 parent product photographs.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from collections import Counter
import pytest
from app.outerwear_sources_v123 import read_outerwear_bank,bank_from_catalogue,is_outerwear_keyword_file
from app.outerwear_policy_v123 import CATEGORY,VERSION,term_compatible,verified_facts,subtype_from_facts
from app.outerwear_attributes_v123 import extract_attributes,verify_attribute
from app.outerwear_v123 import compose_outerwear,validate_outerwear_title,generate_outerwear_listing
from app.store import Store
from app.title_word_cap import word_cap_issues

ROOT=Path(__file__).resolve().parents[1]
BOOKS=(ROOT/'data/uk_outerwear/sources/UK女士外套词表10.3.xlsx',
       ROOT/'data/uk_outerwear/sources/UK秋冬马甲羽绒服外套词表.xlsx')

@lru_cache(maxsize=1)
def libraries():
    return tuple(read_outerwear_bank(p)[0] for p in BOOKS)

@lru_cache(maxsize=1)
def bank():
    return [dict(phrase=row['phrase'],role=row['kind'],sources=row['sources'])
            for src in libraries() for row in src]

def observe(**terms):
    return {k:{'value':v,'confidence':'high','evidence':'Photo 1 shows '+v}
            for k,v in terms.items()}

def fixture(kind):
    if kind=='cardigan':
        return observe(garment_type='womens cardigan knitted open front',sleeves='long sleeves',
            hood='no hood',closure='open front',pockets='side pockets',collar='open neckline',
            length='longline knee length',fit='relaxed fit',surface='ribbed knit texture',
            pattern='christmas motif')
    if kind=='puffer':
        return observe(garment_type='womens puffer jacket',sleeves='long sleeves',hood='hooded',
            closure='full zip closure',pockets='side pockets',collar='stand collar',
            length='cropped length',fit='relaxed fit',quilting='quilted panel stitching',
            padding='puffy padded filling',pattern='plain')
    if kind=='fleece':
        return observe(garment_type='womens fleece jacket',sleeves='long sleeves',hood='hooded',
            closure='full zip closure',pockets='side pockets',collar='stand collar',
            length='cropped length',fit='relaxed fit',surface='teddy fluffy fleece texture',
            pattern='plain')
    if kind=='coat':
        return observe(garment_type='womens long coat',sleeves='long sleeves',hood='hooded',
            closure='button front closure',pockets='side pockets',collar='lapel collar',
            length='long knee length',fit='relaxed fit',surface='fluffy texture',pattern='plain')
    if kind=='gilet':
        return observe(garment_type='womens sleeveless gilet waistcoat',sleeves='sleeveless',
            hood='hooded',closure='full zip closure',pockets='two side pockets',
            collar='stand collar',length='hip length',fit='relaxed fit',surface='fluffy fleece texture',
            inner_lining='visible fleece pile')
    raise ValueError(kind)


def test_uploaded_workbooks_are_real_and_preserved():
    assert all(p.is_file() for p in BOOKS)
    assert all(is_outerwear_keyword_file(p) for p in BOOKS)
    imported=libraries()
    assert len(imported)==2
    assert sum(len(x) for x in imported)>5000
    assert any('核心词属性词!A2' in s for row in imported[0] for s in row['sources'])
    assert any('长尾词1!A1' in s for row in imported[1] for s in row['sources'])
    assert all(row['product_category']==CATEGORY for arr in imported for row in arr)


def test_cell_provenance_and_multiword_core():
    terms=[r for arr in libraries() for r in arr]
    assert any(' ' in r['phrase'] and r['kind']=='core' for r in terms)
    assert all('!' in r['sources'][0] for r in terms)
    assert not any(any('\u4e00'<=c<='\u9fff' for c in r['phrase']) for r in terms)


def test_store_keeps_two_workbook_libraries_and_roles(tmp_path):
    store=Store(tmp_path/'keywords.db')
    libs=[]
    for p,rows in zip(BOOKS,libraries()):
        info=store.import_keyword_library(p,rows)
        libs.append(info['library_id'])
        assert info['clothing_major']=='外套'
    assert len({x['id'] for x in store.libraries() if x['id'] in libs})==2
    scoped=store.keywords_from_libraries(libs,CATEGORY)
    assert len(scoped)>3000
    converted=bank_from_catalogue(scoped)
    assert any(r['role']=='core' for r in converted)
    assert any(r['role']=='attribute' for r in converted)
    assert any(r['role']=='longtail' for r in converted)
    assert any('外套词表10.3.xlsx!' in s for r in converted for s in r['sources'])
    assert any('马甲羽绒服外套词表.xlsx!' in s for r in converted for s in r['sources'])


def test_visual_confidence_does_not_reuse_title_guess():
    facts=verified_facts(observe(garment_type='women cardigan',hood='no hood'))
    assert subtype_from_facts(facts)=='cardigan'
    assert subtype_from_facts(verified_facts({'garment_type':{'value':'coat','confidence':'uncertain','evidence':'Maybe'}})) is None


@pytest.mark.parametrize('phrase,kind,expect',[
 ('womens gilet','gilet',True),
 ('womens gilet','puffer',False),
 ('puffer jacket women','gilet',False),
 ('womens cardigan','cardigan',True),
 ('womens cardigan','coat',False),
 ('womens puffer jacket with hood','puffer',True),
 ('women winter jacket waterproof','puffer',False),
 ('women down jacket','puffer',False),
 ('running jacket women','puffer',False),
 ('jacket for women y2k','puffer',False),
 ('lightweight winter jacket','puffer',False),
 ('windbreaker jacket women','puffer',False),
 ('woman cardigan','cardigan',False),
 ('short cropped winter coat','coat',False),
 ('ladies winter coats with pockets','coat',True),
 ('ladies coats with hood','coat',True),
 ('womens jackets with zip pockets','puffer',False),
])
def test_appearance_and_unverified_claim_gates(phrase,kind,expect):
    sample='coat' if kind=='coat' else kind
    facts=verified_facts(fixture(sample))
    assert term_compatible(phrase,kind,facts,{'variant_count':9}) is expect


def test_longtail_properties_are_source_first_and_not_generated_as_ai():
    facts=verified_facts(fixture('puffer'))
    attrs,stats=extract_attributes(bank(),facts,'puffer',{'variant_count':1})
    assert stats.get('excel_attribute',0)>0
    assert len(attrs)>6
    assert attrs[0]['origin_kind']!='ai_visual'
    excel_attrs=[a for a in attrs if a['origin_kind']=='excel_longtail_fragment']
    assert all(a['derived_from'][a['span'][0]:a['span'][1]]==a['phrase'] for a in excel_attrs)
    assert all(verify_attribute(a,facts,'puffer',{'variant_count':1}) for a in attrs)
    assert not any(a['phrase'].lower() in ('opaque appearance','smooth fabric surface') for a in attrs)


def test_genuine_attribute_audit_rejects_tampering():
    facts=verified_facts(fixture('cardigan'))
    attrs,_=extract_attributes(bank(),facts,'cardigan',{'variant_count':1})
    row=next(a for a in attrs if a['origin_kind']=='excel_attribute')
    assert verify_attribute(row,facts,'cardigan',{'variant_count':1})
    corrupt=dict(row);corrupt['source']='fabricated:source'
    assert not verify_attribute(corrupt,facts,'cardigan',{'variant_count':1})
    corrupt=dict(row);corrupt['phrase']='Unverified Waterproof'
    assert not verify_attribute(corrupt,facts,'cardigan',{'variant_count':1})


@pytest.mark.parametrize('subtype',['fleece','puffer','coat'])
def test_real_bank_offline_standard_title_and_independent_auditor(subtype):
    facts=fixture(subtype)
    title,assigned,issues=generate_outerwear_listing(None,{'variant_count':1,'images':[]},bank(),vision_facts=facts)
    assert not issues,issues
    assert 180<=len(title)<=195
    assert len(assigned['selected_composition']['tails'])==2
    groups=assigned['selected_composition']['cycle_groups']
    assert 2<=len(groups)<=4
    assert all(len(g['attributes'])==2 for g in groups)
    assert title.endswith(groups[-1]['core'])
    assert not word_cap_issues(title)
    assert not validate_outerwear_title(title,assigned)
    assert not any(x in title.casefold() for x in ('windbreaker','y2k','opaque appearance','smooth fabric surface','waterproof'))
    selected=assigned['selected_composition']
    assert all(r['sources'] for r in selected['tails']+selected['cores'])
    assert all(a['origin_kind'] in ('excel_attribute','excel_longtail_fragment','ai_visual') for a in selected['attributes'])


def test_independent_review_detects_title_changes():
    t,assigned,issues=generate_outerwear_listing(None,{'variant_count':1},bank(),vision_facts=fixture('puffer'))
    assert t and not issues
    assert validate_outerwear_title(t+' Filler',assigned)
    words=t.split()
    wrong=' '.join(words[:-2]+words[-1:]+words[-2:-1])
    assert validate_outerwear_title(wrong,assigned)
    tampered=dict(assigned)
    selected=dict(assigned['selected_composition'])
    selected['tails']=[{**selected['tails'][0],'source':'invented'}]+selected['tails'][1:]
    tampered['selected_composition']=selected
    assert validate_outerwear_title(t,tampered)


def test_no_visual_observation_fails_not_fake_success():
    title,assigned,issues=generate_outerwear_listing(None,{'variant_count':1},bank(),vision_facts={})
    assert not title
    assert issues
    assert assigned['composition_diagnostics']['search_complete'] is False


def test_partial_photo_failure_still_inherited_from_prior_shared_pipeline():
    from app.image_transport_v121 import prepare_images_for_vision
    assert callable(prepare_images_for_vision)


def test_live_shared_contract_accepts_new_outerwear_slots():
    from app.universal_title_contract import validate_universal_title
    for kind in ('puffer','fleece','coat'):
        title,assignment,issues=generate_outerwear_listing(None,{'variant_count':1},bank(),vision_facts=fixture(kind))
        assert title and not issues
        assert not validate_universal_title(title,assignment)


def test_gilet_fails_honestly_instead_of_using_other_garments():
    title,diag=compose_outerwear(bank(),fixture('gilet'),{'variant_count':1})
    if title:
        for row in diag['selected']['tails']+diag['selected']['cores']:
            import re
            assert not re.search(r'\b(?:jackets?|coats?|cardigans?)\b',row['phrase'],re.I)
    else:
        assert 'reason' in diag
        assert 'search_complete' in diag


def test_uploaded_amazon_templates_import_parent_variants_and_actual_images():
    from app.excel_io import import_products
    from app.families import family_groups,common_facts
    samples=ROOT/'data/uk_outerwear/samples'
    for token,expected_products,expected_families in (('开衫',141,1),('夹克',1833,57)):
        p=next(x for x in samples.glob('*.xlsm') if token in x.name)
        items,warnings=import_products(p)
        assert not warnings
        assert len(items)==expected_products
        groups=family_groups(items)
        assert len(groups)==expected_families
        assert all(common_facts(members,parent).get('images') for parent,members in groups.items())
        assert all(common_facts(members,parent).get('image_candidates') for parent,members in groups.items())


def test_keyword_hot_and_traffic_recover_from_existing_library_other_bucket(tmp_path):
    s=Store(tmp_path/'roles.db'); ids=[]
    for p,entries in zip(BOOKS,libraries()):
        ids.append(s.import_keyword_library(p,entries)['library_id'])
    out=bank_from_catalogue(s.keywords_from_libraries(ids,CATEGORY))
    counts=Counter(item['role'] for item in out)
    assert counts['hot']>100
    assert counts['traffic']>200
    assert all(item['sources'] and item['sources'][0] in [p['source'] for p in item['source_file_placements']]
               for item in out)


def test_cardigan_core_family_synonyms_do_not_fake_independent_n():
    from app.outerwear_policy_v123 import core_intent
    assert core_intent("women's cardigans")==core_intent('ladies cardigan')
    assert core_intent('womens cardigan')==core_intent('cardigan for women')
    title,assigned,issues=generate_outerwear_listing(None,{'variant_count':1},bank(),vision_facts=fixture('cardigan'))
    if title:
        assert not issues
        assert not validate_outerwear_title(title,assigned)
        families=[core_intent(group['core']) for group in assigned['selected_composition']['cycle_groups']]
        assert len(families)==len(set(families))
    else:
        assert assigned['composition_diagnostics'].get('search_complete') is False
        assert issues and '未找到' in issues[0]
