"""Bounded, resized previews for Windows; all I/O runs off the UI thread."""
from .image_transport_v121 import read_small_previews


def read_previews(images,max_bytes=3*1024*1024):
    # Kept for existing UI callers; returned payload is a JPEG thumbnail.
    return read_small_previews(images, max_count=12)


def read_first_preview(images):
    """Try the product's own alternate URLs, stop at first usable thumbnail."""
    failures=[]
    for url in list(dict.fromkeys(str(x).strip() for x in images or [] if str(x).strip()))[:6]:
        source,data,error=read_small_previews([url],max_count=1)[0]
        if data:return source,data,failures
        failures.append({'url':source,'reason':error})
    return '',b'',failures
