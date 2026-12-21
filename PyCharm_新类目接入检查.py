# -*- coding: utf-8 -*-
"""Offline check: registered ready and draft UK categories. No API request."""
from app.category_profiles_v088 import registered_profiles
from app import RELEASE_VERSION
if __name__ == '__main__':
    print('JSZX',RELEASE_VERSION,'｜英国站新类目阶段一离线状态检查')
    for r in registered_profiles():
        print('  - {profile_id}: {category} [{status}]'.format(**r) if 'category' in r else str(r))
    print('注意：新保暖长裤、Leggings紧身裤、Tights连裤袜均为draft，尚不能正式批量生成。')
    print('可运行 PyCharm_英国裤装词表审计_v100.py 重建词表审计和42父体对应表。')
