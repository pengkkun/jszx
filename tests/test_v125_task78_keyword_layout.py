"""Regression: edited outerwear workbook moved core/attributes and renamed tabs.

No web, no paid vision calls. Generated titles are synthetic visual fixtures;
they must not be presented as actual task78 product-vision replays.
"""
from pathlib import Path
from collections import Counter
import pytest
from app.outerwear_sources_v123 import (
    _header_columns, read_outerwear_bank, bank_from_catalogue)
from app.store import Store
from app.outerwear_policy_v123 import CATEGORY
from app.outerwear_v123 import compose_outerwear,validate_outerwear_title
from test_v123_uk_outerwear import fixture

ROOT=Path(__file__).resolve().parents[1]
ORIGINAL=ROOT/'data/uk_outerwear/sources/UK女士外套词表10.3.xlsx'
EDITED=ROOT/'data/uk_outerwear/sources/UK女士外套词表10.3(1).xlsx'
SECOND=ROOT/'data/uk_outerwear/sources/UK秋冬马甲羽绒服外套词表.xlsx'


def roles(path):
    rows,stats=read_outerwear_bank(path)
    return rows,Counter(x['kind'] for x in rows),stats


def test_header_has_no_fixed_column_letters():
    old={0:'核心词',4:'属性',6:'版型',8:'形容词',10:'材质',12:'风格',14:'场景'}
    new={0:'核心词',2:'属性',4:'版型',6:'形容词',8:'材质',10:'风格',12:'场景'}
    assert _header_columns(old)[0]=='core'
    assert _header_columns(old)[2]=='core'
    assert _header_columns(old)[4]=='attribute'
    assert _header_columns(new)[0]=='core'
    assert _header_columns(new)[2]=='attribute'
    assert _header_columns(new)[4]=='attribute'


def test_original_workbook_import_unchanged():
    _,counts,_=roles(ORIGINAL)
    assert counts['core']==293
    assert counts['attribute']==102
    assert counts['hot']>=200
    assert counts['traffic']>=700


def test_edited_workbook_moved_cells_and_renamed_sheets():
    rows,counts,stats=roles(EDITED)
    assert counts['core']>=140,counts
    assert counts['attribute']==102,counts
    assert counts['hot']>=150,counts
    assert counts['traffic']>=150,counts
    assert counts['longtail']>=800,counts
    indexed={(row['kind'],row['phrase'],src)
             for row in rows for src in row['sources']}
    assert ('core','Fleece Winter Jackets',
      'UK女士外套词表10.3(1).xlsx!核心词属性词!A29') in indexed
    assert ('attribute','with pockets',
      'UK女士外套词表10.3(1).xlsx!核心词属性词!C2') in indexed
    assert ('attribute','Long Sleeve',
      'UK女士外套词表10.3(1).xlsx!核心词属性词!E2') in indexed
    assert any('!卖家精灵热搜词!' in s for row in rows for s in row['sources'])
    assert any('!西柚热搜词!' in s for row in rows for s in row['sources'])
    assert any('!top25W长尾!' in s for row in rows for s in row['sources'])
    assert not any(row['kind']=='core' and row['phrase']=='with pockets' for row in rows)
    assert not any(row['kind']=='core' and row['phrase']=='Long Sleeve' for row in rows)


def test_db_roundtrip_preserves_edited_roles_and_sources(tmp_path):
    s=Store(tmp_path/'e.db')
    ids=[]
    for path in (EDITED,SECOND):
        entries,_=read_outerwear_bank(path)
        ids.append(s.import_keyword_library(path,entries)['library_id'])
    rows=bank_from_catalogue(s.keywords_from_libraries(ids,CATEGORY))
    counts=Counter(x['role'] for x in rows)
    assert all(counts[k]>0 for k in ('core','attribute','longtail','hot','traffic'))
    assert any(x['phrase']=='Full Zip' and x['role']=='attribute' and
               'UK女士外套词表10.3(1).xlsx!核心词属性词!C3' in x['sources'] for x in rows)


@pytest.mark.parametrize('subtype',['coat','fleece'])
def test_modified_bank_still_generates_valid_synthetic_outerwear(subtype):
    a,_=read_outerwear_bank(EDITED)
    b,_=read_outerwear_bank(SECOND)
    bank=[{'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']} for r in a+b]
    title,diag=compose_outerwear(bank,fixture(subtype),{'variant_count':1})
    assert title,diag
    assert 180<=len(title)<=195
    assert diag['selected']['search_phase']=='standard'
    assert len(diag['selected']['cycle_groups'])>=2


def test_cardigan_ambiguous_bank_fails_without_fake_tail():
    a,_=read_outerwear_bank(EDITED)
    b,_=read_outerwear_bank(SECOND)
    bank=[{'phrase':r['phrase'],'role':r['kind'],'sources':r['sources']} for r in a+b]
    title,diag=compose_outerwear(bank,fixture('cardigan'),{'variant_count':1})
    if not title:
        assert 'reason' in diag and diag['search_complete'] is False
        assert diag.get('compatible_tail_pairs',0)==0 or diag['tail_candidate_count']<2


def test_reimport_same_filename_replaces_legacy_bad_roles(tmp_path):
    import shutil
    saved=tmp_path/'UK女士外套词表10.3.xlsx'
    shutil.copyfile(ORIGINAL,saved)
    s=Store(tmp_path/'r.db')
    entries,_=read_outerwear_bank(saved)
    first=s.import_keyword_library(saved,entries)
    old_core=next(x for x in entries if x['phrase']=='Fleece Winter Jackets' and x['kind']=='core')
    assert '核心词属性词!C2' in old_core['sources'][0]
    shutil.copyfile(EDITED,saved)
    updated,_=read_outerwear_bank(saved)
    second=s.import_keyword_library(saved,updated)
    assert first['library_id']==second['library_id']
    rebuilt=bank_from_catalogue(s.keywords_from_libraries([first['library_id']],CATEGORY))
    assert any(x['phrase']=='Fleece Winter Jackets' and x['role']=='core'
               and any('核心词属性词!A29' in src for src in x['sources']) for x in rebuilt)
    assert not any(x['phrase']=='Fleece Winter Jackets' and x['role']=='core'
               and any('核心词属性词!C2' in src for src in x['sources']) for x in rebuilt)
    assert any(x['phrase']=='with pockets' and x['role']=='attribute'
               and any('核心词属性词!C2' in src for src in x['sources']) for x in rebuilt)
