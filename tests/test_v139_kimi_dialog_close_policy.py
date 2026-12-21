from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app' / 'kimi_ui_v138.py'


def test_kimi_dialog_has_explicit_close_button_and_deferred_close():
    text = SOURCE.read_text(encoding='utf-8')
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'KimiDialog')
    methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    assert {'request_close', '_close_after_job', 'finish', 'reject', 'closeEvent'} <= set(methods)
    assert 'QTimer' in text
    assert "QPushButton('关闭窗口')" in text
    assert 'self.close_btn.clicked.connect(self.request_close)' in text
    assert 'QTimer.singleShot(0,self._close_after_job)' in text
    assert 'if self.job is not None and self.job.isRunning()' in text


def test_close_event_does_not_silently_ignore_finished_worker():
    text = SOURCE.read_text(encoding='utf-8')
    # Regression guard: the old unconditional `if self.job is not None: event.ignore(); return`
    # is not allowed. The new handler must distinguish a running worker and schedule close.
    assert 'if self.job is not None:event.ignore();return' not in text.replace(' ', '')
    assert 'self._close_requested=True' in text
    assert 'event.accept()' in text
    assert 'self.main.exp_running=False' in text
