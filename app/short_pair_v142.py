"""v142 low-cost short-pair pipeline.

Goal: produce the 65–75 char title + 120–125 char highlight pair and hand it
to the normal review / export closed loop, at a much lower token cost than the
old cloud multi-turn agent experiment.

Cost controls implemented here:
* Python pre-filters the whole bank into a small candidate shortlist; the full
  catalogue is never sent to the model (kept locally for source validation).
* Only ONE main product image is sent.
* One direct call per SKU; at most one text-only rework (image not resent).
* Thinking is disabled by the shared chat client; output budget is capped.

Backends:
* ``deepseek`` — OpenAI-compatible direct chat completion (cheap default).
* ``kimi``    — Kimi Hosted Agents session, kept as an optional backend; the
  existing ``kimi_hosted_v138`` generator is reused and its report adapted to
  the unified short-pair result shape.

This module never writes drafts itself; the worker/store persists the returned
result through the existing ``save_draft`` path.
"""
from __future__ import annotations

import copy
import hashlib
import re
import time

from . import RELEASE_VERSION
from .llm import chat, extract_json, AIError
from .image_transport_v121 import prepare_images_for_vision
from .title_v063 import banks_by_role
from .prefilter_v078 import shortlist
from .ai_experiment_v136 import snapshot, stable_json
from .short_writer_v136 import audit, COMMON, tokens, root, STOP, SHARED_ROOTS
from .holiday_theme_v095 import holidays_in
from .constraint_title_v134 import holidays_from_facts
from .title_policy_v133 import BRANCH_PROMPTS
from .learning_memory_v135 import branch_for
from .keywords import normalized, stem
from .experiment_usage_v136 import collect, summarize

TITLE_LO, TITLE_HI = 65, 75
HL_LO, HL_HI = 120, 125
SHORT_PAIR_REVISION = 'v142_short_pair_comma_groups'

# Candidate shortlist caps sent to the model. The full bank stays local.
CAP_TAIL = 20
CAP_ATTR = 30
CAP_CORE = 10

DIRECT_MAX_TOKENS = 1000
# First vision call + up to two text-only reworks (image never resent).
MAX_ATTEMPTS = 3
REWORK_ROUNDS = MAX_ATTEMPTS - 1

# Local-composition mode: the model only chooses evidence-backed attribute and
# core terms from the candidate bank; Python assembles the highlight locally.
# The local side never invents a term, adds a fact, or pads a missing group with
# a generic filler.
LOCAL_COMPOSE_PROMPT = (
    '\nLOCAL COMPOSITION MODE: do NOT write the final highlight sentence yourself. '
    'Return only TWO groups in highlight_groups, each '
    '{"attributes":["attribute","attribute"],"keyword":"complete relevant search phrase"}. '
    'Pick every term from candidate_bank using only facts visible in the photo; the '
    'software assembles the highlight locally; each group ends with an English comma, '
    'including the last group, and inside a group attributes and the keyword are '
    'joined by spaces only. Each keyword must be a full core or '
    'longtail search term of 4–7 content words, not a single adjective and not a '
    '10+ word oversized phrase. Each attribute must be a 2-word descriptive phrase '
    '(e.g. High Waisted, Side Pockets, Fleece Lined, Loose Fit); do not use one-word '
    'generic fillers such as Soft, Warm, Thick, Fluffy or Casual. Within one group, '
    'no attribute root may repeat the keyword root. Each group should run about '
    '58–60 characters; the two groups together must total 120–125 characters '
    'including spaces. The two keywords must target different search intent; do not '
    'repeat the same longtail, the audience phrase (women/ladies) or the UK marker '
    'across groups. If the bank cannot supply two evidence-based groups in that '
    'length, return fewer groups and explain in reason; do not pad with generic '
    'filler or invent colour, fabric, motif or performance. Mark any expression not '
    'taken from the bank in source_notes with operation "self_written" and id null. '
    'For the title, do NOT write a finished title sentence: return only two sourced '
    'search phrases in first_longtail and second_longtail. The first longtail must '
    'contain the female audience word (women/ladies), and for a verified festive '
    'product its specific holiday name; the second longtail adds a distinct feature '
    'or core and must not repeat the first longtail\'s roots. The software joins '
    'the two longtails into the 65–75 character title locally.'
)

_PUNCT = re.compile(r'[,;，；/]|\s[-–—]\s')
_GENDER = re.compile(r"\b(?:women(?:['’]s|s)?|woman|ladies|lady|female)\b", re.I)


def _roots(text: str) -> set:
    return {root(w) for w in tokens(text or '') if w not in STOP}


# spelling variants that share one bank term (UK/US English).
_SPELLING = {'pajama': 'pyjama', 'pajamas': 'pyjama', 'pjs': 'pyjama'}


def _stems(phrase: str) -> set:
    return {_SPELLING.get(stem(w), stem(w)) for w in tokens(phrase) if w not in STOP}


def _word_count(phrase: str) -> int:
    return len([w for w in tokens(phrase or '') if w not in STOP])


def _pad_groups(groups: list[dict], snap_rows: list[dict], title_roots: set) -> tuple[list[dict], list[dict]]:
    """Conservative local pad for a short highlight.

    Only same-root longer terms already in the snapshot replace short slots; the
    local side never invents a term, switches search intent, or pulls an
    off-bank phrase. Keyword lengthening requires >=2 shared core stems;
    attribute upgrade requires a shared stem and a >=2-word phrase. Every picked
    term must not repeat a non-shared root already used in title or the other
    group. Returns (groups, padded source notes). The caller re-checks length.
    """
    attr_pool = [r for r in snap_rows if r.get('role') == 'attribute']
    kw_pool = [r for r in snap_rows if r.get('role') in ('longtail', 'core')]
    group_roots = [_roots(' '.join(g['attributes']) + ' ' + g['keyword']) for g in groups]

    def _length() -> int:
        parts = [' '.join([*g['attributes'], g['keyword']]) for g in groups]
        return len(', '.join(parts)) + 1

    if HL_LO <= _length():
        return groups, []

    def _external(idx: int) -> set:
        """Roots outside the current group: title roots + every other group."""
        ext = set(title_roots)
        for j, roots in enumerate(group_roots):
            if j != idx:
                ext |= roots
        return ext

    padded: list[dict] = []

    # 1) Keyword same-root lengthening: keep the same search intent, pick the
    #    longest bank longtail/core sharing >=2 core stems with the short kw.
    for i, g in enumerate(groups):
        kw_stems = _stems(g['keyword'])
        external = _external(i)
        best = None
        best_len = len(g['keyword'])
        for r in kw_pool:
            rp = _stems(r['phrase'])
            if len(rp & kw_stems) < 2:
                continue
            rr = _roots(r['phrase'])
            if rr & (external - SHARED_ROOTS):
                continue
            if len(r['phrase']) <= len(g['keyword']):
                continue
            if len(r['phrase']) > best_len:
                best, best_len = r, len(r['phrase'])
        if best:
            g['keyword'] = best['phrase']
            group_roots[i] = _roots(' '.join(g['attributes']) + ' ' + g['keyword'])
            padded.append({'id': best['id'], 'phrase': best['phrase'], 'operation': 'reference'})

    # 2) One-word generic attribute -> same-stem multi-word bank attribute.
    for i, g in enumerate(groups):
        external = _external(i)
        new_attrs: list[str] = []
        for a in g['attributes']:
            if _word_count(a) >= 2:
                new_attrs.append(a)
                continue
            a_stems = _stems(a)
            best = None
            best_len = len(a)
            for r in attr_pool:
                if _word_count(r['phrase']) < 2:
                    continue
                if not (_stems(r['phrase']) & a_stems):
                    continue
                rr = _roots(r['phrase'])
                if rr & (external - SHARED_ROOTS):
                    continue
                if len(r['phrase']) > best_len:
                    best, best_len = r, len(r['phrase'])
            if best:
                new_attrs.append(best['phrase'])
                padded.append({'id': best['id'], 'phrase': best['phrase'], 'operation': 'reference'})
            else:
                new_attrs.append(a)
        g['attributes'] = new_attrs
        group_roots[i] = _roots(' '.join(g['attributes']) + ' ' + g['keyword'])

    return groups, padded


def _parse_notes(obj: dict, snap_by_id: dict) -> list[dict]:
    notes: list[dict] = []
    for n in (obj.get('source_notes') or []):
        if not isinstance(n, dict):
            continue
        rid = n.get('id')
        row = snap_by_id.get(rid) if isinstance(rid, int) else None
        notes.append({'norm': normalized(str(n.get('phrase') or '')),
                      'stems': _stems(str(n.get('phrase') or '')),
                      'op': n.get('operation'), 'row': row})
    return notes


def _resolve_term(phrase: str, notes: list[dict], snap_by_norm: dict) -> str:
    """bank / self_written / off_bank source status for one selected phrase."""
    n = normalized(phrase)
    if n in snap_by_norm:
        return 'bank'
    stems = _stems(phrase)
    for note in notes:
        if note['op'] == 'self_written' or not note['row']:
            continue
        ns, gs = note['stems'], stems
        overlap = ns & gs
        # Adapted/reference variants may add or drop a modifier; accept when
        # they share >=2 stems (no requirement that one side covers the other).
        if overlap and len(overlap) >= 2:
            return 'bank'
    # self_written: exact normalized match, or the model reworded the labelled
    # self-written phrase slightly (leggings -> trousers, print -> patterned);
    # shared core stems >= 2 still route to human review rather than off-bank.
    for note in notes:
        if note['op'] != 'self_written':
            continue
        if note['norm'] == n or len(note['stems'] & stems) >= 2:
            return 'self_written'
    return 'off_bank'


def _build_highlight(obj: dict, snap_by_norm: dict, snap_by_id: dict, title: str,
                     snap_rows: list[dict] | None = None) -> dict:
    """Deterministic local composition from model-selected groups.

    The model chooses attribute/keyword terms (with source ids and photo
    evidence); Python only groups them, validates against the local snapshot
    and reports length/completeness. Python never adds a new term or fact.

    When ``snap_rows`` is supplied and the assembled highlight is short, a
    conservative local pad may swap a short slot for a same-root longer bank
    term; anything that would overshoot the length band is rolled back.

    Returns a dict with ``highlight`` ('' when not composable), normalised
    ``groups``, ``issues``, ``review`` (human review required), ``composed``,
    ``highlight_characters`` and ``padded`` source notes.
    """
    issues: list[str] = []
    review = False
    groups: list[dict] = []
    notes = _parse_notes(obj, snap_by_id)

    # Evidence gate: without a high-confidence photo fact the highlight cannot
    # be auto-approved; it still goes to human review.
    facts = obj.get('vision_facts')
    facts = facts if isinstance(facts, dict) else {}
    evidenced = [v for v in facts.values()
                  if isinstance(v, dict) and v.get('evidence') and v.get('value')]
    if not any(v.get('confidence') == 'high' for v in evidenced):
        issues.append('缺少高置信度图片事实，亮点需人工复核')
        review = True

    bad_structure = False
    for g in (obj.get('highlight_groups') or []):
        if not isinstance(g, dict):
            bad_structure = True
            continue
        attrs = [str(a).strip() for a in (g.get('attributes') or [])]
        attrs = [a for a in attrs if a]
        kw = str(g.get('keyword') or '').strip()
        if len(attrs) != 2 or not kw:
            bad_structure = True
            continue
        groups.append({'attributes': attrs, 'keyword': kw})

    if len(groups) < 2 or bad_structure:
        issues.append('亮点不足两组（每组两属性一完整核心词），需人工复核；本地不凑通用词')
        review = True
        return {'highlight': '', 'groups': groups, 'issues': issues,
                'review': review, 'composed': False, 'highlight_characters': 0}

    # Bank / source gate: a term outside the snapshot is allowed only when the
    # model honestly labelled it self_written; otherwise reject the group set.
    # Adapted/reference variants are traced back to their bank row via notes.
    off_bank: list[str] = []
    for g in groups:
        for phrase in (*g['attributes'], g['keyword']):
            status = _resolve_term(phrase, notes, snap_by_norm)
            if status == 'bank':
                continue
            if status == 'self_written':
                review = True
                continue
            off_bank.append(phrase)
    if off_bank:
        issues.append('亮点选词不在候选库且未标注自拟：' + '、'.join(dict.fromkeys(off_bank)))
        review = True
        return {'highlight': '', 'groups': groups, 'issues': issues,
                'review': review, 'composed': False, 'highlight_characters': 0}

    title_roots = _roots(title)

    # Conservative local pad: swap a short slot for a same-root longer bank term
    # only. Back up the model groups so an overshoot or conflict can be rolled back.
    padded: list[dict] = []
    backup = copy.deepcopy(groups)
    if snap_rows:
        groups, padded = _pad_groups(groups, snap_rows, title_roots)

    # No separator punctuation inside a group.
    for g in groups:
        inner = ' '.join([*g['attributes'], g['keyword']])
        if _PUNCT.search(inner):
            issues.append('亮点组内不得使用标点分隔词组：' + inner)
            review = True

    # Root duplication: keyword uniqueness, in-group attr/kw overlap, title overlap.
    kws = [g['keyword'].casefold() for g in groups]
    if len(set(kws)) != len(kws):
        issues.append('亮点关键词位重复')
        review = True
    for g in groups:
        attr_roots = _roots(' '.join(g['attributes']))
        kw_roots = _roots(g['keyword'])
        if attr_roots & kw_roots:
            issues.append('亮点属性与核心词词根重复：' + g['keyword'])
            review = True
        overlap = sorted(((attr_roots | kw_roots) & title_roots) - SHARED_ROOTS)
        if overlap:
            issues.append('标题与亮点重复词根：' + ', '.join(overlap))
            review = True

    group_texts = [' '.join([*g['attributes'], g['keyword']]) for g in groups]
    # Groups are comma-separated but the whole highlight has no trailing comma.
    highlight = ', '.join(group_texts)
    length = len(highlight)
    # Roll back the pad only if it overshot the length band; duplication issues
    # are still flagged for review regardless of which group produced them.
    if length > HL_HI:
        groups = backup
        padded = []
        group_texts = [' '.join([*g['attributes'], g['keyword']]) for g in groups]
        highlight = ', '.join(group_texts)
        length = len(highlight)
    if not HL_LO <= length <= HL_HI:
        issues.append(f'亮点本地拼装 {length} 字符，要求 {HL_LO}–{HL_HI}；需更换更合适长度的候选词或人工复核')
        review = True

    return {'highlight': highlight, 'groups': groups, 'issues': issues,
            'review': review, 'composed': True, 'highlight_characters': length,
            'padded': padded}


def _build_title(obj: dict, snap_by_norm: dict, snap_by_id: dict,
                  highlight_roots: set | None = None) -> dict:
    """Deterministic local composition from two model-selected longtails.

    The model picks two evidence-backed sourced phrases; Python joins them into
    the title and checks length, mutual roots, gender slot, holiday facts and
    highlight overlap. Python never invents a term, fact or padding phrase.
    """
    issues: list[str] = []
    review = False
    notes = _parse_notes(obj, snap_by_id)
    t1 = str(obj.get('first_longtail') or '').strip()
    t2 = str(obj.get('second_longtail') or '').strip()

    if not t1 or not t2:
        issues.append('标题不足两条互补长尾，需人工复核；本地不凑通用词')
        return {'title': '', 'title_characters': 0, 'issues': issues,
                'review': True, 'composed': False, 'roots': set()}

    # Source gate: off-bank terms must be honestly labelled self_written.
    off_bank: list[str] = []
    self_written: list[str] = []
    for phrase in (t1, t2):
        status = _resolve_term(phrase, notes, snap_by_norm)
        if status == 'off_bank':
            off_bank.append(phrase)
        elif status == 'self_written':
            self_written.append(phrase)
    if off_bank:
        issues.append('标题选词不在候选库且未标注自拟：' + '、'.join(dict.fromkeys(off_bank)))
        return {'title': '', 'title_characters': 0, 'issues': issues,
                'review': True, 'composed': False, 'roots': set()}
    if self_written:
        review = True

    if not _GENDER.search(t1):
        issues.append('首条长尾须包含女性受众词（women/ladies）')
        review = True
    # The audience word belongs to the first longtail only. Flag a repeated
    # gender token in the second longtail for review; the local side does not
    # rewrite the model-selected phrase (stripping would also shorten a short tail).
    if _GENDER.search(t2):
        issues.append('次条长尾重复女性受众词（women/ladies），受众词仅应保留在首条，需人工调整')
        review = True
    r1, r2 = _roots(t1), _roots(t2)
    if r1 & r2:
        issues.append('标题两条长尾词根重复：' + ', '.join(sorted(r1 & r2)))
        review = True

    highlight_roots = highlight_roots or set()
    overlap = sorted(((r1 | r2) & highlight_roots) - SHARED_ROOTS)
    if overlap:
        issues.append('标题与亮点重复词根：' + ', '.join(overlap))
        review = True

    facts = obj.get('vision_facts')
    facts = facts if isinstance(facts, dict) else {}
    evidenced = {k: v for k, v in facts.items()
                 if isinstance(v, dict) and v.get('evidence') and v.get('value')}
    themes = holidays_from_facts(evidenced)
    title = t1 + ' ' + t2
    if themes and not themes <= holidays_in(t1):
        issues.append('节日款首条长尾须包含：' + ', '.join(sorted(themes)))
        review = True
    unknown_holiday = holidays_in(title) - themes
    if unknown_holiday:
        issues.append('使用未由图片事实确认的节日词：' + ', '.join(sorted(unknown_holiday)))
        review = True

    length = len(title)
    if not TITLE_LO <= length <= TITLE_HI:
        issues.append(f'标题本地拼装 {length} 字符，要求 {TITLE_LO}–{TITLE_HI}；'
                      '需更换更合适长度的候选词或人工复核')
        review = True

    return {'title': title, 'title_characters': length, 'issues': issues,
            'review': review, 'composed': bool(title), 'roots': r1 | r2}


def _product_data(product: dict) -> dict:
    keep = ('sku', 'name', 'category', 'attributes', 'source_title_hints',
            'variant_count', 'selected_keyword_category', 'category_detection')
    return {k: product.get(k) for k in keep if product.get(k) is not None}


def _scope_rows(rows: list, product: dict) -> list:
    """Defensive category re-scope: a full bank passed in is still trimmed to the
    product's chosen writing category. Falls back to the untouched bank when the
    category has no placements here (synthetic fixtures) or its longtails would
    starve the model — matching the conservative scope_product rule.
    """
    category = product.get('selected_keyword_category') or product.get('category') or ''
    if not category:
        return rows
    scoped = [r for r in rows
              if any(p.get('category') == category for p in r.get('placements', []))]
    if not scoped:
        return rows
    longtails = [r for r in scoped
                 if any(p.get('major') == 'longtail' for p in r.get('placements', []))
                 or r.get('kind') == 'longtail']
    return scoped if len(longtails) >= 2 else rows


def _candidates(rows: list, product: dict) -> tuple[list[dict], list[dict], dict]:
    """Local pre-filter: return (candidate shortlist, full snapshot, stats).

    The shortlist carries stable snapshot ids used for source validation.
    """
    banks = banks_by_role(rows)
    picked, stats = shortlist(banks, product, total=CAP_ATTR + CAP_TAIL + CAP_CORE,
                              tail_skew=True)
    snap = snapshot(rows)
    by_norm = {normalized(r['phrase']): r for r in snap}
    candidates: list[dict] = []
    seen = set()
    role_map = (('attribute', 'attribute'), ('core', 'core'), ('longtails', 'longtail'))
    for bank_key, role in role_map:
        for row in picked.get(bank_key, []):
            s = by_norm.get(normalized(row.get('phrase', '')))
            if not s or s['id'] in seen:
                continue
            seen.add(s['id'])
            candidates.append({'id': s['id'], 'role': role, 'phrase': s['phrase']})
    return candidates, snap, stats


def _source_issues(obj: dict, snap_by_id: dict, product: dict) -> tuple[list[str], list[dict]]:
    """Validate reported sources against the local snapshot; no tool round-trip."""
    issues: list[str] = []
    notes = obj.get('source_notes')
    if not isinstance(notes, list) or not notes:
        return ['未报告选词来源'], []
    resolved: list[dict] = []
    for n in notes:
        if not isinstance(n, dict):
            issues.append('无效来源记录')
            continue
        rid = n.get('id')
        phrase = n.get('phrase')
        op = n.get('operation')
        row = snap_by_id.get(rid) if isinstance(rid, int) else None
        if not isinstance(phrase, str) or not phrase.strip():
            issues.append('来源缺少词组')
            continue
        if op == 'self_written' and rid is None:
            resolved.append({'phrase': phrase, 'operation': op})
            continue
        if not row:
            issues.append('来源ID无效或未检索：' + phrase)
            continue
        if op not in ('exact', 'adapted', 'reference'):
            issues.append('来源操作无效：' + phrase)
            continue
        if op == 'exact' and ' '.join(phrase.casefold().split()) != ' '.join(row['phrase'].casefold().split()):
            issues.append('原词不匹配：' + phrase)
        resolved.append({'phrase': phrase, 'operation': op, 'row': row})

    expected = (product.get('category_detection') or {}).get('branch')
    check = obj.get('category_check') or {}
    actual = check.get('branch') if isinstance(check, dict) else ''
    if expected:
        if actual not in ('outerwear', 'bottoms', 'sleepwear', 'sweatshirt') or (
                isinstance(check, dict) and check.get('confidence') != 'high'):
            issues.append('缺少高置信度图片类目确认，不能直接采用当前词库')
        elif actual != expected:
            issues.append('图片识别类目与软件预判类目不一致：图片=' + actual +
                          '，软件=' + str(expected) + '；必须先纠正类目及词库')
    return issues, resolved


def _rework_focus(comp: dict, tcomp: dict | None, last: dict) -> str:
    """Targeted rework instructions: close the length gap and drop repeated roots."""
    length = comp.get('highlight_characters') or 0
    focus: list[str] = []
    if tcomp:
        tlen = tcomp.get('title_characters') or 0
        if tcomp['composed'] and tlen and not TITLE_LO <= tlen <= TITLE_HI:
            if tlen < TITLE_LO:
                focus.append(f'标题偏短 {tlen} 字符，目标 {TITLE_LO}–{TITLE_HI}：两条长尾各选更长的完整搜索词')
            else:
                focus.append(f'标题偏长 {tlen} 字符，目标 {TITLE_LO}–{TITLE_HI}：换更凝练的两条长尾')
    if comp['composed'] and length and not HL_LO <= length <= HL_HI:
        if length < HL_LO:
            focus.append(
                f'亮点偏短 {length} 字符，目标 {HL_LO}–{HL_HI}：每组关键词换 4–7 词的完整长尾，'
                '属性用 2 词描述性短语，不要堆叠 Soft/Warm/Thick/Fluffy/Casual 这类单通用词')
        else:
            focus.append(
                f'亮点偏长 {length} 字符，目标 {HL_LO}–{HL_HI}：关键词换更凝练的 4–7 词搜索词，'
                '不要选 10 词以上的超长长尾')
    # Per-group character budget so the model can balance the two groups.
    for i, g in enumerate(comp.get('groups') or [], 1):
        grp = ' '.join([*g.get('attributes', []), g.get('keyword', '')])
        if grp.strip():
            focus.append(f'第{i}组当前 {len(grp)} 字符（每组目标约 58–60）：{grp}')
    focus.extend(x for x in last.get('issues', []) if '重复' in x)
    focus.append('两组关键词不得重复受众词（women/ladies）或站点标记 UK；不要重复标题已用词根；'
                 '组内属性不得与关键词同根')
    return '；'.join(dict.fromkeys(focus))


def _direct_call(cfg, product: dict, candidates: list[dict], snap: list[dict],
                 pictures: list, branch: str, max_attempts: int = MAX_ATTEMPTS) -> dict:
    """First vision call, then up to two text-only reworks; image is never resent."""
    branch_prompt = BRANCH_PROMPTS.get(branch, '')
    system = COMMON + '\nCATEGORY OBSERVATION: ' + branch_prompt + LOCAL_COMPOSE_PROMPT
    snap_by_norm = {normalized(r['phrase']): r for r in snap}
    snap_by_id = {r['id']: r for r in snap}
    payload = stable_json({'product': _product_data(product), 'candidate_bank': candidates})
    base = [
        {'role': 'system', 'content': system},
        {'role': 'user', 'content': [{'type': 'text', 'text': payload}] + pictures},
    ]
    messages = base
    rework_history: list[dict] = []
    last: dict = {}
    attempts: list[dict] = []
    for _ in range(max_attempts):
        raw = chat(cfg, messages, model=cfg.vision_model or cfg.model,
                   max_tokens=DIRECT_MAX_TOKENS, json_mode=True)
        try:
            obj = extract_json(raw)
        except AIError as exc:
            obj = {'reason': str(exc)}
        # Compose the highlight first (no title yet), then the title against the
        # highlight roots; both are locally assembled and locally validated.
        comp = _build_highlight(obj, snap_by_norm, snap_by_id, '', snap)
        if comp.get('padded'):
            obj.setdefault('source_notes', []).extend(comp['padded'])
        hl_roots = _roots(comp['highlight'])
        tcomp = _build_title(obj, snap_by_norm, snap_by_id, hl_roots)
        obj['needs_human_review'] = comp['review'] or tcomp['review']
        if comp['composed'] and comp['highlight']:
            obj['highlight'] = comp['highlight']
            obj['highlight_groups'] = comp['groups']
        if tcomp['composed'] and tcomp['title']:
            obj['title'] = tcomp['title']
        last = audit(obj)
        last['issues'] = list(dict.fromkeys(last['issues'] + comp['issues'] + tcomp['issues']))
        last['mechanical_pass'] = not last['issues']
        last['needs_human_review'] = comp['review'] or tcomp['review']
        last['title'] = tcomp['title'] or last['title']
        last['characters'] = tcomp['title_characters'] or last['characters']
        last['highlight_characters'] = comp['highlight_characters'] or last['highlight_characters']
        attempts.append({'title': last['title'], 'highlight': last['highlight'],
                         'highlight_characters': last['highlight_characters'],
                         'review': comp['review'] or tcomp['review'],
                         'issues': last['issues'], 'reason': obj.get('reason', '')})
        if last['mechanical_pass'] and not comp['review'] and not tcomp['review']:
            break
        # Rework: text only, do not resend the image; keep prior rework history.
        rework_msg = {'role': 'user', 'content':
            '上一轮未通过基础校验：' + stable_json(last['issues']) +
            '。针对性要求：' + _rework_focus(comp, tcomp, last) +
            '。标题和亮点都由本地按你选的词拼装，不要自己写整句；请只在给定候选与当前图片事实内纠正，不要编造材质/尺码/图案。' +
            '本地拼装结果：' + stable_json({'title': tcomp['title'],
                                            'title_length': tcomp['title_characters'],
                                            'highlight': comp['highlight'],
                                            'highlight_length': comp['highlight_characters']}) +
            '。前稿：' + stable_json(obj)}
        rework_history.append(rework_msg)
        messages = base + rework_history
    last['attempts'] = attempts
    last['rework_rounds'] = len(rework_history)
    return last


def _build_assigned(obj: dict, product: dict, branch: str, backend: str,
                    candidates: list[dict], snap: list[dict], usage: dict,
                    extra: dict | None = None) -> dict:
    groups = obj.get('highlight_groups') or []
    assigned = {
        'writer_rule_version': SHORT_PAIR_REVISION,
        'selected_keyword_category': product.get('selected_keyword_category', ''),
        'selected_site_locale': (product.get('attributes') or {}).get('site_locale', 'en_GB'),
        'backend': backend,
        'selected_composition': {
            'tails': [obj.get('first_longtail'), obj.get('second_longtail')],
            'cycle_groups': groups,
        },
        'source_notes': obj.get('source_notes'),
        'vision_facts': obj.get('vision_facts'),
        'candidate_count': len(candidates),
        'bank_count': len(snap),
        'bank_sha256': hashlib.sha256(stable_json(snap).encode()).hexdigest(),
        'release_version': RELEASE_VERSION,
        'usage': usage,
        'needs_human_review': bool(obj.get('needs_human_review', False)),
    }
    if extra:
        assigned.update(extra)
    return assigned


def run_short_pair(cfg, product: dict, rows: list, *, backend: str = 'deepseek',
                   store=None, branch: str | None = None, kimi_cfg=None,
                   transport=None, registry_path=None, category_options=None,
                   max_attempts: int = MAX_ATTEMPTS) -> dict:
    """Unified short-pair entry used by the batch worker.

    Returns a normalised result dict. It does not persist anything.
    """
    if not rows:
        raise AIError('当前选择词库为空')
    category = product.get('selected_keyword_category') or product.get('category') or ''
    branch = branch or branch_for(category) or 'sweatshirt'
    locale = (product.get('attributes') or {}).get('site_locale', 'en_GB')

    rows = _scope_rows(rows, product)
    candidates, snap, _stats = _candidates(rows, product)
    snap_by_id = {r['id']: r for r in snap}

    pictures, used, failed = prepare_images_for_vision(
        product.get('image_candidates') or product.get('images'), target=1)
    if not pictures:
        raise AIError('没有有效商品图片，未发送 AI 请求')

    start = time.monotonic()

    if backend == 'kimi':
        return _run_kimi(kimi_cfg, product, rows, branch, candidates, snap,
                         transport=transport, registry_path=registry_path,
                         category_options=category_options, start=start)

    # DeepSeek-compatible direct backend (cheap default).
    with collect() as usage:
        result = _direct_call(cfg, product, candidates, snap, pictures, branch, max_attempts)
    source_issues, resolved = _source_issues(result.get('assigned') or {}, snap_by_id, product)
    result['issues'] = list(dict.fromkeys(result['issues'] + source_issues))
    result['mechanical_pass'] = not result['issues']
    obj = result.get('assigned') or {}
    assigned = _build_assigned(obj, product, branch, 'deepseek', candidates, snap,
                               summarize(usage), {'image_count': len(used),
                                                   'failed_image_count': len(failed)})
    return {
        'sku': product.get('sku'),
        'mode': 'v142短标题亮点·直连',
        'backend': 'deepseek',
        'branch': branch,
        'category': category,
        'locale': locale,
        'result': result,
        'assigned': assigned,
        'candidates': candidates,
        'source_resolved': resolved,
        'image_count': len(used),
        'failed_image_count': len(failed),
        'elapsed_seconds': round(time.monotonic() - start, 2),
    }


def _run_kimi(kimi_cfg, product, rows, branch, candidates, snap, *, transport,
              registry_path, category_options, start) -> dict:
    """Adapt the existing Kimi Hosted Agents report to the unified shape."""
    from .kimi_hosted_v138 import generate as kimi_generate
    rep = kimi_generate(kimi_cfg, product, rows, transport=transport,
                        registry_path=registry_path, category_options=category_options,
                        candidate_preview=candidates)
    inner = rep.get('result') or {}
    obj = inner.get('assigned') or {}
    usage = rep.get('reported_usage_events') or []
    assigned = _build_assigned(obj, product, branch, 'kimi', candidates, snap,
                              {'kimi_reported_events': len(usage)},
                              {'kimi_session': rep.get('session'),
                               'verification': rep.get('verification'),
                               'keyword_calls': rep.get('keyword_calls')})
    return {
        'sku': product.get('sku'),
        'mode': 'v142短标题亮点·Kimi托管',
        'backend': 'kimi',
        'branch': branch,
        'category': product.get('selected_keyword_category', ''),
        'locale': (product.get('attributes') or {}).get('site_locale', 'en_GB'),
        'result': inner,
        'assigned': assigned,
        'candidates': candidates,
        'kimi_report': rep,
        'elapsed_seconds': round(time.monotonic() - start, 2),
    }
