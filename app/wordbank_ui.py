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
    dialog.exec()
