"""User-supplied OpenAI-compatible API, no hardcoded provider or secret.
Demo mode is clearly labeled and intentionally does not call a language model.
"""
import base64
import json
import mimetypes
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from threading import Lock
import hashlib
import time
from .testlog_v078 import event as test_event

import httpx
from .keywords import product_context
from .validation import compose


@dataclass
class AIConfig:
    base_url: str = 'https://api.deepseek.com'
    api_key: str = ''
    model: str = 'deepseek-flash'
    vision_model: str = 'deepseek-flash'
    concurrency: int = 3
    demo: bool = False
    candidate_cap: int = 90
    review_cap: int = 2
    extra_match_passes: int = 1


class AIError(Exception): pass


class AIAuthError(AIError):
    """HTTP 401: provider rejected the API credential (not a bank issue)."""


class AIBalanceError(AIError):
    """Non-retryable provider quota or credit exhaustion."""


_balance_lock = Lock()
_balance_blocked = set()
_auth_blocked = set()


def _quota_key(config):
    key = (str(config.base_url).rstrip('/') + '|' + str(config.api_key)).encode('utf-8')
    return hashlib.sha256(key).hexdigest()


def reset_balance_block(config=None):
    """Allow a fresh batch after the user replenishes their account."""
    with _balance_lock:
        if config is None:
            _balance_blocked.clear()
            _auth_blocked.clear()
        else:
            _balance_blocked.discard(_quota_key(config))
            _auth_blocked.discard(_quota_key(config))


def is_balance_error(exc):
    message = str(exc).lower()
    return isinstance(exc, AIBalanceError) or any(x in message for x in
        ('insufficient_balance_error', 'insufficient balance', 'http 402', '余额不足'))


def endpoint(base):
    base=base.strip().rstrip('/')
    if not base.startswith('https://') and not (base.startswith('http://127.0.0.1') or base.startswith('http://localhost')):
        raise AIError('API 地址必须使用 HTTPS（本机测试地址可使用 HTTP）')
    return base if base.endswith('/chat/completions') else base+'/chat/completions'


def extract_json(text):
    """Parse a JSON object, also tolerating chat-style fenced code blocks."""
    if not isinstance(text, str) or not text.strip():
        raise AIError('模型返回空内容（不是不支持图片）；请检查 JSON 模式或输出上限')
    cleaned = text.strip()
    if cleaned.startswith('```'):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned, flags=re.I)
        cleaned = re.sub(r'\s*```$', '', cleaned)
    try:
        result = json.loads(cleaned)
        if isinstance(result, dict):
            return result
        raise AIError('模型返回 JSON，但顶层不是对象 { ... }')
    except json.JSONDecodeError:
        # Tolerate a response wrapped in explanatory prose, without greedily
        # capturing two separate JSON blocks at once.
        decoder = json.JSONDecoder()
        for m in re.finditer(r'\{', cleaned):
            try:
                result, _ = decoder.raw_decode(cleaned[m.start():])
                if isinstance(result, dict):
                    return result
            except json.JSONDecodeError:
                continue
    raise AIError(f'模型未返回有效 JSON（返回 {len(text)} 字符，可能是普通文字或不完整 JSON）')


def _is_official_deepseek(url):
    return (urlparse(url).hostname or '').lower() == 'api.deepseek.com'


def chat(config, messages, model=None, max_tokens=1800, json_mode=False,
         thinking_effort='low', max_attempts=3):
    """OpenAI-compatible Chat Completions. Official DeepSeek thinking is explicitly disabled.

    No reasoning_effort is sent. Completion tokens are reserved for the actual
    visual-match JSON or final quality-review JSON. Third-party compatible
    endpoints retain their normal request format.
    """
    selected_model = model or config.model
    if not config.api_key or not selected_model:
        raise AIError('请先配置模型 ID 和 API Key')
    url = endpoint(config.base_url)
    official_deepseek = _is_official_deepseek(url)
    quota_key = _quota_key(config)
    with _balance_lock:
        if quota_key in _auth_blocked:
            raise AIAuthError('API 配置鉴权失败（HTTP 401）：请核对服务商 API 地址和 API Key，保存修改后重试。此配置已暂停后续网络请求。')
        if quota_key in _balance_blocked:
            raise AIBalanceError('API 余额不足（HTTP 402）：本批任务已停止后续付费请求。充值后请重新启动任务。')
    from .learning_memory_v135 import prepare_messages, cache_usage
    from .testlog_v078 import current_stage
    messages, memory_meta = prepare_messages(messages,current_stage())
    if memory_meta: test_event('memory_injected',**memory_meta)
    payload = {'model': selected_model, 'messages': messages,
               'max_tokens': max_tokens}
    if official_deepseek:
        # v0.7.3: the user explicitly requested thinking mode OFF. Do not send
        # reasoning_effort when thinking is disabled; reserve output tokens for
        # the actual JSON/visual-match result instead of hidden reasoning.
        payload['thinking'] = {'type': 'disabled'}
        payload['max_tokens'] = max(max_tokens, 2200 if json_mode else 1200)
    else:
        payload['temperature'] = 0.35
    if json_mode:
        payload['response_format'] = {'type': 'json_object'}
    headers = {'Authorization': 'Bearer '+config.api_key,
               'Content-Type': 'application/json'}
    errors = []
    for attempt in range(max_attempts):
        start_clock=time.monotonic()
        try:
            with httpx.Client(timeout=httpx.Timeout(150 if official_deepseek else 90,
                                                    connect=12),
                              follow_redirects=False) as client:
                r = client.post(url, json=dict(payload), headers=headers)
            if r.status_code >= 400:
                test_event('api_error',model=selected_model,http_status=r.status_code,
                           attempt=attempt+1,duration_ms=round((time.monotonic()-start_clock)*1000),
                           sent_image=any(isinstance(m.get('content'),list) and
                                          any(isinstance(part,dict) and part.get('type')=='image_url'
                                              for part in m.get('content',[])) for m in messages))
            if r.status_code in (429, 500, 502, 503, 504):
                errors.append(f'HTTP {r.status_code}')
                if attempt + 1 < max_attempts:
                    time.sleep(1.5 * (attempt+1))
                    continue
            if r.status_code >= 400:
                if r.status_code == 401:
                    with _balance_lock:
                        _auth_blocked.add(quota_key)
                    provider=(urlparse(url).hostname or '未识别的服务商')
                    test_event('api_auth_blocked',http_status=401,host=provider,
                               reason='invalid_or_mismatched_api_key',further_requests_blocked=True)
                    raise AIAuthError(f'API 认证失败（HTTP 401），服务地址：{provider}。请核对 API Key 是否由这个服务商签发、模型 ID 是否正确；修复配置后重新运行。当前失败发生在图片识别之前，尚无词库匹配结果。')
                detail = r.text[:450]
                if r.status_code == 402 or 'insufficient_balance_error' in detail.lower():
                    with _balance_lock:
                        _balance_blocked.add(quota_key)
                    raise AIBalanceError('DeepSeek API 余额不足（HTTP 402 / Insufficient Balance）。已阻断本批后续付费调用；请充值或核实账户额度。')
                if json_mode and r.status_code in (400, 422) and 'response_format' in detail:
                    raise AIError('当前接口拒绝 response_format JSON 模式：' + detail)
                raise AIError(f'AI 服务响应 HTTP {r.status_code}：{detail}')
            try:
                data = r.json()
                choice = data['choices'][0]
                content = choice['message'].get('content')
                # `reasoning_content` is an independent field. Never concatenate
                # it into content, the JSON decoder, or review text.
                finish_reason = choice.get('finish_reason')
                usage=data.get('usage') if isinstance(data,dict) else {}
                usage=usage if isinstance(usage,dict) else {}
                input_tokens=usage.get('prompt_tokens')
                output_tokens=usage.get('completion_tokens')
                from .experiment_usage_v136 import record as experiment_usage
                experiment_usage(selected_model,usage)
                test_event('api_call',model=selected_model,attempt=attempt+1,
                           duration_ms=round((time.monotonic()-start_clock)*1000),
                           sent_image=any(isinstance(m.get('content'),list) and
                                          any(isinstance(part,dict) and part.get('type')=='image_url'
                                              for part in m.get('content',[])) for m in messages),
                           input_tokens=input_tokens if isinstance(input_tokens,int) else None,
                           output_tokens=output_tokens if isinstance(output_tokens,int) else None,
                           **cache_usage(usage),
                           finish_reason=finish_reason,
                           provider_usage_available=isinstance(input_tokens,int) and isinstance(output_tokens,int))
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                raise AIError('服务商响应结构异常：缺少 choices/message/content') from exc
            if isinstance(content, list):
                content = '\n'.join(str(x.get('text', '')) for x in content if isinstance(x, dict))
            if finish_reason == 'length' and json_mode:
                # A JSON response can still be truncated. Retry with a larger output
                # budget; never pass partial JSON to title-generation stages.
                if official_deepseek and attempt + 1 < max_attempts and payload['max_tokens'] < 16384:
                    payload['max_tokens'] = min(16384, payload['max_tokens'] * 2)
                    errors.append('JSON输出被截断，已自动增大输出预算')
                    continue
                raise AIError(f'模型输出被截断（finish_reason=length，max_tokens={payload["max_tokens"]}；JSON输出长度不足）')
            if content is None and official_deepseek:
                content = ''  # Thought-only completion; retry or report clearly.
            if not isinstance(content, str):
                raise AIError('模型返回的 content 不是文本；请确认使用 Chat Completions 接口')
            if not content.strip():
                errors.append(f'第 {attempt+1} 次模型返回空内容 (finish_reason={finish_reason})')
                if json_mode and attempt + 1 < max_attempts:
                    if official_deepseek:
                        payload['max_tokens'] = min(16384, payload['max_tokens'] * 2)
                    continue
                raise AIError('模型返回空内容：可能仅输出了思考内容、服务端空响应或输出长度不足；'+errors[-1])
            if json_mode:
                try:
                    extract_json(content)
                except AIError as exc:
                    errors.append(str(exc))
                    if attempt < 1 and attempt + 1 < max_attempts:
                        continue
                    raise AIError('结构化输出失败：'+errors[-1]) from exc
            return content
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            errors.append(type(exc).__name__ + ': ' + str(exc)[:150])
            if attempt + 1 == max_attempts:
                break
    raise AIError('AI 请求失败：' + '; '.join(errors[-2:]))


def _facts(product):
    return {'SKU':product['sku'],'name':product.get('name',''), 'brand':product.get('brand',''),
            'category':product.get('category',''),'description':product.get('description',''),
            'attributes':{k:v for k,v in product.get('attributes',{}).items() if not str(k).startswith('视觉待确认_')},'images':product.get('images',[])}


def _full_prompt(product,assign,previous=None):
    payload={'product_facts':_facts(product),'assigned_title_longtail':
             (assign['title'] or {}).get('phrase',''),
             'assigned_bullet_longtails':[x['phrase'] for x in assign['bullets']],
             'attribute_keywords':[x['phrase'] for x in assign.get('attributes',[])],
             'requirements':{
                'language':'natural English', 'title_max_characters':75,
                'bullet_max_characters_each':125, 'bullet_count':5,
                'slot_order_title':'longtail + attribute + core noun + other verified info',
                'slot_order_bullets':'longtail + attribute + core noun + extra attribute + usage scene',
                'use_only_verified_facts':True,'no_fabricated_features':True,
                'avoid_keyword_stuffing':True, 'avoid_repeated_longtails':True},
             'previous_issues':previous or []}
    return ('Return ONE JSON object with keys title and bullets; title is object containing '
            'attribute, core, extra strings (longtail is inserted by app); bullets is array '
            'of EXACTLY 5 objects, each containing attribute, core, extra, scene strings. '
            'DO NOT put longtail into fields; app inserts preassigned longtail. '
            'Use empty strings for unverifiable fields. Each English sentence must be natural, '
            'concise, factual. No markdown. Input:\n'+json.dumps(payload,ensure_ascii=False))


def _demo_parts(product):
    attr=product.get('attributes') or {}
    values=[str(v) for v in attr.values() if v]
    a=values[0] if values else ''
    # This mode is only to verify UI+workflow, NOT sale-ready AI text.
    return {'title':{'attribute':a,'core':'','extra':''},
            'bullets':[{'attribute':a,'core':'','extra':'','scene':''} for _ in range(5)]}


def generate(config,product,assign,previous_issues=None):
    if config.demo:
        response=_demo_parts(product)
    else:
        response=extract_json(chat(config,[
            {'role':'system','content':'You are a precise English ecommerce product copywriter. Return only valid JSON. Do not invent attributes.'},
            {'role':'user','content':_full_prompt(product,assign,previous_issues)}],json_mode=True))
    if not isinstance(response,dict):raise AIError('模型返回的数据不是 JSON 对象')
    title_parts=response.get('title',{})
    if not isinstance(title_parts,dict):raise AIError('标题 JSON 结构不正确')
    title=compose([(assign.get('title') or {}).get('phrase',''),
                   title_parts.get('attribute',''),title_parts.get('core',''),title_parts.get('extra','')])
    bullet_parts=response.get('bullets',[])
    if not isinstance(bullet_parts,list) or len(bullet_parts)!=5:raise AIError('模型没有返回 5 条亮点')
    bullets=[]
    for i,parts in enumerate(bullet_parts):
        if not isinstance(parts,dict):raise AIError(f'亮点 {i+1} JSON 结构不正确')
        kw=assign['bullets'][i]['phrase'] if i<len(assign['bullets']) else ''
        bullets.append(compose([kw,parts.get('attribute',''),parts.get('core',''),
                                parts.get('extra',''),parts.get('scene','')]))
    return title,bullets


def _image_content(value):
    value=str(value or '').strip()
    if not value:return None
    if value.startswith(('https://','http://')):
        # The model provider will retrieve the URL, not this desktop app.
        return {'type':'image_url','image_url':{'url':value,'detail':'low'}}
    p=Path(value)
    if not p.is_file():return None
    if p.stat().st_size > 6*1024*1024:raise AIError('单张图片不能超过 6MB')
    mime=mimetypes.guess_type(p.name)[0] or 'image/jpeg'
    if mime not in ('image/jpeg','image/png','image/webp','image/gif'):
        raise AIError('图片支持 JPG、PNG、WEBP、GIF')
    uri='data:'+mime+';base64,'+base64.b64encode(p.read_bytes()).decode('ascii')
    return {'type':'image_url','image_url':{'url':uri,'detail':'low'}}


def recognize_images(config,product):
    if config.demo:raise AIError('演示模式不支持图片 AI 识别')
    from .image_transport_v121 import prepare_images_for_vision
    candidates=product.get('image_candidates') or product.get('images') or []
    images,used,failed=prepare_images_for_vision(candidates,target=1)
    test_event('generic_image_fallback',used=used,failed_links=failed,images_sent=len(images))
    for i,item in enumerate(images):
        # Main image low resolution; detail views high only when supplied.
        # Cache makes unchanged images free on subsequent writing attempts.
        item['image_url']['detail']='low' if i==0 or i==3 else 'high'
    if not images:raise AIError('该商品没有可用的本地图片或图片 URL')
    content=[{'type':'text','text':(
        'Stage 0: inspect each supplied photograph as a visual product analyst. '
        'First photo is the main photo; others may show the placket, collar, hem, seams and textile surface. '
        'Describe VISIBLE construction features in separate concise English attribute phrases suitable for title slots. '
        'neckline shape / collar height, closure type and visible extent, cuff construction, hem shape, '
        'sleeve construction, pocket placement, stitching, knit or fabric SURFACE APPEARANCE and pattern. '
        'These features are OPTIONS, not a checklist. For example an item can have a round neck, V neck, stand collar or no collar; report ONLY what the photograph actually shows. '
        'Never add a V-neck, hood, zip, seam, ribbing, placket or pocket just because it appears in a vocabulary list. '
        'Where visible, record independent construction details separately (e.g. collar shape, opening position, sleeve cut, cuffs, hem, pocket style). '
        'A single image cannot prove fibre content (cotton/polyester), weight, softness, breathability '
        'or durability. Do not infer comfort/season or color shared by all SKU variants. '
        'Return JSON: {"name":"short product class","attributes":{"neckline":"...",'
        '"closure":"...","cuffs":"...","hem":"...","sleeves":"...",'
        '"pockets":"...","surface_texture":"...","stitching":"...","pattern":"..."},'
        '"detail_evidence":[{"feature":"...","image_index":1,"reason":"visible"}],'
        '"uncertain":["only important unresolved visual facts"]}. '
        'Omit keys not visibly supported. Do not output empty or invented details.')}]+images
    try:
        data=extract_json(chat(config,[{'role':'user','content':content}],model=config.vision_model or config.model,max_tokens=1000,json_mode=True))
    except AIError as exc:
        if is_balance_error(exc):
            raise AIBalanceError('Stage 0 图片识别中断：DeepSeek API 余额不足') from exc
        raise AIError('Stage 0 多图视觉识别失败：'+str(exc)) from exc
    if not isinstance(data,dict):raise AIError('图片识别结果不是 JSON 对象')
    return data
