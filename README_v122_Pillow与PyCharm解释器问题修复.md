# v0.10.22：Pillow 已安装但提示找不到 PIL 的解释器修复

## 根因
用户看到 `Requirement already satisfied: Pillow in .\.venv\Lib\site-packages (12.3.0)`，但是运行窗口提示使用系统 Python312 的 `python.exe`，故该 Python 的 `importlib.util.find_spec("PIL")` 找不到对应模块。**Pillow 是 pip 包名，PIL 是导入名。**这不是重复安装 Pillow 就能解决的问题。

## 本版行为

1. 从项目根目录尝试 `.venv/Scripts/python.exe`（Windows）或 `.venv/bin/python`（macOS/Linux），以及 `venv` 目录；优先使用项目的 Python 运行，而非 PyCharm Run Configuration 的系统 Python。
2. 若项目 `.venv` 不存在，则使用 PyCharm 选定的解释器并给出准确的检查命令；不会自行下载依赖或误报安装成功。
3. `PyCharm_安装依赖.py` 也优先使用**项目 .venv 的同一个 Python**，打印将安装到哪里。
4. 新增 `PyCharm_环境诊断.py`，可同时查看 PyCharm 当前解释器和本地 `.venv` 中 `PIL` 是否可导入、Pillow 版本及实际路径。
5. 修正 `.run` 中原本写死 `Python312\python.exe` 的 PyCharm SDK 配置，使其使用项目解释器。
6. 修正 `VERSION.json` 与软件版本号不一致的历史遗漏。业务规则仍是 v0.10.21。

## Windows 最快解决方法（无需下载安装）

若项目位于 `C:\Users\Administrator\Desktop\JSZX_v0.10.21`，虚拟环境位于其中 `.venv`：

1. 打开 **PyCharm > Settings > Project > Python Interpreter**，选择该项目的 `.venv\Scripts\python.exe`，或编辑 **Run > Edit Configurations** 中的 **Python interpreter**；不要使用 `C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe` 运行项目脚本。
2. 在同一解释器的终端验证：`python -c "import sys, PIL; print(sys.executable, PIL.__version__)"`。
3. 重新运行 `PyCharm_直接运行.py`。如果新版 v0.10.22 解压在新的目录且要复用旧 `.venv`，请在 PyCharm 运行配置中手动指定旧 `.venv\Scripts\python.exe`，或者在**新版项目根目录**建立自己的 `.venv`；不要随意复制旧虚拟环境（其中可能写死原目录路径）。

启动器检测项目根目录的 `.venv` 后会自动转到该解释器，不要求 PyCharm 手动切换。若 `.venv` 在其他位置，优先修改 PyCharm 配置，也可以设置 `JSZX_PYTHON_EXE` 环境变量为绝对解释器路径。

如果找不到 Pillow，使用 `PyCharm_环境诊断.py` 输出实际两个解释器及 `PIL` 来源。尽量不要在不清楚目标解释器的情况下重复执行 pip。

## 验证边界
本次提供源码和自动化单元验证，Windows PyCharm 实机启动仍需在你的机器验证。原 v0.10.21 全业务回归、视觉API和大词库性能问题不在本次修复范围。
