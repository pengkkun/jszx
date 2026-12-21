# -*- coding: utf-8 -*-
"""依赖安装器：目标解释器与主程序保持一致，优先项目 .venv。"""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path

from app.runtime_python_v122 import project_python_candidates

ROOT = Path(__file__).resolve().parent


def choose_target_interpreter():
    return next(project_python_candidates(ROOT), Path(sys.executable))


def main():
    target = choose_target_interpreter()
    print('当前 PyCharm Python:', sys.executable, platform.python_version(), flush=True)
    print('依赖将安装到:', target, flush=True)
    if not target.is_file():
        print('目标解释器不存在，请在 PyCharm 中选正确的 .venv Python。', flush=True)
        return 2
    req = ROOT / 'requirements_runtime.txt'
    cmd = [str(target), '-m', 'pip', 'install', '--index-url', 'https://pypi.org/simple',
           '--prefer-binary', '--timeout', '30', '-r', str(req)]
    print('命令:', subprocess.list2cmdline(cmd), flush=True)
    result = subprocess.run(cmd, check=False)
    if result.returncode:
        print('依赖安装失败，请保留上方 pip 日志。', flush=True)
    else:
        print('依赖安装成功，请运行「PyCharm_直接运行.py」。', flush=True)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
