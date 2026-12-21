# -*- coding: utf-8 -*-
"""独立的解释器 / Pillow 检查，适用于 PyCharm 和 Windows。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from app.runtime_python_v122 import project_python_candidates

ROOT = Path(__file__).resolve().parent


def inspect_interpreter(python):
    print('\n检查 Python:', python, flush=True)
    code = ('import sys,importlib.util,importlib; '
            'print("实际解释器:",sys.executable); '
            's=importlib.util.find_spec("PIL"); '
            'print("PIL:",s.origin if s else "未安装"); '
            'm=importlib.import_module("PIL") if s else None; '
            'print("Pillow版本:",getattr(m,"__version__","未安装"))')
    result = subprocess.run([str(python), '-c', code], check=False, capture_output=True, text=True,
                            errors='replace', timeout=15)
    print(result.stdout or '', end='')
    if result.stderr:
        print(result.stderr)
    print('诊断返回码:', result.returncode)


if __name__ == '__main__':
    print('PyCharm 启动解释器:', sys.executable)
    inspect_interpreter(sys.executable)
    candidates = list(project_python_candidates(ROOT))
    if not candidates:
        print('项目目录内没有找到 .venv\\Scripts\\python.exe。')
        print('可以在 PyCharm 设置 > Project > Python Interpreter 中选择已有 .venv。')
    for interpreter in candidates:
        if str(interpreter).lower() != str(sys.executable).lower():
            inspect_interpreter(interpreter)
