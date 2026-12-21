"""Task80 offline regression and strict terminal Top scarcity contract.

The ZIP contains textual observations only; high-confidence photo evidence is
simulated for the writer test and is NOT a real image reinspection.
"""
import json, zipfile,copy
from pathlib import Path
from functools import lru_cache
from app.outerwear_sources_v123 import read_outerwear_bank
from app.outerwear_policy_v123 import verified_facts,subtype_from_facts,supported_features
from app.outerwear_v123 import generate_outerwear_listing,validate_outerwear_title
from app.outerwear_top_fallback_v127 import shortage_proof,verify_top_shortage_proof,is_last_top_row

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'tests/fixtures/task80_events.jsonl'
@lru_cache(maxsize=1)
def bank():
    rows=[]
    for name in ['UK女士外套词表10.3(1).xlsx','UK秋冬马甲羽绒服外套词表.xlsx']:
        parsed,_=read_outerwear_bank(ROOT/'data/uk_outerwear/sources'/name)
        rows.extend({'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']} for r in parsed)
    return rows

def facts_for(suffix):
    events=[json.loads(x) for x in FIXTURE.read_text(encoding='utf8').splitlines()]
    raw=next(x['observed_fields'] for x in events
             if x['sku'].endswith(suffix) and x['kind']=='outerwear_visual_v125')
    return {k:{'value':v,'evidence':'Saved task80 text (not real photo proof): '+v,
               'confidence':'high'} for k,v in raw.items()}

def test_task80_shacket_recovers_proven_side_pockets_and_shirt_collar():
    facts=verified_facts(facts_for('GJN240815501'))
    kind=subtype_from_facts(facts)
    assert 'pockets' in supported_features(facts,kind,{'variant_count':31})
    title,assigned,issues=generate_outerwear_listing(None,{'variant_count':31},bank(),
                               vision_facts=facts_for('GJN240815501'))
    assert title and 180<=len(title)<=195,issues
    assert not issues and not validate_outerwear_title(title,assigned)
    assert assigned['selected_composition']['search_phase']=='standard'
    assert not any(c.get('phrase')=='Top' for c in assigned['selected_composition']['cores'])
    assert title.endswith(assigned['selected_composition']['cycle_groups'][-1]['core'])


def test_top_shortage_certificate_only_for_proved_core_shortage():
    def core(p):return {'phrase':p,'origin_kind':'excel_core','source_role':'core'}
    def attr(feature,length):return {'feature':feature,'phrase':'X'*length}
    six=[attr(f'f{i}',length) for i,length in enumerate((17,16,15,14,13,12))]
    one=shortage_proof([core('Ladies Jacket')],six)
    assert one and one['real_core_family_count']==1
    two=shortage_proof([core('Ladies Jacket'),core('Ladies Coat')],six)
    assert two and two['max_two_core_title_length']<180
    assert not shortage_proof([core('Ladies Jacket'),core('Ladies Coat'),core('Fleece Jacket')],six)
    assert not shortage_proof([core('Ladies Jacket'),core('Ladies Coat')],
                             [attr(f'f{i}',40) for i in range(6)])
    assert not shortage_proof([core('Ladies Jacket')],six[:3])
    proper=[{'core':'Ladies Jacket','attributes':['a','b']},
            {'core':'Ladies Coat','attributes':['c','d']},
            {'core':'Top','attributes':['e','f']}]
    assert verify_top_shortage_proof(two,proper)
    assert not verify_top_shortage_proof(two,proper[:-1])
    assert not verify_top_shortage_proof(two,[proper[-1],*proper[:-1]])
    assert not verify_top_shortage_proof({**two,'max_two_core_title_length':200},proper)


def test_top_never_replaces_real_standard_core_or_appears_mid_title():
    title,assigned,issues=generate_outerwear_listing(None,{'variant_count':31},bank(),
                                  vision_facts=facts_for('GJN240815501'))
    assert title and not issues
    changed=copy.deepcopy(assigned)
    changed['selected_composition']['cycle_groups'][-1]['core']='Top'
    changed['selected_composition']['cycle_groups'][-1]['core_row']={
        'phrase':'Top','source':'规则:UK女士外套:核心数量不足末位Top',
        'sources':['规则:UK女士外套:核心数量不足末位Top'],
        'source_role':'rule_only','origin_kind':'top_terminal_exception'}
    errors=validate_outerwear_title(title,changed)
    assert errors and any('Top' in e or '核心词' in e for e in errors)
    assert is_last_top_row(changed['selected_composition']['cycle_groups'][-1]['core_row'])


def test_two_real_core_intents_can_use_top_only_at_last_when_length_bound_proves_shortage():
    from app.outerwear_top_fallback_v127 import find_last_top
    from app.two_stage_format_v117 import audit
    from app.outerwear_policy_v123 import core_intent
    from app.outerwear_v123 import group_slots
    phrases=['Long Sleeve Cut','Button Front','Visible Pockets','Shirt Collar',
             'Relaxed Fit Cut','Hip Length Style','Fleece Texture']
    feats=['sleeve','closure_button','pockets','collar','fit_oversized',
           'length_hip','fleece_surface']
    attrs=[{'phrase':p,'feature':f,'priority':100,'origin_kind':'excel_attribute'}
           for p,f in zip(phrases,feats)]
    cores=[{'phrase':'Ladies Jacket','score':10,'origin_kind':'excel_core'},
           {'phrase':'Ladies Coat','score':10,'origin_kind':'excel_core'}]
    proof=shortage_proof(cores,attrs)
    assert proof and proof['max_two_core_title_length']<180
    tails=(
        {'phrase':'ladies everyday outerwear for the uk','score':30},
        {'phrase':'womens modern outerwear for adults','score':30})
    result=find_last_top([(60,*tails)],cores,attrs,proof,max_seconds=6)
    assert result
    title,selection=result
    assert 180<=len(title)<=195 and title.endswith(' Top')
    assert selection['search_phase']=='top_core_fallback'
    assert [g['core'] for g in selection['cycle_groups']][-1]=='Top'
    assert verify_top_shortage_proof(selection['top_shortage_proof'],
                                     selection['cycle_groups'])
    assert audit(title,[r['phrase'] for r in tails],group_slots(selection['cycle_groups']),
                 family=core_intent,mode='standard').ok


def test_complete_outerwear_top_fallback_integration_produces_terminal_top_only():
    # Deliberately synthetic word bank. The real task80 subject is NOT eligible
    # for this exception; it has abundant distinct core intentions.
    observations={
        'garment_type':'jacket','outerwear_style':'casual jacket',
        'construction':'button-front with side pockets',
        'sleeves':'long sleeves','hood':'no hood','closure':'front buttons',
        'pockets':'side pockets','collar':'shirt collar',
        'length':'hip length','fit':'relaxed fit',
        'scene':'casual everyday model picture'}
    visual={k:{'value':v,'confidence':'high','evidence':'Synthetic photograph: '+v}
            for k,v in observations.items()}
    entries=[('womens jackets for special occasions','longtail'),
             ('ladies smart coats for modern life','longtail'),
             ('Ladies Jacket','core'),('Ladies Coat','core')]
    entries += [(p,'attribute') for p in ('Long Sleeve','Button Front','Side Pockets',
                  'Shirt Collar','Relaxed Fit','Hip Length','Casual')]
    rows=[{'phrase':p,'role':r,'sources':[f'UK_test_outerwear.xlsx!词表!A{i+1}']}
          for i,(p,r) in enumerate(entries)]
    title,assigned,issues=generate_outerwear_listing(None,
                       {'variant_count':1},rows,vision_facts=visual)
    assert title and not issues,issues
    selected=assigned['selected_composition']
    assert selected['search_phase']=='top_core_fallback'
    assert len(title)>=180 and len(title)<=195 and title.endswith(' Top')
    assert [g['core'] for g in selected['cycle_groups']][-1]=='Top'
    assert selected['cycle_groups'][-1]['core_row']['origin_kind']=='top_terminal_exception'
    assert not validate_outerwear_title(title,assigned)
    tampered=copy.deepcopy(assigned)
    tampered['selected_composition']['cycle_groups'][0]['core']='Top'
    assert validate_outerwear_title(title,tampered)
    tampered=copy.deepcopy(assigned)
    tampered['selected_composition']['top_shortage_proof']['max_two_core_title_length']=200
    assert any('Top' in error for error in validate_outerwear_title(title,tampered))


def test_extra_real_core_blocks_top_in_same_product():
    core=lambda text:{'phrase':text,'origin_kind':'excel_core','source_role':'core'}
    attrs=[{'feature':f'f{i}','phrase':'F'*14} for i in range(7)]
    assert shortage_proof([core('Ladies Jacket'),core('Ladies Coat')],attrs)
    assert shortage_proof([core('Ladies Jacket'),core('Ladies Coat'),core('Fleece Jacket')],attrs) is None


def test_no_pocket_statement_does_not_become_a_verified_pocket():
    base=facts_for('GJN240815501')
    base['construction']={'value':'button front and no visible pockets',
                          'confidence':'high','evidence':'Photo says no visible pockets'}
    f=verified_facts(base)
    assert 'pockets' not in supported_features(f,subtype_from_facts(f),{'variant_count':31})
