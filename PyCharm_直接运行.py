# -*- coding: utf-8 -*-
"""在 PyCharm 中运行：若本项目 .venv 存在，自动使用其 Python 启动。"""
from __future__ import annotations

import importlib.util
import platform
import os
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from app import RELEASE_VERSION
from app.runtime_python_v122 import preferred_project_python, project_python_candidates

LIBRARIES = {
    'PySide6': 'PySide6>=6.8,<7',
    'openpyxl': 'openpyxl>=3.1,<4',
    'httpx': 'httpx>=0.27,<1',
    'bs4': 'beautifulsoup4>=4.12,<5',
    'keyring': 'keyring>=25,<27',
    'PIL': 'Pillow>=10,<13',
    'scipy': 'scipy>=1.11,<2',
}


def maybe_relaunch_in_project_venv():
    """Run with the packages already installed in .venv, even if PyCharm chose global Python."""
    if os.environ.get('JSZX_VENV_RELAUNCHED') == '1':
        return None
    interpreter = preferred_project_python(ROOT, sys.executable)
    if interpreter is None:
        return None
    print('检测到项目虚拟环境:', interpreter, flush=True)
    print('PyCharm 当前解释器:', sys.executable, flush=True)
    print('将自动使用项目 .venv 运行，避免误报“缺少 PIL”。', flush=True)
    env = os.environ.copy()
    env['JSZX_VENV_RELAUNCHED'] = '1'
    # Remove environment variables that can leak third-party paths into the project venv.
    env.pop('PYTHONHOME', None)
    env.pop('PYTHONPATH', None)
    try:
        completed = subprocess.run(
            [str(interpreter), str(Path(__file__).resolve()), *sys.argv[1:]],
            cwd=str(ROOT), env=env, check=False)
        return completed.returncode
    except OSError as exc:
        print(f'[启动失败] 项目虚拟环境无法运行: {interpreter} ({exc})', flush=True)
        print('请在 PyCharm 解释器中选择该项目 .venv\\Scripts\\python.exe，'
              '或重建项目 .venv；不要反复给其他 Python 安装 Pillow。', flush=True)
        return 2


def diagnose():
    print(f'=== JSZX无敌标题王 {RELEASE_VERSION} | PyCharm 桌面运行 ===', flush=True)
    print('实际运行解释器:', sys.executable, flush=True)
    print('Python 版本:', platform.python_version(), flush=True)
    print('系统:', platform.platform(), flush=True)
    print('项目根目录:', ROOT, flush=True)
    print('软件发布版本:', RELEASE_VERSION, flush=True)
    print('SQLite 数据目录:',
          str(Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'AmazonCopyStudio'),
          flush=True)
    if not ((3, 11) <= sys.version_info[:2] <= (3, 13)) or sys.maxsize <= 2**32:
        print('\n[未启动] 需要 64 位 Python 3.11、3.12 或 3.13。', flush=True)
        print('请在 PyCharm 设置中选择对应 Python 解释器。', flush=True)
        return False
    missing = [name for name in LIBRARIES if importlib.util.find_spec(name) is None]
    if missing:
        print('\n[未启动] 以下模块在实际运行解释器中不可导入:', ', '.join(missing), flush=True)
        if 'PIL' in missing:
            print('注意：Pillow 的导入名称为 PIL。当前解释器找不到 PIL，'
                  '不代表另一个 .venv 没装 Pillow。', flush=True)
        print('实际运行解释器:', sys.executable, flush=True)
        print('请使用以下命令核对安装位置：', flush=True)
        print(f'"{sys.executable}" -c "import sys, PIL; print(sys.executable, PIL.__version__)"', flush=True)
        print('如果项目 .venv 已有 Pillow，请在 PyCharm Run Configuration 中选'
              ' .venv\\Scripts\\python.exe；或者将现有 .venv 放在本项目根目录，'
              '由启动器自动识别。', flush=True)
        print('真正缺依赖时，可运行「PyCharm_安装依赖.py」，它会优先安装到项目 .venv。', flush=True)
        print('安装命令：', flush=True)
        print(f'"{sys.executable}" -m pip install -r "{ROOT / "requirements_runtime.txt"}"', flush=True)
        return False
    try:
        import PIL
        print('Pillow 版本:', PIL.__version__, '| 路径:', PIL.__file__, flush=True)
    except ImportError:
        pass
    return True


def main():
    relaunched = maybe_relaunch_in_project_venv()
    if relaunched is not None:
        return relaunched
    if not diagnose():
        return 2
    try:
        from main import main as app_main
        app_main()
        return 0
    except Exception:
        print('\n[程序出错] 完整错误：', flush=True)
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
