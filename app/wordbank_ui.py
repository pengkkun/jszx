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
    if board:
        summary = f"{board['start']} 至 {board['end']} · 去重 {len(board['rows'])} 条"
        summary += ' · 优先参与选词' if valid else ' · 已过期，仅供查看'
    layout.addWidget(QLabel(summary + '　周报结束超过 14 天后停止优先排序。'))
    layout.addWidget(QLabel('榜单只影响合格双长尾的排序。生成时按当批所选词表、下拉记录和商品证据重新筛选。'))
    row = QHBoxLayout()
    layout.addLayout(row)
    seeds = QComboBox()
    seeds.addItem('全部大词')
    seeds.addItems(de_aba.SEEDS)
    row.addWidget(seeds)
    query = QLineEdit()
    query.setPlaceholderText('查找榜单原词')
    row.addWidget(query)
    uploaded_only = QCheckBox('只看命中本机上传词表的四词以上原词')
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

    def update(history):
        if history and not 1 <= len(checks) <= 100:
            window.warn('原词数量不符', '需要 1–100 条本机下拉记录。')
            return
        detail = (f'查询本机已核验的 {len(checks)} 条下拉原词近 52 周的德国站数据。'
                  if history else f'查询 {len(de_aba.SEEDS)} 个大词，每个最多 {de_aba.MAX_PAGES} 页。')
        if QMessageBox.question(dialog, '更新西柚数据', detail + '会消耗西柚额度，继续？') != QMessageBox.StandardButton.Yes:
            return
        dialog.accept()
        def done(result):
            window.info('已更新西柚数据', f'本次消耗 {result[1]} 额度。')
            inspect_aba(window)
        if history:
            window.launch_background(de_traffic.refresh, (window.store, window.bank_settings.secret('XIYOU_MCP_URL'),
                                     sorted(checks)), done, '查询西柚原词历史')
        else:
            window.launch_background(repo.refresh_aba, (), done, '更新西柚 ABA 周榜')

    if window.bank_settings.mode != 'client':
        for label, history in [('更新周榜（付费）', False), ('更新本机原词历史（付费）', True)]:
            button = buttons.addButton(label, QDialogButtonBox.ButtonRole.ActionRole)
            button.clicked.connect(lambda _, h=history: update(h))
    dialog.exec()
