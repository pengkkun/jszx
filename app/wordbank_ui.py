"""Settings for the host or a LAN client. No secrets are embedded in releases."""
from datetime import datetime
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QSpinBox, QVBoxLayout,
)
from .xiyou_catalog import SEEDS, seeds_for
from .xiyou_system import COUNTRIES


def bank_report(key, status):
    if status.get('needs_sync'):
        return f'{key} 暂无有效数据'
    expires = datetime.fromisoformat(status['expires_at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    return (f"{key} · 关键词 {status['keyword_count']} / 长尾 {status['longtail_count']} / "
            f"属性 {status['attribute_count']} · 本地时间有效至 {expires}")


def configure(window):
    settings = window.bank_settings
    dialog = QDialog(window)
    dialog.setWindowTitle('西柚洞察词库与局域网共享')
    dialog.setMinimumWidth(565)
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    layout.addLayout(form)
    mode = QComboBox()
    for name, key in [('本机使用', 'local'), ('共享主机', 'host'), ('连接局域网主机', 'client')]:
        mode.addItem(name, key)
    mode.setCurrentIndex(max(0, mode.findData(settings.mode)))
    form.addRow('工作模式', mode)
    address = QLineEdit(settings.address)
    address.setPlaceholderText('http://192.168.1.10:8765')
    form.addRow('主机地址', address)
    port = QSpinBox()
    port.setRange(1024, 65535)
    port.setValue(settings.port)
    form.addRow('共享端口', port)
    token = QLineEdit()
    token.setEchoMode(QLineEdit.EchoMode.Password)
    token.setPlaceholderText('主机与客户端相同，至少 16 位，已设置可留空')
    form.addRow('局域网密钥', token)
    url = QLineEdit()
    url.setEchoMode(QLineEdit.EchoMode.Password)
    url.setPlaceholderText('仅主机或本机需要，已设置可留空')
    form.addRow('西柚 MCP 链接', url)
    note = QLabel()
    note.setWordWrap(True)
    layout.addWidget(note)

    def update():
        host = mode.currentData() == 'host'
        client = mode.currentData() == 'client'
        port.setEnabled(host)
        address.setEnabled(client)
        url.setEnabled(not client)
        token.setEnabled(host or client)
        note.setText(('只向可信局域网开放 HTTP。共享主机运行期间，持密钥的客户端可触发付费找词。\n' if host else '')
                     + ('只访问主机的西柚词库，不上传商品或自有词库。' if client else f'西柚数据库存放在 {settings.path}'))

    mode.currentIndexChanged.connect(update)
    update()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    layout.addWidget(buttons)
    buttons.rejected.connect(dialog.reject)

    def save():
        try:
            persistent = settings.apply(mode.currentData(), address.text().strip(), port.value(),
                                        token.text().strip() if token.isEnabled() else '',
                                        url.text().strip() if url.isEnabled() else '')
        except (ValueError, OSError) as exc:
            window.warn('词库设置失败', str(exc))
            return
        if not persistent:
            window.warn('系统凭据管理器不可用', '本次输入的密钥或链接仅在本次运行期间有效。')
        dialog.accept()
        if settings.mode == 'host':
            window.set_status(f'西柚词库已共享，端口 {settings.port}，关闭软件后停止共享')
        elif settings.mode == 'client':
            window.launch_background(settings.repo.categories, (),
                                     lambda data: window.info('词库连接成功', f'主机已有 {len(data)} 个站点大类'),
                                     '连接主机词库')
        else:
            window.set_status('已切换到本机西柚词库')

    buttons.accepted.connect(save)
    dialog.exec()


def inspect_bank(window):
    dialog = QDialog(window)
    dialog.setWindowTitle('西柚词库管理')
    layout = QVBoxLayout(dialog)
    row = QHBoxLayout()
    country, major = QComboBox(), QComboBox()
    for cc in SEEDS:
        country.addItem(f"{COUNTRIES[cc]['zh']} ({cc})", cc)
    def fill_categories():
        major.clear()
        major.addItems(list(SEEDS[country.currentData()]))
    country.currentIndexChanged.connect(fill_categories)
    fill_categories()
    row.addWidget(country)
    row.addWidget(major)
    layout.addLayout(row)
    layout.addWidget(QLabel('查看状态不消耗额度。找词仅在空库或满 30 天时调用西柚。'))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)

    def request(fetch):
        key = country.currentData() + major.currentText()
        if fetch and QMessageBox.question(dialog, '西柚找词',
                f'{key} 如需更新将查询 {len(seeds_for(key))} 页，消耗主机西柚额度。继续？') != QMessageBox.StandardButton.Yes:
            return
        try:
            repo = window.bank_settings.start()
        except (OSError, ValueError) as exc:
            window.warn('词库不可用', str(exc))
            return
        dialog.accept()
        window.launch_background(repo.refresh if fetch else repo.status, (key,),
                                 lambda data: window.info('西柚词库', bank_report(key, data)), '获取西柚词库')

    buttons.addButton('查看状态', QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(lambda: request(False))
    buttons.addButton('获取词库', QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(lambda: request(True))
    aba = buttons.addButton('德国男鞋 ABA 周榜', QDialogButtonBox.ButtonRole.ActionRole)
    aba.clicked.connect(lambda: inspect_aba(window))
    dialog.exec()


def inspect_aba(window):
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QAbstractItemView, QCheckBox
    from . import de_aba, de_suggestions, de_traffic
    try:
        repo = window.bank_settings.start()
        board = repo.aba_board(de_aba.CATEGORY)
    except Exception:
        window.warn('无法读取周榜', '请检查西柚词库连接，并确认共享主机已更新。')
        return
    checks = de_suggestions.load(window.store)
    ids = [r['id'] for r in window.store.libraries() if r['writing_category'] == de_aba.CATEGORY]
    uploaded = de_suggestions.uploaded(window.store.keywords_from_libraries(ids, de_aba.CATEGORY)) if ids else {}
    dialog = QDialog(window)
    dialog.setWindowTitle('西柚 · 德国男鞋 ABA 周榜')
    dialog.resize(990, 600)
    layout = QVBoxLayout(dialog)
    valid = de_aba.active(board)
    summary = '尚未保存榜单'
    if board.get('rows'):
        summary = f"{board['start']} 至 {board['end']} · 去重 {len(board['rows'])} 条"
        summary += ' · 优先参与选词' if valid else ' · 已过期，仅供查看'
    layout.addWidget(QLabel(summary + '　周报结束超过 14 天后停止优先排序。'))
    layout.addWidget(QLabel('默认榜单只参与上传原词排序。开启西柚补词后，表外词也须核对网页下拉与商品证据。'))
    row = QHBoxLayout()
    layout.addLayout(row)
    seeds = QComboBox()
    seeds.addItem('全部大词')
    seeds.addItems(de_aba.SEEDS)
    row.addWidget(seeds)
    query = QLineEdit()
    query.setPlaceholderText('查找榜单原词')
    row.addWidget(query)
    uploaded_only = QCheckBox('只看命中本机上传词表的主副长尾')
    row.addWidget(uploaded_only)
    count = QLabel()
    row.addWidget(count)
    table = QTableWidget(0, 6)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setHorizontalHeaderLabels(['ABA 排名', '周搜索量', '德国站原词', '上传词表', '下拉记录', '来源大词'])
    table.verticalHeader().hide()
    layout.addWidget(table)

    def display(*_):
        text = de_suggestions.key(query.text())
        rows = [r for r in board.get('rows', []) if text in r['phrase']
                and (not seeds.currentIndex() or seeds.currentText() in r['seeds'])
                and (not uploaded_only.isChecked() or r['phrase'] in uploaded)]
        count.setText(f'{len(rows)} 条')
        table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            term = r['phrase']
            values = [f"{r['rank']:,}", f"{r['volume']:,}" if r['volume'] is not None else '未返回',
                      term, '命中' if term in uploaded else '—', checks.get(term, {}).get('observed', '—'),
                      ' / '.join(r['seeds'])]
            for j, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(' / '.join(uploaded[term]) if j == 3 and term in uploaded else value)
                table.setItem(i, j, cell)
        table.resizeColumnsToContents()
        table.setColumnWidth(2, 330)

    seeds.currentIndexChanged.connect(display)
    query.textChanged.connect(display)
    uploaded_only.toggled.connect(display)
    display()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)

    seasons = buttons.addButton('原词季节榜', QDialogButtonBox.ButtonRole.ActionRole)
    seasons.clicked.connect(lambda: inspect_seasons(dialog, window.store, uploaded, checks))
    expand = buttons.addButton('扩展候选池', QDialogButtonBox.ButtonRole.ActionRole)
    expand.clicked.connect(lambda: inspect_expansion(dialog, window, repo, uploaded, checks))

    def verify_pending():
        from . import de_dropdown
        terms = de_dropdown.pending(uploaded, checks)
        if not terms:
            window.info('德国站下拉', '本机词表中没有可识别且待查验的主副长尾。')
            return
        msg = (f'将用独立浏览器在 Amazon.de 逐个输入 {len(terms)} 条待查原词的前缀，'
               '配送地为柏林 10115。只保存完整命中项，不登录账号，不调用付费服务。继续？')
        if QMessageBox.question(dialog, '批量查验德国站下拉', msg) != QMessageBox.StandardButton.Yes:
            return
        dialog.accept()

        def done(records):
            if records:
                de_suggestions.import_records(window.store, records)
            window.info('德国站下拉', f'本次查验 {len(terms)} 条，网页完整命中 {len(records)} 条。原词历史须另行更新。')
            inspect_aba(window)

        window.launch_background(de_dropdown.inspect, (terms,), done, '查验德国站下拉')

    verify = buttons.addButton('批量查下拉', QDialogButtonBox.ButtonRole.ActionRole)
    verify.clicked.connect(verify_pending)

    def update(history):
        terms = sorted(checks.keys() & uploaded.keys())
        if history and not 1 <= len(terms) <= 100:
            window.warn('原词数量不符', '需要 1–100 条已查验下拉的上传原词。')
            return
        detail = (f'查询本机已核验的 {len(terms)} 条上传原词近 52 周的德国站数据。'
                  if history else f'查询 {len(de_aba.SEEDS)} 个大词，每个最多 {de_aba.MAX_PAGES} 页。')
        if QMessageBox.question(dialog, '更新西柚数据', detail + '会消耗西柚额度，继续？') != QMessageBox.StandardButton.Yes:
            return
        dialog.accept()
        def done(result):
            window.info('已更新西柚数据', f'本次消耗 {result[1]} 额度。')
            inspect_aba(window)
        if history:
            window.launch_background(de_traffic.refresh, (window.store, window.bank_settings.secret('XIYOU_MCP_URL'),
                                     terms), done, '查询西柚原词历史')
        else:
            window.launch_background(repo.refresh_aba, (), done, '更新西柚 ABA 周榜')

    if window.bank_settings.mode != 'client':
        for label, history in [('更新周榜（付费）', False), ('更新本机原词历史（付费）', True)]:
            button = buttons.addButton(label, QDialogButtonBox.ButtonRole.ActionRole)
            button.clicked.connect(lambda _, h=history: update(h))
    dialog.exec()


def inspect_seasons(parent, store, uploaded, checks):
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QAbstractItemView
    from . import de_season, de_traffic
    records = de_traffic.load(store)
    terms = sorted(checks.keys() & uploaded.keys())
    dialog = QDialog(parent)
    dialog.setWindowTitle('德国男鞋 · 原词季节榜')
    dialog.resize(1100, 590)
    layout = QVBoxLayout(dialog)
    periods = QComboBox()
    for period in de_season.PERIODS:
        periods.addItem(de_season.label(period))
    layout.addWidget(periods)
    summary = QLabel()
    layout.addWidget(summary)
    layout.addWidget(QLabel('只看本机上传且已查验下拉的原词。排名越小越靠前，中位数只统计有记录的周。悬停原词查看出处。'))
    headers = ['德国站原词', '同季上榜周数', 'ABA 排名中位数', '有搜索量周数', '周搜索量中位数',
               '末周排名', '末周搜索量', '周报截止日', '季节排序']
    table = QTableWidget(len(terms), len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().hide()
    layout.addWidget(table)

    def display(index):
        period = de_season.PERIODS[index]
        rows = [(term, de_season.summarize(records.get(term), period)) for term in terms]
        rows.sort(key=lambda r: de_season.strength(r[1]), reverse=True)
        eligible = sum(bool(de_season.strength(s)) for _, s in rows)
        summary.setText(f'共 {len(terms)} 条，{eligible} 条参与季节排序。需要完整 52 周明细、同季至少两周上榜且周报在 28 天内。')
        number = de_season.number
        for i, (term, s) in enumerate(rows):
            record = records.get(term, {})
            status = ('缺明细' if not s else '已过期' if s['expired'] else
                      '不足两周' if s['ranked'] < 2 else '参与')
            stats = ([f"{s['ranked']} / {s['weeks']}", number(s['median_rank']),
                      f"{s['observed']} / {s['weeks']}", number(s['median_volume'])] if s else ['—'] * 4)
            values = [term, *stats, number(record.get('rank')), number(record.get('volume')),
                      record.get('end', '—'), status]
            for j, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(' / '.join(uploaded[term]) if j == 0 else de_season.describe(s))
                table.setItem(i, j, cell)
        table.resizeColumnsToContents()

    periods.currentIndexChanged.connect(display)
    display(periods.currentIndex())
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()


def inspect_expansion(parent, window, repo, uploaded, checks):
    import json
    from pathlib import Path
    from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog,
                                   QTableWidget, QTableWidgetItem, QPlainTextEdit, QInputDialog)
    from . import de_aba, de_expansion as dx, de_slots

    dialog = QDialog(parent)
    dialog.setWindowTitle('德国男鞋 · 西柚扩展候选池')
    dialog.resize(1040, 640)
    layout = QVBoxLayout(dialog)
    note = QLabel('本页排除本机男鞋词表原词。生成时仅勾选西柚补词且通过网页下拉与商品证据核验的表外原词可入稿。'
                  '搜索建议接口和网页下拉分别记录，历史周报不参与当前榜单排名。')
    note.setWordWrap(True)
    layout.addWidget(note)
    summary = QLabel()
    layout.addWidget(summary)
    toolbar = QHBoxLayout()
    layout.addLayout(toolbar)
    query = QLineEdit()
    query.setPlaceholderText('搜索原词、需求或主体 SKU')
    toolbar.addWidget(query)
    source = QComboBox()
    source.addItems(['所有来源', '有效周榜', '补充周报'])
    toolbar.addWidget(source)
    matched = QCheckBox('只看商品匹配')
    toolbar.addWidget(matched)
    hidden = QCheckBox('显示未识别词')
    toolbar.addWidget(hidden)
    table = QTableWidget(0, 8)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setHorizontalHeaderLabels(['德国站原词', '周报截至', 'ABA 排名', '周搜索量', '需求', '网页下拉', '建议接口', '匹配款数'])
    table.verticalHeader().hide()
    layout.addWidget(table)
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setMaximumHeight(140)
    layout.addWidget(detail)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    rows, visible = [], []
    samples = {}
    review = json.loads(window.store.setting(dx.REVIEW, '{}'))
    matches = {}
    for sku, hits in review.get('matches', {}).items():
        for hit in hits:
            matches.setdefault((hit['phrase'], hit['end']), {})[sku] = hit['partners']

    def position(item):
        if not item:
            return '未查'
        return f"第 {item['rank']} 条" if item.get('rank') else '未命中'

    def selected(*_):
        index = table.currentRow()
        if not 0 <= index < len(visible):
            detail.clear()
            return
        r, products = visible[index]
        term = r['phrase']
        lines = [term + '　' + ('西柚周榜 · ' + ' / '.join(r['seeds']) if r['current'] else '西柚补充周报')]
        for label, data in [('网页下拉', checks.get(term)), ('搜索建议接口', samples.get(term))]:
            if data:
                lines.append(f"{label}　{data['observed']}　{data.get('delivery', '未指定配送地')}　"
                             f"输入「{data['prefix']}」　{position(data)}")
        if not r['query']:
            lines.append('未通过完整词义识别。品牌、型号、其他品类和缺少已识别属性的词不会匹配商品。')
        for sku, partners in products.items():
            lines.append(sku + '　可对照的上传词　' + (' / '.join(partners) or '无独立搭配'))
        lines.append('仅比较商品证据、重复词、属性与两条原词的总长度，未通过完整标题和亮点终审。')
        detail.setPlainText('\n'.join(lines))

    def display(*_):
        table.setRowCount(0)
        visible.clear()
        text = query.text().lower().strip()
        for r in rows:
            term, q = r['phrase'], r['query']
            products = matches.get((term, r['end']), {})
            if (not q and not hidden.isChecked()) or (matched.isChecked() and not products):
                continue
            if source.currentIndex() and r['current'] != (source.currentIndex() == 1):
                continue
            needs = ' / '.join(de_slots.NEEDS[k] for k in q['attrs']) if q else '未识别'
            if text not in ' '.join([term, needs, *products]).lower():
                continue
            i = len(visible)
            visible.append((r, products))
            table.insertRow(i)
            values = [term, r['end'], f"{r['rank']:,}", str(r['volume']) if r['volume'] is not None else '未返回',
                      needs, position(checks.get(term)), position(samples.get(term)), str(len(products))]
            for j, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                table.setItem(i, j, cell)
        summary.setText(f"主副长尾候选 {len(rows)} 条　可识别 {sum(bool(r['query']) for r in rows)} 条"
                        f"　当前显示 {len(visible)} 条　商品比对来自最近一次德国男鞋任务 {review.get('task', '暂无')}")
        table.resizeColumnsToContents()
        table.setColumnWidth(0, 285)
        if visible:
            table.selectRow(0)
        selected()

    def reload_rows():
        rows[:] = dx.candidates(repo.aba_board(de_aba.CATEGORY), uploaded)
        samples.update(json.loads(window.store.setting(dx.SAMPLES, '{}')))
        display()

    def import_file(api):
        path, _ = QFileDialog.getOpenFileName(dialog, '导入搜索建议接口记录' if api else '导入西柚原词周报',
                                               '', 'JSON (*.json)')
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text('utf-8-sig'))
            if api:
                dx.import_samples(window.store, data)
            else:
                repo.import_de_history(data)
        except Exception:
            window.warn('导入失败', '请核对文件类型、德国站原词和报表日期。')
            return
        reload_rows()

    def check_selected():
        index = table.currentRow()
        if not 0 <= index < len(visible):
            return
        term = visible[index][0]['phrase']
        prefix, ok = QInputDialog.getText(
            dialog, '复查德国站搜索建议',
            f'原词　{term}\n仅发送以下前缀给 Amazon.de，不指定配送地。结果不计入网页下拉。\n输入前缀',
            text=term.rsplit(' ', 1)[0] + ' ' + term.split()[-1][0])
        if not ok:
            return

        def done(record):
            dx.import_samples(window.store, [record])
            samples.update(json.loads(window.store.setting(dx.SAMPLES, '{}')))
            if dialog.isVisible():
                display()
                for i, (r, _) in enumerate(visible):
                    if r['phrase'] == term:
                        table.selectRow(i)
                        break
            window.info('本次接口复查', f"{term}　{position(record)}\n同日记录优先保留已命中的前缀。")
        window.launch_background(dx.check_prefix, (term, prefix), done, '复查德国站搜索建议')

    buttons.addButton('复查选中词的建议接口', QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(check_selected)
    if window.bank_settings.mode != 'client':
        buttons.addButton('导入西柚原词周报', QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(
            lambda: import_file(False))
    buttons.addButton('导入搜索建议接口记录', QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(
        lambda: import_file(True))
    query.textChanged.connect(display)
    source.currentIndexChanged.connect(display)
    matched.toggled.connect(display)
    hidden.toggled.connect(display)
    table.currentCellChanged.connect(selected)
    try:
        reload_rows()
    except Exception:
        window.warn('候选池不可用', '请检查西柚词库和局域网连接。')
        return
    dialog.exec()
