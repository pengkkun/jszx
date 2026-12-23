"""Review decomposition, then optionally classify only selected unknown words."""

from collections import defaultdict
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from . import keyword_index as index
from .catalog import MAJOR_LABELS

PAGE_SIZE = 150
STATES = {'pending': '待确认', 'suggested': 'AI 建议 · 待确认', 'confirmed': '已确认', 'local': '本地识别'}
FILTERS = {
    'all': '全部原词',
    'heads': '大词汇总',
    'attribute': '含属性词',
    'longtail': '识别为长尾词',
    'pending': '待确认候选',
    'suggested': 'AI 建议',
    'confirmed': '已确认候选',
    'other': '其他',
}
CANDIDATES = {'pending', 'suggested', 'confirmed'}


class SuggestionJob(QThread):
    def __init__(self, dialog, cfg, terms):
        super().__init__(dialog)
        self.store = dialog.host.store
        self.cfg = cfg
        self.terms = terms
        self.error = ''

    def run(self):
        try:
            self.count = index.suggest(self.store, self.cfg, self.terms)
        except Exception as exc:  # noqa: BLE001 - report failures from the worker to the dialog
            self.error = str(exc)[:300]


class TermEditor(QDialog):
    def __init__(self, parent, term, current):
        super().__init__(parent)
        self.setWindowTitle('确认分类 · ' + term)
        self.resize(520, 300)
        layout = QFormLayout(self)
        note = QLabel(
            '此确认在本机英文词库中按词根复用。选择标准大词后，UK 短标题仅使用你指定的标准词，并继续核对商品证据。留空只做归档。'
        )
        note.setWordWrap(True)
        layout.addRow(note)
        self.role = QComboBox()
        for k, v in index.ROLES.items():
            self.role.addItem(v, k)
        self.role.setCurrentIndex(self.role.findData(current.get('role', 'core')))
        self.major = QComboBox()
        self.major.addItems(index.MAJORS)
        self.major.setCurrentText(current.get('major', '其他'))
        self.head = QComboBox()
        self.head.addItem('仅归档', '')
        for word in index.canonical_choices():
            self.head.addItem(word, word)
        self.head.setCurrentIndex(self.head.findData(current.get('head', '')))
        self.meaning = QLineEdit(current.get('meaning', ''))
        self.applicable = QLineEdit(current.get('applicable', ''))
        for label, field in [
            ('词类', self.role),
            ('服装大类', self.major),
            ('中文释义', self.meaning),
            ('适用款式', self.applicable),
            ('对应标准大词', self.head),
        ]:
            layout.addRow(label, field)
        self.role.currentIndexChanged.connect(self.toggle_head)
        self.toggle_head()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def toggle_head(self):
        self.head.setEnabled(self.role.currentData() == 'core')

    def value(self):
        return {
            'role': self.role.currentData(),
            'major': self.major.currentText(),
            'meaning': self.meaning.text(),
            'applicable': self.applicable.text(),
            'head': self.head.currentData() if self.head.isEnabled() else '',
        }


class IndexDialog(QDialog):
    def __init__(self, host, ids):
        super().__init__(host)
        self.host = host
        self.ids = ids
        self.job = None
        self.setWindowTitle('英文词库识别与校正')
        self.resize(1080, 650)
        layout = QVBoxLayout(self)
        self.overview = QLabel()
        layout.addWidget(self.overview)
        help_text = QLabel(
            '按所选源文件统计，原表分类保持不变。候选按英文词根合并，双击可人工分类。AI 建议需人工确认，导入和本地识别不调用模型。'
        )
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        row = QHBoxLayout()
        self.view = QComboBox()
        for key, name in FILTERS.items():
            self.view.addItem(name, key)
        row.addWidget(self.view)
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索原词、大词、属性、释义或来源')
        row.addWidget(self.search)
        layout.addLayout(row)
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        layout.addWidget(self.table)
        controls = QHBoxLayout()
        self.prev = QPushButton('上一页')
        self.next = QPushButton('下一页')
        self.pages = QLabel()
        self.ask = QPushButton('AI 分类所选待确认词')
        self.edit = QPushButton('确认或修改')
        self.reset = QPushButton('撤销分类')
        for w in (self.prev, self.pages, self.next):
            controls.addWidget(w)
        controls.addStretch()
        for w in (self.ask, self.edit, self.reset):
            controls.addWidget(w)
        layout.addLayout(controls)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.prev.clicked.connect(lambda: self.render(self.page - 1))
        self.next.clicked.connect(lambda: self.render(self.page + 1))
        self.view.currentIndexChanged.connect(self.filter_rows)
        self.search.textChanged.connect(self.filter_rows)
        self.ask.clicked.connect(self.suggest)
        self.edit.clicked.connect(self.correct)
        self.reset.clicked.connect(self.undo)
        self.table.cellDoubleClicked.connect(self.open_row)
        self.reload()

    def reload(self):
        self.rows = index.indexed_rows(self.host.store, self.ids)
        s = index.summary(self.rows)
        self.overview.setText(
            f'去重原词 {s["phrases"]}   ·   不同大词 {s["heads"]}   ·   属性 {s["attributes"]}   ·   长尾词 {s["longtails"]}   ·   待确认词根 {s["pending"]}'
        )
        self.filter_rows()

    def filter_rows(self):
        mode = self.view.currentData()
        q = self.search.text().strip().casefold()
        self.results = []
        if mode == 'heads' or mode in CANDIDATES:
            groups = defaultdict(list)
            for x in self.rows:
                if mode == 'heads':
                    for h in x['heads']:
                        groups[h].append(x)
                elif x['candidate'] and (
                    x['state'] == mode or (mode == 'pending' and x['state'] == 'suggested')
                ):
                    groups[x['candidate']].append(x)
            for key, items in sorted(groups.items(), key=lambda x: (-len(x[1]), x[0])):
                first = items[0]
                d = first.get('decision', {})
                samples = ' / '.join(v['phrase'] for v in items[:5])
                if mode == 'heads':
                    cells = [key, str(len(items)), samples, first['origins']]
                else:
                    cells = [
                        key,
                        STATES[first['state']],
                        str(len(items)),
                        index.ROLES.get(d.get('role'), ''),
                        d.get('major', ''),
                        d.get('head', ''),
                        d.get('meaning', ''),
                        d.get('applicable', ''),
                        samples,
                    ]
                if (
                    not q
                    or q in ' '.join(cells).casefold()
                    or any(q in (r['phrase'] + ' ' + r['origins']).casefold() for r in items)
                ):
                    self.results.append((cells, first))
        else:
            for x in self.rows:
                if mode != 'all' and not (x['attributes'] if mode == 'attribute' else x['role'] == mode):
                    continue
                cells = [
                    x['phrase'],
                    ' / '.join(x['heads']),
                    ' / '.join(x['attributes']),
                    MAJOR_LABELS.get(x['role'], '待确认'),
                    x['candidate'],
                    STATES[x['state']],
                    ' / '.join(MAJOR_LABELS.get(r, r) for r in x['roles']),
                    x['origins'],
                ]
                if not q or q in ' '.join(cells).casefold():
                    self.results.append((cells, x))
        self.render(0)

    def render(self, page):
        self.page = page
        mode = self.view.currentData()
        if mode == 'heads':
            labels = ['大词词根', '原词数', '原词示例', '来源示例']
            widths = [140, 75, 460]
        elif mode in CANDIDATES:
            labels = [
                '候选词根',
                '状态',
                '原词数',
                '词类',
                '大类',
                '标准大词',
                '释义',
                '适用款式',
                '原词示例',
            ]
            widths = [115, 140, 65, 62, 66, 105, 105, 155]
        else:
            labels = [
                '原词',
                '大词词根',
                '属性词',
                '识别词类',
                '候选词根',
                '状态',
                '原表词类',
                'Excel 来源',
            ]
            widths = [195, 112, 150, 82, 95, 115, 85]
        self.table.clearContents()
        self.table.setColumnCount(len(labels))
        self.table.setHorizontalHeaderLabels(labels)
        for col, width in enumerate(widths):
            self.table.setColumnWidth(col, width)
        start = page * PAGE_SIZE
        current = self.results[start : start + PAGE_SIZE]
        self.table.setRowCount(len(current))
        for i, (cells, _) in enumerate(current):
            for j, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                self.table.setItem(i, j, cell)
        self.pages.setText(f'{start + 1 if current else 0}–{start + len(current)} / {len(self.results)}')
        self.prev.setEnabled(page > 0)
        self.next.setEnabled(start + PAGE_SIZE < len(self.results))
        self.ask.setEnabled(mode == 'pending' and self.job is None)
        self.edit.setEnabled(mode != 'heads' and self.job is None)
        self.reset.setEnabled(mode in CANDIDATES and self.job is None)

    def selected(self):
        return [
            self.results[self.page * PAGE_SIZE + i.row()][1]
            for i in self.table.selectionModel().selectedRows()
        ]

    def open_row(self, row, column):
        if self.view.currentData() == 'heads':
            key = self.table.item(row, 0).text()
            self.view.setCurrentIndex(0)
            self.search.setText(key)
        elif not self.job:
            self.correct()

    def correct(self):
        rows = self.selected()
        if len(rows) != 1 or not rows[0]['candidate']:
            self.status.setText('请选中一个候选词根。原表词类可在关键词库主页调整。')
            return
        item = rows[0]
        term = item['candidate']
        dialog = TermEditor(self, term, item.get('decision', {}))
        if dialog.exec():
            try:
                index.confirm(self.host.store, term, dialog.value())
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.reload()
            self.status.setText(f'已确认 {term}，后续同词自动复用。')

    def undo(self):
        rows = self.selected()
        if len(rows) != 1 or not rows[0].get('decision'):
            self.status.setText('请选择一个已有建议或确认记录的候选词。')
            return
        term = rows[0]['candidate']
        if (
            QMessageBox.question(self, '撤销分类', f'将本机各词库中 {term} 恢复为待确认？')
            == QMessageBox.StandardButton.Yes
        ):
            index.confirm(self.host.store, term, None)
            self.reload()

    def suggest(self):
        terms = [x['candidate'] for x in self.selected() if x['state'] == 'pending']
        if not 1 <= len(terms) <= index.BATCH_SIZE:
            self.status.setText(f'请选中 1–{index.BATCH_SIZE} 个没有 AI 建议的待确认词。')
            return
        cfg = self.host.config()
        if cfg.demo or not cfg.model or not cfg.api_key:
            self.status.setText(
                '请先在 AI 模型设置中配置文本模型、密钥，并退出演示模式。也可直接人工分类。'
            )
            return
        try:
            from .llm import AIError, endpoint

            host = urlsplit(endpoint(cfg.base_url)).hostname
            if not host:
                raise ValueError
        except (ValueError, AIError):
            self.status.setText('请先检查文本模型的 API 地址。')
            return
        msg = (
            f'将向 {host} 的 {cfg.model} 发送以下 {len(terms)} 个候选词，'
            '最多请求一次，可能消耗额度。不会发送词表文件、来源、商品或图片。是否继续？\n\n'
            + '、'.join(terms)
        )
        if (
            QMessageBox.question(
                self,
                '确认使用模型额度',
                msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.job = SuggestionJob(self, cfg, terms)
        self.job.finished.connect(self.finish)
        self.render(self.page)
        self.status.setText('正在获取分类建议…')
        self.job.start()

    def finish(self):
        job, self.job = self.job, None
        self.reload()
        self.status.setText(job.error or f'获得 {job.count} 条建议。双击核对后保存，其余词保留原状态。')
        job.deleteLater()

    def reject(self):
        if not self.job:
            super().reject()
