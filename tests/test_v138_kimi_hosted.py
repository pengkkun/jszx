import base64,json,copy
from unittest.mock import patch
import httpx,pytest
from app.kimi_hosted_v138 import Config,Bank,Hosted,verify_memory,verify_result,generate,new_probe,audit_pair,TOOLS
from test_v136_short_writer import OBJ,ROWS,P

C=Config('mock-key','agent_test','env_test','mstr_test','Test Store','a'*32)
PHOTO={'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(b'fake-jpeg').decode()}}

def ev(n,kind,data):return {'id':'sevt_'+str(n),'type':kind,'data':data}
def fake(*,mount=True,read=True,correct=True,product=False,search=True,completion=True):
    captured=[];sent=[];state={'filename':None}
    def handle(req):
        path=req.url.path;captured.append(req)
        assert req.headers['kimi-api-version']=='2026-09-01-beta'
        assert req.headers['authorization']=='Bearer mock-key'
        # The probe is only present in server responses, not in any client requests.
        assert C.probe.encode() not in req.content
        if path=='/v1/files':
            import re
            state['filename']=re.search(rb'filename="([^"]+)"',req.content).group(1).decode()
            return httpx.Response(201,json={'id':'file_img','filename':state['filename']})
        if path=='/v1/sessions' and req.method=='POST':
            obj=json.loads(req.content);assert obj['resources'][0]['access']=='read_only';assert obj['resources'][0]['memory_store_id']==C.memory_id
            assert obj['agent_overrides']['model']=={'id':'kimi-k3.1-pro','reasoning_effort':'low'}
            custom=[x for x in obj['agent_overrides']['tools'] if x.get('type')=='custom']
            assert 'additionalProperties' not in req.content.decode()
            if custom:
                assert len(custom)==3
                assert all(set(x['input_schema']) <= {'type','properties','required'} for x in custom)
            assert 'complete_selected_bank' not in req.content.decode();assert '180–195' not in req.content.decode()
            assert obj['agent_overrides']['tools'][0]['configs'][0]['enabled'];assert not obj['agent_overrides']['tools'][0]['default_config']['enabled']
            return httpx.Response(201,json={'id':'sesn_test'})
        if path=='/v1/sessions/sesn_test':return httpx.Response(200,json={'resources':[{'type':'memory_store','memory_store_id':C.memory_id if mount else 'mstr_wrong','access':'read_only'}]})
        if path.endswith('/events') and req.method=='POST':
            sent.extend(json.loads(req.content)['events']);return httpx.Response(202,json={})
        if path.endswith('/events'):
            events=[]
            if read:events.extend([ev(1,'agent.tool_use',{'tool_use':{'name':'read_file','id':'read1','input':{'file_path':C.path}}}),ev(2,'agent.tool_result',{'tool_result':{'tool_use_id':'read1','content':[{'type':'text','text':'JSZX_MEMORY_CHECK='+C.probe}]}})])
            if product:
                events.append(ev(3,'agent.tool_use',{'tool_use':{'name':'read_file','id':'pic','input':{'file_path':'/mnt/upload/'+state['filename']}}}))
                events.append(ev('picresult','agent.tool_result',{'tool_result':{'tool_use_id':'pic','content':[{'type':'text','text':'image received'}],'is_error':False}}))
                if search:events.append(ev(4,'agent.custom_tool_use',{'name':'search_keywords','input':{'query':'unrelated','role':'longtail'}}))
                if search and not any(x['type']=='user.custom_tool_result' for x in sent):return httpx.Response(200,json={'items':events})
            obj={'memory_check':C.probe if correct else 'wrong'}
            if product:obj.update(copy.deepcopy(OBJ),source_notes=[{'id':1,'phrase':ROWS[0]['phrase'],'operation':'reference'}])
            events.append(ev(5,'agent.message',{'content':[{'type':'text','text':json.dumps(obj)}]}))
            if completion:events.append(ev(6,'session.status',{'status':'idle','stop_reason':{'type':'end_turn'}}))
            return httpx.Response(200,json={'items':events})
        raise AssertionError(path)
    return httpx.MockTransport(handle),captured,sent

def test_readonly_bound_and_secret_roundtrip(tmp_path):
    t,req,sent=fake();r=verify_memory(C,t,registry_path=tmp_path/'sessions.json');v=r['verification'];assert v['verified'] and v['correlated_tool_result_contains_marker'];assert len(sent)==1;assert C.probe not in json.dumps(r);assert not any(x.method=='POST' and '/memory-stores/' in x.url.path for x in req)

@pytest.mark.parametrize('read,correct',[(False,True),(True,False),(False,False)])
def test_self_report_not_enough(read,correct):
    t,_,_=fake(read=read,correct=correct);v=verify_memory(C,t)['verification'];assert not v['verified'];assert v['actual_rule_read_event']==read and v['random_marker_match']==correct

def test_wrong_mount_blocks_before_model_call():
    t,_,sent=fake(mount=False)
    with pytest.raises(RuntimeError,match='服务器未确认'):verify_memory(C,t)
    assert not sent

def test_dynamic_bank_paginated_full_search_and_roles():
    rows=[{'phrase':f'Jacket {i}','kind':'longtail','sources':[f'a.xlsx!A{i}']} for i in range(101)]+[{'phrase':'Jacket 0','kind':'core','sources':['b.xlsx!B2']}]
    b=Bank(rows);p=b.call('search_keywords',{'query':'jacket','role':'longtail','limit':40});assert p['total']==101 and p['next_offset']==40 and len(p['items'])==40
    assert b.call('search_keywords',{'query':'jacket','role':'longtail','offset':80,'limit':40})['next_offset'] is None
    assert b.call('search_keywords',{'query':'jacket','role':'core'})['total']==1
    assert b.call('keyword_details',{'ids':[102]})['items'][0]['sources']==['b.xlsx!B2']
    with pytest.raises(ValueError):b.call('search_keywords',{'query':'jacket','role':'all','limit':10000})

def test_generation_real_event_protocol_and_no_full_bank(tmp_path):
    t,req,sent=fake(product=True)
    with patch('app.kimi_hosted_v138.prepare_images_for_vision',return_value=([PHOTO],['url'],[])),patch('app.kimi_hosted_v138.time.sleep'):
        r=generate(C,P,ROWS,t,registry_path=tmp_path/'sessions.json')
    assert r['verification']['verified'] and r['result']['mechanical_pass'],r
    assert r['result']['characters']==66 and r['result']['highlight_characters']==123
    assert r['returned_unique_count']==1 and len(r['keyword_calls'])==1
    assert r['reported_usage_events']==[] and 'memory_check' not in r['result']['assigned']
    assert r['image_read_events'];result=[x for x in sent if x['type']=='user.custom_tool_result'];assert len(result)==1 and result[0]['data']['event_id']=='sevt_4'
    assert all(b'complete_selected_bank' not in x.content for x in req)

def test_bad_memory_blocks_good_pair(tmp_path):
    t,_,_=fake(product=True,correct=False)
    with patch('app.kimi_hosted_v138.prepare_images_for_vision',return_value=([PHOTO],['url'],[])),patch('app.kimi_hosted_v138.time.sleep'):
        r=generate(C,P,ROWS,t,registry_path=tmp_path/'sessions.json')
    assert not r['result']['mechanical_pass'] and not r['verification']['verified']

def test_bad_source_cannot_pass():
    b=Bank(ROWS);b.call('search_keywords',{'query':'','role':'all'});o={**OBJ,'source_notes':[{'id':999,'phrase':'fabricated','operation':'exact'}]};assert not audit_pair(o,b)['mechanical_pass']

def test_no_photo_no_paid_request():
    t,req,_=fake(product=True)
    with patch('app.kimi_hosted_v138.prepare_images_for_vision',return_value=([],[],['bad'])):
        with pytest.raises(ValueError,match='没有有效'):generate(C,P,ROWS,t)
    assert not req

def test_random_marker_format():assert len(new_probe())==32 and new_probe()!=new_probe()


def test_custom_tool_schemas_use_kimi_safe_subset():
    # Kimi Hosted Agents rejects additionalProperties on input_schema (HTTP 400).
    # Keep the wire schema deliberately small; enforce bounds and unknown keys locally.
    for tool in TOOLS:
        schema=tool['input_schema']
        assert set(schema) <= {'type','properties','required'}
        assert 'additionalProperties' not in schema
        assert schema['type']=='object'
        for prop in schema['properties'].values():
            assert set(prop) <= {'type','items','enum'}
            assert 'additionalProperties' not in prop


def test_tool_argument_bounds_are_enforced_locally_without_schema_keywords():
    b=Bank([{'phrase':'Jacket','kind':'longtail','sources':['a.xlsx!A1']}])
    with pytest.raises(ValueError,match='Unexpected tool arguments'):
        b.call('keyword_stats',{'extra':True})
    with pytest.raises(ValueError,match='Invalid search parameters'):
        b.call('search_keywords',{'query':'jacket','role':'all','limit':10000})
    with pytest.raises(ValueError,match='Invalid IDs'):
        b.call('keyword_details',{'ids':[1]*31})


def test_empty_first_draft_triggers_one_text_only_rework(tmp_path):
    # First turn returns an empty-shell JSON; the generator must send ONE text-only
    # rework in the same session (no image/bank resend) and adopt the good second draft.
    import re
    sent=[];events=[];state={'filename':None};round_no={'n':0}
    base=[
        ev(1,'agent.tool_use',{'tool_use':{'name':'read_file','id':'read1','input':{'file_path':C.path}}}),
        ev(2,'agent.tool_result',{'tool_result':{'tool_use_id':'read1','content':[{'type':'text','text':'JSZX_MEMORY_CHECK='+C.probe}]}}),
        ev(4,'agent.custom_tool_use',{'name':'search_keywords','input':{'query':'','role':'all'}}),
    ]
    def handle(req):
        path=req.url.path
        if path=='/v1/files':
            state['filename']=re.search(rb'filename="([^"]+)"',req.content).group(1).decode()
            return httpx.Response(201,json={'id':'file_img','filename':state['filename']})
        if path=='/v1/sessions' and req.method=='POST':
            return httpx.Response(201,json={'id':'sesn_test'})
        if path=='/v1/sessions/sesn_test':
            return httpx.Response(200,json={'resources':[{'type':'memory_store','memory_store_id':C.memory_id,'access':'read_only'}]})
        if path.endswith('/events') and req.method=='POST':
            sent.extend(json.loads(req.content)['events']);round_no['n']+=1
            base.append(ev(3,'agent.tool_use',{'tool_use':{'name':'read_file','id':'pic','input':{'file_path':'/mnt/upload/'+state['filename']}}}))
            base.append(ev('pic','agent.tool_result',{'tool_result':{'tool_use_id':'pic','content':[{'type':'text','text':'image received'}],'is_error':False}}))
            if round_no['n']==1:
                empty={'title':'','highlight':'','first_longtail':'','second_longtail':'','highlight_groups':[],
                       'category_check':{'branch':'sweatshirt','confidence':'high','evidence':'x'},
                       'source_notes':[{'id':1,'phrase':ROWS[0]['phrase'],'operation':'reference'}]}
                events.append(ev(50,'agent.message',{'content':[{'type':'text','text':json.dumps(empty)}]}))
            else:
                good=copy.deepcopy(OBJ);good['memory_check']=C.probe
                good['source_notes']=[{'id':1,'phrase':ROWS[0]['phrase'],'operation':'reference'}]
                events.append(ev(51,'agent.message',{'content':[{'type':'text','text':json.dumps(good)}]}))
            events.append(ev(60+round_no['n'],'session.status',{'status':'idle','stop_reason':{'type':'end_turn'}}))
            return httpx.Response(202,json={})
        if path.endswith('/events'):
            return httpx.Response(200,json={'items':base+events})
        raise AssertionError(path)
    t=httpx.MockTransport(handle)
    with patch('app.kimi_hosted_v138.prepare_images_for_vision',return_value=([PHOTO],['url'],[])),patch('app.kimi_hosted_v138.time.sleep'):
        r=generate(C,P,ROWS,t,registry_path=tmp_path/'sessions.json')
    # Two outbound messages: original prompt + one text-only rework.
    assert [x['type'] for x in sent if x['type']=='user.message']==['user.message','user.message']
    assert r['result']['title']==OBJ['title'] and r['result']['highlight']==OBJ['highlight']
    assert r['result']['mechanical_pass'],r['result']['issues']
