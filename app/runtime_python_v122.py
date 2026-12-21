# -*- coding: utf-8 -*-
"""Select the project's interpreter rather than mistaking an installed Pillow for missing PIL.

No network calls and no dependency installations are performed by the launcher.
"""
from __future__ import annotations

import os
from pathlib import Path


def project_python_candidates(project_root: Path, windows: bool | None = None):
    """Discover only local project venvs, plus an explicitly provided override.

    No PATH search: a globally installed python.exe may point at the wrong packages.
    """
    project_root = Path(project_root)
    if windows is None:
        windows = (os.name == 'nt')
    rel = Path('Scripts/python.exe') if windows else Path('bin/python')
    explicit = os.environ.get('JSZX_PYTHON_EXE', '').strip().strip('"')
    candidates = [Path(explicit)] if explicit else []
    candidates.extend([project_root / '.venv' / rel,
                       project_root / 'venv' / rel])
    seen = set()
    for candidate in candidates:
        key = os.path.normcase(os.path.abspath(str(candidate)))
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file():
            yield candidate


def same_python(first: str | Path, second: str | Path) -> bool:
    """Compare Windows paths without requiring the compared file to exist."""
    import ntpath
    a, b = str(first), str(second)
    if '\\' in a or ':' in a or '\\' in b or ':' in b:
        return ntpath.normcase(ntpath.normpath(a)) == ntpath.normcase(ntpath.normpath(b))
    return os.path.realpath(a) == os.path.realpath(b)


def preferred_project_python(project_root: Path, current: str | Path):
    for candidate in project_python_candidates(project_root):
        if not same_python(candidate, current):
            return candidate
        return None
    return None
