"""Task 53 regression: broader category matching, theme image gate, punctuation repair."""
import json
import random
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from app.category_semantics_v098 import relation, category_match, duplicate_product_intent
from app.product_theme_v098 import theme_signal, themes_in
from app.sleepwear_v089 import (_phrase_suitable,rank_sleepwear_tail_pairs,
     _evidence,_compatible_lounge_pending,generate_pyjamas_listing,validate_pyjamas_title)
from app.sleepwear_fact_copy_v097 import _assemble, compose_fact_title, validate_fact_plan
from test_v097_fact_copy import cream_stripe,CORE,TAILS,f


def test_pyjamas_are_loungewear_but_reverse_does_not_follow():
    assert relation('pyjamas','loungewear')
    assert relation('pyjamas','nightwear')
    assert not relation('loungewear','pyjamas')
    assert category_match('pyjamas','Womens Lounge Wear Sets')
    assert not category_match('loungewear','Womens Pyjama Set')
    assert duplicate_product_intent('Womens Pyjama Set','Ladies Loungewear')
    assert not duplicate_product_intent('Womens Pyjama Set','Button Front Top')


def test_lounge_core_and_longtail_are_eligible_on_confirmed_pyjamas():
    visual=_evidence(cream_stripe())
    assert _phrase_suitable('Womens Lounge Wear Sets Long Sleeve',visual,{})
    assert _phrase_suitable('Ladies Loungewear Set',visual,{})
    assert not _phrase_suitable('Womens Short Sleeve Loungewear',visual,{})
    assert not _phrase_suitable('Womens Track Suit',visual,{})


def test_lounge_only_photo_does_not_prove_pyjamas():
    visual={'is_loungewear':f('yes'),'is_sleepwear':{'value':'uncertain'},
            'is_pyjamas_set':{'value':'uncertain'}, 'is_tracksuit':f('no')}
    assert _compatible_lounge_pending(_evidence(visual),'Women Pyjamas Set')
    assert not _compatible_lounge_pending(_evidence(visual),'Womens Loungewear')
    visual['is_tracksuit']=f('yes')
    assert not _compatible_lounge_pending(_evidence(visual),'Women Pyjamas Set')


def test_sports_print_and_flag_require_photo_not_original_title():
    print_fact={'pattern':f('Football ball print and Union Jack flag graphics on the top'),
                'theme':f('Football theme with United Kingdom flag')}
    signal=theme_signal(_evidence(print_fact),['Football Pajamas UK Flag'])
    assert {'sport:football','flag:uk'} <= set(signal['verified'])
    assert 'sport:football' in signal['corroborated']
    assert themes_in('UK womens loungewear')==set()  # UK marketplace != UK flag
    assert {'sport:football','flag:uk'} <= themes_in('Football Print With Union Jack Flag')
    assert theme_signal({},['Football Print with Union Jack Flag'])['verified']==[]
    assert not _phrase_suitable('Football Print Pyjamas',_evidence(cream_stripe()),{})
    assert not _phrase_suitable('Union Jack Flag Pajamas',_evidence(cream_stripe()),{})


def test_sports_holiday_flag_signal_prioritises_qualified_tail_pair():
    visual=_evidence({**cream_stripe(), 'theme':f('Football pattern graphic'),
                      'motif':f('Football printed across both pieces')})
    tails=[{'role':'longtail','phrase':x,'sources':['Sheet!C'+str(i)]} for i,x in enumerate([
      'Womens Pyjamas Long Sleeve','Ladies Pyjamas Zip Front',
      'Football Print Pyjamas','Loungewear Set with Football Print',
      'Striped Pyjamas'],1)]
    pairs,audit=rank_sleepwear_tail_pairs(visual,tails,limit=10,rng=random.Random(3),
                                         original_titles=['Football Graphic Pyjamas'])
    assert pairs,audit
    assert 'sport:football' in audit['product_theme_signal']['verified']
    assert any(any('Football' in q for q in p['phrases']) for p in pairs)


def test_title_joining_uses_spaces_only_not_punctuation_rescue():
    opening='Womens Two Piece Pyjama Set'
    seg={'group':'top','text':'Long Sleeve Top with Button Front and Notched Collar', 'fields':['sleeves']}
    spaced=_assemble(opening,[seg],' ')
    legacy_comma=_assemble(opening,[seg],', ')
    legacy_dash=_assemble(opening,[seg],' - ')
    assert spaced==legacy_comma==legacy_dash
    assert ',' not in spaced and ' - ' not in spaced


def test_fact_copy_only_uses_backed_loungewear_core():
    visual=_evidence(cream_stripe())
    lounge=[{'role':'core','phrase':'Womens Loungewear Set','sources':['Core Sheet B2']}]
    result=compose_fact_title(visual,lounge)
    assert result['candidate'],result['reason']
    title=result['candidate']['title']
    assert 'Loungewear' in title
    assert 180<=len(title)<=195
    claim={'vision_facts':cream_stripe(),'v097_fact_plan':result['candidate']['plan'],
           'v097_core_sources':lounge,'variant_colour_scope':'representative_only'}
    assert not validate_fact_plan(title,claim)
    # Fact-copy rescue can be factually supported but it is not a compliant
    # final title until it also follows the global double-tail/core-cycle contract.
    errors=[x for x in validate_pyjamas_title(title,claim) if str(x).startswith('错误：')]
    assert any('全品类双长尾结构' in x for x in errors)
    assert any('属性1 属性2 核心词循环' in x for x in errors)


def test_ambiguous_loungewear_is_draft_only_not_verified_success(monkeypatch):
    import app.sleepwear_v089 as sw
    import app.title_rules_v095 as rules
    facts=cream_stripe()
    facts['is_sleepwear']={'value':'uncertain','confidence':'uncertain','evidence':'not distinctive'}
    facts['is_pyjamas_set']={'value':'uncertain','confidence':'uncertain','evidence':'not distinctive'}
    facts['is_loungewear']=f('yes')
    facts['is_tracksuit']=f('no')
    monkeypatch.setattr(sw,'_image_content',lambda _: {'type':'image_url','image_url':{'url':'https://example.com/a.jpg'}})
    monkeypatch.setattr(sw,'chat',lambda *a,**kw:json.dumps(facts))
    monkeypatch.setattr(rules,'search_pairs',lambda *a,**kw:{'candidate':None,'partial':None,'diagnostics':{'reason':'no core slots'}})
    config=SimpleNamespace(vision_model='mock-vision',model='mock-writer',api_key='')
    product={'category':'PAJAMAS','sku':'ZFK-DEMO','name':'Womens Pyjama Set Lounge Wear Long Sleeve',
             'images':['https://example.com/a.jpg'],'attributes':{}}
    title,assigned,issues=generate_pyjamas_listing(config,product,CORE+TAILS)
    assert 180<=len(title)<=195,(title,issues)
    assert assigned['v098_category_review_required']
    assert any('尚未证实睡衣' in issue for issue in issues)
