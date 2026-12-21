"""Cross-writer length gate and fact relaxation contract regressions."""
from app.title_policy_v133 import final_result_issues, positive_text, prompt_for, BRANCH_PROMPTS
from app.title_global_v093 import length_issues
from app.sleepwear_semantics_v096 import core_intent
from app.sleepwear_v089 import _phrase_suitable
from tests.test_v114_shared_contract import TITLE, ASSIGNED
import pytest

@pytest.mark.parametrize('n,ok',[(179,False),(180,True),(195,True),(196,False)])
def test_exact_raw_length(n,ok):
    assert (not length_issues('x'*n))==ok
    if not ok:assert any('字符' in e for e in final_result_issues('x'*n,{}))

def test_final_gate_reconstructs_and_blocks_padding():
    assert final_result_issues(TITLE,ASSIGNED)==[]
    assert final_result_issues(TITLE.replace(' ','  ',1),ASSIGNED)
    assert final_result_issues(TITLE+' ',ASSIGNED)
    assert final_result_issues(TITLE.replace(' ','\t',1),ASSIGNED)
    assert final_result_issues(TITLE,ASSIGNED,['错误：类别冲突'])

def test_common_prompt_consistency():
    for branch in BRANCH_PROMPTS:
        prompt=prompt_for(branch)
        for word in ('180-195','TWO','gender','source','vision-only','bounded search'):
            assert word.lower() in prompt.lower()

def test_negation_retains_unrelated_fact():
    assert positive_text('Long sleeves; no hood')=='long sleeves'
    assert not positive_text('no pockets')
    assert not positive_text('possibly elastic waistband')

def test_core_intent_not_inflated_by_set_and_gender():
    assert core_intent('Women Pyjamas')==core_intent('Ladies Pjs Set')
    assert core_intent('Long Sleeve Pyjamas')!=core_intent('Button Front Pyjamas')

def test_ordinary_winter_style_but_not_thermal_without_facts():
    v={k:{'value':val,'source':'test observation'} for k,val in {'sleeves':'long sleeves','bottoms':'full-length trousers','fit':'loose fit'}.items()}
    assert _phrase_suitable('Winter Pyjamas',v,{})
    assert not _phrase_suitable('Thermal Pyjamas',v,{})
    assert not _phrase_suitable('Slim Fit Pyjamas',v,{})

def test_sleepwear_generic_noun_not_a_duplicate_feature():
    from app.title_rules_v095 import fragment_collision
    assert not fragment_collision('Pyjama Trousers','Full Length Trousers')
    assert fragment_collision('Long Sleeve Pyjamas','Long Sleeve Top')

def test_sleepwear_opening_window_consistent():
    from app.title_rules_v095 import verify_pair
    pair=['Womens Long Sleeve Button Front Pyjamas With Pockets','Comfortable Casual Everyday Nightwear For Home']
    bank=[{'phrase':p,'role':'longtail','sources':['TEST']} for p in pair]
    assert any('75' in e for e in verify_pair(pair,{},bank))


def test_sleepwear_motif_is_not_generic_print():
    v={'pattern':{'value':'all-over feather print','source':'pictured'}}
    assert not _phrase_suitable('Cat Print Pyjamas',v,{})
    assert not _phrase_suitable('Dog Design Pyjamas',v,{})
    assert _phrase_suitable('Feather Print Pyjamas',v,{})
    assert not _phrase_suitable('Trousers Pjs Set Trousers',v,{})


def test_size_and_bare_category_are_not_unverified_attributes():
    from app.sleepwear_v089 import select_keywords
    assert not _phrase_suitable('Tall Pyjamas',{}, {})
    assert not select_keywords({},[{'role':'attribute','phrase':'Trousers Pants'}],{})


def test_outerwear_everyday_style_is_compatibility_not_sport_or_weather_claim():
    from app.outerwear_policy_v123 import verified_facts,term_compatible
    from app.outerwear_attributes_v123 import extract_attributes,verify_attribute
    f=verified_facts({'garment_type':{'value':'fleece jacket','confidence':'high','evidence':'Jacket visible'},'scene':{'value':'studio','confidence':'high','evidence':'Studio photo'}})
    assert term_compatible('Casual Jacket','fleece_jacket',f)
    assert not term_compatible('Running Jacket','fleece_jacket',f)
    assert not term_compatible('Waterproof Jacket','fleece_jacket',f)
    rows,_=extract_attributes([{'phrase':'Casual','role':'attribute','sources':['test.xlsx!Sheet!A1']}],f,'fleece_jacket')
    assert any(r['phrase']=='Casual' and verify_attribute(r,f,'fleece_jacket') for r in rows)

def test_long_set_not_short_pyjamas():
    v={'bottoms':{'value':'full-length trousers','source':'pictured'}}
    assert not _phrase_suitable('Short Pyjamas',v,{})
