"""v0.7.8 structured diagnostic logs. No API key, image bytes, or raw prompts."""
from __future__ import annotations
import contextvars, json, time, re, threading, zipfile
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
from .store import app_dir

_ctx=contextvars.ContextVar("jszx_trace",default=None)
_stage=contextvars.ContextVar("jszx_stage",default="unspecified")
_lock=threading.Lock()
_secret=re.compile(r"(sk-[A-Za-z0-9._-]{8,}|Bearer\s+\S+|api[_ -]?key\s*[:=]\s*\S+)",re.I)

def log_path(task_id):
    folder=app_dir()/'test_logs'
    folder.mkdir(parents=True,exist_ok=True)
    return folder/f"task_{int(task_id)}.jsonl"

@contextmanager
def track_task(task_id,sku):
    tok=_ctx.set((int(task_id),str(sku)))
    try:yield
    finally:_ctx.reset(tok)

@contextmanager
def stage(name):
    token=_stage.set(str(name))
    try:yield
    finally:_stage.reset(token)

def current_stage():
    return _stage.get()

def clean(v,depth=0):
    if depth>4:return "<omitted>"
    if isinstance(v,str):
        return _secret.sub("[REDACTED]",v[:800])
    if isinstance(v,(int,float,bool)) or v is None:return v
    if isinstance(v,dict):
        return {str(k)[:60]:clean(value,depth+1) for k,value in list(v.items())[:45]
                if not any(x in str(k).lower() for x in ("api_key","api-key","image_data",
                                                          "data_uri","raw_prompt","base64","password"))}
    if isinstance(v,(list,tuple)):
        return [clean(x,depth+1) for x in list(v)[:45]]
    return str(type(v).__name__)

def event(kind,**fields):
    identity=_ctx.get()
    if identity is None:return
    task_id,sku=identity
    rec={'time':datetime.now(timezone.utc).isoformat(timespec="seconds"),
         'task_id':task_id,'sku':sku,'kind':str(kind),'stage':current_stage()}
    rec.update({str(k):clean(v) for k,v in fields.items()})
    with _lock:
        with log_path(task_id).open('a',encoding='utf-8') as output:
            output.write(json.dumps(rec,ensure_ascii=False,separators=(',',':'))+'\n')

def read_records(task_id):
    p=log_path(task_id)
    if not p.exists():return []
    records=[]
    for line in p.read_text(encoding='utf-8').splitlines():
        try:records.append(json.loads(line))
        except (ValueError,TypeError):continue
    return records

def summary_text(task_id):
    events=read_records(task_id)
    api=[e for e in events if e.get('kind')=='api_call']
    known=[e for e in api if isinstance(e.get('input_tokens'),int) and
                             isinstance(e.get('output_tokens'),int)]
    input_total=sum(e['input_tokens'] for e in known)
    output_total=sum(e['output_tokens'] for e in known)
    cached=[e for e in api if type(e.get('prompt_cache_hit_tokens')) is int and type(e.get('prompt_cache_miss_tokens')) is int]
    hits=sum(e['prompt_cache_hit_tokens'] for e in cached)
    misses=sum(e['prompt_cache_miss_tokens'] for e in cached)
    cache_summary=(f'服务商缓存统计：{len(cached)}/{len(api)} 次返回完整命中/未命中数据；命中 {hits} Token，未命中 {misses} Token；命中率 {hits/(hits+misses):.1%}' if hits+misses else '服务商缓存统计：暂无可计算的缓存命中率（未返回或零输入）')
    skus=sorted({e.get('sku') for e in events if e.get('sku')})
    versions=sorted({e.get('writer_rule_version') for e in events if
                     e.get('kind')=='task_start' and e.get('writer_rule_version')})
    generating_version=', '.join(versions) if versions else '历史日志未记录生成版本'
    lines=[
        f'JSZX无敌标题王 v0.8.7 日志导出器 - 任务 #{int(task_id)}',
        f'任务生成版本: {generating_version}',
        f'主体 SKU: {", ".join(skus) if skus else "暂无"}',
        f'日志事件: {len(events)}',
        f'AI 请求响应记录: {len(api)} 次；提供完整 usage 的请求: {len(known)} 次',
        f'已知输入 Token: {input_total}; 已知输出 Token: {output_total}; 已知合计: {input_total+output_total}',
        cache_summary,
        '注意：接口未返回 usage 的请求不计入 Token 合计；因此可能低估。',
        '不含 API Key、原始请求 Prompt、图片数据或缓存全文。',
        '',
        '逐商品:',
    ]
    for sku in skus:
        es=[e for e in events if e.get('sku')==sku]
        result=[e for e in es if e.get('kind')=='result']
        last=result[-1] if result else {}
        calls=[e for e in es if e.get('kind')=='api_call']
        memory_calls=[e for e in es if e.get('kind')=='memory_injected']
        if memory_calls: lines.append('  本地记忆注入：%d 次；经验卡 %s；范例ID %s' % (len(memory_calls),memory_calls[-1].get('card_ids',[]),memory_calls[-1].get('example_ids',[])))
        swaps=[e for e in es if e.get('kind')=='category_tail_replacement']
        plans=[e for e in es if e.get('kind')=='local_pair_replanning']
        warmth=[e for e in es if e.get('kind')=='warmth_bank_expansion']
        planner=[e for e in es if e.get('kind')=='planner']
        last_plan=planner[-1] if planner else {}
        lines.append(f'- {sku}: {last.get("status","未结束")} | {last.get("detail","")[:260]}')
        lines.append(f'  API 响应 {len(calls)} 次, 最后规划 {last_plan.get("best_characters","未知")} 字符, 原始候选 {last_plan.get("pairs_considered","未知")} 对')
        if plans:
            last_match=plans[-1]
            lines.append('  本地长尾重新配对：模型提交 %s 对，新增/替换 %s 对；没有新增AI请求' %
                         (last_match.get('model_pairs',0),last_match.get('local_or_replaced_pairs',0)))
        if swaps:lines.append('  词库核心词替换方案 %d 条（每条保留原长尾和核心词来源）' % len(swaps))
        if warmth:lines.append('  卫衣保暖词库新增候选 %d 条' %
                               max(int(x.get('added_count',0) or 0) for x in warmth))
        observations=[e for e in es if e.get('kind')=='v084_vision_observations']
        decisions=[e for e in es if e.get('kind')=='v084_vision_attribute_decisions']
        refills=[e for e in es if e.get('kind')=='v084_attribute_repair']
        uses=[e for e in es if e.get('kind')=='v084_final_attribute_usage']
        guard=[e for e in es if e.get('kind')=='v085_tail_preflight']
        if guard:
            latest=guard[-1]
            lines.append('  新版长尾真实性筛选: 扫描 %s 条，保留 %s 条；本地新增 %s 组候选；主要排除 %s' %(
                latest.get('scanned',0),latest.get('compatible',0),
                latest.get('source_backed_fallback_pairs',0),latest.get('rejected_reasons',{})))
        outer_visual=[e for e in es if e.get('kind')=='outerwear_visual_v125']
        outer_gen=[e for e in es if e.get('kind')=='outerwear_v123_generation']
        if outer_visual:
            lines.append('  外套识图明细: '+', '.join(str(k)+'='+str(v)[:60]
                         for k,v in (outer_visual[-1].get('observed_fields') or {}).items()))
        if outer_gen:
            g=outer_gen[-1]
            lines.append('  外套核心来源: '+str(g.get('selected_core_slots') or []))
            lines.append('  外套标准组合: 已检查'+str(g.get('attempted_slot_combinations',0))+
                         '次; 找到'+str(g.get('standard_candidates',0))+'个合规候选; 截断='+
                         str(g.get('search_budget_exhausted')))
        if observations:
            lines.append(f'  主图识别记录 {len(observations)} 轮；第一轮字段: '+
                         ', '.join((observations[0].get('observations') or {}).keys()))
        if decisions:
            lines.append('  AI属性建议: %s 条，代码批准 %s 条，拒绝 %s 条' %(
                decisions[0].get('ai_proposed_count',0),
                decisions[0].get('approved_count',0),decisions[0].get('rejected_count',0)))
        if refills:
            latest=refills[-1]
            lines.append('  最后一次智能补足: %s→%s 字符；新增 %s 条；搜索 %s 次；原因: %s' %(
                latest.get('original_characters'),latest.get('result_characters'),
                len(latest.get('added') or []),latest.get('expansions'),latest.get('reason')))
        if uses:
            lines.append('  规划实际使用属性: '+', '.join(uses[-1].get('source_attributes') or []))
    lines+=['','详细 JSONL 记录见 task_events.jsonl。日志可能包含商品 SKU、生成的标题和失败原因；发送前请按需要检查。']
    return '\n'.join(lines)+'\n'

def vision_attribute_report(task_id):
    """Readable original observations → accepted/rejected → used attributes."""
    events=read_records(task_id)
    skus=sorted({e.get('sku') for e in events if e.get('sku')})
    lines=['JSZX v0.8.6 | 主图AI识别与属性准入诊断',
           '注意：主图观察原句是AI输出，并不是人工确认的照片事实。',
           '请逐个检查模型是否把拉链、领口、口袋、衣长、保暖内里等识别准确。',
           '内容不包括图片文件、API Key 或原始完整 Prompt。','']
    for sku in skus:
        lines.append('==== 商品 '+sku+' ====')
        for ev in (e for e in events if e.get('sku')==sku):
            kind=ev.get('kind')
            if kind=='outerwear_visual_v125':
                lines.append('【外套AI视觉高可信字段】'+str(ev.get('raw_observation_count'))+'项原始返回')
                for key,value in (ev.get('observed_fields') or {}).items():
                    lines.append('  '+str(key)+': '+str(value))
            elif kind=='outerwear_v123_generation':
                lines.append('【外套生成与审核】标题字符='+str(ev.get('chars'))+
                             '；实际标题='+str(ev.get('selected_title') or '(未生成)'))
                lines.append('  双长尾='+str(ev.get('selected_tails') or []))
                lines.append('  核心词槽='+str(ev.get('selected_core_slots') or []))
                lines.append('  属性词槽='+str(ev.get('selected_attribute_slots') or []))
                lines.append('  失败诊断='+str(ev.get('issues') or []))
            elif kind=='v084_vision_observations':
                lines.append('【识图观察】'+str(ev.get('source'))+' 缓存='+str(ev.get('cached')))
                for key,value in (ev.get('observations') or {}).items():
                    lines.append('  '+str(key)+': '+str(value))
                if ev.get('uncertainties'):lines.append('  不确定项: '+str(ev.get('uncertainties')))
            elif kind=='v084_vision_attribute_decisions':
                lines.append('【AI主图新属性审核】提出 %s，接受 %s，拒绝 %s' %(
                    ev.get('ai_proposed_count'),ev.get('approved_count'),ev.get('rejected_count')))
                for item in ev.get('decisions') or []:
                    lines.append('  %s | %s | 证据: %s | %s' %(
                        '通过' if item.get('status')=='approved' else '排除',
                        item.get('phrase',''),item.get('evidence_quote',''),item.get('reason','')))
                lines.append('【AI匹配词库属性（未经本地核验）】')
                for item in ev.get('bank_attribute_proposals') or []:
                    lines.append('  '+str(item.get('phrase',''))+' | 依据: '+str(item.get('evidence_quote','')))
            elif kind=='v084_bank_attribute_decisions':
                lines.append('【AI词库属性逐条核验】模型建议 %s，直接核验通过 %s' %(
                    ev.get('proposed_count'),ev.get('passed_count')))
                for item in ev.get('decisions') or []:
                    lines.append('  %s | %s | 证据: %s | %s' %(
                        '通过' if item.get('status')=='approved' else '排除',
                        item.get('phrase',''),item.get('evidence_quote',''),item.get('reason','')))
            elif kind=='v084_verified_attribute_pool':
                lines.append('【本地核实后可用属性池】总数='+str(ev.get('count')))
                for item in ev.get('attributes') or []:
                    lines.append('  '+str(item.get('phrase',''))+' | 来源: '+str(item.get('source','')))
            elif kind=='v084_attribute_repair':
                lines.append('【智能属性补足】%s→%s 字符 | 添加=%s | 替换=%s | 拒绝原因=%s | %s' %(
                    ev.get('original_characters'),ev.get('result_characters'),
                    ev.get('added'),ev.get('replacements'),ev.get('rejection_counts'),ev.get('reason')))
            elif kind=='v085_tail_preflight':
                lines.append('【整库长尾真实性筛选】扫描 %s；适用候选 %s；排除原因 %s' %(
                    ev.get('scanned'),ev.get('compatible'),ev.get('rejections')))
            elif kind=='v085_verified_visual_expansion_proposals':
                lines.append('【从已有主图观察提出的有来源属性】 '+', '.join(ev.get('phrases') or []))
            elif kind=='v085_attribute_admission':
                lines.append('【属性准入硬过滤】排除 %s；保留 %s' %(
                    ev.get('blocked'),ev.get('approved_count')))
            elif kind=='v084_final_attribute_usage':
                lines.append('【标题规划实际使用】 '+', '.join(ev.get('source_attributes') or []))
        lines.append('')
    return '\n'.join(lines)+'\n'


def export_task(task_id,destination):
    """Write user-shareable ZIP with summary and diagnostic events. No secrets/photos."""
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    content=log_path(task_id)
    with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('任务测试摘要.txt',summary_text(task_id))
        z.writestr('task_events.jsonl',content.read_text(encoding='utf-8') if content.exists() else '')
        z.writestr('主图AI属性识别与筛选明细.txt',vision_attribute_report(task_id))
        replay=content.with_suffix('.replay.jsonl')
        if replay.exists():z.write(replay,'task_replay_snapshots.jsonl')
        z.writestr('如何发送.txt','在 ChatGPT 中上传此 ZIP 即可分析。发送前可先查看摘要与 JSONL；不要另外发送 API Key、数据库或图片。\n')
    return str(destination)

# Full replay data is separate from the deliberately truncated event display.
# A whitelist excludes API config, images/URLs, raw prompts, and credentials.
def replay_snapshot(label,bank,facts=None,selected=None,diagnostics=None):
    identity=_ctx.get()
    if identity is None:return
    task_id,sku=identity
    def safe(v):
        if isinstance(v,str):return _secret.sub('[REDACTED]',v)
        if isinstance(v,dict):return {str(k):safe(x) for k,x in v.items() if not any(t in str(k).lower() for t in ('api_key','password','image_url','data_uri','raw_prompt','base64'))}
        if isinstance(v,(list,tuple,set,frozenset)):return [safe(x) for x in v]
        if isinstance(v,(int,float,bool)) or v is None:return v
        return str(v)
    rows=[{k:r[k] for k in ('phrase','role','kind','source','sources','source_role','origin_kind','feature','derived_from','audience_derivation_v132','core_derivation') if k in r} for r in bank if isinstance(r,dict)]
    import hashlib
    payload=safe(rows)
    bank_hash=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    record={'sku':sku,'stage':label,'bank_sha256':bank_hash,'bank_count':len(rows),'bank':payload,'visual':safe(facts or {}),'selected':safe(selected or {}),'diagnostics':safe(diagnostics or {})}
    path=log_path(task_id).with_suffix('.replay.jsonl')
    with _lock:
        with path.open('a',encoding='utf-8') as out:out.write(json.dumps(record,ensure_ascii=False)+'\n')
