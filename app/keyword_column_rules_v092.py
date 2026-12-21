"""Shared v0.9.2 import rule: header-designated core columns outrank word-count heuristics.

Only the cell's actual header determines this particular role. A core keyword may
be a multi-word expression. Explicit cell lists are divided on list separators,
never on spaces or hyphens. All values keep their original cell provenance.
"""
from __future__ import annotations
import re

_CORE_CN = ('关键词', '核心词')
_CORE_EN = re.compile(r'(?i)\b(?:keywords?|core[\s_-]+(?:terms?|words?|phrases?))\b')
_LIST_SEPARATOR = re.compile(r'[,，、;；|\r\n]+')


def core_header(value):
    """Any header containing 关键词 or 核心词, including longer descriptive labels."""
    text = str(value or '').strip()
    return bool(text and (any(tag in text for tag in _CORE_CN) or _CORE_EN.search(text)))


def core_columns(rows, max_header_rows=8):
    """Sparse row input [(1-based row_number, {0-based column: cell_text}), ...].

    Multiple header bands are allowed. For repeated column headers keep the last
    header encountered before data; callers ignore the header cell itself.
    """
    result = {}
    for rownum, cells in rows:
        if rownum > max_header_rows:
            break
        for col, value in cells.items():
            if core_header(value):
                result[col] = rownum
    return result


def core_phrases(cell):
    """Split clearly separated entries, keeping each complete English phrase.

    'Womens Pyjama Set' remains one core keyword; 'Womens Pyjamas, Ladies Pjs'
    becomes two. Slash and whitespace do not split a phrase.
    """
    if cell is None:
        return []
    result = []
    for piece in _LIST_SEPARATOR.split(str(cell)):
        term = ' '.join(piece.strip().split())
        if term and term not in result:
            result.append(term)
    return result
