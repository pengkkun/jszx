# -*- coding: utf-8 -*-
"""直接在 PyCharm 中运行；不需要 PySide6，也不连接 API。"""
from pathlib import Path
from app import RELEASE_VERSION

ROOT = Path(__file__).resolve().parent
print('软件发布版本:', RELEASE_VERSION)
print('项目根目录:', ROOT)
print('主窗口源文件:', ROOT / 'app' / 'window.py')
assert RELEASE_VERSION == 'v0.10.41', '版本错误：当前不是 v0.10.41 项目'
import json
meta=json.loads((ROOT/'VERSION.json').read_text(encoding='utf-8'))
assert meta.get('release_display') == RELEASE_VERSION, 'VERSION.json与运行版本不一致'
print('版本信息检查通过。请从该目录运行 PyCharm_直接运行.py。')
