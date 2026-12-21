"""Task82 regression: same SKU succeeded in task80 with inaccurate category/SEO,
failed in task82 after filters; restore *truthful* standard generation.
Log observations are NOT a new photo inspection. Bundled workbook != live 4731 DB.
"""
import json
from pathlib import Path
from functools import lru_cache
import pytest
from app.outerwear_sources_v123 import read_outerwear_bank
from app.outerwear_v123 import generate_outerwear_listing,validate_outerwear_title,all_candidates
from app.outerwear_policy_v123 import verified_facts,subtype_from_facts,term_compatible,supported_features,claim_features
from app.outerwear_attributes_v123 import extract_attributes,verify_attribute
from app.title_word_cap import word_cap_issues

ROOT=Path(__file__).resolve().parents[1]
LOG=json.loads((ROOT/'tests/fixtures/task82_denim_visual_regression.json').read_text(encoding='utf8'))

def vision(key='task82'):
    return {name:{'value':value,'confidence':'high','evidence':'Recorded model observation: '+value}
            for name,value in LOG[key].items()}

@lru_cache(maxsize=1)
def bank():
    res=[]
    for name in ('UK女士外套词表10.3(1).xlsx','UK秋冬马甲羽绒服外套词表.xlsx'):
        rows,_=read_outerwear_bank(ROOT/'data/uk_outerwear/sources'/name)
        res.extend({'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']} for r in rows)
    return res

@pytest.mark.parametrize('key',['task80','task82'])
def test_identical_sku_denim_outer_has_stable_category(key):
    assert subtype_from_facts(verified_facts(vision(key)))=='denim_jacket'


def test_reject_short_sleeve_long_sleeve_item_and_wrong_coat_or_size():
    f=verified_facts(vision())
    assert term_compatible('denim jackets for women','denim_jacket',f,{'variant_count':9})
    for text in ('denim jackets short sleeve','womens coats and jackets',
                 'jackets for women uk xsmall','Teddy Fleece Jacket'):
        assert not term_compatible(text,'denim_jacket',f,{'variant_count':9}),text


def test_diagonal_visual_details_and_no_hallucinated_cuffs():
    facts=verified_facts(vision())
    features=supported_features(facts,'denim_jacket',{'variant_count':9})
    assert {'buttoned_cuffs','contrast_trim','denim_twill','lining','pockets','collar','hoodless'} <= features
    attrs,_=extract_attributes(bank(),facts,'denim_jacket',{'variant_count':9})
    for feature in ('buttoned_cuffs','contrast_trim','denim_twill','collar'):
        rows=[row for row in attrs if row['feature']==feature]
        assert rows and all(verify_attribute(row,facts,'denim_jacket',{'variant_count':9}) for row in rows)
    assert 'hood' not in claim_features('No Hood')
    raw=vision()
    raw['sleeves']['value']='long sleeves with plain cuffs'
    raw['surface']['value']='dark denim, plain smooth finish'
    raw['fabric_appearance']['value']='dark denim, no contrasting trim'
    raw['construction']['value']='front button closure'
    raw['collar']['value']='plain fold down collar'
    changed=verified_facts(raw)
    assert 'buttoned_cuffs' not in supported_features(changed,'denim_jacket',{'variant_count':9})


def test_task82_denim_title_recovers_with_real_core_roles_and_independent_audit():
    title,assigned,issues=generate_outerwear_listing(None,{'variant_count':9},bank(),vision_facts=vision())
    assert title and 180<=len(title)<=195,issues
    assert not issues and not validate_outerwear_title(title,assigned)
    assert 'denim' in title.lower()
    assert 'teddy fleece jacket' not in title.lower()
    assert 'xsmall' not in title.lower()
    assert not word_cap_issues(title)
    s=assigned['selected_composition'];d=assigned['composition_diagnostics']
    assert s['search_phase']=='standard' and len(s['cycle_groups'])>=2
    assert all(row['source_role']=='core' for row in s['cores'])
    assert all(len(g['attributes'])==2 for g in s['cycle_groups'])
    assert title.endswith(s['cycle_groups'][-1]['core']) and not title.endswith(' Top')
    # For small screened pools, no pair is discarded by a second quota.
    assert d['compatible_tail_pairs']==d['reviewed_pair_count']
    assert not d['time_budget_reached']
    # Cuffs, trim, liner, denim cannot bypass both source and feature review.
    attrs=s['attributes']
    assert all(verify_attribute(row,verified_facts(vision()),'denim_jacket',{'variant_count':9}) for row in attrs)


def test_core_count_excludes_empty_intent_outerwear():
    f=verified_facts(vision());t,c,_=all_candidates(bank(),'denim_jacket',f,{'variant_count':9})
    assert all(row['phrase'].lower()!='outerwear' for row in c)
