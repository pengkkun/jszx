"""v0.9.7 task screenshot regressions: two different real image fact sets."""
import json
from pathlib import Path
from types import SimpleNamespace

from app.sleepwear_fact_copy_v097 import (compose_fact_title,validate_fact_plan,
    fact_title_issues,choose_audited_copy)
from app.sleepwear_v089 import _evidence,generate_pyjamas_listing,validate_pyjamas_title,VERSION


def f(value):
    return {'value':value,'confidence':'high','evidence':'Direct, high confidence pixels confirm: '+value}


def cream_stripe():
    return {'is_sleepwear':f('yes'),'is_pyjamas_set':f('yes'),
      'visible_garments':f('top and trousers'), 'piece_count':f('two pieces: top and trousers'),
      'sleeves':f('long sleeves'), 'bottoms':f('full length wide leg trousers'),
      'bottom_cuffs':f('plain hem'), 'closure':f('partial zip'),
      'neckline':f('zip-up high neck / mandarin collar'),
      'pockets':f('side pockets'), 'pattern':f('ribbed stripes and contrast black side stripes'),
      'theme':f('plain / striped'), 'motif':f('none visible'),
      'colour':f('cream with black side stripes'), 'fit':f('relaxed')}


def xmas_trees():
    return {'is_sleepwear':f('yes'),'is_pyjamas_set':f('yes'),
      'visible_garments':f('top and trousers'), 'piece_count':f('two pieces: top and trousers'),
      'sleeves':f('long sleeves'), 'bottoms':f('full-length wide-leg trousers'),
      'bottom_cuffs':f('plain hem'), 'closure':f('button-front top'),
      'neckline':f('collared V / notched collar'),
      'pockets':{'value':'none visible','confidence':'uncertain','evidence':'none'},
      'pattern':f('all-over print of Christmas trees and bows'),
      'theme':f('Christmas'), 'motif':f('Christmas trees with red bows'),
      'colour':f('green base with red and black motifs'), 'fit':f('relaxed')}

CORE=[{'role':'core','phrase':'Womens Pyjama Set','sources':['UK keyword core column']},
      {'role':'core','phrase':'Pyjamas','sources':['UK core']}]
TAILS=[{'role':'longtail','phrase':'Womens Two Piece Pyjamas','sources':['UK longtail']},
       {'role':'longtail','phrase':'Christmas Pyjamas','sources':['UK longtail']},
       {'role':'longtail','phrase':'Long Sleeve Pyjamas','sources':['UK longtail']}]


def test_zip_collar_stripe_pockets_writes_full_length_without_spam():
    r=compose_fact_title(_evidence(cream_stripe()),CORE)
    c=r['candidate'];assert c,r
    title=c['title']
    assert 180 <= len(title) <=195
    assert 'Zip Front' in title and 'Stripes' in title and 'Trousers' in title
    assert 'Christmas' not in title and 'Button' not in title
    assert not fact_title_issues(title,_evidence(cream_stripe()))
    a={'writer_rule_version':VERSION,'vision_facts':cream_stripe(),
       'v097_fact_plan':c['plan'],'v097_core_sources':CORE,
       'variant_colour_scope':'representative_only'}
    assert not validate_fact_plan(title,a)
    contract_errors=[x for x in validate_pyjamas_title(title,a) if str(x).startswith('错误：')]
    assert any('全品类双长尾结构' in x for x in contract_errors)
    assert validate_fact_plan(title+' EXTRA',a)


def test_christmas_two_piece_print_is_first_priority():
    r=compose_fact_title(_evidence(xmas_trees()),CORE)
    c=r['candidate'];assert c,r
    title=c['title'];assert 180 <= len(title) <=195
    assert 'Christmas' in title.split(',')[0] and 'Two Piece' in title.split(',')[0]
    assert 'Button Front' in title and 'Bow' in title and 'Trousers' in title
    assert 'Pockets' not in title
    assert not fact_title_issues(title,_evidence(xmas_trees()))
    assert not validate_fact_plan(title,{'vision_facts':xmas_trees(),
        'v097_fact_plan':c['plan'],'v097_core_sources':CORE,
        'variant_colour_scope':'representative_only'})


def test_no_colour_claim_when_variant_scope_unverified():
    for facts in [cream_stripe(),xmas_trees()]:
        r=compose_fact_title(_evidence(facts),CORE,'unverified');c=r['candidate']
        assert c,r
        assert 180<=len(c['title'])<=195
        assert not any(x in c['title'].lower().split() for x in ('cream','green','red','black'))


def test_no_false_holiday_two_piece_or_material():
    facts=cream_stripe()
    title=compose_fact_title(_evidence(facts),CORE)['candidate']['title']
    assert fact_title_issues(title.replace('Two Piece','Christmas Two Piece'),_evidence(facts))
    assert fact_title_issues(title.replace('Womens','Cotton Womens'),_evidence(facts))
    facts['piece_count']=f('one garment')
    facts['visible_garments']=f('top only')
    assert fact_title_issues(title,_evidence(facts))


def test_image_facts_and_core_source_cannot_be_forged():
    image=_evidence(cream_stripe())
    assert not compose_fact_title(image,[])['candidate']
    plan=compose_fact_title(image,CORE)['candidate']
    claim={'vision_facts':cream_stripe(),'v097_fact_plan':plan['plan'],
           'v097_core_sources':CORE,'variant_colour_scope':'representative_only'}
    claim['vision_facts']['closure']=f('button-front')
    assert validate_fact_plan(plan['title'],claim)


def test_actual_generation_path_rescues_failed_cycle(monkeypatch):
    import app.sleepwear_v089 as sw
    import app.title_rules_v095 as rules
    monkeypatch.setattr(sw,'_image_content',lambda _: {'type':'image_url','image_url':{'url':'https://example.com/product.jpg'}})
    monkeypatch.setattr(sw,'chat',lambda *a,**k:json.dumps(cream_stripe()))
    monkeypatch.setattr(rules,'search_pairs',lambda *a,**k:{'candidate':None,'partial':None,
        'diagnostics':{'reason':'strict cycle impossible without repeat'}})
    config=SimpleNamespace(vision_model='mock-vision',model='mock-text',api_key='')
    prod={'category':'PAJAMAS','sku':'TEST','images':['https://example.com/product.jpg'],
          'original_title':'Womens Long Sleeve Two Piece Pjs Set','attributes':{}}
    title,assigned,issues=generate_pyjamas_listing(config,prod,CORE+TAILS)
    assert assigned['writer_rule_version']==VERSION
    assert assigned.get('v097_fact_plan')
    assert 180<=len(title)<=195
    assert any('全品类双长尾结构' in s for s in issues),issues
    assert 'Zip Front' in title


def test_old_recommendation_removed_and_global_length_kept():
    root=Path(__file__).resolve().parent.parent
    content=(root/'app/window.py').read_text(encoding='utf-8')
    assert '推荐110–185' not in content
    assert '建议110–185' not in content
    assert '睡衣建议' not in content
    assert '符合180–195' in content
    assert (root/'VERSION.json').read_text(encoding='utf-8').find(__import__('app').RELEASE_VERSION) >=0


def test_review_not_misclassified_as_historical():
    root=Path(__file__).resolve().parent.parent
    ui=(root/'app/window.py').read_text(encoding='utf-8')
    assert "is_sleepwear=assigned.get('writer_rule_version') in PYJAMAS_VERSIONS" in ui
    assert "if assigned.get('writer_rule_version')!=WRITER_VERSION:" in ui
    assert '当前睡衣生成结构：' in ui
    assert '旧版标题长尾：' in ui  # still available for genuinely old drafts


def test_valid_but_generic_cycle_can_be_replaced_by_more_specific_fact_title():
    from app.sleepwear_fact_copy_v097 import prefer_factual_copy
    visual=_evidence(xmas_trees())
    detailed=compose_fact_title(visual,CORE)['candidate']['title']
    generic=('Womens Christmas Pyjamas Set Two Piece Long Sleeve '
             'Matching Nightwear Lounge Wear Classic Casual Design ')
    prefer,comparison=prefer_factual_copy(generic,detailed,visual)
    assert prefer,comparison
    assert comparison['improvement']>=22
