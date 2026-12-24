"""API keys for the desktop app and its paid model checks."""
import sys
from urllib.parse import urlsplit


OFFICIAL = 'https://api.deepseek.com'
ACCOUNT = 'user_api_key'


def scope(base_url):
    url = urlsplit(base_url.strip())
    if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
            or url.query or url.fragment or '\\' in url.netloc):
        raise ValueError('请检查 API 地址')
    origin = url.scheme + '://' + url.netloc.lower()
    path = url.path.rstrip('/')
    if origin == OFFICIAL and path in ('', '/v1'):
        return OFFICIAL
    return origin + path


def _vault():
    if sys.platform == 'win32':
        from keyring.backends.Windows import WinVaultKeyring
        return WinVaultKeyring()
    import keyring
    return keyring.get_keyring()


def _service(base_url):
    target = scope(base_url)
    # Keep compatibility with the original DeepSeek credential.
    return 'AmazonCopyStudio' if target == OFFICIAL else 'AmazonCopyStudio:' + target


def read(base_url):
    return _vault().get_password(_service(base_url), ACCOUNT) or ''


def save(base_url, value):
    value = value.strip()
    if not value or not value.isascii() or any(c.isspace() for c in value):
        raise ValueError('请检查 API Key 格式')
    if scope(base_url) == OFFICIAL and (not value.startswith('sk-') or len(value) <= 3):
        raise ValueError('请填写 DeepSeek API Key')
    _vault().set_password(_service(base_url), ACCOUNT, value)
    if read(base_url) != value:
        raise RuntimeError('系统凭据未能读回')


def forget(base_url):
    if read(base_url):
        _vault().delete_password(_service(base_url), ACCOUNT)
    if read(base_url):
        raise RuntimeError('系统凭据仍存在')
