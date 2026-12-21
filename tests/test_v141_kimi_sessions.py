import json
from pathlib import Path
import httpx
import pytest
from app.kimi_hosted_v138 import (
    Bank, Config, Hosted, SessionRegistry, infer_category, make_session_key,
    audit_pair,
)
from test_v136_short_writer import OBJ, ROWS, P

C = Config('mock-key','agent_test','env_test','mstr_test','Test Store','a'*32)


def test_search_limit_200_is_clamped_and_paginated():
    rows=[{'phrase':f'Christmas jacket {i}','kind':'longtail','sources':[f'bank.xlsx!A{i+1}']} for i in range(100)]
    b=Bank(rows)
    out=b.call('search_keywords',{'query':'christmas','role':'longtail','limit':200,'offset':0})
    assert len(out['items'])==40
    assert out['requested_limit']==200 and out['effective_limit']==40
    assert out['next_offset']==40
    assert 'clamped' in out['notice']
    second=b.call('search_keywords',{'query':'christmas','role':'longtail','limit':200,'offset':out['next_offset']})
    assert len(second['items'])==40 and second['next_offset']==80


def test_keyword_details_rejects_unsearched_or_guessed_ids():
    b=Bank([{'phrase':'High Waisted Trousers','kind':'longtail','sources':['bank.xlsx!A2']}])
    before=b.call('keyword_details',{'ids':[1,999]})
    assert before['items']==[]
    assert before['not_previously_returned']==[1,999]
    b.call('search_keywords',{'query':'high waisted','role':'longtail'})
    after=b.call('keyword_details',{'ids':[1,999]})
    assert after['items'][0]['phrase']=='High Waisted Trousers'
    assert after['not_previously_returned']==[999]


def test_infer_category_from_product_text_without_excel_category_column():
    product={'sku':'x','name':'Womens Fleece Lined Trousers','category':'',
             'description':'High waisted thermal leggings','source_title_hints':[], 'attributes':{}}
    libs=[{'id':1,'writing_category':'UK女士外套','word_count':500},
          {'id':2,'writing_category':'UK女士保暖裤','word_count':300}]
    category,proof=infer_category(product,'UK女士外套',libs)
    assert category=='UK女士保暖裤'
    assert proof['branch']=='bottoms' and proof['confidence']=='high'
    assert proof['method']=='商品名称/原标题/描述/属性自动识别'


def test_infer_category_blocks_when_detected_branch_has_no_selected_bank():
    product={'name':'Womens Pyjamas Set','category':'','attributes':{}}
    libs=[{'id':1,'writing_category':'UK女士外套','word_count':200}]
    with pytest.raises(ValueError,match='不包含该类目'):
        infer_category(product,'UK女士外套',libs)


def test_ambiguous_category_uses_only_provisional_scope_fallback():
    product={'name':'Womens Clothing','category':'','attributes':{}}
    libs=[{'id':1,'writing_category':'UK女士外套','word_count':200}]
    category,proof=infer_category(product,'UK女士外套',libs)
    assert category=='UK女士外套'
    assert proof['confidence']=='provisional'


def test_session_key_separates_country_category_and_bank():
    product={**P,'selected_keyword_category':'UK女士外套','attributes':{'site_locale':'en_GB'}}
    k1,_,m1=make_session_key(C,product,ROWS)
    p2={**product,'selected_keyword_category':'UK女士睡衣'}
    k2,_,m2=make_session_key(C,p2,ROWS)
    p3={**product,'attributes':{'site_locale':'de_DE'}}
    k3,_,m3=make_session_key(C,p3,ROWS)
    assert len({k1,k2,k3})==3
    assert m1['locale']=='en_GB' and m2['category']=='UK女士睡衣' and m3['locale']=='de_DE'


def test_session_registry_tracks_usage_and_can_be_cleared(tmp_path):
    path=tmp_path/'sessions.json';r=SessionRegistry(path)
    r.put('abc',{'session_id':'sesn_1','use_count':0,'token_total':0,'pending':False})
    r.mark_pending('abc','SKU1')
    assert r.get('abc')['pending'] is True
    entry=r.complete('abc',[{'usage':{'total_tokens':123}}],{'verified':True,'server_bound_read_only':True,
        'actual_rule_read_event':True,'random_marker_match':True,'correlated_tool_result_contains_marker':True,
        'rule_path':'data_1','read_events':[]})
    assert entry['use_count']==1 and entry['token_total']==123 and entry['memory_verified'] is True
    assert 'api_key' not in path.read_text(encoding='utf-8')
    r.clear();assert not path.exists()


def test_reuse_existing_idle_session_adds_only_new_image_resources():
    requests=[]
    def handle(req):
        requests.append(req)
        if req.method=='GET' and req.url.path=='/v1/sessions/sesn_cached':
            return httpx.Response(200,json={'status':'idle','resources':[{'type':'memory_store','memory_store_id':C.memory_id,'access':'read_only'}]})
        if req.method=='POST' and req.url.path=='/v1/sessions/sesn_cached/resources':
            return httpx.Response(201,json={'id':'resource_img'})
        raise AssertionError((req.method,req.url.path))
    with Hosted(C,httpx.MockTransport(handle)) as h:
        ok=h.reuse({'session_id':'sesn_cached','memory_verified':True,'tools_ready':True},['file_new'])
        assert ok and h.sid=='sesn_cached' and h.reused and h.bound
    assert [r.method for r in requests]==['GET','POST']
    assert json.loads(requests[-1].content)=={'type':'file','file_id':'file_new'}


def test_reused_session_does_not_replay_previous_custom_tool_calls():
    old={'id':'sevt_old','type':'agent.custom_tool_use','data':{'name':'keyword_stats','input':{}}}
    state={'events':[old]}
    def handle(req):
        if req.method=='POST' and req.url.path=='/v1/sessions/sesn_cached/events':
            state['events'].extend([
                {'id':'sevt_new_msg','type':'agent.message','data':{'content':[{'type':'text','text':'done'}]}},
                {'id':'sevt_new_end','type':'session.status','data':{'status':'idle','stop_reason':{'type':'end_turn'}}},
            ])
            return httpx.Response(202,json={})
        if req.method=='GET' and req.url.path=='/v1/sessions/sesn_cached/events':
            return httpx.Response(200,json={'items':state['events']})
        raise AssertionError((req.method,req.url.path))
    with Hosted(C,httpx.MockTransport(handle)) as h:
        h.sid='sesn_cached';h.bound=True;h.reused=True
        bank=Bank(ROWS)
        out=h.run('new SKU',bank,timeout=1)
        assert out['text']=='done'
        assert bank.log==[]


def test_verify_memory_persists_bootstrap_session_for_first_sku(tmp_path):
    from test_v138_kimi_hosted import fake
    from app.kimi_hosted_v138 import verify_memory, make_bootstrap_key
    transport,_,_=fake()
    path=tmp_path/'bootstrap.json'
    result=verify_memory(C,transport,registry_path=path)
    assert result['verification']['verified']
    entry=SessionRegistry(path).get(make_bootstrap_key(C))
    assert entry['session_id']=='sesn_test'
    assert entry['memory_verified'] is True
    assert entry['tools_ready'] is False


def test_reuse_bootstrap_session_patches_in_keyword_tools_before_product_run():
    calls=[]
    def handle(req):
        calls.append(req)
        if req.method=='GET' and req.url.path=='/v1/sessions/sesn_boot':
            return httpx.Response(200,json={'status':'idle','resources':[{'type':'memory_store','memory_store_id':C.memory_id,'access':'read_only'}]})
        if req.method=='PATCH' and req.url.path=='/v1/sessions/sesn_boot':
            body=json.loads(req.content)
            names=[x.get('name') for x in body['agent_overrides']['tools'] if x.get('type')=='custom']
            assert names==['keyword_stats','search_keywords','keyword_details']
            return httpx.Response(200,json={'id':'sesn_boot'})
        if req.method=='POST' and req.url.path=='/v1/sessions/sesn_boot/resources':
            return httpx.Response(201,json={'id':'res1'})
        raise AssertionError((req.method,req.url.path))
    with Hosted(C,httpx.MockTransport(handle)) as h:
        assert h.reuse({'session_id':'sesn_boot','tools_ready':False},['file_1'],title='JSZX en_GB | UK女士外套')
    assert [x.method for x in calls]==['GET','PATCH','POST']


def test_category_mismatch_is_an_independent_audit_failure():
    bank=Bank(ROWS);bank.call('search_keywords',{'query':'unrelated','role':'longtail'})
    obj={**OBJ,'source_notes':[{'id':1,'phrase':ROWS[0]['phrase'],'operation':'exact'}],
         'category_check':{'branch':'bottoms','confidence':'high','evidence':'visible trousers'}}
    product={'category_detection':{'branch':'outerwear','category':'UK女士外套'}}
    result=audit_pair(obj,bank,product)
    assert any('图片识别类目与软件预判类目不一致' in x for x in result['issues'])


def test_get_retries_on_429_but_post_is_never_automatically_replayed(monkeypatch):
    monkeypatch.setattr('app.kimi_hosted_v138.time.sleep',lambda _:None)
    calls=[]
    def handle(req):
        calls.append(req.method)
        if req.method=='GET' and calls.count('GET')==2:return httpx.Response(200,json={'status':'idle'})
        return httpx.Response(429,text='rate limited',headers={'Retry-After':'1'})
    with Hosted(C,httpx.MockTransport(handle)) as h:
        assert h.req('GET','sessions/sesn_demo')['status']=='idle'
        with pytest.raises(RuntimeError,match='HTTP 429'):h.req('POST','sessions',json={})
    assert calls==['GET','GET','POST']


def test_pending_other_category_blocks_new_paid_call(tmp_path,monkeypatch):
    from app.kimi_hosted_v138 import generate
    from test_v138_kimi_hosted import PHOTO
    path=tmp_path/'sessions.json'
    registry=SessionRegistry(path)
    registry.put('other_scope',{'session_id':'sesn_pending','pending':True,'pending_sku':'old'})
    monkeypatch.setattr('app.kimi_hosted_v138.prepare_images_for_vision',lambda *a,**kw:([PHOTO],['url'],[]))
    calls=[]
    def handle(req):calls.append(req);raise AssertionError('unexpected paid call')
    with pytest.raises(RuntimeError,match='sesn_pending'):
        generate(C,P,ROWS,httpx.MockTransport(handle),registry_path=path)
    assert not calls


def test_two_skus_reuse_verified_session_without_rereading_rules(tmp_path,monkeypatch):
    from app.kimi_hosted_v138 import generate
    from test_v138_kimi_hosted import PHOTO
    import copy,re
    monkeypatch.setattr('app.kimi_hosted_v138.prepare_images_for_vision',lambda *a,**kw:([PHOTO],['url'],[]))
    monkeypatch.setattr('app.kimi_hosted_v138.time.sleep',lambda _:None)
    requests=[];prompts=[];events=[];image_names=[];turn=0
    def event(kind,data):
        events.append({'id':'sevt_'+str(len(events)+1),'type':kind,'data':data})
    def handle(req):
        nonlocal turn
        requests.append((req.method,req.url.path));path=req.url.path
        if req.method=='POST' and path=='/v1/files':
            name=re.search(rb'filename="([^"]+)"',req.content).group(1).decode();image_names.append(name)
            return httpx.Response(201,json={'id':'file_'+str(len(image_names)),'filename':name})
        if req.method=='POST' and path=='/v1/sessions':return httpx.Response(201,json={'id':'sesn_shared'})
        if req.method=='GET' and path=='/v1/sessions/sesn_shared':
            return httpx.Response(200,json={'status':'idle','resources':[{'type':'memory_store','memory_store_id':C.memory_id,'access':'read_only'}]})
        if req.method=='PATCH' and path=='/v1/sessions/sesn_shared':return httpx.Response(200,json={'id':'sesn_shared'})
        if req.method=='POST' and path.endswith('/resources'):return httpx.Response(201,json={'id':'res_'+str(turn+1)})
        if req.method=='GET' and path.endswith('/events'):return httpx.Response(200,json={'items':events})
        if req.method=='POST' and path.endswith('/events'):
            e=json.loads(req.content)['events'][0]
            if e['type']=='user.message':
                turn+=1;prompts.append(e['data']['content'][0]['text'])
                if turn==1:
                    event('agent.tool_use',{'tool_use':{'name':'read_file','id':'read_rule','input':{'file_path':C.path}}})
                    event('agent.tool_result',{'tool_result':{'tool_use_id':'read_rule','content':[{'type':'text','text':C.probe}]}})
                pic='pic'+str(turn)
                event('agent.tool_use',{'tool_use':{'name':'read_file','id':pic,'input':{'file_path':'/mnt/agents/upload/'+image_names[-1]}}})
                event('agent.tool_result',{'tool_result':{'tool_use_id':pic,'content':[{'type':'text','text':'image'}]}})
                event('agent.custom_tool_use',{'name':'search_keywords','input':{'query':'unrelated','role':'longtail','limit':200,'offset':0}})
            elif e['type']=='user.custom_tool_result':
                data=json.loads(e['data']['content'][0]['text']);assert data['items'][0]['id']==1
                obj={**copy.deepcopy(OBJ),'memory_check':C.probe if turn==1 else '',
                     'source_notes':[{'id':1,'phrase':ROWS[0]['phrase'],'operation':'reference'}]}
                event('agent.message',{'content':[{'type':'text','text':json.dumps(obj)}]})
                event('session.status',{'status':'idle','stop_reason':{'type':'end_turn'},'usage':{'total_tokens':1000}})
            return httpx.Response(202,json={})
        raise AssertionError((req.method,path))
    t=httpx.MockTransport(handle);path=tmp_path/'sessions.json'
    first=generate(C,{**P,'sku':'SKU1'},ROWS,t,registry_path=path)
    second=generate(C,{**P,'sku':'SKU2'},ROWS,t,registry_path=path)
    assert first['result']['mechanical_pass'] and second['result']['mechanical_pass']
    assert not first['session']['reused'] and second['session']['reused']
    assert second['verification']['reused_session_proof']
    assert requests.count(('POST','/v1/sessions'))==1
    assert len(image_names)==2 and image_names[1] in prompts[1] and image_names[0] not in prompts[1]
    assert C.path not in prompts[1] and C.probe not in ''.join(prompts)
    assert 'SKU2' in prompts[1] and len(second['keyword_calls'])==1
    assert second['session']['use_count']==2 and second['session']['token_total']==2000


def test_session_key_changes_when_bank_or_credential_changes():
    from dataclasses import replace
    a,_,_=make_session_key(C,P,ROWS)
    b,_,_=make_session_key(C,P,ROWS+[{'phrase':'New term','kind':'longtail','sources':['new.xlsx!A1']}])
    c,_,_=make_session_key(replace(C,api_key='other-key'),P,ROWS)
    assert len({a,b,c})==3


def test_status_only_recovery_unlocks_idle_and_preserves_running(tmp_path):
    from app.kimi_hosted_v138 import inspect_pending_sessions
    registry=SessionRegistry(tmp_path/'sessions.json')
    registry.put('one',{'session_id':'sesn_finished','pending':True,'pending_sku':'old','memory_verified':True})
    registry.put('two',{'session_id':'sesn_running','pending':True,'pending_sku':'other'})
    calls=[]
    def handler(req):
        calls.append(req.method)
        assert req.method=='GET'
        return httpx.Response(200,json={'status':'idle' if req.url.path.endswith('finished') else 'running'})
    out=inspect_pending_sessions(C,httpx.MockTransport(handler),registry_path=registry.path)
    assert out['still_pending']==1 and calls==['GET','GET']
    assert registry.get('one')['memory_verified'] and not registry.get('one')['pending']
    assert registry.get('two')['pending']


def test_pending_memory_verification_does_not_submit_another_task(tmp_path):
    from app.kimi_hosted_v138 import verify_memory
    registry=SessionRegistry(tmp_path/'sessions.json')
    registry.put('existing',{'session_id':'sesn_old','pending':True,'pending_sku':'old'})
    calls=[]
    def handler(req):calls.append(req);raise AssertionError('must not call')
    with pytest.raises(RuntimeError,match='sesn_old'):
        verify_memory(C,httpx.MockTransport(handler),registry_path=registry.path)
    assert not calls
