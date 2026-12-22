import copy,json
from unittest.mock import patch
from app.short_writer_v136 import audit,run_short,save_approved_pair,approved_pairs,COMMON,STAGE
from app.learning_memory_v135 import active_memory,prepare_messages
from app.llm import AIConfig
from app.store import Store
from app.ai_experiment_v136 import run_comparison

# Synthetic output used for transport and length checks, NOT a real listing.
TITLE='Christmas Sweatshirts for Women Festive Reindeer Graphic Pullovers'
GROUPS=[{'attributes':['Dropped Shoulders','Ribbed Cuffs'],'keyword':'Casual Jumper'},{'attributes':['Crew Neck','Relaxed Fit'],'keyword':'Winter Top'},{'attributes':['Long Sleeves','Contrast Hem'],'keyword':'Everyday Knitwear'}]
HIGHLIGHT=', '.join(' '.join(g['attributes']+[g['keyword']]) for g in GROUPS)
OBJ={'title':TITLE,'highlight':HIGHLIGHT,'first_longtail':'Christmas Sweatshirts for Women','second_longtail':'Festive Reindeer Graphic Pullovers','highlight_groups':GROUPS,'vision_facts':{'holiday_theme':{'value':'Christmas','confidence':'high','evidence':'synthetic fixture only'}}}
P={'sku':'test','selected_keyword_category':'UK女士卫衣','attributes':{'site_locale':'en_GB'},'images':['https://example.invalid/test.jpg']}
ROWS=[{'phrase':'unrelated bank reference','kind':'longtail','sources':['demo.xlsx!A1']}]
IMG={'type':'image_url','image_url':{'url':'data:image/jpeg;base64,FAKE'}}

def test_pair_counts_and_free_words():
    r=audit(OBJ)
    assert r['mechanical_pass'],r['issues']
    assert (r['characters'],r['highlight_characters'])==(66,123)
    assert r['title']==TITLE and r['highlight']==HIGHLIGHT

def test_length_boundaries_and_spaces():
    for field,lo,hi in [('title',65,75),('highlight',120,125)]:
        for n in (lo-1,lo,hi,hi+1):
            o={**OBJ,field:'x'*n};r=audit(o)
            assert any(field+' 实际' in x for x in r['issues'])==(n not in range(lo,hi+1))
    assert not audit({**OBJ,'title':TITLE+' '})['mechanical_pass']

def test_holiday_and_gender():
    o={**OBJ,'title':'Sweatshirts for Women Festive Christmas Reindeer Graphic Pullovers','first_longtail':'Sweatshirts for Women'}
    assert any('节日款第一长尾' in x for x in audit(o)['issues'])
    o={**OBJ,'first_longtail':'Christmas Sweatshirts'}
    assert any('女性' in x for x in audit(o)['issues'])

def test_duplicate_root_and_wrong_group():
    o=copy.deepcopy(OBJ);o['highlight']=HIGHLIGHT.replace('Contrast Hem','Reindeer Hem');o['highlight_groups'][2]['attributes'][1]='Reindeer Hem'
    assert any('重复词根' in x for x in audit(o)['issues'])
    o=copy.deepcopy(OBJ);o['highlight_groups'][0]['attributes'].pop()
    assert not audit(o)['mechanical_pass']

def test_full_bank_and_retry_no_solver(tmp_path):
    s=Store(tmp_path/'short.db');cfg=AIConfig(api_key='mock')
    with patch('app.short_writer_v136.prepare_images_for_vision',return_value=([IMG],['ok'],['bad'])),patch('app.short_writer_v136.chat',side_effect=[json.dumps({**OBJ,'title':'bad'}),json.dumps(OBJ)]) as m:
        r=run_comparison(cfg,P,ROWS,s,('B',))['results']['B']
    assert r['mechanical_pass'] and len(r['attempts'])==2 and r['failed_image_count']==1
    messages=m.call_args_list[0].args[1];data=json.loads(messages[1]['content'][0]['text'])
    assert len(data['complete_selected_bank'])==1 and messages[1]['content'][1]==IMG
    assert '65–75' in messages[0]['content'] and '120–125' in messages[0]['content']
    assert '实际 3 字符' in m.call_args_list[1].args[1][-1]['content']
    assert s.draft('test') is None

def test_memory_separation_and_human_approval(tmp_path):
    s=Store(tmp_path/'memory.db')
    with active_memory(s,'UK女士卫衣','en_GB','test'):
        messages=[{'role':'system','content':COMMON}]
        assert prepare_messages(messages,STAGE)==(messages,None)
    report={'sku':'test','category':'UK女士卫衣','locale':'en_GB','results':{'B':audit(OBJ)}}
    assert not approved_pairs(s,'UK女士卫衣','en_GB','another')
    save_approved_pair(s,report)
    assert approved_pairs(s,'UK女士卫衣','en_GB','another')[0]['highlight']==HIGHLIGHT
    assert not approved_pairs(s,'UK女士睡衣','en_GB','another')
    assert not approved_pairs(s,'UK女士卫衣','en_GB','test')
    assert not s.examples('UK女士卫衣','en_GB')
    s.save_setting('ai_learning_memory_enabled','0')
    assert not approved_pairs(s,'UK女士卫衣','en_GB','another')

def test_invalid_json_retry_and_no_image(tmp_path):
    import pytest
    from app.llm import AIError
    cfg=AIConfig(api_key='mock')
    with patch('app.short_writer_v136.prepare_images_for_vision',return_value=([],[],['bad'])),patch('app.short_writer_v136.chat') as m:
        with pytest.raises(AIError):run_short(cfg,P,ROWS,'sweatshirt')
        assert not m.called
    with patch('app.short_writer_v136.prepare_images_for_vision',return_value=([IMG],['ok'],[])),patch('app.short_writer_v136.chat',side_effect=['bad',json.dumps(OBJ)]):
        assert run_short(cfg,P,ROWS,'sweatshirt')['mechanical_pass']

def test_holiday_theme_observed_in_garment_type_facts():
    # Model folds the holiday motif into garment_type.value/evidence instead of a
    # dedicated holiday_theme field; the guard must still corroborate the holiday.
    o=copy.deepcopy(OBJ)
    o['vision_facts']={'garment_type':{'value':"Women's full-length Christmas-print sweatshirt",
        'confidence':'high','evidence':'Photo shows Santa, reindeer and tree motifs.'}}
    r=audit(o)
    assert not any('节日' in x for x in r['issues']), r['issues']


def test_ai_only_receives_combined_bank_and_does_not_assemble(tmp_path):
    from app.lan.word_repo import ManagedWordRepository
    from app.xiyou_system import set_words
    store = Store(tmp_path/'studio.db')
    repo = ManagedWordRepository(tmp_path/'xiyou.db', '')
    set_words(repo._store, 'UK裤子', 'keyword', ['thermal leggings'])
    product = dict(P, selected_keyword_category='UK女士保暖裤')
    with patch('app.short_writer_v136.prepare_images_for_vision', return_value=([IMG], ['ok'], [])), \
         patch('app.short_writer_v136.chat', return_value=json.dumps(OBJ)) as call, \
         patch('app.ai_experiment_v136.run_program') as program:
        report = run_comparison(AIConfig(api_key='mock'), product, ROWS, store, ('B',), repo)
    program.assert_not_called()
    call.assert_called_once()
    messages = call.call_args.args[1]
    assert 'prefer rows whose sources include xiyou_system' in messages[0]['content']
    sent = json.loads(messages[1]['content'][0]['text'])['complete_selected_bank']
    assert sent == report['selected_bank_snapshot']
    assert {r['phrase'] for r in sent} == {'thermal leggings', ROWS[0]['phrase']}
    assert report['xiyou']['category'] == 'UK裤子' and report['xiyou']['count'] == 1
    assert report['results']['B']['title'] == OBJ['title']
    assert report['results']['B']['highlight'] == OBJ['highlight']
    assert not store.drafts()


def test_missing_requested_xiyou_stops_before_paid_ai(tmp_path):
    import pytest
    from app.lan.word_repo import ManagedWordRepository
    repo = ManagedWordRepository(tmp_path/'xiyou.db', '')
    with patch('app.short_writer_v136.chat') as call, pytest.raises(ValueError, match='MCP'):
        run_comparison(AIConfig(api_key='mock'), P, ROWS, Store(tmp_path/'studio.db'), ('B',), repo)
    call.assert_not_called()


def test_large_bank_retains_every_phrase_and_role_without_cell_addresses(tmp_path):
    from app.ai_experiment_v136 import snapshot
    long_ref = 'source.xlsx!A1' * 110000
    rows = [
        {'phrase':'thermal leggings', 'kind':'longtail', 'sources':[long_ref,'xiyou_system']},
        {'phrase':'thermal leggings', 'kind':'core', 'sources':['terms.xlsx!A1'], 'volume':30},
        {'phrase':'warm leggings', 'kind':'traffic', 'sources':['xiyou_system']},
    ]
    with patch('app.short_writer_v136.prepare_images_for_vision', return_value=([IMG], ['ok'], [])), \
         patch('app.short_writer_v136.chat', return_value=json.dumps(OBJ)) as call:
        result = run_short(AIConfig(api_key='mock'), P, rows, 'sweatshirt')
    packet = json.loads(call.call_args.args[1][1]['content'][0]['text'])
    assert 'bank_format' in packet and long_ref not in str(packet)
    assert packet['complete_selected_bank'] == [
        ['thermal leggings', [[1,'longtail','both'],[2,'core','uploaded',30]]],
        ['warm leggings', [[3,'traffic','xiyou_system']]],
    ]
    assert result['bank_count'] == len(snapshot(rows)) == 3
    assert result['title'] == TITLE and result['highlight'] == HIGHLIGHT
