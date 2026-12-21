"""Task81: offline code-path replay from saved visual *text* (not pixel inspection).

The bundled Excel files re-parse to ~5.8k rows, versus the 4,731 terms of
user task81's live DB. These checks assert behavior for the bundled sources,
not a faithful recreation of the user's unpublished database state.
"""
from functools import lru_cache
from pathlib import Path
import json,re
import pytest
from app.outerwear_sources_v123 import read_outerwear_bank
from app.outerwear_policy_v123 import verified_facts,subtype_from_facts,supported_features,term_compatible
from app.outerwear_attributes_v123 import extract_attributes
from app.outerwear_v123 import compose_outerwear,generate_outerwear_listing,validate_outerwear_title
from app.title_word_cap import word_cap_issues

ROOT=Path(__file__).resolve().parents[1]
SAVED=json.loads((ROOT/'tests/fixtures/task81_visual_text.json').read_text(encoding='utf8'))

@lru_cache(maxsize=1)
def _bank():
    rows=[]
    for name in ('UK女士外套词表10.3(1).xlsx','UK秋冬马甲羽绒服外套词表.xlsx'):
        parsed,_=read_outerwear_bank(ROOT/'data/uk_outerwear/sources'/name)
        rows += [{'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']} for r in parsed]
    return rows

def vision(suffix):
    obs=next(e['observed_fields'] for e in SAVED if e['sku'].endswith(suffix))
    return {key:{'value':value,'confidence':'high',
                 'evidence':'Saved task81 text only (not an independent image inspection): '+value}
            for key,value in obs.items()}


def test_task81_failed_coat_can_use_verified_extra_features():
    fields=verified_facts(vision('CBK210828712'))
    assert subtype_from_facts(fields)=='coat'
    supported=supported_features(fields,'coat',{'variant_count':31})
    assert {'length_thigh','curly_pile','hoodless'}<=supported
    attrs,stats=extract_attributes(_bank(),fields,'coat',{'variant_count':31})
    assert any(x['origin_kind']=='excel_attribute' and x['feature']=='length_thigh' for x in attrs)
    assert any(x['feature']=='curly_pile' and x['evidence'] for x in attrs)


def test_task81_failed_coat_standard_title_exists_without_top():
    title,assigned,errors=generate_outerwear_listing(None,{'variant_count':31},
                                         _bank(),vision_facts=vision('CBK210828712'))
    assert title and 180<=len(title)<=195,errors
    assert not errors and not validate_outerwear_title(title,assigned)
    selected=assigned['selected_composition']
    assert selected['search_phase']=='standard'
    assert len(selected['cycle_groups'])==3
    assert title.endswith(selected['cycle_groups'][-1]['core'])
    assert ' Top' not in title and not word_cap_issues(title)
    assert selected['core_count']==3
    assert all(r['source_role'] in ('core','longtail') for r in selected['cores'])
    assert selected['attribute_source_counts'].get('excel_attribute',0)>=4


def test_task81_quality_guards_reject_unverified_tail_residue():
    f=verified_facts(vision('CBK210828712'))
    for bad in ('winter rain coats for women uk','winter coats for women uk xl',
                'ladies smart winter coats uk','winter coats for women uk thermal',
                'mid length coat women'):
        assert not term_compatible(bad,'coat',f,{'variant_count':31}),bad
    assert term_compatible('coats for women uk autumn','coat',f,{'variant_count':31})


def test_task81_extra_features_never_invented_without_photo_text():
    raw=vision('CBK210828712')
    raw['hood']['value']='hood visible'
    raw['surface']['value']='smooth plain weave, no curly pile'
    raw['length']['value']='hip length'
    f=verified_facts(raw)
    used=supported_features(f,'coat',{'variant_count':31})
    assert 'hoodless' not in used
    assert 'length_thigh' not in used
    assert 'curly_pile' not in used


@pytest.mark.parametrize('suffix',[ 'CBK210831712','CAD240918502'])
def test_task81_other_two_subjects_still_generate(suffix):
    title,assigned,errors=generate_outerwear_listing(None,{'variant_count':31},
                                              _bank(),vision_facts=vision(suffix))
    assert title and 180<=len(title)<=195,errors
    assert not errors and not validate_outerwear_title(title,assigned)
