"""Guard against shipping a newer ZIP with an older GUI release label."""
from pathlib import Path
import ast
from app import RELEASE_VERSION, __version__

ROOT=Path(__file__).resolve().parents[1]

def test_release_version_is_latest():
    from app import TITLE_CONTRACT_REVISION
    import json
    version=json.loads((ROOT/'VERSION.json').read_text(encoding='utf-8'))
    assert version['release_version']==__version__
    assert RELEASE_VERSION==f'v{__version__}'
    assert TITLE_CONTRACT_REVISION==version['title_contract_revision']

def test_gui_uses_single_version_source():
    src=(ROOT/'app/window.py').read_text(encoding='utf-8')
    ast.parse(src)
    assert 'from . import RELEASE_VERSION' in src
    assert "self.setWindowTitle(f'JSZX无敌标题王 · 真实主图标题工作台 {RELEASE_VERSION}')" in src
    assert "真实主图标题工作台 v0.9.2" not in src

def test_launcher_and_worker_use_single_version_source():
    for relative in ('PyCharm_直接运行.py','app/worker.py'):
        src=(ROOT/relative).read_text(encoding='utf-8')
        ast.parse(src)
        assert 'RELEASE_VERSION' in src
    assert 'release=RELEASE_VERSION' in (ROOT/'app/worker.py').read_text(encoding='utf-8')

def test_entrypoint_is_local_project():
    entry=(ROOT/'.run/JSZX无敌标题王 (PyCharm).run.xml').read_text(encoding='utf-8')
    assert '$PROJECT_DIR$/PyCharm_直接运行.py' in entry
    assert '$PROJECT_DIR$' in entry

def test_release_notes_mark_current():
    text=(ROOT/'README.md').read_text(encoding='utf-8')
    assert f'JSZX无敌标题王 {RELEASE_VERSION}（当前交付版本）' in text
    assert '当前最新版本 v0.9.2' not in text
