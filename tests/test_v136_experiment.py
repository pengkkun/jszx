import copy,json
from unittest.mock import patch
from app.ai_experiment_v136 import audit_response,snapshot,run_direct,run_comparison,direct_prompt
from app.example_memory_v136 import examples_for
from app.store import Store
from app.llm import AIConfig

# Synthetic schema/format fixture, not a real product or approved example.
PHRASES=['Christmas Sweatshirts for Women','Festive Graphic Pullovers','Drop Shoulder Design','Ribbed Cuffs','Crew Neck Jumper','Relaxed Fit','Long Sleeves','Casual Top','Contrast Hem','Soft Pile Lining','Winter Sweatshirt']
ROLES=['longtail','longtail','attribute','attribute','core','attribute','attribute','core','attribute','attribute','core']
ROWS=[{'phrase':p,'kind':r,'sources':[f'DEMO.xlsx!{r}!A{i+1}']} for i,(p,r) in enumerate(zip(PHRASES,ROLES))]
PRODUCT={'sku':'SYNTHETIC','selected_keyword_category':'UK女士卫衣','attributes':{'site_locale':'en_GB'},'images':['https://example.invalid/image.jpg'],'variant_count':1}

def obj():
    slots=[{'id':i+1,'phrase':p,'operation':'exact'} for i,p in enumerate(PHRASES)]
    return {'title':' '.join(PHRASES),'tails':slots[:2],'groups':[{'attributes':slots[i:i+2],'core':slots[i+2]} for i in (2,5,8)],'vision_facts':{'holiday_theme':{'value':'Christmas','confidence':'high','evidence':'Photo 1 visible Christmas motif'}}}

def test_format_and_source_roundtrip():
    r=audit_response(obj(),snapshot(ROWS),'sweatshirt',PRODUCT)
    assert 180<=r['characters']<=195
    assert r['mechanical_pass'],r['issues']

def test_forged_source_and_full_longtail_as_core_rejected():
    o=obj();o['groups'][0]['core']['id']=99999
    assert any('来源ID' in x for x in audit_response(o,snapshot(ROWS),'sweatshirt',PRODUCT)['issues'])
    o=obj();rows=copy.deepcopy(ROWS);rows[4]['kind']='longtail'
    assert any('核心词原始角色' in x for x in audit_response(o,snapshot(rows),'sweatshirt',PRODUCT)['issues'])

def test_holiday_gender_and_title_mismatch():
    o=obj();o['tails'].reverse();o['title']=' '.join([x['phrase'] for x in o['tails']]+PHRASES[2:]);r=audit_response(o,snapshot(ROWS),'sweatshirt',PRODUCT)
    assert not r['mechanical_pass'] and any('节日款第一条' in x for x in r['issues'])
    o=obj();o['title']+=' extra'
    assert any('词槽不一致' in x for x in audit_response(o,snapshot(ROWS),'sweatshirt',PRODUCT)['issues'])

def test_ai_receives_full_bank_and_retries_without_solver():
    cfg=AIConfig(api_key='MOCK');first=obj();first['title']='short';good=obj();rows=ROWS+[{'phrase':'additional reference','kind':'hot','sources':['DEMO.xlsx!热搜!A99']}]
    image={'type':'image_url','image_url':{'url':'data:image/jpeg;base64,FAKE'}}
    with patch('app.ai_experiment_v136.prepare_images_for_vision',return_value=([image],['one'],['two'])),patch('app.ai_experiment_v136.chat',side_effect=[json.dumps(first),json.dumps(good)]) as model:
        r=run_direct(cfg,PRODUCT,rows,'sweatshirt')
    assert r['mechanical_pass'] and len(r['attempts'])==2 and r['bank_count']==len(rows)
    sent=model.call_args_list[0].args[1];data=json.loads(sent[1]['content'][0]['text'])
    assert len(data['complete_selected_bank'])==len(rows) and sent[1]['content'][1]==image
    assert 'hist-sweat-01' in sent[0]['content'] and '180-195' in sent[0]['content']

def test_comparison_does_not_write_production_drafts(tmp_path):
    s=Store(tmp_path/'a.db');s.save_draft('SYNTHETIC','Original',[],{},[],approved=True)
    dummy={'title':'candidate','characters':9,'issues':['example'],'mechanical_pass':False}
    with patch('app.ai_experiment_v136.run_program',return_value=dict(dummy)),patch('app.short_writer_v136.run_short',return_value=dict(dummy)):
        r=run_comparison(AIConfig(api_key='MOCK'),PRODUCT,ROWS,s)
    assert set(r['results'])=={'A','B'} and len(r['selected_bank_snapshot'])==len(ROWS)
    assert s.draft('SYNTHETIC')['title']=='Original' and s.draft('SYNTHETIC')['approved']

def test_examples_in_both_memory_modes():
    for branch in ('outerwear','bottoms','sleepwear','sweatshirt'):
        assert len(examples_for(branch))>=3
        assert all(x['id'] in direct_prompt(branch) for x in examples_for(branch))

def test_usage_collector_never_guesses_cache():
    from app.experiment_usage_v136 import collect,record,summarize
    with collect() as rs:
        record('mock',{'prompt_tokens':100,'completion_tokens':30,'prompt_cache_hit_tokens':80,'prompt_cache_miss_tokens':20})
        record('mock',{})
    out=summarize(rs)
    assert out['recorded_responses']==2 and out['responses_with_usage']==1
    assert out['cache_hit_ratio']==.8 and out['input_tokens']==100
    assert summarize([])['cache_hit_ratio'] is None

def test_source_role_snapshot_separates_reference_sources():
    rows=[{'kind':'other','phrase':'example','sources':['a','b','c'],'source_file_placements':[{'role':'other','subcategory':'热搜词','source':'a'},{'role':'other','subcategory':'流量词','source':'b'}]}]
    assert [(x['role'],x['sources']) for x in snapshot(rows)]==[('hot',['a']),('traffic',['b']),('other',['c'])]

def test_program_route_uses_existing_writers_not_draft_worker(tmp_path):
    from app.ai_experiment_v136 import run_program
    s=Store(tmp_path/'route.db');cfg=AIConfig(api_key='MOCK')
    for cat,branch,adapter,writer in [
        ('UK女士外套','outerwear','app.outerwear_sources_v123.bank_from_catalogue','app.outerwear_v123.generate_outerwear_listing'),
        ('UK女士保暖裤','bottoms','app.winter_category_v101.bank_from_catalogue','app.winter_bottoms_v101.generate_winter_listing'),
        ('UK女士睡衣','sleepwear','app.category_engine_v091.sleepwear_bank_from_catalogue','app.sleepwear_v089.generate_pyjamas_listing')]:
        product={**PRODUCT,'selected_keyword_category':cat}
        with patch(adapter,return_value=ROWS),patch(writer,return_value=('',{},['错误：模拟'])) as f:
            result=run_program(cfg,product,ROWS,s,branch)
            assert f.call_count==1 and not result['mechanical_pass']
    with patch('app.ai_title_v073.generate_listing_v073',return_value=('',[],{},['错误：模拟'])) as f:
        result=run_program(cfg,PRODUCT,ROWS,s,'sweatshirt')
        assert f.call_count==1 and not result['mechanical_pass']
    assert s.draft('SYNTHETIC') is None
