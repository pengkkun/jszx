"""Task 83 regression: real saved observation TEXT; no claim of new picture verification."""
import json
import zipfile
from functools import lru_cache
from pathlib import Path

import pytest
from app.outerwear_policy_v123 import verified_facts, subtype_from_facts, supported_features, term_compatible
from app.outerwear_attributes_v123 import _fragment_verified, verify_attribute
from app.outerwear_v123 import _attr_pair_options, compose_outerwear, validate_outerwear_title, VERSION
from app.title_word_cap import outerwear_noun_form_issues
from app.outerwear_sources_v123 import read_outerwear_bank

ROOT=Path(__file__).resolve().parents[1]
LOG=ROOT/'tests/fixtures/task83_visual_observations.json'

def values(**kwargs):
    return {k:{'value':v,'confidence':'high','evidence':'Saved test observation: '+v} for k,v in kwargs.items()}

def test_raised_pile_like_surface_not_claimed_as_fibre():
    f=verified_facts(values(garment_type='jacket',surface='raised textured pile-like surface'))
    flags=supported_features(f,'jacket')
    assert 'raised_pile' in flags and 'lining' not in flags
    assert _fragment_verified('raised_pile','Raised Pile Texture',f,'jacket')
    f2=verified_facts(values(garment_type='jacket',surface='no raised pile texture is present'))
    assert 'raised_pile' not in supported_features(f2,'jacket')

def test_elastic_cuffs_not_ribbed_cuffs():
    facts=verified_facts(values(garment_type='fleece jacket',sleeves='long sleeves with elasticized cuffs'))
    assert _fragment_verified('cuff_detail','Elastic Cuffs',facts,'fleece_jacket')
    assert not _fragment_verified('cuff_detail','Ribbed Cuffs',facts,'fleece_jacket')
    assert not term_compatible('womens ribbed cuffs fleece jackets','fleece_jacket',facts)
    f2=verified_facts(values(garment_type='fleece jacket',sleeves='long sleeves with rib-knit cuffs'))
    assert _fragment_verified('cuff_detail','Ribbed Cuffs',f2,'fleece_jacket')
    assert not _fragment_verified('cuff_detail','Elastic Cuffs',f2,'fleece_jacket')

def test_unverified_showerproof_and_multicategory_rejected():
    facts=verified_facts(values(garment_type='jacket',hood='attached hood'))
    assert not term_compatible('ladies showerproof jackets with hood','jacket',facts)
    assert not term_compatible('coats and jackets for women','jacket',facts)
    assert term_compatible('jackets with hood for women','jacket',facts)

def test_length_is_checked_against_image():
    facts=verified_facts(values(garment_type='fleece jacket',length='hip length'))
    assert not term_compatible('ladies coats','fleece_jacket',facts)
    assert not term_compatible('womens longer length fleece jackets','fleece_jacket',facts)

def test_plural_category_limit_not_bypassed():
    problems=outerwear_noun_form_issues('coats jackets jackets jacket jackets')
    assert any('jacket' in p.lower() for p in problems)

def test_attribute_frontier_includes_visual_only_feature():
    attrs=[{'phrase':f'{f} {i}', 'feature':f, 'origin_kind':'excel_attribute','priority':120}
           for f in ('hood','closure_zip','pockets','sleeve','length_thigh','scene_outdoor') for i in range(3)]
    attrs.append({'phrase':'Raised Pile Texture','feature':'raised_pile','origin_kind':'ai_visual','priority':50})
    pairs=_attr_pair_options(attrs,frozenset(),limit=17)
    assert any('raised_pile' in (a['feature'],b['feature']) for _,_,a,b in pairs)

@lru_cache(1)
def bank():
    src=ROOT/'data/uk_outerwear/sources'
    all_rows=[]
    for name in ('UK女士外套词表10.3(1).xlsx','UK秋冬马甲羽绒服外套词表.xlsx'):
        rows,_=read_outerwear_bank(src/name)
        all_rows.extend({'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']} for r in rows)
    return all_rows

def test_task83_failed_subject_finds_valid_cycle_in_rebuilt_bank():
    # This is the project-supplied 5,792-row library, NOT the 4,731-row
    # snapshot used by the customer's production task. No new image calls.
    records=json.loads(LOG.read_text(encoding='utf8'))['records']
    raw=values(**records['HAW260806502'])
    title,diag=compose_outerwear(bank(),raw,{'variant_count':30},max_seconds=17)
    assert title, diag.get('reason')
    assert 180<=len(title)<=195
    assert diag['pairs_started']>0 and diag['pairs_started']<=diag['scheduled_pair_count']
    assert diag['pairs_completed']<=diag['pairs_started']
    assert diag['n_search_attempts']
    assert not validate_outerwear_title(title,{
        'writer_rule_version':VERSION,
        'selected_composition':diag['selected'],
        'vision_facts':raw,
        'variant_count':30}), title
    assert not outerwear_noun_form_issues(title)


def test_recovery_pair_shift_changes_actual_screened_frontier():
    from app.outerwear_v123 import _pair_pool
    tails=[{'phrase':f'variant{i} jackets'+(' for women' if i<25 else ''),'score':20,'sources':['synthetic']}
           for i in range(50)]
    first,total=_pair_pool(tails,limit=50,offset=0)
    shifted,total2=_pair_pool(tails,limit=50,offset=120)
    assert total==total2 and total>400
    ids=lambda pool:{(a['phrase'],b['phrase']) for _,a,b in pool}
    assert ids(first)!=ids(shifted), 'recovery must explore different source pairs'

def test_variants_do_not_inherit_single_sku_pattern_or_size():
    f=verified_facts(values(garment_type='fleece jacket',pattern='colour-block stripes'))
    assert not term_compatible('patterned fleece jackets','fleece_jacket',f,{'variant_count':48})
    assert not term_compatible('womens winter jackets xxs','fleece_jacket',f,{'variant_count':48})
