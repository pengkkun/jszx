"""v0.10.30: prevent recurrence of beam, double-tail and review regressions.

All inputs are local synthetic facts or saved textual logs; none are image
observations newly verified against actual product photographs.
"""
from collections import Counter
from pathlib import Path
from functools import lru_cache
import json

import pytest
import app.outerwear_v123 as writer
from app.outerwear_policy_v123 import verified_facts, subtype_from_facts, term_compatible
from app.outerwear_sources_v123 import read_outerwear_bank

ROOT=Path(__file__).resolve().parents[1]


def _state(features,score):
    return {'length':125,'used':frozenset(features),
            'core_families':frozenset(('jacket',)),
            'ai_count':0,'score':score}


def test_beam_keeps_distinct_fact_occupancy_at_same_length():
    candidates=[_state(('hood',),100), _state(('hood',),99),
                _state(('pockets',),40)]
    got=writer._bucket_beam(candidates,2)
    assert len(got)==2
    assert {s['used'] for s in got}=={frozenset(('hood',)),frozenset(('pockets',))}


def test_fleece_lining_does_not_erase_a_different_tail_teddy_surface():
    first='fleece lined jacket'
    second='teddy jacket'
    occupied=writer._modifiers(first)|writer._modifiers(second)
    assert 'lining' in occupied and 'fleece_surface' in occupied


def test_attribute_pair_options_never_repeat_the_same_feature_within_pair():
    attrs=[]
    for i,feature in enumerate(('sleeve','closure_zip','pockets','collar')):
        attrs.append({'phrase':f'Tested {feature}',
                      'feature':feature, 'origin_kind':'excel_attribute',
                      'priority':10-i})
    pairs=writer._attr_pair_options(attrs,frozenset(),20)
    assert len(pairs)==6
    assert all(a['feature']!=b['feature'] for _,_,a,b in pairs)


def test_denim_with_fleece_trim_not_mislabeled_as_whole_teddy_jacket():
    fixture=json.loads((ROOT/'tests/fixtures/task82_denim_visual_regression.json').read_text(encoding='utf8'))
    fields={k:{'value':v,'confidence':'high','evidence':'Recorded observation '+v}
            for k,v in fixture['task82'].items()}
    facts=verified_facts(fields)
    assert subtype_from_facts(facts)=='denim_jacket'
    for phrase in ('Womens Teddy Outerwear','Teddy Fleece Jacket','Teddy Bear Jackets','Sherpa Jacket'):
        assert not term_compatible(phrase,'denim_jacket',facts,{'variant_count':9}),phrase
    assert term_compatible('denim jackets for women','denim_jacket',facts,{'variant_count':9})


@lru_cache(maxsize=1)
def _bank():
    bank=[]
    for filename in ('UK女士外套词表10.3(1).xlsx','UK秋冬马甲羽绒服外套词表.xlsx'):
        rows,_=read_outerwear_bank(ROOT/'data/uk_outerwear/sources'/filename)
        bank.extend({'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']}
                    for r in rows)
    return bank


def test_task82_saved_vision_replay_only_publishes_independently_approved_title():
    saved=json.loads((ROOT/'tests/fixtures/task82_denim_visual_regression.json').read_text(encoding='utf8'))
    facts={key:{'value':value,'confidence':'high','evidence':'Saved Task82 text '+value}
           for key,value in saved['task82'].items()}
    title,assigned,issues=writer.generate_outerwear_listing(
        None, {'variant_count':9}, _bank(), vision_facts=facts)
    assert title and 180<=len(title)<=195,issues
    assert not issues
    assert not writer.validate_outerwear_title(title,assigned)
    selected=assigned['selected_composition']
    assert selected['search_phase']=='standard'
    assert all(r['source_role']=='core' for r in selected['cores'])
    assert title.endswith(selected['cycle_groups'][-1]['core'])
    assert len(selected['cycle_groups'])>=2


def test_composer_never_returns_candidate_rejected_by_independent_reviewer(monkeypatch):
    """Even a perfect-length candidate cannot bypass the final verifier."""
    saved=json.loads((ROOT/'tests/fixtures/task82_denim_visual_regression.json').read_text(encoding='utf8'))
    raw={key:{'value':value,'confidence':'high','evidence':'Saved Task82 text '+value}
         for key,value in saved['task82'].items()}
    monkeypatch.setattr(writer,'validate_outerwear_title',lambda title,assigned:['forced independent rejection'])
    title,diagnostics=writer.compose_outerwear(_bank(),raw,{'variant_count':9},max_seconds=5)
    assert not title
    assert diagnostics['independent_rejection_count']>0
    assert not diagnostics.get('selected')


def test_no_result_triggers_bounded_different_pair_frontier(monkeypatch):
    calls=[]
    def fake_compose(bank,raw_facts,product,**kwargs):
        calls.append(kwargs)
        if len(calls)==1:
            return '',{'reason':'标准循环有限搜索未找到合规标题',
                       'compatible_tail_pairs':235,'reviewed_pair_count':120,
                       'search_complete':False,'subtype':'jacket'}
        return 'A'*185,{'selected':{'search_phase':'standard'},'subtype':'jacket'}
    monkeypatch.setattr(writer,'compose_outerwear',fake_compose)
    monkeypatch.setattr(writer,'validate_outerwear_title',lambda *_:[])
    title,assigned,issues=writer.generate_outerwear_listing(
        None,{'variant_count':1},[{'phrase':'nonempty'}],vision_facts={})
    assert len(calls)==2 and calls[1]['pair_shift']>0
    assert calls[1]['max_seconds']==10
    assert assigned['composition_diagnostics']['recovery_pass_succeeded'] is True
    assert title=='A'*185 and not issues


def test_proven_insufficient_components_do_not_trigger_recovery(monkeypatch):
    calls=[]
    def fake_compose(bank,raw_facts,product,**kwargs):
        calls.append(kwargs)
        return '',{'reason':'已证实候选不足：独立商品属性1/4',
                   'compatible_tail_pairs':0,'subtype':'jacket'}
    monkeypatch.setattr(writer,'compose_outerwear',fake_compose)
    title,assigned,issues=writer.generate_outerwear_listing(
        None,{'variant_count':1},[{'phrase':'nonempty'}],vision_facts={})
    assert not title and len(calls)==1
    assert any('已证实候选不足' in x for x in issues)
