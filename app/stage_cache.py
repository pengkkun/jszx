"""Versioned SQLite-backed per-stage memoization (never stores API secrets)."""
import hashlib
import json
import os
from pathlib import Path

CACHE_VERSION='v073-thinking-disabled-multimodal-fullbank-local-compose-v075-pair-policy'


def key(stage,payload):
    """Image file stat included so a replaced local image invalidates visual cache."""
    def convert(value):
        if isinstance(value,dict):return {str(k):convert(v) for k,v in sorted(value.items())}
        if isinstance(value,list):return [convert(v) for v in value]
        if isinstance(value,str) and len(value)<1500 and os.path.isfile(value):
            p=Path(value);stat=p.stat()
            return {'path':str(p.resolve()),'size':stat.st_size,'mtime_ns':stat.st_mtime_ns}
        return value
    raw=json.dumps({'stage':stage,'version':CACHE_VERSION,'args':convert(payload)},ensure_ascii=False,sort_keys=True,default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def load(store,stage,payload):
    if store is None:return None
    return store.cached_stage(key(stage,payload))


def save(store,stage,payload,result):
    if store is not None:store.cache_stage(key(stage,payload),stage,result)
