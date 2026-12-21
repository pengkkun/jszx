"""Task 54: recorded vision-field fixtures, not live-image or API verification.

The original log had no raw photo pixels. These high-confidence fields came
from the task log; they must not be used as evidence for unrelated products.
"""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from app.sleepwear_v089 import _evidence, generate_pyjamas_listing, load_bank, validate_pyjamas_title
from app.sleepwear_fact_copy_v097 import compose_fact_title,validate_fact_plan,fact_title_issues

FIXTURES=json.loads((Path(__file__).parent/'fixtures'/'task54_vision_samples.json').read_text(encoding='utf-8'))
CORE=[x for x in load_bank() if x.get('role')=='core']
assert CORE

@pytest.mark.parametrize('key,expected',[
    ('blue_flower_pending',['Flower','Pockets','Round Neck']),
    ('bonne_nuit_confirmed',['Bonne Nuit','Chest Pocket','Piped']),
])
def test_actual_task54_facts_produce_180_to_195_char_non_colour_title(key,expected):
    visual=_evidence(FIXTURES[key])
    result=compose_fact_title(visual,CORE,'unverified')
    candidate=result['candidate']
    assert candidate, result
    title=candidate['title']
    assert 180 <= len(title) <= 195,(title,len(title))
    for detail in expected:
        assert detail.casefold() in title.casefold(),title
    for banned in ('Christmas','Cotton','Silk','Track Suit','Cream','Orange','Blue'):
        assert banned.casefold() not in title.casefold(),title
    assert not fact_title_issues(title,visual,'unverified')
    assigned={'writer_rule_version':'v099_uk_womens_pyjamas_task54_image_detail_rescue',
        'vision_facts':FIXTURES[key], 'v097_fact_plan':candidate['plan'],
        'v097_core_sources':CORE, 'variant_colour_scope':'unverified'}
    assert not validate_fact_plan(title,assigned)
    assert not [e for e in validate_pyjamas_title(title,assigned) if e.startswith('错误：')]


def test_task54_title_does_not_survive_removing_its_print_evidence():
    visual=_evidence(FIXTURES['bonne_nuit_confirmed'])
    item=compose_fact_title(visual,CORE,'unverified')['candidate']
    assert item
    tampered={k:dict(v) for k,v in FIXTURES['bonne_nuit_confirmed'].items()}
    for k in ('theme','pattern','motif'):
        tampered[k]['value']='plain without writing or flowers'
    record={'vision_facts':tampered,'v097_fact_plan':item['plan'],'v097_core_sources':CORE,
            'variant_colour_scope':'unverified'}
    assert validate_fact_plan(item['title'],record)


@pytest.mark.parametrize('key,confirmed',[
    ('blue_flower_pending',False),('bonne_nuit_confirmed',True)
])
def test_task54_actual_generation_path_creates_full_draft_with_correct_review_state(key,confirmed):
    import app.sleepwear_v089 as writer
    import app.title_rules_v095 as rules
    facts=FIXTURES[key]
    bank=load_bank()
    def mock_chat(*args,**kw):return json.dumps(facts)
    # Force the historical failing double-tail path so the local rescue is
    # exercised against the actual 54 evidence and real exported keyword bank.
    with patch.object(writer,'chat',side_effect=mock_chat),\
         patch.object(writer,'_image_content',return_value={'type':'image_url','image_url':{'url':'https://example.com/mock.jpg'}}),\
         patch.object(rules,'search_pairs',return_value={'candidate':None,'partial':None,
                     'diagnostics':{'reason':'historical task54 core overlap'}}):
        title,assigned,issues=generate_pyjamas_listing(
            SimpleNamespace(vision_model='offline',model='offline',api_key=''),
            {'category':'PAJAMAS','images':['https://example.com/mock.jpg'],
             'name':'Womens Pyjamas Set with Button Front','original_title':'Womens Pyjamas Set',
             'attributes':{},'family_members':[]}, bank)
    assert 180<=len(title)<=195,(title,issues)
    assert assigned.get('v097_fact_plan')
    assert assigned.get('v098_category_review_required') is (not confirmed)
    blocking=[x for x in issues if x.startswith('错误：')]
    if confirmed:
        assert not blocking,blocking
        assert 'Bonne Nuit' in title
    else:
        assert blocking and all('尚未证实睡衣' in x for x in blocking),blocking


def test_image_wording_cannot_be_forged_for_other_print_or_pocket():
    visual=_evidence(FIXTURES['bonne_nuit_confirmed'])
    assert fact_title_issues('Womens Two Piece Pyjama Set, Christmas Tree Print',visual)
    record={k:dict(v) for k,v in FIXTURES['bonne_nuit_confirmed'].items()}
    record['pockets']['value']='no pockets visible'
    visual2=_evidence(record)
    assert not any('Chest Pocket' in x['text'] for x in
                   __import__('app.sleepwear_fact_copy_v097',fromlist=['_options'])._options(visual2,'unverified')['pocket'])
