"""Bounded image downloads, same-SKU URL failover, and cached thumbnails.

All external image URLs require publicly routable HTTPS. Do not follow redirects
or share photo/bytes with another SKU. Remote sources are downloaded in the
worker rather than leaving the vision provider to fetch unreliable URLs.
"""
from __future__ import annotations
from collections import OrderedDict
from io import BytesIO
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit
import base64
import ipaddress
import mimetypes
import socket
import httpx

IMAGE_MAX_BYTES=8*1024*1024
CANDIDATE_LIMIT=12
_cache=OrderedDict()
_cache_lock=Lock()
CACHE_LIMIT=48


def _public_https(value):
    u=urlsplit(value)
    if u.scheme != 'https' or not u.hostname or u.username or u.password:
        raise ValueError('图片必须是公网 HTTPS 地址')
    if u.port not in (None,443):raise ValueError('图片地址端口不允许')
    host=u.hostname.casefold()
    if host=='localhost' or host.endswith(('.local','.internal')):raise ValueError('不允许本地图片服务')
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or not all(ipaddress.ip_address(x[4][0]).is_global for x in addresses):
        raise ValueError('图片域名未解析为公网地址')


def _raw_bytes(locator,max_bytes=IMAGE_MAX_BYTES):
    locator=str(locator or '').strip()
    if not locator:raise ValueError('图片链接为空')
    if locator.startswith(('http://','https://')):
        _public_https(locator)
        # Refuse redirects so a public URL cannot redirect into a private host.
        with httpx.Client(timeout=httpx.Timeout(5.0,connect=2.5),follow_redirects=False,trust_env=False) as client:
            with client.stream('GET',locator,headers={'Accept':'image/avif,image/webp,image/png,image/jpeg,image/*'}) as response:
                response.raise_for_status()
                if response.is_redirect:raise ValueError('图片跳转链接不被信任')
                ctype=response.headers.get('content-type','').lower()
                if not ctype.startswith('image/') or 'svg' in ctype:raise ValueError('响应不是受支持的图片')
                size=response.headers.get('content-length','')
                if size.isdigit() and int(size)>max_bytes:raise ValueError('图片超过大小上限')
                buf=bytearray()
                for part in response.iter_bytes():
                    buf.extend(part)
                    if len(buf)>max_bytes:raise ValueError('图片超过大小上限')
                return bytes(buf)
    file=Path(locator)
    if not file.is_file() or file.stat().st_size>max_bytes:raise ValueError('图片文件不存在或过大')
    return file.read_bytes()


def _compact_image(data,thumbnail=False):
    """Decode and bound pixel area OFF the UI thread, convert to small JPEG."""
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as exc:
        raise RuntimeError('运行依赖缺少 Pillow，请安装 requirements_runtime.txt') from exc
    with Image.open(BytesIO(data)) as im:
        if im.width*im.height>35_000_000:raise ValueError('图片像素过大')
        im=ImageOps.exif_transpose(im)
        im.thumbnail((240,180) if thumbnail else (1440,1440),Image.Resampling.LANCZOS)
        if im.mode != 'RGB':
            if im.mode in ('RGBA','LA','P'):
                im=im.convert('RGBA')
                bg=Image.new('RGB',im.size,'white');bg.paste(im,mask=im.getchannel('A'))
                im=bg
            else:im=im.convert('RGB')
        buf=BytesIO();im.save(buf,'JPEG',quality=78 if thumbnail else 85,optimize=True)
        return buf.getvalue()


def image_bytes(locator,*,thumbnail=False):
    key=(str(locator),bool(thumbnail))
    with _cache_lock:
        if key in _cache:
            result=_cache.pop(key);_cache[key]=result
            return result
    data=_compact_image(_raw_bytes(locator),thumbnail=thumbnail)
    with _cache_lock:
        _cache[key]=data
        while len(_cache)>CACHE_LIMIT:_cache.popitem(last=False)
    return data


def _unique(urls):
    seen=set()
    for raw in urls or []:
        loc=str(raw or '').strip()
        if not loc or loc in seen:continue
        seen.add(loc);yield loc


def prepare_images_for_vision(urls,*,target=3,max_candidates=CANDIDATE_LIMIT,fresh=False):
    """Try alternate links from the *same SKU* until target valid images.

    Returns (successful image objects, actual original links, failures). At least
    one successful photo is sufficient for the caller to start visual analysis.
    No duplicate image is fabricated to reach three.
    """
    parts=[];used=[];failed=[]
    seen_data=set()
    for locator in list(_unique(urls))[:max_candidates]:
        if len(parts)>=target:break
        try:
            data = _compact_image(_raw_bytes(locator)) if fresh else image_bytes(locator)
            if fresh:
                if data in seen_data:
                    continue
                seen_data.add(data)
            parts.append({'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+
                          base64.b64encode(data).decode('ascii'),'detail':'low' if not parts else 'high'}})
            used.append(locator)
        except Exception as exc:
            failed.append({'url':locator,'reason':str(exc)[:170]})
    return parts,used,failed


def read_small_previews(images,max_count=4):
    output=[]
    for locator in list(_unique(images))[:max_count]:
        try:output.append((locator,image_bytes(locator,thumbnail=True),''))
        except Exception as exc:output.append((locator,b'',str(exc)[:160]))
    return output
