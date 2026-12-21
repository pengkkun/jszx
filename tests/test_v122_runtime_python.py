"""v0.10.22 regression: Pillow installed in a different interpreter must not be reported missing."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from app.runtime_python_v122 import (
    project_python_candidates, preferred_project_python, same_python,
)

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str):
    path = ROOT / name
    spec = importlib.util.spec_from_file_location('jszx_' + name.replace('.', '_'), path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_local_windows_venv_is_detected(tmp_path, monkeypatch):
    monkeypatch.delenv('JSZX_PYTHON_EXE', raising=False)
    py = tmp_path / '.venv' / 'Scripts' / 'python.exe'
    py.parent.mkdir(parents=True)
    py.touch()
    assert list(project_python_candidates(tmp_path, windows=True)) == [py]


def test_local_posix_venv_takes_priority(tmp_path, monkeypatch):
    monkeypatch.delenv('JSZX_PYTHON_EXE', raising=False)
    py = tmp_path / '.venv' / 'bin' / 'python'
    py.parent.mkdir(parents=True)
    py.touch()
    assert preferred_project_python(tmp_path, '/usr/bin/python3') == py


def test_windows_case_does_not_create_false_mismatch():
    assert same_python(r'C:\Users\Administrator\Desktop\x\.venv\Scripts\python.exe',
                       r'c:\users\ADMINISTRATOR\desktop\x\.venv\Scripts\PYTHON.EXE')


def test_relaunch_passes_script_to_project_python(monkeypatch, capsys):
    entry = load_script('PyCharm_直接运行.py')
    monkeypatch.delenv('JSZX_VENV_RELAUNCHED', raising=False)
    target = Path('C:/Local/JSZX/.venv/Scripts/python.exe')
    with mock.patch.object(entry, 'preferred_project_python', return_value=target), \
         mock.patch.object(entry.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
        assert entry.maybe_relaunch_in_project_venv() == 0
        cmd = run.call_args.args[0]
        assert cmd[0] == str(target)
        assert cmd[1] == str((ROOT / 'PyCharm_直接运行.py').resolve())
        assert run.call_args.kwargs['env']['JSZX_VENV_RELAUNCHED'] == '1'
        assert '项目虚拟环境' in capsys.readouterr().out


def test_relaunch_marker_prevents_infinite_reentry(monkeypatch):
    entry = load_script('PyCharm_直接运行.py')
    monkeypatch.setenv('JSZX_VENV_RELAUNCHED', '1')
    with mock.patch.object(entry, 'preferred_project_python') as locate:
        assert entry.maybe_relaunch_in_project_venv() is None
        locate.assert_not_called()


def test_installer_uses_same_venv_interpreter(tmp_path, monkeypatch):
    installer = load_script('PyCharm_安装依赖.py')
    monkeypatch.delenv('JSZX_PYTHON_EXE', raising=False)
    py = tmp_path / '.venv' / ('Scripts/python.exe' if __import__('os').name == 'nt' else 'bin/python')
    py.parent.mkdir(parents=True)
    py.touch()
    with mock.patch.object(installer, 'ROOT', tmp_path):
        assert installer.choose_target_interpreter() == py


def test_version_json_matches_code():
    from app import RELEASE_VERSION
    data = json.loads((ROOT / 'VERSION.json').read_text(encoding='utf-8'))
    assert RELEASE_VERSION == 'v0.10.25'
    assert data['release_display'] == RELEASE_VERSION
    assert data['release_version'] == '0.10.25'


def test_pillow_is_python_import_PIL():
    import PIL
    assert PIL.__version__


def test_pycharm_run_configuration_no_longer_pins_global_python():
    import xml.etree.ElementTree as ET
    xml = ROOT / '.run' / 'JSZX无敌标题王 (PyCharm).run.xml'
    options = {node.get('name'): node.get('value') for node in ET.parse(xml).iter('option')}
    assert options.get('SDK_HOME', '') == ''
    assert options.get('SDK_NAME', '') == ''
    assert options.get('IS_MODULE_SDK') == 'true'


def test_missing_PIL_diagnostic_mentions_actual_interpreter(monkeypatch, capsys):
    entry = load_script('PyCharm_直接运行.py')
    actual_find_spec = entry.importlib.util.find_spec
    with mock.patch.object(entry.importlib.util, 'find_spec',
                           side_effect=lambda name: None if name == 'PIL' else actual_find_spec(name)):
        assert entry.diagnose() is False
    output = capsys.readouterr().out
    assert 'PIL' in output
    assert 'Pillow 的导入名称为 PIL' in output
    assert '实际运行解释器:' in output
