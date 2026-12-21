"""Gitee-based software update *interface* (reserved).

The final phase will:

1. fetch a signed/versioned manifest (``update.json`` on ``master``) or the
   latest Gitee release;
2. compare versions;
3. download the packaged archive to a staging dir and verify SHA-256;
4. back up the current install, replace files and restart the app.

Only read-only version checking and URL construction are implemented now.
Download/apply deliberately raise ``NotImplementedError`` so unfinished
replacement logic can never overwrite the working installation.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Optional

from .. import __version__

DEFAULT_REPO = 'JXXJSZX/jszx-title-generation'
DEFAULT_BRANCH = 'master'
MANIFEST_NAME = 'update.json'


def parse_version(text: str) -> tuple[int, ...]:
    """Extract numeric version components; tolerates leading ``v``/suffixes."""
    nums = re.findall(r'\d+', str(text or ''))
    return tuple(int(x) for x in nums) if nums else (0,)


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    width = max(len(a), len(b))
    a += (0,) * (width - len(a))
    b += (0,) * (width - len(b))
    return a > b


@dataclass
class UpdateInfo:
    available: bool
    current: str
    latest: str = ''
    channel: str = 'gitee-manifest'
    notes: str = ''
    package_url: str = ''
    sha256: str = ''
    min_version: str = ''
    published_at: str = ''
    status: str = 'unknown'          # update_available | latest | unavailable | reserved
    error: str = ''

    def to_dict(self) -> dict:
        return asdict(self)


class UpdateProvider:
    """Abstract update source."""

    def fetch_remote(self) -> dict:
        raise NotImplementedError

    def check(self, current_version: str = __version__) -> UpdateInfo:
        raise NotImplementedError

    def download_and_stage(self, info: UpdateInfo, dest_dir: str) -> str:
        raise NotImplementedError('更新包下载/校验将在最后阶段实现')

    def apply_staged(self, archive_path: str) -> None:
        raise NotImplementedError('安装替换/重启将在最后阶段实现')


class GiteeUpdateProvider(UpdateProvider):
    def __init__(self, repo: str = DEFAULT_REPO, branch: str = DEFAULT_BRANCH,
                 manifest_name: str = MANIFEST_NAME, token: str = '',
                 timeout: float = 10.0):
        self.repo = repo.strip('/')
        self.branch = branch
        self.manifest_name = manifest_name
        self.token = token
        self.timeout = timeout

    @property
    def manifest_url(self) -> str:
        return (f'https://gitee.com/{self.repo}/raw/{self.branch}/'
                f'{self.manifest_name}')

    @property
    def latest_release_api(self) -> str:
        return (f'https://gitee.com/api/v5/repos/{self.repo}/releases/latest')

    def _get_json(self, url: str) -> dict:
        headers = {'Accept': 'application/json'}
        if self.token:
            # Gitee private repos accept access_token query param as well;
            # header form keeps it out of logs/URLs where supported.
            headers['Authorization'] = f'token {self.token}'
        req = urllib.request.Request(url, headers=headers, method='GET')
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode('utf-8')
        # raw manifest may be JSON text; API always is JSON.
        return json.loads(raw)

    def fetch_manifest(self) -> dict:
        data = self._get_json(self.manifest_url)
        return data if isinstance(data, dict) else {}

    def fetch_latest_release(self) -> dict:
        data = self._get_json(self.latest_release_api)
        return data if isinstance(data, dict) else {}

    def fetch_remote(self) -> dict:
        """Prefer the lightweight manifest; fall back to a Gitee release."""
        try:
            manifest = self.fetch_manifest()
            if manifest.get('version'):
                manifest.setdefault('_channel', 'gitee-manifest')
                return manifest
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError, OSError):
            pass
        release = self.fetch_latest_release()
        assets = release.get('assets') or []
        package_url = ''
        sha256 = ''
        for a in assets:
            name = str(a.get('name') or '')
            if name.endswith(('.zip', '.7z', '.exe')):
                package_url = a.get('browser_download_url') or a.get('url') or ''
                sha256 = a.get('sha256') or ''
                break
        return {
            '_channel': 'gitee-release',
            'version': release.get('tag_name') or '',
            'notes': release.get('body') or '',
            'package_url': package_url,
            'sha256': sha256,
            'published_at': release.get('created_at') or '',
        }

    def check(self, current_version: str = __version__) -> UpdateInfo:
        info = UpdateInfo(available=False, current=current_version)
        try:
            remote = self.fetch_remote()
        except Exception as exc:  # offline / no manifest / no release: never block app
            info.status = 'unavailable'
            info.error = f'{type(exc).__name__}: {str(exc)[:160]}'
            return info

        latest = str(remote.get('version') or '').lstrip('v')
        info.channel = remote.get('_channel') or 'gitee'
        info.latest = latest
        info.notes = str(remote.get('notes') or remote.get('body') or '')
        info.package_url = str(remote.get('package_url') or '')
        info.sha256 = str(remote.get('sha256') or '')
        info.min_version = str(remote.get('min_version') or '')
        info.published_at = str(remote.get('published_at') or '')
        if not latest:
            info.status = 'unavailable'
            info.error = '远端缺少 version 字段'
            return info
        if is_newer(latest, current_version):
            info.available = True
            info.status = 'update_available'
        else:
            info.status = 'latest'
        return info


def check_for_updates(current_version: str = __version__, *,
                      repo: str = DEFAULT_REPO, branch: str = DEFAULT_BRANCH,
                      token: str = '') -> UpdateInfo:
    """Convenience entry used by the future settings/about-page button."""
    return GiteeUpdateProvider(repo=repo, branch=branch, token=token).check(current_version)
