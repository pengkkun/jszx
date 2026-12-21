from app.constraint_title_v134 import solve,holidays_from_facts,holiday_issues
from app.two_stage_format_v117 import audit
from tests.test_v114_shared_contract import TAILS,ATTRS,CORES,TITLE,ASSIGNED
from app.universal_title_contract import validate_universal_title


def test_joint_solver_finds_exact_cycle_and_hard_length():
    result,diag=solve(TAILS,ATTRS,CORES,feature=lambda r,x:{x['phrase']},family=lambda s:s,validate=lambda t,ts,gs:list(audit(t,ts,[{'attributes':list(a),'core':c} for a,c in gs]).errors),timeout=5)
    assert result and 180<=len(result[0])<=195,diag
    assert all(len(a)==2 for a,c in result[2])
    assert diag['status']=='feasible'


def test_distinct_role_missing_is_model_unsat_not_shortage_permission():
    result,diag=solve(TAILS,ATTRS[:1],CORES,feature=lambda r,x:{x['phrase']},family=lambda s:s,validate=lambda *a:[],timeout=5)
    assert not result and diag['status']=='infeasible' and diag['complete']
    assert 'core_shortage_exception' not in diag


def test_holiday_required_in_first_tail_and_rechecked_at_review():
    facts={'holiday_theme':{'value':'Christmas Santa motif','confidence':'high'}}
    assert holidays_from_facts(facts)=={'christmas'}
    assert holiday_issues(TAILS[0]['phrase'],facts)
    assert not holiday_issues('Christmas Leggings for Women UK',facts)
    assert any('节日' in s for s in validate_universal_title(TITLE,{**ASSIGNED,'vision_facts':facts}))
    result,diag=solve(TAILS,ATTRS,CORES,feature=lambda r,x:set(),family=lambda s:s,validate=lambda *a:[],facts=facts)
    assert result is None and diag['candidate_counts'].get('first',0)==0


def test_unverified_or_ambiguous_pattern_does_not_force_holiday():
    for value in ('Fair Isle geometric print','no Christmas design','pumpkin pattern'):
        assert not holidays_from_facts({'pattern':{'value':value,'confidence':'high'}})
    assert not holidays_from_facts({'theme':{'value':'Christmas','confidence':'uncertain'}})


def test_timeout_not_infeasible():
    result,diag=solve(TAILS,ATTRS,CORES,feature=lambda r,x:set(),family=lambda s:s,validate=lambda *a:[],timeout=0)
    assert not result and diag['status']=='timeout' and not diag['complete']


def test_unsupported_word_contamination():
    from app.winter_bottoms_v101 import _candidate_claims_valid
    for phrase in ('Scrunch Leggings','Scrub Bottoms','Horse Riding Leggings','Leather Look Leggings','Ladies Leggings Multi Packs','Sweat Bottoms'):
        assert not _candidate_claims_valid(phrase,'UK女士紧身裤',[],set(),{},{}),phrase


def test_winter_source_roles_preserved_on_import_and_legacy_bank():
    from pathlib import Path
    from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
    from app.winter_bottoms_sources_v100 import winter_source_role
    from app.winter_category_v101 import bank_from_catalogue
    root=Path(__file__).resolve().parents[1]
    p=root/'data/uk_winter_bottoms/sources/UK女士保暖裤词表11.3.xlsx'
    rows,_=winter_workbook_rows(p)
    assert all(winter_source_role(s)==r['kind'] for r in rows for s in r['sources'])
    # Previously promoted, mixed-role historical row.
    refs=['new:UK女士保暖裤词表11.3.xlsx!核心词属性词!A2','new:UK女士保暖裤词表11.3.xlsx!长尾词!J14']
    bank=bank_from_catalogue([{'phrase':"Women's Leggings",'placements':[{'category':WINTER_CATEGORY,'major':'core'}],'source_file_placements':[{'role':'core','source':s} for s in refs]}],WINTER_CATEGORY)
    assert {r['role']:r['sources'] for r in bank}=={'core':[refs[0]],'longtail':[refs[1]]}
