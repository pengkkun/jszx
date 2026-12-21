"""Per-experiment usage collection, thread-local; provider may omit usage."""
from contextvars import ContextVar
from contextlib import contextmanager
_active=ContextVar('experiment_usage_v136',default=None)

@contextmanager
def collect():
    records=[];token=_active.set(records)
    try:yield records
    finally:_active.reset(token)

def record(model,usage):
    records=_active.get()
    if records is None:return
    from .learning_memory_v135 import cache_usage
    records.append({'model':model,'input_tokens':usage.get('prompt_tokens'),'output_tokens':usage.get('completion_tokens'),**cache_usage(usage)})

def summarize(records):
    known=[r for r in records if type(r.get('input_tokens')) is int and type(r.get('output_tokens')) is int]
    cache=[r for r in records if type(r.get('prompt_cache_hit_tokens')) is int and type(r.get('prompt_cache_miss_tokens')) is int]
    hits=sum(r['prompt_cache_hit_tokens'] for r in cache);misses=sum(r['prompt_cache_miss_tokens'] for r in cache)
    return {'recorded_responses':len(records),'responses_with_usage':len(known),'input_tokens':sum(r['input_tokens'] for r in known) if known else None,'output_tokens':sum(r['output_tokens'] for r in known) if known else None,'responses_with_cache_usage':len(cache),'cache_hit_tokens':hits if cache else None,'cache_miss_tokens':misses if cache else None,'cache_hit_ratio':round(hits/(hits+misses),4) if hits+misses else None,'note':'只统计服务商实际返回的usage；失败或遗漏usage的请求可能未计入。'}
