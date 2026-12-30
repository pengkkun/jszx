"""German men's shoe workbooks. Keep the keyword columns, never competitor bullets or ASINs."""

import re
from pathlib import Path

from .de_shoes import CATEGORY
from .keywords import make_keyword, normalized

NOUNS = [
    'Schuhe',
    'Sneaker',
    'Sportschuhe',
    'Turnschuhe',
    'Anzugschuhe',
    'Schnürhalbschuhe',
    'Schnürschuhe',
    'Freizeitschuhe',
    'Walkingschuhe',
    'Wanderschuhe',
    'Trekkingschuhe',
    'Schlupfschuhe',
    'Slipper',
    'Pantoffeln',
    'Schlappen',
    'Hallenschuhe',
    'Hallenturnschuhe',
    'Outdoorschuhe',
    'Straßenlaufschuhe',
    'Traillaufschuhe',
    'Glitzerschuhe',
    'Knöchelturnschuhe',
    'Skateboardschuhe',
    'Skateschuhe',
    'Laufschuhe',
    'Joggingschuhe',
    'Tennisschuhe',
    'Herrenboots',
    'Gesundheitsschuhe',
    'Stoffschuhe',
    'Lederschuhe',
    'Stiefel',
    'Arbeitsschuhe',
    'Wasserschuhe',
    'Segelschuhe',
    'Fitnessschuhe',
    'Barfußschuhe',
    'Bootsschuhe',
    'Halbschuhe',
    'Fußballschuhe',
    'Golfschuhe',
    'Kochschuhe',
    'Multisportschuhe',
    'Sommerschuhe',
    'Sicherheitsschuhe',
    'Bequemschuhe',
]
ALIASES = {n.casefold(): n for n in NOUNS}
ALIASES.update({n[:-1].casefold(): n for n in NOUNS if n.endswith('schuhe') or n == 'Schuhe'})
ALIASES.update(
    {
        'sneakers': 'Sneaker',
        'herrensneaker': 'Sneaker',
        'herrenschuhe': 'Schuhe',
        'herrenschuh': 'Schuhe',
        'outdoor schuhe': 'Outdoorschuhe',
        'lauf schuhe': 'Laufschuhe',
        'slip on schuhe': 'Schlupfschuhe',
        'skateschuh': 'Skateschuhe',
    }
)
HEAD_RE = re.compile(r'\b(?:' + '|'.join(map(re.escape, sorted(ALIASES, key=len, reverse=True))) + r')\b')
SCENES = {
    'alltag',
    'wandern',
    'reisen',
    'outdoor',
    'laufen',
    'walking',
    'joggen',
    'training',
    'fitnessstudio',
    'sport',
}
ATTRS = {
    'mesh',
    'schnürung',
    'schnürsenkel',
    'leicht',
    'atmungsaktiv',
    'wasserdicht',
    'rutschfest',
    'leder',
    'flach',
    'breit',
    'bequem',
    'dämpfung',
    'reißverschluss',
    'gefüttert',
}


def heads(text):
    return list(dict.fromkeys(ALIASES[m] for m in HEAD_RE.findall(normalized(text).casefold())))


def analyse(phrase, roles):
    term = normalized(phrase)
    nouns = heads(phrase)
    words = term.split()
    attrs = [w for w in words if w in ATTRS or w.removesuffix('e') in ATTRS]
    scenes = [w for w in words if w in SCENES]
    if roles == ['attribute']:
        nouns = []
        if not scenes:
            attrs = [term]
    tail = bool(nouns and term.casefold() not in ALIASES)
    return {
        'heads': nouns,
        'attributes': attrs,
        'scenes': scenes,
        'candidate': '',
        'unparsed': [],
        'longtail': tail,
    }


def read_book(path):
    from .excel_io import _excel_col, _is_english_phrase, read_rows

    sheets = list(read_rows(path))
    core = next((rows for name, rows in sheets if name == '关键词、属性词'), None)
    if (
        not core
        or len(
            {h for r in core[1:] for cell in r if cell for h in heads(str(cell)) if h.endswith('schuhe')}
        )
        < 3
    ):
        return []
    if '男士运动鞋' not in Path(path).name:
        # An unlabelled workbook needs explicit men's queries, not just shoe nouns.
        genders = {'herren': set(), 'damen': set()}
        for sheet, rows in sheets:
            if sheet not in ('关键词、属性词', '长尾词', '热搜词', '关键词挖掘', '西柚找词'):
                continue
            for row in rows:
                for value in row[::2]:
                    if not isinstance(value, str) or not heads(value):
                        continue
                    words = value.lower().split()
                    for gender in genders:
                        if gender in words:
                            genders[gender].add(value.lower())
        if len(genders['herren']) < 3 or len(genders['damen']) >= len(genders['herren']):
            return []
    merged = {}
    for sheet, rows in sheets:
        if not rows:
            continue
        columns = {}
        if sheet == '关键词、属性词':
            role = None
            for j, header in enumerate(rows[0]):
                if header in ('关键词', '属性词', '适用情形', '适用场景', '季节'):
                    role = {'关键词': 'core', '属性词': 'attribute'}.get(header, 'scene')
                if j % 2 == 0 and role:
                    columns[j] = role
        elif sheet == '长尾词':
            columns = {i: 'longtail' for i in range(0, len(rows[0]), 2)}
        elif sheet in ('热搜词', '关键词挖掘', 'TOP25W', '西柚找词', '卖家精灵'):
            columns = {0: 'longtail'}
            if len(rows[0]) >= 5:
                columns[3] = 'longtail'
        elif '埋词' in sheet or sheet == '3.31':
            for j, cell in enumerate(rows[0]):
                if re.fullmatch(r'(长尾词|关键词|埋词)\d*', str(cell or '').strip()):
                    columns[j] = 'longtail'
            if sheet == '节点，关键词，五点，埋词':
                columns[8] = 'longtail'
        for i, row in enumerate(rows, 1):
            for j, role in columns.items():
                if j >= len(row) or not isinstance(row[j], str):
                    continue
                for raw in re.split('[,，;；\n|]', row[j]):
                    phrase = ' '.join(raw.split())
                    if not _is_english_phrase(phrase) or re.search(
                        r'^[=+@]|https?://|\bB0[A-Z0-9]{8}\b', phrase, re.IGNORECASE
                    ):
                        continue
                    if len(phrase) > 105 or len(phrase.split()) > 14:
                        continue
                    source = f'{Path(path).name}!{sheet}!{_excel_col(j)}{i}'
                    major = 'attribute' if role == 'scene' else role
                    # Low-Top and Low Top differ for exact search-box matching
                    # and the four-word minimum, including across workbooks.
                    storage_key = phrase.lower() if role == 'longtail' else normalized(phrase)
                    key = storage_key, role
                    if key not in merged:
                        item = make_keyword(phrase, source, declared=major)
                        item.update(
                            normalized=storage_key,
                            kind=major,
                            major=major,
                            product_category=CATEGORY,
                            subcategory={
                                'core': '德语鞋类大词',
                                'attribute': '德语鞋类属性',
                                'scene': '德语鞋类场景',
                                'longtail': '德语鞋类长尾',
                            }[role],
                        )
                        merged[key] = item
                    elif source not in merged[key]['sources']:
                        merged[key]['sources'].append(source)
    entries = list(merged.values())
    if entries:
        from .de_competitors import cells
        entries[0]['de_asin_cells'] = cells(sheets)
    return entries
