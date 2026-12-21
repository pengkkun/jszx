"""Task79 code regression using *summaries* of historical visual AI outputs.

The saved log omits original visual confidence, evidence quotes, and image pixels.
We artificially mark the logged descriptions high-confidence for an offline
code-path test only. This does NOT certify the real product images.
"""
from __future__ import annotations
import copy,json
from functools import lru_cache
from pathlib import Path
import pytest
from app.outerwear_sources_v123 import read_outerwear_bank
from app.outerwear_policy_v123 import term_compatible,verified_facts,subtype_from_facts
from app.outerwear_v123 import generate_outerwear_listing,validate_outerwear_title,all_candidates
from app.testlog_v078 import vision_attribute_report,summary_text

ROOT=Path(__file__).resolve().parents[1]
DATA=json.loads((ROOT/'tests/fixtures/task79_visual_observations.json').read_text(encoding='utf-8'))

@lru_cache(maxsize=1)
def bank():
    result=[]
    for name in ('UK女士外套词表10.3(1).xlsx','UK秋冬马甲羽绒服外套词表.xlsx'):
        rows,_=read_outerwear_bank(ROOT/'data/uk_outerwear/sources'/name)
        result.extend({'phrase':x['phrase'],'role':x['kind'],'sources':x['sources']} for x in rows)
    return result

def visual(item):
    return {k:{'value':v,'confidence':'high','evidence':'Saved task79 observation: '+v}
            for k,v in item['observed_fields'].items()}

@lru_cache(maxsize=16)
def listing(index,variants=1,pattern_shared=False):
    attributes={'pattern_shared_across_variants':True} if pattern_shared else {}
    return generate_outerwear_listing(None,
        {'variant_count':variants,'attributes':attributes},bank(),vision_facts=visual(DATA[index]))

@pytest.mark.parametrize('index',[0,1,2])
def test_three_task79_summaries_find_source_safe_standard_titles(index):
    observed=DATA[index]
    title,assigned,issues=listing(index)
    assert title and not issues, (observed['sku'],issues)
    assert 180<=len(title)<=195
    selected=assigned['selected_composition']
    assert selected['search_phase']=='standard'
    assert selected['core_count']>=2
    assert title.endswith(selected['cycle_groups'][-1]['core'])
    assert not validate_outerwear_title(title,assigned)
    for row in selected['cores']:
        assert row['origin_kind'] in ('excel_core','excel_derived_core')
        if row['origin_kind']=='excel_core':assert row['source_role']=='core'
        else:assert row['source_role']=='longtail' and row['phrase']!=row['derived_from']
    assert not any(w in title.lower() for w in ('with hoods','boucle','rain jackets','cardigan jacket','opaque appearance'))


def test_longtail_is_not_silently_renamed_to_core():
    facts=verified_facts(visual(DATA[0]));kind=subtype_from_facts(facts)
    _,cores,_=all_candidates(bank(),kind,facts,{'variant_count':1})
    assert cores
    assert all(c['source_role']=='core' if c['origin_kind']=='excel_core'
               else c['source_role']=='longtail' and c['phrase']!=c['derived_from']
               for c in cores)


def test_manually_approved_invalid_core_role_still_fails_review():
    title,assigned,issues=listing(1)
    assert title and not issues
    tampered=copy.deepcopy(assigned)
    group=tampered['selected_composition']['cycle_groups'][0]
    group['core_row']['source_role']='longtail'
    assert any('核心词来源分类错误' in e for e in validate_outerwear_title(title,tampered))


def test_no_hood_plurals_false_categories_and_unproven_lining_blocked():
    for entry in DATA:
        facts=verified_facts(visual(entry));kind=subtype_from_facts(facts)
        assert not term_compatible('womens jackets with hoods',kind,facts)
        assert not term_compatible('Womens Cardigan Jacket',kind,facts)
        assert not term_compatible('Lined Puffer Jacket',kind,facts)
    facts=verified_facts(visual(DATA[2]))
    assert not term_compatible('womens boucle jackets and coats',subtype_from_facts(facts),facts)


def test_outerwear_visual_and_slots_are_not_empty_in_exported_logs(monkeypatch):
    from app import testlog_v078 as logs
    rec=[{'kind':'task_start','sku':'SKU-TEST','writer_rule_version':'outerwear'},
         {'kind':'outerwear_visual_v125','sku':'SKU-TEST','raw_observation_count':17,
          'observed_fields':{'garment_type':'fleece jacket','hood':'none'}},
         {'kind':'outerwear_v123_generation','sku':'SKU-TEST','chars':189,'selected_title':'Example',
          'selected_tails':[{'phrase':'first','source':'bank.xlsx!sheet!A1'}],
          'selected_core_slots':[{'phrase':'Fleece Jacket','role':'core'}],
          'selected_attribute_slots':[{'phrase':'Full Zip'}],
          'attempted_slot_combinations':1337,'standard_candidates':11,'issues':[]}]
    monkeypatch.setattr(logs,'read_records',lambda task_id:rec)
    report=vision_attribute_report(79);summary=summary_text(79)
    assert 'fleece jacket' in report and 'hood: none' in report
    assert 'Fleece Jacket' in report and 'Full Zip' in report
    assert '外套识图明细' in summary and '1337' in summary

@pytest.mark.parametrize('index,variants',[(0,49),(1,31),(2,31)])
def test_task79_actual_parent_variant_counts_do_not_copy_unconfirmed_pattern(index,variants):
    title,assigned,issues=listing(index,variants)
    # No unverified attribute is introduced merely to manufacture success.
    # The 49-child gilet loses its only check-print attribute when a shared
    # pattern cannot be confirmed. This genuine constraint must be visible.
    if index==0 and not title:
        assert issues and '禁止补属性例外' in issues[0]
        assert not assigned['composition_diagnostics']['search_complete']
        return
    assert title and not issues,(DATA[index]['sku'],issues)
    assert 180<=len(title)<=195
    assert not validate_outerwear_title(title,assigned)
    # A representative SKU photo cannot establish all children's patterns.
    assert all(x not in title.casefold() for x in
               ('checked','plaid','tartan','gingham','solid colour','qulited','with hoods'))


def test_excel_draft_manual_approval_cannot_bypass_outerwear_role_audit(tmp_path):
    from app.excel_io import export_template
    observed=DATA[2]
    title,assigned,issues=listing(2,31)
    assert title and not issues
    altered=copy.deepcopy(assigned)
    # Falsify the slot's declared origin/role regardless of which real
    # core the ranked search happened to select.
    row=altered['selected_composition']['cycle_groups'][0]['core_row']
    if row['origin_kind']=='excel_derived_core':row['origin_kind']='excel_core'
    else:row['source_role']='longtail'
    assert validate_outerwear_title(title,altered)
    template=ROOT/'data/uk_outerwear/samples/11.10UK夹克外套上架20%.xlsm'
    draft={'sku':observed['sku'],'title':title,'approved':True,
           'assigned':altered,'issues':[]}
    with pytest.raises(ValueError,match='未匹配到任何可回填'):
        export_template(template,tmp_path/'blocked.xlsm',[draft],
                        approved_only=True,copy_mode='long_title',sync_variations=True)


def test_confirmed_shared_pattern_legally_restores_gilet_standard_loop():
    title,assigned,issues=listing(0,49,True)
    assert title and not issues,issues
    assert 180<=len(title)<=195
    assert not validate_outerwear_title(title,assigned)
