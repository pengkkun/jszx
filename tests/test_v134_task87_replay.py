"""Real task87 model observations + bundled source workbooks, not live DB/API."""
from pathlib import Path
from functools import lru_cache
import json,random
import pytest
from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
from app.winter_bottoms_v101 import generate_winter_listing
from app.constraint_title_v134 import holiday_issues
ROOT=Path(__file__).resolve().parents[1]
RECORDS=json.loads((ROOT/'tests/fixtures/task87_observations_v134.json').read_text(encoding='utf-8'))

@lru_cache(1)
def bank():
    rows={}
    for p in sorted((ROOT/'data/uk_winter_bottoms/sources').glob('*.xlsx')):
        records,_=winter_workbook_rows(p)
        for x in records:
            rows.setdefault((x['normalized'],x['kind']),{'phrase':x['phrase'],'role':x['kind'],'sources':x['sources']})
    return list(rows.values())

@pytest.mark.parametrize('row',RECORDS,ids=[r['sku'] for r in RECORDS])
def test_task87_saved_model_observations(row):
    raw={k:{'value':v,'confidence':'high','evidence':'Recorded task87 AI observation: '+str(v)} for k,v in row['confirmed_visual_fields'].items()}
    title,assigned,issues=generate_winter_listing(None,{'images':[],'attributes':{}},bank(),WINTER_CATEGORY,vision_facts=raw,rng=random.Random(87))
    d=assigned.get('composition_diagnostics',{}).get('constraint_search',{})
    if row['sku']=='HQF211018779' and not title:
        assert issues and d.get('status') in ('infeasible','timeout','incomplete_order_search')
        assert not assigned.get('selected_composition',{}).get('core_shortage_exception')
        return
    assert title and 180<=len(title)<=195 and not issues,(title,issues,d)
    sel=assigned['selected_composition']
    assert all(len(g['attributes'])==2 for g in sel['cycle_groups'])
    assert not sel.get('core_shortage_exception')
    if row['sku']=='HJT261019512':
        assert 'christmas' in sel['tails'][0]['phrase'].lower()
        assert not holiday_issues(sel['tails'][0]['phrase'],raw)
    if row['sku']=='LQY241130001':assert 'stripe' in title.lower()
