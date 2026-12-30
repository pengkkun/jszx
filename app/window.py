"""Chinese-language Windows UI. Built entirely with desktop widgets (no browser required)."""
import json
import shutil
from datetime import datetime,timezone
import os
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import Qt,QThread,Signal,QSize,QTimer
from PySide6.QtGui import QFont,QIcon,QPixmap
from PySide6.QtWidgets import (
    QApplication,QCheckBox,QComboBox,QDialog,QDialogButtonBox,QFileDialog,QFormLayout,
    QFrame,QGridLayout,QGroupBox,QHBoxLayout,QHeaderView,QInputDialog,QLabel,QLineEdit,
    QListWidget,QMainWindow,QMessageBox,QPlainTextEdit,QProgressBar,QPushButton,
    QScrollArea,QSpinBox,QSplitter,QTabWidget,QTableWidget,QTableWidgetItem,QTextEdit,
    QVBoxLayout,QWidget,QAbstractItemView,QTreeWidget,QTreeWidgetItem,QListWidgetItem
)

from . import RELEASE_VERSION
from .image_sheet_v087 import import_image_updates, validate_image_updates
from .store import Store
from .shared_bank import BankSettings
from . import wordbank_ui, pair_contract, model_credentials
from .excel_io import import_products,export_template
from .keywords import rank_keywords
from .llm import AIConfig,chat
from .validation import validate,blocking
from .copywriter import validate_listing
from .families import representative_skus,common_facts,family_groups
from .worker import GenerateWorker
from .preview import read_previews,read_first_preview
from .auxiliary import suggest_auxiliary
from .aux_refs import parse_aux_refs,select_refs
from .copywriter import collect_evidence
from .longtitle import validate_long_title, locked_front_roots, TITLE_MIN, TITLE_MAX
from .catalog import parent_catalog, MAJOR_LABELS
from .title_v073 import (COPY_MODE_V073 as COPY_MODE, VERSION_V087 as WRITER_VERSION,
                         validate_source_provenance, validate_v073_title, too_similar)
from .title_cycle import category_locale
from .category_scope import pick_category,scope_product
from .testlog_v078 import export_task as export_test_log, read_records as read_test_records
from .sleepwear_v089 import (CATEGORY as PYJAMAS_CATEGORY, VERSION as PYJAMAS_VERSION,
                            LEGACY_VERSIONS as PYJAMAS_VERSIONS,
                            validate_pyjamas_title, manual_override_valid)
from .category_engine_v091 import migrate_legacy_sleepwear_to_main_catalogue
from .keyword_library_v102 import read_upload
from .winter_bottoms_v101 import VERSIONS as WINTER_VERSIONS, validate_winter_title
from .outerwear_policy_v123 import VERSION as OUTERWEAR_VERSION
from .outerwear_v123 import validate_outerwear_title

STYLES = '''
/* JSZX / editorial desktop UI · Pearl / deep navy / bright indigo */
QMainWindow, QWidget { background:#F5F7FB; color:#1B2A41; font-family:"Microsoft YaHei UI","Segoe UI","Noto Sans CJK SC"; font-size:13px; }
QMainWindow { background:#F3F6FB; }
QLabel { background:transparent; }
QLabel#h1 { font-size:25px; font-weight:800; color:#18253C; padding:5px 0px; }
QLabel#muted { color:#748399; font-size:12px; }
QLabel#number { color:#315EDB; font-size:30px; font-weight:800; }
QTabWidget::pane { border:1px solid #DFE6F0; border-radius:12px; background:#FFFFFF; top:-1px; }
QTabBar::tab { background:#EAF0F7; border:1px solid #E1E7F0; color:#536782;
                padding:11px 20px; margin-right:5px; margin-bottom:5px; border-radius:9px; min-width:70px; }
QTabBar::tab:hover { color:#244AB4; background:#F0F4FF; }
QTabBar::tab:selected { background:#2E5CE3; color:white; font-weight:700; border-color:#2E5CE3; }
QPushButton { background:#FFFFFF; color:#324765; border:1px solid #D5E0ED;
              border-radius:9px; padding:9px 15px; min-height:18px; font-weight:600; }
QPushButton:hover { background:#EEF4FF; border-color:#AFC4EC; color:#254FC4; }
QPushButton:pressed { background:#DEE9FC; }
QPushButton#primary { background:#315EE1; border-color:#315EE1; color:#FFFFFF;
                      padding:10px 17px; font-weight:700; }
QPushButton#primary:hover { background:#224FCD; border-color:#224FCD; color:#FFFFFF; }
QPushButton:disabled { background:#EFF2F6; border-color:#E0E5EB; color:#A9B4C2; }
QPushButton#compact { padding:5px 10px; min-height:19px; max-height:31px; border-radius:7px; font-size:12px; }
QLineEdit,QPlainTextEdit,QTextEdit,QSpinBox,QComboBox { background:#FFFFFF; color:#1B2A41;
          border:1px solid #CFDBEA; border-radius:9px; padding:7px 10px; selection-background-color:#D7E4FF; }
QLineEdit:focus,QPlainTextEdit:focus,QTextEdit:focus,QSpinBox:focus,QComboBox:focus { border:2px solid #718FF2; }
QComboBox::drop-down { border:0px; width:25px; }
QTableWidget { background:#FFFFFF; border:1px solid #E1E7F0; border-radius:10px;
               gridline-color:#EDF1F7; alternate-background-color:#F9FBFE;
               selection-background-color:#E1EBFF; selection-color:#1A376A; }
QTableWidget::item { padding:6px 9px; }
QHeaderView::section { background:#F2F5FA; color:#42536D; padding:10px;
                       border:0px; border-bottom:1px solid #DFE7F0; font-weight:700; }
QGroupBox { margin-top:16px; border:1px solid #E0E7F1; background:#FFFFFF;
            border-radius:12px; padding:16px; font-weight:700; color:#263853; }
QGroupBox::title { subcontrol-origin:margin; left:16px; padding:0px 8px; color:#3159BC; }
QTreeWidget,QListWidget { background:#FFFFFF; border:1px solid #DFE6F0;
                          border-radius:10px; color:#2B3A51; alternate-background-color:#F8FAFD; }
QTreeWidget::item { padding:6px 4px; }
QTreeWidget::item:selected,QListWidget::item:selected { color:#1B3868; background:#E4EDFF; }
QFrame#reviewCard { background:#FFFFFF; border:1px solid #E1E7F1; border-radius:12px; }
QWidget#reviewCanvas { background:#FFFFFF; }
QLabel#reviewImage { background:#F8FAFD; color:#91A0B4; border:1px solid #E3EAF2; border-radius:12px; }
QPlainTextEdit#reviewOriginal { background:#FFFFFF; border:0px; color:#718199; padding:8px; }
QPlainTextEdit#reviewTitle { background:#FDFEFF; border:1px solid #AFC5EA; border-radius:12px; padding:12px; font-size:14px; }
QLabel#reviewSection { color:#203551; font-size:14px; font-weight:700; }
QLabel#reviewCharOk { color:#16825E; font-weight:800; }
QLabel#reviewCharError { color:#C54855; font-weight:800; }
QProgressBar { background:#EAF0F7; border:0px; border-radius:8px; height:18px; text-align:center; color:#344F76; font-weight:700; }
QProgressBar::chunk { background:#4D76E7; border-radius:8px; }
QStatusBar { background:#FFFFFF; color:#667C96; border-top:1px solid #E1E7F1; }
QScrollBar:vertical { width:10px; background:#F3F6FA; }
QScrollBar::handle:vertical { background:#C7D3E3; border-radius:5px; min-height:24px; }
QSplitter::handle { background:#E3EAF3; width:3px; }
QMessageBox { background:#FFFFFF; }
'''


def button(label,func=None,primary=False):
    b=QPushButton(label)
    if primary:b.setObjectName('primary')
    if func:b.clicked.connect(func)
    return b


def checkable_sku_item(sku,checked=False):
    entry=cell(sku)
    entry.setFlags(entry.flags()|Qt.ItemFlag.ItemIsUserCheckable)
    entry.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
    return entry


def compact_button(label,func=None):
    btn=button(label,func)
    btn.setObjectName('compact')
    btn.setFixedHeight(28)
    return btn


def make_table(columns,selection=QAbstractItemView.SelectionMode.ExtendedSelection):
    tbl=QTableWidget(0,len(columns));tbl.setHorizontalHeaderLabels(columns)
    tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tbl.setSelectionMode(selection);tbl.setAlternatingRowColors(True)
    tbl.verticalHeader().setVisible(False)
    tbl.horizontalHeader().setStretchLastSection(True)
    tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    return tbl


def cell(s):
    item=QTableWidgetItem(str(s if s is not None else ''))
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


class BackgroundCall(QThread):
    done = Signal(object)
    fail = Signal(str)
    def __init__(self,fn,*args,parent=None):
        super().__init__(parent);self.fn=fn;self.args=args
    def run(self):
        try:self.done.emit(self.fn(*self.args))
        except Exception as exc:self.fail.emit(str(exc))


class ProductEditor(QDialog):
    """Edit existing product facts or add a single SKU without importing a file."""
    def __init__(self,product=None,parent=None):
        super().__init__(parent)
        self.product=product or {}
        self.setWindowTitle('编辑商品信息' if product else '新增商品')
        self.resize(720,560)
        lay=QVBoxLayout(self);form=QFormLayout()
        self.inputs={}
        fields=[('sku','SKU'),('parent_sku','父 SKU（选填）'),('name','商品名称'),
                ('brand','品牌'),('category','商品类目'),('source_url','商品链接（选填）')]
        for field,label in fields:
            edit=QLineEdit(str(self.product.get(field,'') or ''))
            if field=='sku' and product:edit.setReadOnly(True)
            form.addRow(label,edit);self.inputs[field]=edit
        self.description=QPlainTextEdit(str(self.product.get('description','') or ''))
        self.description.setMaximumHeight(65);form.addRow('商品描述',self.description)
        attrs=self.product.get('attributes') or {}
        self.attrs=QPlainTextEdit(json.dumps(attrs,ensure_ascii=False,indent=2))
        self.attrs.setMinimumHeight(125);form.addRow('属性 JSON（英文键值）',self.attrs)
        self.images=QPlainTextEdit('\n'.join(self.product.get('images',[])))
        self.images.setMaximumHeight(65);form.addRow('图片地址/路径（每行一个）',self.images)
        lay.addLayout(form)
        tip=QLabel('注意：以“视觉待确认_”开头的识图属性不会作为已证实属性交给 AI。核实后可删除此前缀。')
        tip.setWordWrap(True);tip.setObjectName('muted');lay.addWidget(tip)
        actions=QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        actions.accepted.connect(self.verify);actions.rejected.connect(self.reject)
        lay.addWidget(actions)
        self.payload=None

    def verify(self):
        sku=self.inputs['sku'].text().strip()
        if not sku:QMessageBox.warning(self,'缺少 SKU','SKU 不能为空');return
        try:attrs=json.loads(self.attrs.toPlainText().strip() or '{}')
        except ValueError:QMessageBox.warning(self,'属性错误','请输入合法 JSON 对象，例如 {"color":"Blue"}');return
        if not isinstance(attrs,dict):QMessageBox.warning(self,'属性错误','属性必须为 JSON 对象');return
        self.payload={k:w.text().strip() for k,w in self.inputs.items()}
        self.payload.update({'description':self.description.toPlainText().strip(),
                             'attributes':attrs,
                             'images':[x.strip() for x in self.images.toPlainText().splitlines() if x.strip()]})
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.store=Store();migrate_legacy_sleepwear_to_main_catalogue(self.store)
        self.worker=None;self.background=[];self.session_key=''
        self._key_address=None;self._temporary_key=False
        self._thumbnail_cache={};self._thumbnail_pending=set()
        self._review_preview_request=0
        self._product_image_debounce=QTimer(self)
        self._product_image_debounce.setSingleShot(True)
        self._product_image_debounce.setInterval(95)
        self._product_image_debounce.timeout.connect(self.load_visible_product_images)
        self._checked_product_skus=set();self._checked_review_skus=set()
        self.setWindowTitle(f'JSZX无敌标题王 · 真实主图标题工作台 {RELEASE_VERSION}')
        self.resize(1440,880);self.setMinimumSize(1120,720)
        self.setStyleSheet(STYLES)
        main=QWidget();self.setCentralWidget(main);root=QVBoxLayout(main);root.setContentsMargins(24,20,24,18);root.setSpacing(14)
        title=QHBoxLayout();t=QLabel('JSZX无敌标题王');t.setObjectName('h1');title.addWidget(t)
        title.addStretch();sub=QLabel('Windows 本地桌面版  ·  数据默认保存在本机');sub.setObjectName('muted');title.addWidget(sub)
        root.addLayout(title)
        self.tabs=QTabWidget();root.addWidget(self.tabs)
        self.build_dashboard();self.build_products();self.build_keywords()
        self.build_jobs();self.build_reviews();self.build_export();self.build_settings();self.build_ai_experiment()
        self.statusBar().showMessage('就绪 · 请先导入商品、关键词并配置 AI 服务')
        self.load_settings();self.refresh_everything()
        self.bank_settings = BankSettings(self.store)
        if self.bank_settings.mode == 'host':
            try:
                self.bank_settings.start()
                self.set_status(f'西柚词库共享中，端口 {self.bank_settings.port}')
            except (OSError, ValueError) as exc:
                self.set_status(f'西柚共享主机未启动，请检查词库设置：{exc}')

    def info(self,title,text):QMessageBox.information(self,title,str(text))
    def warn(self,title,text):QMessageBox.warning(self,title,str(text))
    def guard(self,fn):
        try:return fn()
        except Exception as exc:self.warn('操作失败',str(exc));return None

    def set_status(self,text):self.statusBar().showMessage(text,12000)

    def layout_tab(self,title):
        w=QWidget();outer=QVBoxLayout(w);outer.setContentsMargins(16,18,16,14);outer.setSpacing(11)
        self.tabs.addTab(w,title)
        return outer

    def build_dashboard(self):
        outer=self.layout_tab('总览')
        tip=QLabel('工作流程：导入商品 → 导入关键词 → 配置 API → 批量生成 → 审核 → 标题导出')
        tip.setWordWrap(True);outer.addWidget(tip)
        cards=QHBoxLayout();self.stats={}
        for name in ('商品数量','关键词数量','已生成文案','已审核通过'):
            gb=QGroupBox(name);v=QVBoxLayout(gb);value=QLabel('0');value.setObjectName('number');v.addWidget(value)
            cards.addWidget(gb);self.stats[name]=value
        outer.addLayout(cards)
        action=QHBoxLayout();action.addWidget(button('① 导入商品',lambda:self.tabs.setCurrentIndex(1)))
        action.addWidget(button('② 导入关键词',lambda:self.tabs.setCurrentIndex(2)))
        action.addWidget(button('③ AI 模型设置',lambda:self.tabs.setCurrentIndex(6)))
        action.addWidget(button('④ 开始批量生成',lambda:self.tabs.setCurrentIndex(3),True))
        outer.addLayout(action)
        label=QLabel('最近任务');label.setStyleSheet('font-weight:bold');outer.addWidget(label)
        self.dashboard_tasks=make_table(['编号','状态','总数','成功','失败','建立时间'])
        outer.addWidget(self.dashboard_tasks)
        note=QLabel('注意：本软件为独立文案工作台。生成内容需要人工核验，不代表亚马逊官方审核通过。')
        note.setObjectName('muted');outer.addWidget(note)

    def build_products(self):
        outer=self.layout_tab('商品管理')
        top=QHBoxLayout()
        top.addWidget(button('导入标题表 / 商品表',self.on_import_products,True))
        top.addWidget(button('编辑主体属性',self.on_edit_product))
        top.addWidget(button('通过表格更新主图',self.on_image_sheet_prompt))
        # Bulk deletion is next to the row checkboxes/search below.
        outer.addLayout(top)
        search=QHBoxLayout();search.addWidget(QLabel('搜索主体 / 子 SKU'))
        self.product_query=QLineEdit();self.product_query.setPlaceholderText('主体 SKU / 子体 SKU / 标题 / 类目')
        self.product_query.textChanged.connect(self.refresh_products)
        search.addWidget(self.product_query)
        search.addWidget(button('全选',self.select_all_products))
        search.addWidget(button('批量删除',self.on_delete_products))
        self.parent_count=QLabel('');search.addWidget(self.parent_count)
        outer.addLayout(search)
        self.product_table=make_table(['勾选 / 主体 SKU','标题','类目','图片','来源'])
        self.product_table.itemChanged.connect(self.on_product_checkbox_changed)
        self.product_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.product_table.setColumnWidth(0,165)
        self.product_table.setColumnWidth(2,140)
        self.product_table.setColumnWidth(3,140)
        self.product_table.setColumnWidth(4,205)
        self.product_table.verticalHeader().setDefaultSectionSize(100)
        self.product_table.setIconSize(QSize(112,84))
        self.product_table.verticalScrollBar().valueChanged.connect(
            lambda _:self._product_image_debounce.start())
        outer.addWidget(self.product_table)
        hint=QLabel('图片更新：点击「通过表格更新主图」，下载示例表，仅填写 SKU 与 HTTPS 图片链接即可更新现有商品。不会新增 SKU，已有审核标题的图片依据变化时会自动撤销确认。')
        hint.setWordWrap(True);hint.setObjectName('muted');outer.addWidget(hint)

    def build_keywords(self):
        outer=self.layout_tab('关键词库')
        top=QHBoxLayout()
        top.addWidget(button('批量导入词库 Excel / CSV / TXT',self.on_import_keywords,True))
        top.addWidget(button('调整选中词库的大类/子类',self.on_move_library))
        top.addWidget(button('调整选中词的词类',self.on_assign_keyword_group))
        top.addWidget(button('查看选中主体匹配词',self.on_show_matches))
        top.addWidget(button('清空关键词库',self.on_clear_keywords))
        outer.addLayout(top)
        row=QHBoxLayout();row.addWidget(QLabel('查找关键词'))
        self.keyword_query=QLineEdit();self.keyword_query.setPlaceholderText('搜索词语、Excel来源、词库')
        self.keyword_query.textChanged.connect(self.refresh_keywords);row.addWidget(self.keyword_query)
        row.addWidget(button('显示全部词库',self.on_reset_keyword_tree))
        row.addWidget(button('词库识别与校正',self.on_review_index))
        row.addWidget(button('导入德国站下拉记录', self.on_de_suggestions))
        row.addWidget(button('西柚词库管理',lambda: wordbank_ui.inspect_bank(self)))
        row.addWidget(button('西柚与局域网设置',self.configure_bank))
        self.keyword_count=QLabel();row.addWidget(self.keyword_count);outer.addLayout(row)
        split=QSplitter(Qt.Orientation.Horizontal)
        self.keyword_tree=QTreeWidget()
        self.keyword_tree.setHeaderLabels(['服装大类 / 商品子类 / 上传词库 / 词类'])
        self.keyword_tree.setMinimumWidth(240)
        self.keyword_tree.setMaximumWidth(420)
        self.keyword_tree.setToolTip('服装大类 → 商品子类 → 原Excel源词库 → 核心词/属性词/长尾词/其他。词类只是同一份文件内的筛选视图，不复制词库。')
        self.keyword_tree.itemSelectionChanged.connect(self.refresh_keywords)
        split.addWidget(self.keyword_tree)
        self.keyword_table=make_table(['关键词','所属源词库','词类','用途','原Excel单元格来源'])
        self.keyword_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.keyword_table.setColumnWidth(1,120);self.keyword_table.setColumnWidth(2,83)
        self.keyword_table.setColumnWidth(3,100);self.keyword_table.setColumnWidth(4,215)
        split.addWidget(self.keyword_table);split.setStretchFactor(1,4)
        outer.addWidget(split)
        tip=QLabel('词库四级树：服装大类 → 商品子类 → 原始Excel文件 → 核心词／属性词／长尾词／其他。德国男鞋优先双长尾，具体且搜索记录更强的三词副长尾可参与比较，缺词时按范本补属性。')
        tip.setObjectName('muted');tip.setWordWrap(True);outer.addWidget(tip)

    def build_jobs(self):
        outer=self.layout_tab('批量生成 / 任务')
        top=QHBoxLayout()
        self.start_all=button('全部主体一键生成',self.on_start_all,True);top.addWidget(self.start_all)
        self.start_selected=button('生成选中 SKU 所属主体',self.on_start_selected);top.addWidget(self.start_selected)
        self.pause_btn=button('暂停',self.on_pause);top.addWidget(self.pause_btn)
        self.resume_btn=button('继续',self.on_resume);top.addWidget(self.resume_btn)
        self.retry_btn=button('重试选中任务失败项',self.on_retry);top.addWidget(self.retry_btn)
        top.addWidget(button('恢复中断任务',self.on_resume_historical))
        outer.addLayout(top)
        self.progress=QProgressBar();self.progress.setValue(0);outer.addWidget(self.progress)
        self.job_table=make_table(['编号','名称','状态','总数','完成','失败','开始时间'],QAbstractItemView.SelectionMode.SingleSelection)
        self.job_table.setMaximumHeight(255);outer.addWidget(self.job_table)
        log_toolbar=QHBoxLayout()
        log_toolbar.addWidget(QLabel('任务日志'))
        log_toolbar.addStretch()
        log_toolbar.addWidget(button('导出选中任务测试日志 ZIP',self.on_export_test_log))
        outer.addLayout(log_toolbar)
        self.job_log=QPlainTextEdit();self.job_log.setReadOnly(True);outer.addWidget(self.job_log)
        note=QLabel('生成前必须指定词库品类，站点语言由品类确定；按主体分组，不为颜色尺码变体重复生成。暂停仅阻止下一次 API 请求；正在执行的单次请求完成后才会暂停。已审核文案默认不会被批量任务覆盖。')
        note.setObjectName('muted');note.setWordWrap(True);outer.addWidget(note)

    def build_reviews(self):
        outer=self.layout_tab('文案审核')
        outer.setSpacing(14)
        toolbar=QHBoxLayout()
        toolbar.addWidget(button('刷新',self.refresh_reviews))
        toolbar.addWidget(button('仅看待审核',lambda:self.set_unapproved(True)))
        toolbar.addWidget(button('全部商品',lambda:self.set_unapproved(False)))
        toolbar.addWidget(compact_button('全选',self.toggle_review_checks))
        toolbar.addWidget(compact_button('删除',self.on_bulk_delete_reviews))
        toolbar.addStretch()
        toolbar.addWidget(button('批量确认勾选文案',self.on_bulk_approve,True))
        outer.addLayout(toolbar);self.unapproved_only=False

        split=QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.review_table=make_table(['勾选 / 主体 SKU','状态','错误数','更新时间','操作'],QAbstractItemView.SelectionMode.SingleSelection)
        self.review_table.itemChanged.connect(self.on_review_checkbox_changed)
        self.review_table.setMinimumWidth(390);self.review_table.setMaximumWidth(455)
        self.review_table.verticalHeader().setDefaultSectionSize(37)
        self.review_table.itemSelectionChanged.connect(self.load_review)
        split.addWidget(self.review_table)

        scroll=QScrollArea();scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet('QScrollArea { background:#ffffff; border:0; } QScrollBar:vertical { width:11px; }')
        right=QWidget();right.setObjectName('reviewCanvas')
        v=QVBoxLayout(right);v.setContentsMargins(14,8,14,15);v.setSpacing(10)
        self.review_sku=QLabel('选择左侧主体商品，核对 AI 生成的大标题')
        self.review_sku.setStyleSheet('font-weight:800;font-size:18px;color:#1b2d4b;padding:4px 0;')
        v.addWidget(self.review_sku)
        self.source_check_label=QLabel('来源校验：未检查')
        self.length_check_label=QLabel('长度校验：未检查')
        self.duplicate_check_label=QLabel('重复校验：未检查')
        check_row=QHBoxLayout()
        for lab in (self.source_check_label,self.length_check_label,self.duplicate_check_label):
            lab.setStyleSheet('padding:5px 9px;border:1px solid #d7e0ea;border-radius:6px;color:#65758a;background:#f7f9fc;font-weight:600;')
            check_row.addWidget(lab)
        check_row.addStretch()
        v.addLayout(check_row)
        self.review_gate_hint=QLabel('自动检查会显示问题，但人工确认优先级最高；确认后可导出且保留诊断。')
        self.review_gate_hint.setObjectName('muted');self.review_gate_hint.setWordWrap(True)
        v.addWidget(self.review_gate_hint)

        # Photo and original listing are one clean white product-information card.
        original_card=QFrame();original_card.setObjectName('reviewCard')
        info_row=QHBoxLayout(original_card)
        info_row.setContentsMargins(13,12,13,12);info_row.setSpacing(16)
        self.preview_labels=[]
        photo=QLabel('暂无主图');photo.setObjectName('reviewImage')
        photo.setFixedSize(202,178)
        photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_labels.append(photo)
        info_row.addWidget(photo)
        original_right=QWidget();original_right.setObjectName('reviewCanvas')
        ov=QVBoxLayout(original_right);ov.setContentsMargins(0,0,0,0);ov.setSpacing(6)
        title_label=QLabel('商品原始信息（仅供对照，不作为 AI 判断依据）')
        title_label.setObjectName('reviewSection');ov.addWidget(title_label)
        self.original=QPlainTextEdit();self.original.setObjectName('reviewOriginal')
        self.original.setReadOnly(True)
        self.original.setMinimumHeight(98)
        self.original.setMaximumHeight(145)
        ov.addWidget(self.original)
        info_row.addWidget(original_right,1)
        v.addWidget(original_card)

        trow=QHBoxLayout()
        self.title_header_label=QLabel('标题复核 · 180–195字符硬限制 · 来源可追溯')
        self.title_header_label.setObjectName('reviewSection');trow.addWidget(self.title_header_label)
        trow.addStretch()
        self.title_chars=QLabel('未选择文案');self.title_chars.setObjectName('reviewCharError')
        trow.addWidget(self.title_chars)
        v.addLayout(trow)
        self.title_edit=QPlainTextEdit()
        self.title_edit.setObjectName('reviewTitle')
        self.title_edit.setMinimumHeight(94)
        self.title_edit.setMaximumHeight(120)
        self.title_edit.setPlaceholderText('AI生成180–195字符完整标题；优先精确双长尾和真实卖点；严格词槽无法满足时允许有来源的图片事实自然描述修订。')
        v.addWidget(self.title_edit)
        self.title_edit.textChanged.connect(self.update_chars)
        hrow=QHBoxLayout()
        self.highlight_header_label=QLabel('亮点复核 · 120–125字符 · 组间英文逗号分隔')
        self.highlight_header_label.setObjectName('reviewSection');hrow.addWidget(self.highlight_header_label)
        hrow.addStretch()
        self.highlight_chars=QLabel('');self.highlight_chars.setObjectName('reviewCharError')
        hrow.addWidget(self.highlight_chars)
        v.addLayout(hrow)
        self.highlight_edit=QPlainTextEdit()
        self.highlight_edit.setObjectName('reviewTitle')
        self.highlight_edit.setMinimumHeight(64)
        self.highlight_edit.setMaximumHeight(90)
        self.highlight_edit.setPlaceholderText('亮点按所选模式校验；两属性一关键词，词组之间用一个英文逗号加空格分隔，组内不用标点。')
        v.addWidget(self.highlight_edit)
        self.highlight_edit.textChanged.connect(self.update_chars)
        detail_label=QLabel('关键词来源与规则检查')
        detail_label.setObjectName('reviewSection')
        v.addWidget(detail_label)
        self.review_details=QPlainTextEdit();self.review_details.setReadOnly(True)
        self.review_details.setMinimumHeight(100)
        self.review_details.setMaximumHeight(150)
        v.addWidget(self.review_details)
        buttons=QHBoxLayout()
        buttons.addWidget(button('保存并校验',self.on_save_review))
        self.approve_button=button('确认此主体',self.on_approve,True)
        self.approve_button.setEnabled(False)
        buttons.addWidget(self.approve_button)
        buttons.addWidget(button('重新生成',self.on_regenerate))
        buttons.addWidget(button('存入黄金范例',self.on_save_golden))
        v.addLayout(buttons)

        # Advanced columns are optional, never mixed with the main-title review.
        self.aux_toggle=button('高级选项：AG–AK 五点 / AL 后台埋词  ▾')
        v.addWidget(self.aux_toggle)
        self.aux_panel=QFrame();self.aux_panel.setObjectName('reviewCard')
        av=QVBoxLayout(self.aux_panel)
        av.addWidget(QLabel('以下内容只在单独批准时回填，不影响 G 列大标题。'))
        self.aux_editor=QPlainTextEdit();self.aux_editor.setMaximumHeight(115)
        self.aux_editor.setPlaceholderText('{"bullet_points":["...","...","...","...","..."],"search_terms":"..."}')
        av.addWidget(self.aux_editor)
        auxbuttons=QHBoxLayout()
        auxbuttons.addWidget(button('AI 建议修复',self.on_suggest_auxiliary))
        auxbuttons.addWidget(button('保存并单独批准 AG–AL',self.on_approve_auxiliary))
        av.addLayout(auxbuttons)
        self.aux_panel.setVisible(False)
        self.aux_toggle.clicked.connect(lambda:self.aux_panel.setVisible(not self.aux_panel.isVisible()))
        v.addWidget(self.aux_panel)
        v.addStretch()
        scroll.setWidget(right);split.addWidget(scroll)
        split.setStretchFactor(0,1);split.setStretchFactor(1,4)
        split.setSizes([260,950]);outer.addWidget(split)
        self.current_sku=None

    def build_export(self):
        outer=self.layout_tab('标题导出')
        group=QGroupBox('后台上架表填入');f=QFormLayout(group)
        tw=QHBoxLayout();self.template_path=QLineEdit();tw.addWidget(self.template_path)
        tw.addWidget(button('选择后台上架表',self.on_choose_template));f.addRow('后台上架表',tw)
        ow=QHBoxLayout();self.output_path=QLineEdit();ow.addWidget(self.output_path)
        ow.addWidget(button('选择导出文件',self.on_choose_output));f.addRow('输出位置',ow)
        self.inherit_parent=QCheckBox('主体与所有变体共用一个完整大标题（推荐）')
        self.inherit_parent.setChecked(True)
        f.addRow('',self.inherit_parent)
        self.export_approved=QCheckBox('仅回填已审核确认的 SKU（推荐）');self.export_approved.setChecked(True)
        f.addRow('',self.export_approved)
        self.export_clear_h=QCheckBox('清空原表格亮点');self.export_clear_h.setChecked(True)
        f.addRow('',self.export_clear_h)
        self.export_repair_bullets=QCheckBox('可选：覆盖五点描述（仅单独批准的修复结果）')
        self.export_repair_terms=QCheckBox('可选：覆盖后台埋词（仅单独批准的修复结果）')
        f.addRow('',self.export_repair_bullets);f.addRow('',self.export_repair_terms)
        outer.addWidget(group)
        outer.addWidget(button('按 SKU 回填并导出 Excel',self.on_export,True))
        self.export_log=QPlainTextEdit();self.export_log.setReadOnly(True);outer.addWidget(self.export_log)
        tip=QLabel('按表头自动定位 SKU、标题与标题亮点；默认清空成功回填行的原标题亮点，无法识别则保留并提示。五点描述及后台埋词不受此开关影响。'
                   '导出为新 xlsx/xlsm，不覆盖原文件；复杂宏及图形对象仍需 Windows Excel 实机核对。')
        tip.setWordWrap(True);tip.setObjectName('muted');outer.addWidget(tip)

    def build_settings(self):
        outer=self.layout_tab('AI 模型设置')
        gb=QGroupBox('自定义 AI 服务（OpenAI 兼容接口）');form=QFormLayout(gb)
        self.base_edit=QLineEdit();self.base_edit.setPlaceholderText('https://api.deepseek.com')
        form.addRow('API Base URL',self.base_edit)
        self.key_edit=QLineEdit();self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText('粘贴你自己的 API Key')
        form.addRow('API Key',self.key_edit)
        self.model_edit=QLineEdit();self.model_edit.setPlaceholderText('模型 ID，如你所在服务商给出的模型名称')
        form.addRow('文字模型 ID',self.model_edit)
        self.vision_edit=QLineEdit();self.vision_edit.setPlaceholderText('支持图片输入的模型 ID；留空使用文案模型（文案模型必须支持视觉）')
        form.addRow('图片模型 ID',self.vision_edit)
        self.concurrent=QSpinBox();self.concurrent.setRange(1,10);self.concurrent.setValue(3)
        form.addRow('任务并发数',self.concurrent)
        self.candidate_cap=QSpinBox();self.candidate_cap.setRange(60,120)
        self.candidate_cap.setSingleStep(30);self.candidate_cap.setValue(90)
        form.addRow('AI 首轮候选词上限',self.candidate_cap)
        self.review_cap=QSpinBox();self.review_cap.setRange(1,2);self.review_cap.setValue(2)
        form.addRow('最多 AI 审核标题数',self.review_cap)
        self.extra_match_passes=QSpinBox();self.extra_match_passes.setRange(0,1)
        self.extra_match_passes.setValue(1)
        form.addRow('补充匹配最多轮数',self.extra_match_passes)
        self.memory_mode=QCheckBox('启用本地AI记忆（文字匹配/审核可发送同类已确认范例；试验功能）')
        self.memory_mode.setChecked(True)
        form.addRow('',self.memory_mode)
        self.demo_mode=QCheckBox('离线演示模式（真实大标题生成不可用）')
        form.addRow('',self.demo_mode)
        self.save_secret=QCheckBox('保存设置时记住此接口的 API Key（Windows 凭据管理器）')
        form.addRow('',self.save_secret)
        outer.addWidget(gb)
        row=QHBoxLayout()
        row.addWidget(button('保存设置',self.on_save_settings,True))
        row.addWidget(button('清除此接口密钥',self.on_forget_model_key))
        row.addWidget(button('清除视觉/关键词 AI 缓存',self.on_clear_cache))
        row.addWidget(button('测试模型 API 连接',self.on_test_api))
        row.addWidget(button('配置 Kimi 托管智能体',self.exp_kimi))
        row.addStretch();outer.addLayout(row)
        thinking_note=QLabel('DeepSeek 官方 API：思考模式已关闭；正式大标题由程序组合；AI自主生成实验由模型独立写短标题与亮点。')
        thinking_note.setWordWrap(True);thinking_note.setObjectName('muted');outer.addWidget(thinking_note)
        self.api_status=QLabel()
        self.api_status.setObjectName('muted');self.api_status.setWordWrap(True);outer.addWidget(self.api_status)
        self.base_edit.textChanged.connect(self._model_address_changed)
        self.base_edit.editingFinished.connect(self.load_model_key)
        outer.addStretch()

    def build_ai_experiment(self):
        layout=self.layout_tab('AI自主生成实验')
        intro=QLabel('A：原程序＋本地记忆   /   B：AI独立写65–75字符标题＋120–125字符亮点，词库仅供参考，程序不拼接。两种结果仅用于对比，不覆盖生产文案，不进入正式审核或上架表。')
        intro.setWordWrap(True);layout.addWidget(intro)
        note=QLabel('B模式将当前商品图片、选定完整词库、规则及相关范例发送至所配置的AI接口，不上传长期文件。测试会产生真实API费用。当前范围：英国卫衣、睡衣、裤装及外套。')
        note.setWordWrap(True);layout.addWidget(note)
        bar=QHBoxLayout();bar.addWidget(QLabel('主SKU / 子SKU：'))
        self.exp_sku=QLineEdit();self.exp_sku.setPlaceholderText('输入SKU，或从商品管理已选择的单个商品带入');bar.addWidget(self.exp_sku,1)
        bar.addWidget(button('带入已选商品',self.exp_pick_product))
        self.exp_scope=None;self.exp_scope_label=QLabel('未选词库');bar.addWidget(button('选择品类与词库',self.exp_choose_scope));layout.addLayout(bar);layout.addWidget(self.exp_scope_label)
        actions=QHBoxLayout()
        self.exp_a=button('仅测试A（原程序）',lambda:self.exp_run(('A',)))
        self.exp_b=button('仅测试B（AI短标题＋亮点）',lambda:self.exp_run(('B',)))
        self.exp_ab=button('A/B 对比测试',lambda:self.exp_run(('A','B')),True)
        self.exp_save=button('保存实验报告',self.exp_save_report);self.exp_save.setEnabled(False)
        self.exp_learn=button("人工确认B为短标题范例",self.exp_approve_pair);self.exp_learn.setEnabled(False)
        for b in (self.exp_a,self.exp_b,self.exp_ab,self.exp_save,self.exp_learn):actions.addWidget(b)
        actions.addWidget(button('C｜Kimi云端记忆实验',self.exp_kimi))
        actions.addStretch();layout.addLayout(actions)
        self.exp_status=QLabel('未运行');layout.addWidget(self.exp_status)
        splitter=QSplitter(Qt.Orientation.Horizontal)
        self.exp_a_text=QPlainTextEdit();self.exp_b_text=QPlainTextEdit()
        for name,widget in (('A｜原程序组合',self.exp_a_text),('B｜AI短标题＋亮点',self.exp_b_text)):
            w=QGroupBox(name);v=QVBoxLayout(w);widget.setReadOnly(True);widget.setPlaceholderText('显示实际标题、字符、审核问题、耗时和词槽来源');v.addWidget(widget);splitter.addWidget(w)
        layout.addWidget(splitter,1)
        from .example_memory_v136 import EXAMPLES
        ref=QPlainTextEdit();ref.setReadOnly(True);ref.setMaximumHeight(130)
        ref.setPlainText('历史写作示例（A与B字符规范独立，示例只学方法，不继承商品事实）\n'+'\n'.join(x['title']+' ｜ '+x['lesson'] for x in EXAMPLES))
        layout.addWidget(ref)
        self.exp_result=None;self.exp_running=False;self.kimi_key138=''

    def exp_kimi(self):
        if self.exp_running or (self.worker and self.worker.isRunning()):self.warn('任务运行中','请先完成当前任务');return
        from .kimi_ui_v138 import KimiDialog
        KimiDialog(self).exec()

    def exp_pick_product(self):
        selected=self.selected_product_skus()
        if len(selected)!=1:self.warn('请选择一个主体','请在商品管理中仅勾选一个主体，或直接输入SKU。');return
        self.exp_sku.setText(selected[0])

    def exp_choose_scope(self):
        scope=self.choose_batch_categories(experiment=True)
        if scope is not None:
            self.exp_scope=scope
            self.exp_scope_label.setText('已选：'+', '.join(scope[0])+' | '+str(len(scope[2]))+' 份源词库'+(' + 西柚' if scope[3] else ''))

    def exp_run(self,modes):
        from .ai_experiment_v136 import run_comparison
        from .learning_memory_v135 import branch_for
        if self.exp_running:return
        if self.worker and self.worker.isRunning():self.warn('请勿同时执行','正式生成任务运行中。');return
        sku=self.exp_sku.text().strip()
        if not sku:self.warn('缺少SKU','请输入SKU或带入已选商品。');return
        products=self.store.products();groups=family_groups(products)
        key=next((k for k,v in groups.items() if k==sku or any(m['sku']==sku for m in v)),None)
        if key is None:self.warn('未找到商品','请先导入商品表。');return
        if self.exp_scope is None:self.exp_choose_scope()
        if self.exp_scope is None:return
        cats,fallback,ids,use_xiyou=self.exp_scope
        category=cats[0]
        if not branch_for(category) or category_locale(category,fallback)!='en_GB':self.warn('实验类目未支持','当前仅支持英国四品类。');return
        rows=self.store.keywords_from_libraries(ids,category)
        if not rows:self.warn('词库为空','请重新选择。');return
        group=common_facts(groups[key],key);group['family_members']=groups[key];group['selected_keyword_category']=category;group['attributes']['site_locale']='en_GB'
        from .keyword_library_v102 import WINTER_CATEGORY
        if category==WINTER_CATEGORY:
            from .winter_image_policy_v104 import winter_three_images
            chosen=winter_three_images(groups[key],group.get('image_representative_sku') or key)
            group.update(images=chosen['images'],image_candidates=chosen['candidate_urls'],image_representative_sku=chosen['representative_sku'],image_selection=chosen)
        cfg=self.config()
        if cfg.demo or not cfg.api_key:self.warn('需要真实API','请先在AI模型设置填写API Key并关闭演示模式。');return
        detail='将向所配置的AI服务发送当前商品图片及字段。'
        if 'A' in modes:detail+=' A使用原正式生成流程。'
        if 'B' in modes:detail+=f' B发送全部 {len(rows)} 条选定词库记录、规则及范例。'
        if use_xiyou:
            detail+=' 本次还将合并西柚词库，缺少有效数据时会消耗西柚额度。获取失败将停止实验。'
        if QMessageBox.question(self,'开始付费实验',detail+' 确认运行 '+ '/'.join(modes)+'？')!=QMessageBox.StandardButton.Yes:return
        try:
            repo = self.bank_settings.start() if use_xiyou else None
        except (OSError, ValueError) as exc:
            self.warn('西柚词库不可用', str(exc))
            return
        self.exp_running=True;self.exp_result=None;self.exp_save.setEnabled(False);self.exp_learn.setEnabled(False)
        for b in (self.exp_a,self.exp_b,self.exp_ab):b.setEnabled(False)
        for t in (self.exp_a_text,self.exp_b_text):t.clear()
        self.exp_status.setText('实验运行中：'+key+' | '+str(len(rows))+'条词库')
        def done(report):
            self.exp_result=report
            for mode,widget in (('A',self.exp_a_text),('B',self.exp_b_text)):
                result=report['results'].get(mode)
                if not result:widget.setPlainText('未运行');continue
                widget.setPlainText(('机械审核通过，待人工核图' if result.get('mechanical_pass') else '未通过 / 未生成')+'\n字符：'+str(result.get('characters',0))+' | 耗时：'+str(result.get('elapsed_seconds',0))+'秒\nToken与缓存：'+json.dumps(result.get('usage',{}),ensure_ascii=False)+'\n\n'+str(result.get('title',''))+('\n\n亮点（'+str(result.get('highlight_characters',0))+'字符）：\n'+str(result.get('highlight','')) if mode=='B' else '')+'\n\n审核问题：\n'+'\n'.join(map(str,result.get('issues',[])))+'\n\n人工复核提示：\n'+'\n'.join(map(str,result.get('warnings',[])))+'\n\nAI自报拆解及来源：\n'+json.dumps(result.get('assigned',{}),ensure_ascii=False,indent=2,default=str))
            bank = report.get('xiyou') or {}
            info = f" · {bank['category']} {bank['count']} 条，合并后 {report['bank_count']} 条" if bank else ''
            self.exp_status.setText('实验完成：'+key+info+'。未写入正式草稿。');self.exp_save.setEnabled(True)
            self.exp_learn.setEnabled(bool(report['results'].get('B',{}).get('mechanical_pass')))
        def finish():
            self.exp_running=False
            for b in (self.exp_a,self.exp_b,self.exp_ab):b.setEnabled(True)
            if self.exp_result is None:self.exp_status.setText('实验未完成，请检查错误信息。')
        job=BackgroundCall(run_comparison,cfg,group,rows,self.store,modes,repo,parent=self)
        self.background.append(job);job.done.connect(done);job.fail.connect(lambda e:self.warn('实验失败',e));job.finished.connect(finish)
        job.finished.connect(lambda:self.background.remove(job) if job in self.background else None);job.start()

    def exp_approve_pair(self):
        if not self.exp_result:return
        if QMessageBox.question(self,'人工确认','你已核对实际图片、两个精准长尾、亮点循环、词根去重及英文自然度？确认后仅存入短标题范例库，不写入正式草稿。')!=QMessageBox.StandardButton.Yes:return
        from .short_writer_v136 import save_approved_pair
        self.guard(lambda:save_approved_pair(self.store,self.exp_result))
        self.exp_learn.setEnabled(False)

    def exp_save_report(self):
        if not self.exp_result:return
        from .ai_experiment_v136 import save_report
        path,_=QFileDialog.getSaveFileName(self,'保存独立实验报告','AI实验_'+self.exp_result['sku']+'.json','JSON (*.json)')
        if path:self.guard(lambda:save_report(self.exp_result,path))

    def _model_address_changed(self):
        self.key_edit.clear()
        self.session_key=''
        self._key_address=None
        self._temporary_key=False
        self.save_secret.setChecked(False)
        self.key_edit.setPlaceholderText('确认接口地址后自动检查已保存的密钥')
        self.api_status.setText('更换接口时不会沿用其他接口的密钥。')

    def load_model_key(self):
        address=self.base_edit.text().strip()
        if address == self._key_address and self.session_key:
            return
        self._key_address=address
        self.session_key=''
        self._temporary_key=False
        try:
            official=model_credentials.scope(address)==model_credentials.OFFICIAL
            self.session_key=model_credentials.read(address)
        except ValueError:
            self.api_status.setText('请填写有效的 API Base URL。')
            return
        except Exception:
            self.api_status.setText('无法读取凭据管理器，可输入临时密钥。')
            return
        self.save_secret.setChecked(bool(self.session_key) or official)
        if self.session_key:
            self.key_edit.setPlaceholderText('已绑定，留空沿用，输入新密钥可替换')
            self.api_status.setText('已读取 Windows 凭据。软件和复测将自动使用此接口的密钥。')
        else:
            self.key_edit.setPlaceholderText('粘贴你自己的 API Key')
            self.api_status.setText('勾选记住并保存设置后，下次自动读取。取消勾选不会删除已保存的密钥。')

    def on_forget_model_key(self):
        if QMessageBox.question(self,'清除 API Key','从当前 Windows 用户的凭据管理器和本窗口中清除此接口的密钥？',
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        try:
            model_credentials.forget(self.base_edit.text())
        except Exception:
            self.warn('清除失败','未能确认密钥已从凭据管理器删除，请检查接口地址和系统凭据。')
            return
        self._model_address_changed()
        self.save_secret.setChecked(False)
        self.key_edit.setPlaceholderText('粘贴你自己的 API Key')
        self.api_status.setText('已清除此接口的密钥。')

    def config(self):
        if self._key_address!=self.base_edit.text().strip() or (not self.session_key and not self.key_edit.text()):
            self.load_model_key()
        return AIConfig(base_url=self.base_edit.text().strip(),
                        api_key=self.key_edit.text().strip() or self.session_key,
                        model=self.model_edit.text().strip(),vision_model=self.vision_edit.text().strip(),
                        concurrency=self.concurrent.value(),demo=self.demo_mode.isChecked(),
                        candidate_cap=self.candidate_cap.value(),review_cap=self.review_cap.value(),
                        extra_match_passes=self.extra_match_passes.value())

    def load_settings(self):
        self.base_edit.setText(self.store.setting('base_url','https://api.deepseek.com'))
        self.model_edit.setText(self.store.setting('model','deepseek-flash'))
        self.vision_edit.setText(self.store.setting('vision_model','deepseek-flash'))
        try:self.concurrent.setValue(int(self.store.setting('concurrency','3')))
        except ValueError:pass
        for spin,key,default in ((self.candidate_cap,'candidate_cap','90'),
                                 (self.review_cap,'review_cap','2'),
                                 (self.extra_match_passes,'extra_match_passes','1')):
            try:spin.setValue(int(self.store.setting(key,default)))
            except (ValueError,TypeError):pass
        self.memory_mode.setChecked(self.store.setting('ai_learning_memory_enabled','1')!='0')
        self.demo_mode.setChecked(self.store.setting('demo')=='1')
        self.load_model_key()
        path=self.store.setting('template')
        self.template_path.setText(path)
        if path:
            p=Path(path);self.output_path.setText(str(p.with_name(p.stem+'_AI回填'+p.suffix)))

    def on_save_settings(self):
        entered=self.key_edit.text().strip()
        if not entered and self._temporary_key and self.save_secret.isChecked():
            entered=self.session_key
        if not entered.isascii() or any(c.isspace() for c in entered):
            self.warn('API Key 格式不正确', '请检查密钥中是否包含空格或非 ASCII 字符。设置尚未保存。')
            return
        address=self.base_edit.text().strip()
        if entered and self.save_secret.isChecked():
            try:
                model_credentials.save(address,entered)
            except ValueError:
                self.warn('设置未保存','请检查 API 地址与密钥格式。')
                return
            except Exception:
                self.warn('设置未保存','凭据管理器写入或读回失败。可以取消勾选，仅在本次运行中使用。')
                return
        for key,val in {'base_url':self.base_edit.text(),'model':self.model_edit.text(),
                        'vision_model':self.vision_edit.text(),
                        'concurrency':self.concurrent.value(),'demo':int(self.demo_mode.isChecked()),
                        'candidate_cap':self.candidate_cap.value(),'review_cap':self.review_cap.value(),
                        'extra_match_passes':self.extra_match_passes.value(),
                        'ai_learning_memory_enabled':int(self.memory_mode.isChecked())}.items():
            self.store.save_setting(key,val)
        if entered:
            self.session_key=entered
            self._key_address=address
            self._temporary_key=not self.save_secret.isChecked()
            self.key_edit.clear()
            if self.save_secret.isChecked():
                self.key_edit.setPlaceholderText('已绑定，留空沿用，输入新密钥可替换')
                self.api_status.setText('已保存并读回 Windows 凭据，下次自动使用。')
            else:
                self.key_edit.setPlaceholderText('本次运行使用临时密钥')
                self.api_status.setText('临时密钥仅本次有效，已保存的凭据未更改。')
        self.set_status('AI 设置已保存')

    def launch_background(self,fn,args,callback,description='正在处理'):
        job=BackgroundCall(fn,*args,parent=self)
        self.background.append(job)
        job.done.connect(callback)
        job.fail.connect(lambda e:self.warn(description+'失败',e))
        job.finished.connect(lambda:self.background.remove(job) if job in self.background else None)
        job.start();self.set_status(description+'…')

    def on_test_api(self):
        cfg=self.config()
        if cfg.demo:
            self.info('测试结果','离线演示模式不调用 API。');return
        def test():return chat(cfg,[{'role':'user','content':'Reply OK and nothing else.'}],max_tokens=256,thinking_effort='low')
        self.launch_background(test,(),lambda res:self.info('AI 服务响应',str(res)[:400]),'连接测试')

    def refresh_everything(self):
        self.refresh_products();self.refresh_keyword_tree();self.refresh_keywords()
        self.refresh_jobs();self.refresh_reviews()
        products=self.store.products();drafts=self.store.drafts()
        self.stats['商品数量'].setText(str(len(parent_catalog(products))))
        self.stats['关键词数量'].setText(str(len(self.store.keywords())))
        self.stats['已生成文案'].setText(str(len(drafts)))
        self.stats['已审核通过'].setText(str(sum(bool(x['approved']) for x in drafts)))

    def refresh_products(self,*args):
        parents=parent_catalog(self.store.products(),self.product_query.text().strip())
        self.product_table.blockSignals(True)
        self.product_table.setRowCount(len(parents))
        visible=set()
        for i,p in enumerate(parents):
            visible.add(p['sku'])
            d=self.store.draft(p['sku'])
            title=d['title'] if d and d.get('title') else p['original_title']
            sku_item=checkable_sku_item(p['sku'],p['sku'] in self._checked_product_skus)
            sku_item.setToolTip(f"主体组：{len(p['sku_members'])} 条 SKU（含主体/变体）" +
                                ('\n父体记录未单独出现，按父 SKU 汇总显示' if not p['parent_exists'] else ''))
            self.product_table.setItem(i,0,sku_item)
            title_item=cell(title)
            title_item.setToolTip(('AI 大标题：' if d else '原表旧标题：')+title)
            self.product_table.setItem(i,1,title_item)
            self.product_table.setItem(i,2,cell(p['category'] or '未填写'))
            images=p.get('image_candidates') or p.get('images',[])
            # Cheap per-row item, no QLabel widgets or original-image decoding
            # during each search/filter refresh. Only visible rows fetch JPEG thumbs.
            image_url=str(images[0]) if images else ''
            photo=cell('加载中' if image_url else '无图片')
            photo.setData(Qt.ItemDataRole.UserRole,image_url)
            photo.setData(Qt.ItemDataRole.UserRole+1,images[:6])
            photo.setToolTip('\n'.join(str(x) for x in images[:4]))
            self.product_table.setItem(i,3,photo)
            source=cell(p['source']);source.setToolTip(p['source'])
            self.product_table.setItem(i,4,source)
        self.product_table.blockSignals(False)
        self.parent_count.setText(f'显示 {len(parents)} 个主体 · 勾选 {len(self._checked_product_skus)} 个')
        self._product_image_debounce.start()

    def show_product_thumbnail(self,item,content):
        # Content is already 240x180 thumbnail JPEG; never decode a full source
        # photo or create a QWidget for each table row.
        pix=QPixmap()
        if not pix.loadFromData(content):
            item.setText('图片无法显示');return
        item.setIcon(QIcon(pix));item.setText('')

    def _visible_product_rows(self):
        tbl=self.product_table
        if tbl.rowCount()==0:return []
        viewport=tbl.viewport()
        start=max(0,tbl.rowAt(0))
        end=tbl.rowAt(max(0,viewport.height()-1))
        if end<start:end=min(tbl.rowCount()-1,start+10)
        return range(start,min(tbl.rowCount(),end+2))

    def load_visible_product_images(self,*args):
        tbl=self.product_table
        visible=list(self._visible_product_rows());todo=[]
        requests=[]
        for row in visible:
            item=tbl.item(row,3)
            if item is None:continue
            url=item.data(Qt.ItemDataRole.UserRole) or ''
            if not url:continue
            if url in self._thumbnail_cache:
                if item.text()=='加载中':
                    if self._thumbnail_cache[url]:self.show_product_thumbnail(item,self._thumbnail_cache[url])
                    else:item.setText('图片加载失败')
                continue
            if url not in self._thumbnail_pending and len(todo)<4:
                self._thumbnail_pending.add(url);todo.append(url)
                requests.append((url,item.data(Qt.ItemDataRole.UserRole+1) or [url]))
        if not todo:return
        def fetch_batch(items):
            return [(url,*read_first_preview(candidates)) for url,candidates in items]
        def complete(results):
            for url,used,data,failures in results:
                self._thumbnail_pending.discard(url)
                self._thumbnail_cache[url]=data or None
            # Bounded UI cache: item icons for visible rows remain, inactive
            # thumbnails can be downloaded again on demand after eviction.
            if len(self._thumbnail_cache)>128:
                for url in list(self._thumbnail_cache)[:len(self._thumbnail_cache)-128]:
                    self._thumbnail_cache.pop(url,None)
            for row in self._visible_product_rows():
                item=tbl.item(row,3)
                if item is None:continue
                url=item.data(Qt.ItemDataRole.UserRole) or ''
                if url in self._thumbnail_cache:
                    if self._thumbnail_cache[url]:self.show_product_thumbnail(item,self._thumbnail_cache[url])
                    else:item.setText('图片加载失败')
            # Keep filling visible rows without launching dozens of downloads.
            if todo:self._product_image_debounce.start()
        self.launch_background(fetch_batch,(requests,),complete,'加载商品缩略图')

    def on_product_checkbox_changed(self,item):
        if item.column()!=0:return
        if item.checkState()==Qt.CheckState.Checked:self._checked_product_skus.add(item.text())
        else:self._checked_product_skus.discard(item.text())
        self.parent_count.setText(f'显示 {self.product_table.rowCount()} 个主体 · 勾选 {len(self._checked_product_skus)} 个')

    def select_all_products(self):
        """First click checks all visible groups; next click unchecks them."""
        rows=[self.product_table.item(i,0) for i in range(self.product_table.rowCount())]
        rows=[x for x in rows if x]
        if not rows:return
        to_check=not all(x.checkState()==Qt.CheckState.Checked for x in rows)
        for item in rows:item.setCheckState(Qt.CheckState.Checked if to_check else Qt.CheckState.Unchecked)
        self.set_status(f'{"已全选" if to_check else "已取消勾选"} · 当前勾选 {len(self._checked_product_skus)} 个主体')

    def selected_product_skus(self):
        # Checkboxes win over the active/highlighted row. If none are checked,
        # retain the historical click-to-select workflow for editing/generation.
        checked=[self.product_table.item(i,0).text() for i in range(self.product_table.rowCount())
                 if self.product_table.item(i,0) and self.product_table.item(i,0).checkState()==Qt.CheckState.Checked]
        if checked:return list(dict.fromkeys(checked))
        return list(dict.fromkeys(self.product_table.item(i.row(),0).text()
                   for i in self.product_table.selectionModel().selectedRows()
                   if self.product_table.item(i.row(),0)))

    def on_edit_product(self):
        skus=self.selected_product_skus()
        if len(skus)!=1:self.warn('提示','请先选中一个商品 SKU');return
        existing=self.store.product(skus[0])
        if not existing:
            self.warn('主体未单独入库','当前主体只有子 SKU 引用，原表中没有独立的父体行。\n请重新导入包含父体行的商品 Excel/CSV 表。')
            return
        dialog=ProductEditor(existing,self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        self.guard(lambda:self.store.update_product_details(skus[0],dialog.payload))
        self.refresh_everything()

    def on_import_products(self):
        paths,_=QFileDialog.getOpenFileNames(self,'选择标题表 / 商品表','','商品文件 (*.xls *.xlsx *.xlsm *.csv *.tsv)')
        if not paths:return
        def do():
            added=0;warnings=[]
            for path in paths:
                prods,alerts=import_products(path)
                self.store.upsert_products(prods)
                added+=len(prods);warnings+=alerts
                if Path(path).suffix.lower() in ('.xlsx','.xlsm') and not any(p.get('attributes',{}).get('title_sheet_import') for p in prods):
                    self.store.save_setting('template',path)
            return added,warnings
        def finished(result):
            cnt,warnings=result;self.refresh_everything()
            path=self.store.setting('template');self.template_path.setText(path)
            if path:
                p=Path(path);self.output_path.setText(str(p.with_name(p.stem+'_AI回填'+p.suffix)))
            self.info('导入完成',f'共读取 {cnt} 条商品记录。'+('\n'+'\n'.join(warnings[:8]) if warnings else ''))
        self.launch_background(do,(),finished,'导入商品')

    def on_image_sheet_prompt(self):
        box=QMessageBox(self)
        box.setWindowTitle('批量关联商品主图')
        box.setIcon(QMessageBox.Icon.Information)
        box.setText('使用 Excel 表格按 SKU 更新商品主图')
        box.setInformativeText('A 列填写已经导入的商品 SKU，B 列填写 HTTPS 图片链接。\n'
                               '支持 .xlsx/.csv/.tsv；未在表格中的商品不变，错误行不会部分更新。')
        save_button=box.addButton('保存示例表格',QMessageBox.ButtonRole.ActionRole)
        upload_button=box.addButton('选择表格并更新',QMessageBox.ButtonRole.AcceptRole)
        box.addButton('取消',QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton()==save_button:
            template=Path(__file__).resolve().parent.parent/'assets'/'SKU主图链接批量更新_示例模板.xlsx'
            if not template.exists():
                self.warn('模板缺失','程序未找到随包附带的图片更新模板');return
            filename,_=QFileDialog.getSaveFileName(self,'保存 SKU 图片更新模板',template.name,'Excel (*.xlsx)')
            if filename:
                shutil.copy2(template,filename)
                self.info('模板已保存','请编辑第一个工作表的 A 列 SKU、B 列图片链接，然后选择表格上传。')
        elif box.clickedButton()==upload_button:
            path,_=QFileDialog.getOpenFileName(self,'选择 SKU 主图更新表格','','图片更新表 (*.xlsx *.csv *.tsv)')
            if not path:return
            try:
                mappings,errors=validate_image_updates(self.store,path)
                if errors:raise ValueError('\n'.join(errors[:20]))
                confirmation=QMessageBox.question(self,'确认批量更新主图',
                    f'即将按表格更新 {len(mappings)} 个现有 SKU 的主图。\n'
                    '原图片链接将被替换；已审核标题如果依赖旧图，将撤销人工确认。\n确认更新？')
                if confirmation!=QMessageBox.StandardButton.Yes:return
                count=import_image_updates(self.store,path)
                self._thumbnail_cache.clear();self.refresh_everything()
                self.info('主图更新完成',f'成功更新 {count} 个 SKU 的主图。未填写的商品保持不变。')
            except Exception as exc:
                self.warn('图片表格未导入',str(exc))

    def on_delete_products(self):
        # Destructive bulk action intentionally requires checkboxes. An
        # accidentally highlighted/active row is NOT a delete selection.
        skus=[self.product_table.item(i,0).text() for i in range(self.product_table.rowCount())
              if self.product_table.item(i,0) and
              self.product_table.item(i,0).checkState()==Qt.CheckState.Checked]
        skus=list(dict.fromkeys(skus))
        if not skus:
            self.warn('没有选中商品','请在商品管理列表的 SKU 前勾选主体，再点击「批量删除」。')
            return
        groups=family_groups(self.store.products())
        victims=list(dict.fromkeys(member['sku'] for sku in skus for member in groups.get(sku,[])))
        ans=QMessageBox.question(self,'确认删除主体组',
            f'你选择了 {len(skus)} 个主体组，共包含 {len(victims)} 条主体/子体 SKU。\n'
            '删除将同时删除其数据库记录及对应文案（不修改原始 Excel 文件）。是否继续？')
        if ans!=QMessageBox.StandardButton.Yes:return
        self.store.delete_products(victims)
        self._checked_product_skus.difference_update(skus)
        self._checked_review_skus.difference_update(skus)
        self.refresh_everything()
        self.set_status(f'已删除 {len(skus)} 个主体组（含 {len(victims)} 个SKU）；原始Excel及词库未改动')

    def library_tree_selection(self):
        items=self.keyword_tree.selectedItems()
        if not items:return ('all','','',0)
        value=items[0].data(0,Qt.ItemDataRole.UserRole)
        return tuple(value) if isinstance(value,(tuple,list)) and len(value)==4 else ('all','','',0)

    def keyword_tree_filter(self):
        # Legacy manual keyword classification still works, but no longer
        # controls the ownership or the tree position of an uploaded workbook.
        typ,big,minor,lib_id=self.library_tree_selection()
        for lib in self.store.libraries():
            if (typ=='library' and lib['id']==lib_id) or (typ=='minor' and
                lib['clothing_major']==big and lib['clothing_minor']==minor):
                return lib['writing_category'],'',''
        return '','',''

    def on_reset_keyword_tree(self):
        self.keyword_tree.clearSelection()
        self.refresh_keywords()

    def refresh_keyword_tree(self):
        previous=self.library_tree_selection()
        old_items=self.keyword_tree.selectedItems()
        previous_role=(old_items[0].data(0,int(Qt.ItemDataRole.UserRole)+1)
                       if old_items and previous[0]=='role' else None)
        self.keyword_tree.blockSignals(True)
        self.keyword_tree.clear()
        top=QTreeWidgetItem(self.keyword_tree,['全部上传词库'])
        top.setData(0,Qt.ItemDataRole.UserRole,('all','','',0))
        choices={('all','','',0):top};majors={};minors={};role_choices={}
        for lib in self.store.libraries():
            big,small=lib['clothing_major'],lib['clothing_minor']
            if big not in majors:
                node=QTreeWidgetItem(self.keyword_tree,[big])
                node.setData(0,Qt.ItemDataRole.UserRole,('major',big,'',0))
                choices[('major',big,'',0)]=node;majors[big]=node
            if (big,small) not in minors:
                node=QTreeWidgetItem(majors[big],[small])
                node.setData(0,Qt.ItemDataRole.UserRole,('minor',big,small,0))
                choices[('minor',big,small,0)]=node;minors[(big,small)]=node
            node=QTreeWidgetItem(minors[(big,small)],
                                 [f"{lib['file_name']} ({lib['word_count']})"])
            key=('library',big,small,int(lib['id']))
            node.setData(0,Qt.ItemDataRole.UserRole,key)
            node.setToolTip(0,'每个上传文件独立保存；下级词类是文件内部子集，不是新的词库')
            choices[key]=node
            # Fourth level: a filtered view INSIDE one source workbook.
            # This never creates another library record or duplicates Excel words.
            roles={}
            for word in self.store.keywords_from_libraries([int(lib['id'])]):
                role=word.get('major') if word.get('major') in ('core','attribute','longtail') else 'other'
                roles[role]=roles.get(role,0)+1
            for role,label in [('core','核心词'),('attribute','属性词'),('longtail','长尾词'),('other','其他／热搜词')]:
                count=roles.get(role,0)
                if not count:continue
                child=QTreeWidgetItem(node,[f'{label}（{count}）'])
                subkey=('role',big,small,int(lib['id']))
                child.setData(0,Qt.ItemDataRole.UserRole,subkey)
                child.setData(0,int(Qt.ItemDataRole.UserRole)+1,role)
                role_choices[(big,small,int(lib['id']),role)]=child
                child.setToolTip(0,f'{lib["file_name"]} 内的{label}；点击只过滤右侧词语，仍属同一Excel源词库')
        top.setExpanded(True)
        for node in majors.values():node.setExpanded(True)
        for node in minors.values():node.setExpanded(True)
        selected=(role_choices.get((previous[1],previous[2],previous[3],previous_role))
                  if previous[0]=='role' else choices.get(previous))
        if selected:self.keyword_tree.setCurrentItem(selected)
        self.keyword_tree.blockSignals(False)

    def refresh_keywords(self,*args):
        typ,big,small,lib_id=self.library_tree_selection()
        if typ in ('library','role'):ids=[lib_id]
        elif typ=='minor':ids=self.store.library_ids_for_branch(big,small)
        elif typ=='major':ids=self.store.library_ids_for_branch(big)
        else:ids=self.store.library_ids_for_branch()
        query=self.keyword_query.text().strip()
        kws=self.store.keywords_from_libraries(ids,search=query) if ids else []
        if typ=='role':
            selected=self.keyword_tree.selectedItems()
            role=selected[0].data(0,int(Qt.ItemDataRole.UserRole)+1) if selected else None
            if role:kws=[k for k in kws if k.get('major')==role or (role=='other' and k.get('major') not in ('core','attribute','longtail'))]
        # Support old manually entered keywords that had no workbook provenance.
        if typ=='all' and not ids:kws=self.store.keywords(search=query)
        self.keyword_table.setRowCount(len(kws))
        for i,k in enumerate(kws):
            libraries='；'.join(k.get('library_names') or [k.get('product_category','未绑定')])
            values=[k['phrase'],libraries,MAJOR_LABELS.get(k['major'],'其他'),
                    k['subcategory'],'；'.join(k['sources'])]
            for j,value in enumerate(values):
                entry=cell(value)
                if j==0:entry.setData(Qt.ItemDataRole.UserRole,k['id'])
                if j in (1,4):entry.setToolTip(value)
                self.keyword_table.setItem(i,j,entry)
        self.keyword_count.setText(f'显示 {len(kws)} 条｜源词库 {len(ids)} 份')

    def on_de_suggestions(self):
        from .de_suggestions import import_records
        path, _ = QFileDialog.getOpenFileName(self, '导入已查验的 Amazon.de 下拉记录', '', 'JSON (*.json)')
        if not path:
            return
        try:
            total = import_records(self.store, json.loads(Path(path).read_text('utf-8-sig')))
        except (OSError, ValueError) as exc:
            self.warn('导入失败', str(exc))
            return
        self.info('已保存下拉记录', f'本机共有 {total} 条记录。德国男鞋每条长尾均须匹配本批上传词表和下拉记录。')

    def on_move_library(self):
        typ,big,small,lib_id=self.library_tree_selection()
        if typ not in ('library','role'):
            self.warn('请先选择上传词库','请在左侧展开到某个Excel词库文件，再调整它的大类和子类。')
            return
        options=['上衣','卫衣','外套','裤子','家居服','连衣裙','其他','未分类']
        index=options.index(big) if big in options else 0
        next_big,ok=QInputDialog.getItem(self,'服装大类','选择大类：',options,index,True)
        if not ok:return
        next_small,ok=QInputDialog.getText(self,'商品子类','输入商品子类，例如 保暖裤／牛仔裤：',text=small)
        if not ok:return
        try:self.store.update_library_group(lib_id,next_big,next_small)
        except ValueError as exc:self.warn('分类修改失败',str(exc));return
        self.refresh_keyword_tree();self.refresh_keywords()
        self.set_status(f'已移动词库到 {next_big} → {next_small}；Excel原词和来源未改变')

    def on_assign_keyword_group(self):
        typ,big,small,lib_id=self.library_tree_selection()
        if typ not in ('library','role'):
            self.warn('请先选中具体词库','调整词类时请先在左侧点击一份Excel源词库，防止错误修改其他上传文件的相同词。')
            return
        ids=[self.keyword_table.item(r.row(),0).data(Qt.ItemDataRole.UserRole)
             for r in self.keyword_table.selectionModel().selectedRows()
             if self.keyword_table.item(r.row(),0)]
        if not ids:self.warn('提示','请先选择需要调整词类的关键词（支持多选）');return
        labels=list(MAJOR_LABELS.values())
        label,ok=QInputDialog.getItem(self,'选择词类','本源词库内的词类：',labels,0,False)
        if not ok:return
        major=next(key for key,value in MAJOR_LABELS.items() if value==label)
        minor,ok=QInputDialog.getText(self,'关键词用途','输入子类/用途：',
                                    text={'core':'核心商品词','attribute':'属性词',
                                          'longtail':'长尾词','other':'热搜参考词'}[major])
        if not ok:return
        try:count=self.store.update_library_keyword_roles(lib_id,ids,major,minor)
        except ValueError as exc:self.warn('词类更新失败',str(exc));return
        self.refresh_keyword_tree();self.refresh_keywords()
        self.set_status(f'仅在当前源词库中修改了 {count} 条关键词的类别；其他词库中同词不受影响')

    def on_review_index(self):
        from .keyword_review import IndexDialog
        typ,big,small,lib_id=self.library_tree_selection()
        ids=([lib_id] if typ in ('library','role') else self.store.library_ids_for_branch(big,small))
        if not ids:
            self.info('词库识别','请先导入英文词库。')
            return
        IndexDialog(self,ids).exec()

    def on_import_keywords(self):
        paths,_=QFileDialog.getOpenFileNames(self,'选择需要保存的源词库文件','','关键词 (*.xlsx *.xlsm *.xls *.csv *.tsv *.txt)')
        if not paths:return
        def do():
            from .keyword_index import indexed_rows,semantic_summary
            totals=[]
            for path in paths:
                rows,aux=read_upload(path)
                if aux:
                    self.store.add_auxiliary_references(parse_aux_refs(path))
                result=self.store.import_keyword_library(path,rows)
                result.update(semantic_summary(indexed_rows(self.store,[result['library_id']])))
                totals.append(result)
            return totals
        def done(result):
            self.refresh_everything()
            lines=[f"{x['file_name']} · 去重 {x['phrases']} 条，大词 {x['heads']} 个，属性 {x['attributes']} 个，长尾 {x['longtails']} 条，场景 {x['scenes']} 个，禁用 {x['blocked']} 条，疑似非服装 {x['unrelated']} 条，待确认 {x['pending']} 个，本地建议 {x['hints']} 个"
                   for x in result]
            self.info('源词库导入完成','\n'.join(lines)+
                '\n点击「词库识别与校正」查看词根与原词。分类不代表商品适用性，导入未调用 AI。')
        self.launch_background(do,(),done,'导入词库并识别关键词')

    def on_show_matches(self):
        skus=self.selected_product_skus()
        if not skus:
            self.warn('提示','请先在商品管理页选择一个 SKU，再返回关键词页点击查看');return
        p=self.store.product(skus[0])
        if not p:
            members=family_groups(self.store.products()).get(skus[0],[])
            p=common_facts(members,skus[0]) if members else None
        if not p:self.warn('错误','未找到主体记录');return
        typ,big,small,lib_id=self.library_tree_selection()
        if typ in ('library','role'):library_ids=[lib_id]
        elif typ=='minor':library_ids=self.store.library_ids_for_branch(big,small)
        elif typ=='major':library_ids=self.store.library_ids_for_branch(big)
        else:library_ids=self.store.library_ids_for_branch()
        library_rows=self.store.keywords_from_libraries(library_ids) if library_ids else []
        match=rank_keywords(p,library_rows)[:30]
        text='\n'.join(f'{i+1}. {k["phrase"]} · 相关性 {k["relevance"]} · 来源 {", ".join(k["sources"])}' for i,k in enumerate(match))
        self.info('关键词匹配：'+p['sku'],text or '没有匹配的关键词，请补充商品属性或关键词库')

    def on_clear_keywords(self):
        if QMessageBox.question(self,'确认清空','确定删除所有关键词、识别索引和本地分类记录吗？已生成的关键词分配记录不会删除。')!=QMessageBox.StandardButton.Yes:return
        self.store.clear_keywords();self.refresh_everything()

    def refresh_jobs(self):
        jobs=self.store.tasks();self.job_table.setRowCount(len(jobs))
        self.dashboard_tasks.setRowCount(min(len(jobs),10))
        for i,j in enumerate(jobs):
            status = j['status']
            if j.get('pending_terms'):
                status = ('待复核' if status == '已完成' else status) + f" · 待核词 {j['pending_terms']}"
            data=[j['id'],j['label'],status,j['total'],j['done'],j['failed'],j['created_at']]
            for col,value in enumerate(data):self.job_table.setItem(i,col,cell(value))
            if i<10:
                short=[j['id'],status,j['total'],j['done'],j['failed'],j['created_at']]
                for col,value in enumerate(short):self.dashboard_tasks.setItem(i,col,cell(value))

    def configure_bank(self):
        if (self.worker and self.worker.isRunning()) or any(x.isRunning() for x in self.background):
            self.warn('任务运行中','请等待当前任务结束后再更改词库连接')
            return
        wordbank_ui.configure(self)

    def choose_batch_categories(self, allow_system=True, *, experiment=False, uk_upper=False):
        """Choose ONE writing policy but MULTIPLE source Excel libraries."""
        libraries=self.store.libraries()
        libraries=[x for x in libraries if x.get('word_count',0)>0]
        if not libraries:
            self.warn('没有可用词库','请先在关键词库中导入Excel源词库。')
            return None
        dialog=QDialog(self);dialog.setWindowTitle('选择标题商品类目及来源词库（可多选）')
        dialog.resize(635,580)
        layout=QVBoxLayout(dialog)
        note=QLabel('先选择本批商品标题所属类目，再勾选一份或多份上传的Excel词库。\n多份词库合并为候选池，系统会按所选类目与真实图片证据逐词筛选；不会自动复制成多个词库。')
        note.setWordWrap(True);layout.addWidget(note)
        group=QHBoxLayout();group.addWidget(QLabel('本批商品的标题类目：'))
        target=QComboBox()
        target_categories=sorted({x['writing_category'] for x in libraries if x.get('writing_category') and x['writing_category']!='未分类·待整理'})
        if uk_upper and any(c.startswith(('UK女士上衣','UK女士外套','UK女士卫衣','上衣·')) for c in target_categories):
            target_categories.extend(c for c in ('UK女士上衣','UK女士外套') if c not in target_categories)
        for category in target_categories:target.addItem(category,category)
        group.addWidget(target,1);layout.addLayout(group)
        layout.addWidget(QLabel('勾选参加匹配的源词库（支持多选）：'))
        items=QTreeWidget();items.setHeaderLabels(['服装大类 / 子类 / 上传的Excel源词库'])
        parents={};children={};all_leaf=[]
        for lib in libraries:
            big,small=lib['clothing_major'],lib['clothing_minor']
            if big not in parents:
                parents[big]=QTreeWidgetItem(items,[big])
            if (big,small) not in children:
                children[(big,small)]=QTreeWidgetItem(parents[big],[small])
            leaf=QTreeWidgetItem(children[(big,small)],[f"{lib['file_name']}（{lib['word_count']}词）"])
            leaf.setFlags(leaf.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            leaf.setCheckState(0,Qt.CheckState.Unchecked)
            leaf.setData(0,Qt.ItemDataRole.UserRole,int(lib['id']))
            all_leaf.append((leaf,lib))
        for item in parents.values():item.setExpanded(True)
        for item in children.values():item.setExpanded(True)
        layout.addWidget(items,1)
        layout.addWidget(QLabel('商品站点（类目已指定国家时自动锁定）：'))
        fallback=QComboBox();fallback.addItem('英国英语 (en_GB)','en_GB')
        fallback.addItem('德语 (de_DE)','de_DE');fallback.addItem('美国英语 (en_US)','en_US')
        fallback.addItem('法语 (fr_FR)','fr_FR')
        fallback.addItem('意大利语 (it_IT)','it_IT')
        layout.addWidget(fallback)
        def suggest_check(*args):
            category=target.currentData()
            if not category:return
            locale = category_locale(category, '')
            if locale:
                fallback.setCurrentIndex(fallback.findData(locale))
            fallback.setEnabled(not locale)
            # Only preselect books matching the chosen product category.
            # The user may freely check other source books as additional pools.
            for leaf,lib in all_leaf:
                source = lib.get('writing_category') or ''
                matches = source == category or (category == 'UK女士上衣' and
                                                  (source == 'UK女士卫衣' or source.startswith('上衣·')))
                leaf.setCheckState(0,Qt.CheckState.Checked if matches else Qt.CheckState.Unchecked)
        target.currentIndexChanged.connect(suggest_check)
        suggest_check()

        from .xiyou_catalog import bank_category, seeds_for
        sys_chk=QCheckBox('额外加入西柚洞察词库 · 同等相关性下优先使用')
        sys_status=QLabel()
        sys_status.setWordWrap(True)
        if allow_system:
            layout.addWidget(sys_chk)
            layout.addWidget(sys_status)
            layout.addWidget(button('西柚与局域网设置', self.configure_bank))

        def refresh_sys(*_):
            sys_chk.setChecked(False)
            sys_chk.setText('额外加入西柚洞察词库 · 同等相关性下优先使用')
            try:
                key = bank_category(target.currentData(), fallback.currentData())
                sys_chk.setEnabled(allow_system)
                failure = '失败时停止实验。' if experiment else '失败时提示并仅使用上传词库。'
                sys_status.setText(f'西柚分库：{key[:2]} → {key[2:]}。确认生成后先查库，空库或满 30 天时'
                                   f'自动查询 {len(seeds_for(key))} 页，消耗主机额度。{failure}')
                if key == 'DE男士运动鞋' and uk_upper and not experiment:
                    sys_chk.setText('西柚补词 · 核验通过的表外原词可直接用于本批标题')
                    sys_status.setText('默认仅用勾选的上传词表。自动查德国站网页下拉。每款先看最多 3 张图，鞋型存疑时最多另看同一变体的 3 张新图，一脚蹬与系带冲突时可复核原图一次，低帮套脚鞋还可独立复核一次运动鞋外形。识图、复核和选稿会消耗模型额度。'
                                       '主长尾至少四词。三词副长尾可凭更强搜索记录参与选稿，也可在缺词时补位。勾选后按商品卖点查询西柚。本机或主机每批最多查 10 个表内 ASIN 资料、3 页同类竞品、16 页自然流量词、6 页关联词及 50 条原词的'
                                       ' 52 周数据，消耗西柚额度。局域网客户端只读已有数据。')
            except ValueError as exc:
                sys_chk.setEnabled(False)
                sys_status.setText(str(exc))

        target.currentIndexChanged.connect(refresh_sys)
        fallback.currentIndexChanged.connect(refresh_sys)
        refresh_sys()
        hint=QLabel('例如：裤子 → 保暖裤下的11.3词表和8.14词表可同时勾选。标题仍按“保暖裤”生成；Leggings/Tights等只作为候选词，须根据图片确认款式。')
        hint.setWordWrap(True);hint.setObjectName('muted');layout.addWidget(hint)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        def accept():
            if not target.currentData():
                self.warn('请选择类目','没有可用的标题商品类目');return
            if not any(leaf.checkState(0)==Qt.CheckState.Checked for leaf,_ in all_leaf):
                self.warn('请选择源词库','至少勾选一份上传的Excel词库');return
            dialog.accept()
        buttons.accepted.connect(accept);buttons.rejected.connect(dialog.reject)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return None
        chosen=[lib['id'] for leaf,lib in all_leaf if leaf.checkState(0)==Qt.CheckState.Checked]
        use_xiyou=bool(sys_chk.isChecked())
        return [target.currentData()],fallback.currentData(),chosen,use_xiyou

    def _kimi_config_from_settings(self):
        from .kimi_hosted_v138 import Config
        s=self.store
        fields=['agent_id','environment_id','memory_id','memory_name','probe','rule_path']
        kw={k:s.setting('kimi138_'+k,'') for k in fields}
        kw['api_key']=s.setting('kimi138_api_key','') or self.kimi_key138
        return Config(**kw)

    def choose_mode_backend(self):
        """Pick copy mode and AI backend before starting a batch. Returns (mode, backend) or None."""
        dialog=QDialog(self);dialog.setWindowTitle('选择生成模式与 AI 后端')
        layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel('生成模式：'))
        mode_box=QComboBox()
        mode_box.addItem('长标题合同（180–195 字符，正式上架标题）','long')
        mode_box.addItem('短标题 65–75 · 亮点 v150 目标 110–120，上限 125 / Kimi 120–125','short_pair')
        layout.addWidget(mode_box)
        layout.addWidget(QLabel('AI 后端：'))
        backend_box=QComboBox()
        backend_box.addItem('DeepSeek 兼容直连（英国女士裤装、上衣和外套短标题仅调用识图）','deepseek')
        backend_box.addItem('Kimi 托管智能体（云端会话，保留可选）','kimi')
        layout.addWidget(backend_box)
        note=QLabel('英国女士裤装、上衣和外套短标题选 DeepSeek 时，同一 SKU 最多发送 3 张图及品名、类目。词库、标题和亮点在本机处理，识图结果可复用。Kimi 使用 v142。')
        note.setWordWrap(True);note.setObjectName('muted');layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return None
        return mode_box.currentData(),backend_box.currentData()

    def start_task(self,skus,label,force=False):
        if getattr(self,'exp_running',False):self.warn('实验运行中','请先完成AI实验，再启动正式任务。');return
        if self.worker and self.worker.isRunning():
            self.warn('任务运行中','请先完成当前任务，再启动下一批');return
        if not skus:self.warn('提示','没有可生成的 SKU');return
        skus=representative_skus(self.store.products(),skus)
        cfg=self.config()
        if cfg.demo:
            self.warn('严格生成模式','当前 v0.3 需要真实模型 API；演示数据不应冒充符合规范的商品文案。');return
        mode_backend=self.choose_mode_backend()
        if mode_backend is None:return
        mode,backend=mode_backend
        if backend=='deepseek' and (not cfg.api_key or not cfg.model):
            self.warn('AI 服务未配置','请先在「AI 模型设置」填写 API Key 和模型 ID。');return
        if backend == 'deepseek' and not cfg.api_key.isascii():
            self.warn('API Key 格式不正确', '密钥含非 ASCII 字符，请在「AI 模型设置」中重新填写。')
            return
        if not self.store.keywords():
            self.warn('关键词库为空','请先导入关键词，否则无法分配精准长尾词');return
        scope=self.choose_batch_categories(uk_upper=mode=='short_pair' and backend=='deepseek')
        if scope is None:return
        selected_categories,default_locale,selected_library_ids,use_xiyou_system=scope
        all_rows=self.store.keywords_from_libraries(selected_library_ids,selected_categories[0])
        if not all_rows:
            self.warn('词库为空','所选源词库没有可用词，请重新选择');return
        groups=family_groups(self.store.products())
        for sku in skus:
            members=groups.get(sku,[])
            if not members:continue
            try:
                # The worker checks combined supply after the optional remote lookup.
                scope_product(common_facts(members,sku),all_rows,selected_categories,default_locale,
                              require_pair=not use_xiyou_system and (mode!='short_pair' or backend=='kimi'))
            except ValueError as exc:
                self.warn('品类选择需要调整',str(exc));return
        kimi_cfg=None
        if backend=='kimi':
            try:
                kimi_cfg=self._kimi_config_from_settings();kimi_cfg.validate()
            except Exception as exc:
                self.warn('Kimi 配置不完整',str(exc));return
        label=label+' | '+', '.join(selected_categories)+' | '+str(len(selected_library_ids))+'份源词库'+(' | 含西柚系统词库' if use_xiyou_system else '')
        repo = None
        read_board = (selected_categories == ['DE男士运动鞋'] and mode == 'short_pair'
                      and backend == 'deepseek')
        if use_xiyou_system or read_board:
            try:
                repo = self.bank_settings.start()
            except (OSError, ValueError) as exc:
                if use_xiyou_system:
                    self.warn('请检查西柚与局域网设置', str(exc))
                    return
                self.warn('无法读取 ABA 周榜', '本批仅使用已上传的词库和已核实的下拉原词。')
        task_id=self.store.create_task(skus,label)
        self.worker=GenerateWorker(self.store,task_id,skus,cfg,force,parent=self,
                                   selected_categories=selected_categories,fallback_locale=default_locale,
                                   selected_library_ids=selected_library_ids,
                                   mode=mode,backend=backend,kimi_cfg=kimi_cfg,
                                   use_xiyou_system=use_xiyou_system,word_repo=repo)
        self.worker.bank_warning.connect(self.on_bank_warning)
        self.worker.log.connect(self.job_log.appendPlainText)
        self.worker.progress.connect(self.on_progress)
        self.worker.ended.connect(self.on_task_finished)
        self.progress.setValue(0);self.progress.setMaximum(len(skus));self.worker.start()
        self.tabs.setCurrentIndex(3);self.refresh_jobs();self.set_status('开始批量生成任务 #'+str(task_id))

    def on_export_test_log(self):
        rows=self.job_table.selectionModel().selectedRows()
        if rows:
            task_id=int(self.job_table.item(rows[0].row(),0).text())
        elif self.worker is not None:
            task_id=self.worker.task_id
        else:
            self.warn('请选择任务','在任务表中选中需要导出日志的任务');return
        if not read_test_records(task_id):
            self.warn('暂无结构化日志','这条任务还没有 v0.8.0 测试记录。旧版历史任务需要在新版中重新运行后才能导出详细日志。')
            return
        default=f'JSZX_测试日志_任务{task_id}.zip'
        path,_=QFileDialog.getSaveFileName(self,'导出可发送的测试日志 ZIP',
                                            str(Path.home()/'Desktop'/default),'ZIP 文件 (*.zip)')
        if not path:return
        if not path.lower().endswith('.zip'):path+='.zip'
        try:
            exported=export_test_log(task_id,path)
        except Exception as exc:
            self.warn('测试日志导出失败',str(exc));return
        self.info('日志已导出',f'日志保存至：{exported}\\n请检查内容后直接上传 ZIP；里面不包含 API Key 或图片。')

    def on_start_all(self):
        self.start_task([p['sku'] for p in self.store.products()],'全部商品批量生成')

    def on_start_selected(self):
        skus=self.selected_product_skus()
        self.start_task(skus,'选中商品批量生成')

    def on_progress(self,done,total,failed,msg):
        self.progress.setMaximum(total);self.progress.setValue(done)
        self.job_log.appendPlainText(f'[{done}/{total}] {msg}')
        self.refresh_jobs();self.set_status(f'生成进度 {done}/{total}，失败 {failed}')

    def on_bank_warning(self, message):
        self.warn('西柚词库未加入', message)

    def on_task_finished(self,id_,state):
        self.job_log.appendPlainText(f'任务 #{id_}：{state}')
        self.refresh_everything();self.set_status(f'任务 #{id_} {state}')

    def on_pause(self):
        if self.worker and self.worker.isRunning():self.worker.pause();self.refresh_jobs();self.job_log.appendPlainText('任务暂停请求已发出')

    def on_resume(self):
        if self.worker and self.worker.isRunning():self.worker.resume();self.refresh_jobs();self.job_log.appendPlainText('任务继续执行')

    def on_retry(self):
        rows=self.job_table.selectionModel().selectedRows()
        if not rows:self.warn('提示','请先选中一条历史任务');return
        task_id=int(self.job_table.item(rows[0].row(),0).text())
        failed=self.store.failed_skus(task_id)
        if not failed:self.info('提示','这条任务没有失败 SKU');return
        self.start_task(failed,f'失败重试（来源任务 #{task_id}）',force=True)

    def on_resume_historical(self):
        rows=self.job_table.selectionModel().selectedRows()
        if not rows:self.warn('提示','请先选中历史任务');return
        idx=rows[0].row()
        task_id=int(self.job_table.item(idx,0).text())
        state=self.job_table.item(idx,2).text()
        if state not in ('中断','已停止','异常终止'):
            self.warn('提示','仅支持恢复中断、停止或异常终止的任务');return
        skus=self.store.unfinished_skus(task_id)
        if not skus:self.info('提示','没有未完成的 SKU，请使用失败重试');return
        self.start_task(skus,f'恢复中断任务 #{task_id}',force=False)

    def set_unapproved(self,value):self.unapproved_only=value;self.refresh_reviews()

    def refresh_reviews(self):
        drafts=self.store.drafts()
        drafts.sort(key=lambda x:x.get('updated_at',''),reverse=True)
        if self.unapproved_only:drafts=[x for x in drafts if not x['approved']]
        self.review_table.blockSignals(True)
        self.review_table.setRowCount(len(drafts))
        for i,d in enumerate(drafts):
            errors=sum(x.startswith('错误：') for x in d['issues'])
            version=(d.get('assigned') or {}).get('writer_rule_version')
            status=('成功（人工确认）' if manual_override_valid(d) else
                    '已确认' if d['approved'] else
                    '生成未达标·需复核' if errors else
                    '待审核' if pair_contract.is_pair(d.get('assigned')) or version in (WRITER_VERSION,*PYJAMAS_VERSIONS,OUTERWEAR_VERSION) else '旧版草稿·可人工复核')
            data=d.get('assigned') or {}
            if data.get('reference_only'):
                status='待核词·仅参考'
            elif data.get('composition_tier')=='facts' and not errors and not d['approved']:
                status='商品事实稿·待审'
            elif (data.get('composition_tier') != 'facts' and pair_contract.is_pair(data) and data.get('selected_keyword_category')=='DE男士运动鞋'
                    and len(data.get('search_queries') or [])!=(1 if data.get('composition_tier')=='sample' else 2)):
                status='长尾依据不全·需重生成'
                errors=max(1,errors)
            elif data.get('composition_tier') in ('support','sample') and not errors and not d['approved']:
                status='互补双长尾·待审' if data['composition_tier']=='support' else '范本单长尾·待审'
            vals=[d['sku'],status,errors,str(d.get('updated_at',''))[:16].replace('T',' ')]
            for j,v in enumerate(vals):
                self.review_table.setItem(i,j,checkable_sku_item(v,v in self._checked_review_skus) if j==0 else cell(v))
            remove=button('删除文案',lambda checked=False,sku=d['sku']:self.delete_review_draft(sku))
            remove.setToolTip('只删除此 SKU 的生成文案，不删除商品、关键词或任务历史')
            self.review_table.setCellWidget(i,4,remove)
            self.review_table.setRowHeight(i,38)
        self.review_table.blockSignals(False)
        for col in (0,1,2,3):self.review_table.resizeColumnToContents(col)

    def on_review_checkbox_changed(self,item):
        if item.column()!=0:return
        if item.checkState()==Qt.CheckState.Checked:self._checked_review_skus.add(item.text())
        else:self._checked_review_skus.discard(item.text())

    def toggle_review_checks(self):
        """Toggle all *visible* drafts, respecting the pending-only filter."""
        rows=[self.review_table.item(i,0) for i in range(self.review_table.rowCount())]
        rows=[x for x in rows if x]
        if not rows:return
        to_check=not all(x.checkState()==Qt.CheckState.Checked for x in rows)
        for item in rows:item.setCheckState(Qt.CheckState.Checked if to_check else Qt.CheckState.Unchecked)
        self.set_status(f'{"已全选" if to_check else "已取消勾选"} · 勾选 {len(self._checked_review_skus)} 条文案')

    def on_bulk_delete_reviews(self):
        """Delete only checked drafts from the review list, never products."""
        skus=[self.review_table.item(i,0).text() for i in range(self.review_table.rowCount())
              if self.review_table.item(i,0) and
              self.review_table.item(i,0).checkState()==Qt.CheckState.Checked]
        skus=list(dict.fromkeys(skus))
        if not skus:
            self.warn('未勾选文案','请先在文案审核左侧勾选文案，或点击「全选」。')
            return
        answer=QMessageBox.question(self,'批量删除确认',
            f'确定删除已勾选的 {len(skus)} 条主体文案吗？\n\n'
            '仅删除生成的标题及审核记录，不删除商品、图片、词库和历史任务。\n'
            '删除后需要重新生成，才能恢复这些文案。')
        if answer!=QMessageBox.StandardButton.Yes:return
        count=self.store.delete_drafts(skus)
        self._checked_review_skus.difference_update(skus)
        if self.current_sku in skus:self.clear_review_display()
        self.refresh_everything()
        self.set_status(f'批量删除 {count} 条文案；商品及词库均已保留')

    def clear_review_display(self):
        self.current_sku=None
        self.review_sku.setText('选择左侧主体商品，核对 AI 生成的大标题')
        self.original.clear();self.title_edit.clear();self.review_details.clear();self.aux_editor.clear()
        self.highlight_edit.clear();self.highlight_chars.setText('')
        self.title_chars.setText('未选择文案')
        for lab in self.preview_labels:lab.clear();lab.setText('暂无主图')
        for lab in (self.source_check_label,self.length_check_label,self.duplicate_check_label):
            lab.setText(lab.text().split('：')[0]+'：未检查')
        self.approve_button.setEnabled(False)

    def delete_review_draft(self,sku):
        draft=self.store.draft(sku)
        if not draft:return
        answer=QMessageBox.question(self,'确认删除生成文案',
            f'确定删除主体 SKU {sku} 的生成文案吗？\n\n'
            '只删除文案审核记录和生成标题；不会删除商品资料、商品图片、关键词库或历史任务记录。\n'
            '如果以后需要，可以重新生成。')
        if answer!=QMessageBox.StandardButton.Yes:return
        self.store.delete_draft(sku)
        self._checked_review_skus.discard(sku)
        if self.current_sku==sku:self.clear_review_display()
        self.refresh_everything()
        self.set_status(f'{sku} 的生成文案已删除；商品和历史任务保留')

    def load_review(self):
        rows=self.review_table.selectionModel().selectedRows()
        if not rows:return
        sku=self.review_table.item(rows[0].row(),0).text()
        d=self.store.draft(sku)
        if not d:return
        p=self.store.product(sku)
        self.current_sku=sku
        live_issues=(validate_outerwear_title(d.get('title',''),d.get('assigned') or {})
                     if (d.get('assigned') or {}).get('writer_rule_version')==OUTERWEAR_VERSION
                     else validate_winter_title(d.get('title',''),d.get('assigned') or {})
                     if (d.get('assigned') or {}).get('writer_rule_version') in WINTER_VERSIONS
                     else d['issues'])
        status='成功（人工确认）' if manual_override_valid(d) else ('已审核确认' if d['approved'] and not blocking(live_issues) else ('生成未达标·需复核' if blocking(live_issues) else '待审核'))
        if d['assigned'].get('reference_only'):
            status='待核词参考稿，不能确认或导出'
        self.review_sku.setText(f'SKU：{sku}  ·  {status}')
        original_text='原标题（G）：'+(p['original_title'] or p['name'] or '无')
        old_h=p.get('attributes',{}).get('原标题亮点','')
        if old_h: original_text+='\n原标题亮点（H）：'+old_h
        # AG–AK 五点描述与本次单条 G 列大标题不同，不在这里编辑。
        self.original.setPlainText(original_text)
        self.title_edit.setPlainText(d['title'])
        is_short_pair=pair_contract.is_pair(d.get('assigned'))
        hl=(d.get('bullets') or [''])[0] if d.get('bullets') else ''
        self.highlight_edit.setPlainText(hl or '')
        if is_short_pair:
            self.title_header_label.setText('标题复核 · 65–75字符 · 来源可追溯')
            if d['assigned'].get('selected_keyword_category') == 'DE男士运动鞋':
                tails=(d['assigned'].get('selected_composition') or {}).get('tails') or []
                self.title_header_label.setWordWrap(True)
                tier=d['assigned'].get('composition_tier')
                expected=1 if tier=='sample' else 2
                label=d['assigned']['strategy'] if tier else '双长尾'
                opening=(d['assigned'].get('selected_composition') or {}).get('opening')
                if opening:
                    label='词表核心词＋属性　' + opening['text'] + '　/　单长尾'
                self.title_header_label.setText('德国男鞋 · 65–75字符 · ' + (
                    label + '　' + '  /  '.join(tails) if len(tails)==len(d['assigned'].get('search_queries') or [])==expected
                    else '长尾证据不全，需重新生成'))
                if tier=='facts':
                    self.title_header_label.setText('德国男鞋 · 商品事实稿 · 仅核心词有词表依据，请复核鞋型')
                if d['assigned'].get('reference_only'):
                    self.title_header_label.setText('德国男鞋 · 待核词参考稿 · 核心词与属性，不计作长尾')
            self.title_edit.setPlaceholderText('65–75字符短标题；两个互补搜索长尾，优先有来源的真实卖点。')
            low = pair_contract.highlight_min(d['assigned'])
            self.highlight_header_label.setText(f'亮点复核 · {low}–125字符 · 组间英文逗号分隔')
            self.highlight_header_label.setVisible(True)
            self.highlight_edit.setVisible(True)
        else:
            self.title_header_label.setText('标题复核 · 180–195字符硬限制 · 来源可追溯')
            self.title_edit.setPlaceholderText('AI生成180–195字符完整标题；优先精确双长尾和真实卖点；严格词槽无法满足时允许有来源的图片事实自然描述修订。')
            self.highlight_header_label.setVisible(False)
            self.highlight_edit.setVisible(False)
        self.show_draft_details(d)
        aux=(d.get('assigned') or {}).get('auxiliary')
        if aux:
            self.aux_editor.setPlainText(json.dumps({k:aux.get(k) for k in ('bullet_points','search_terms')},ensure_ascii=False,indent=2))
        else:self.aux_editor.clear()
        self.load_image_previews(sku)
        self.update_chars()

    def show_draft_details(self,d):
        assign=d['assigned'] or {};texts=[]
        if pair_contract.is_pair(assign):
            sel=assign.get('selected_composition') or {}
            hl=(d.get('bullets') or [''])[0]
            low = pair_contract.highlight_min(assign)
            texts.append(f'【短标题亮点 · 后端 {assign.get("backend","?")}】标题 {len(d.get("title",""))} 字符 / 亮点 {len(hl)} 字符（要求 65–75 / {low}–125）')
            if assign.get('manually_edited'):
                texts.append('已人工编辑，以下为原生成稿的词组和来源，请复核改动。')
            if assign.get('core_words'):
                from .uk_heads import TITLE_SEPARATOR, head_of
                from . import uk_upper
                from . import de_shoes
                if assign.get('writer_rule_version') == de_shoes.REVISION:
                    from .de_shoes import head_of
                if assign.get('writer_rule_version') == uk_upper.REVISION:
                    from .uk_upper import head_of
                    sources = assign['fact_evidence'].get('head_sources', {})
                    actual = {head_of(p) for p in d['title'].split(TITLE_SEPARATOR) + hl.split(', ')}
                    unused = [h for h in sources if h not in actual]
                    derived = [h for h in sources if h in actual and sources[h].get('derivation')]
                    texts.append(f'不同大词覆盖 {len(sources)-len(unused)}/{len(sources)}，其中扩展词 {len(derived)} 个')
                    if unused:
                        texts.append('未采用：'+' / '.join(unused))
                    texts.append('全部匹配大词及词库原词（含未采用）')
                    for head, info in sources.items():
                        label = '（扩展）' if info.get('derivation') else ''
                        texts.append(f"{head}{label} ← {info['phrase']}　" + '、'.join(info['sources']))
                heads = [head_of(part) for part in d['title'].split(TITLE_SEPARATOR) + hl.split(', ')]
                if assign.get('writer_rule_version')==uk_upper.REVISION and not assign.get('manually_edited'):
                    heads = assign['core_words']
                title_count = 2
                if (assign.get('fact_evidence') or {}).get('slots'):
                    heads = assign['core_words']
                    title_count = (len(sel.get('tails') or []) or 1) + int(bool(sel.get('opening')))
                    texts.append('标题大词：' + ' / '.join(heads[:title_count])
                                 + f'　亮点大词（{len(heads)-title_count} 组）：' + ' / '.join(heads[title_count:]))
                    texts.append('标题属性：' + (' / '.join(sel.get('title_attributes', [])) or '无额外属性'))
                    texts.append('长尾按词库原序使用。后接属性按商品证据组合。词库收录不能证明实时下拉或搜索量。')
                elif len(heads) >= 3 and all(heads):
                    texts.append(f'标题大词：{heads[0]} / {heads[1]}　亮点大词（{len(heads)-2} 组）：' + ' / '.join(heads[2:]))
                from .uk_head_grades import grade_lines
                texts.extend(grade_lines((assign.get('fact_evidence') or {}).get('head_grades'), heads,
                                         title_count=title_count))
            for i,t in enumerate(sel.get('tails') or [],1):
                if t:texts.append(f'长尾{i}：{t}')
            for i,g in enumerate(sel.get('cycle_groups') or [],1):
                if isinstance(g,dict):
                    attrs=g.get('attributes') or []
                    texts.append(f'亮点组{i}：'+(g.get('text') or ' '.join([*attrs,g.get('keyword','')])))
            for n in (assign.get('source_notes') or []):
                if isinstance(n,dict):texts.append('来源：'+str(n.get('phrase',''))+'（'+str(n.get('operation',''))+'）'+'、'.join(n.get('sources') or []))
            for k,obs in (assign.get('vision_facts') or {}).items():
                if isinstance(obs,dict):texts.append('识图 '+str(k)+'：'+str(obs.get('value',''))+' / '+str(obs.get('confidence','')))
            if assign.get('composition_tier') == 'facts':
                texts.append('商品事实稿 · 未计作核验长尾 · ' + assign['fallback_reason'])
                if assign['fact_evidence'].get('combined_views'):
                    texts.append('两组同款图片均确认靴型，采用无冲突的可见结构。')
                texts.append('图片依据　' + ' / '.join(assign['fact_evidence']['features'].values()))
                texts.append('请在导出前核对鞋型及适用人群。')
            elif assign.get('reference_only'):
                from .uk_quality import review_lines
                texts.extend(review_lines(assign))
            elif assign.get('strategy') and 'pair_count' in assign:
                status = '复用缓存' if assign.get('cache_hit') else '新识图'
                texts.append(f"{status} · {assign.get('image_sku')} · {assign.get('image_count')} 张图")
                texts.append(f"词库 {assign['bank_count']} 行，匹配 {assign['candidate_count']} 词，比较 {assign['pair_count']} 组")
                if assign.get('quality_review'):
                    from .uk_quality import review_lines
                    texts.append('组合方式　'+assign['strategy'])
                    texts.extend(review_lines(assign))
                    if assign.get('selected_keyword_category') == 'DE男士运动鞋':
                        from . import de_sources
                        texts.extend(de_sources.review_gaps(self.store, assign))
                else:
                    texts.append(f"本地策略 {assign['strategy']} · {assign['score']} / 100")
                    labels = dict(facts='事实', search='搜索匹配', distinctive='核心卖点', natural='自然度',
                                  coverage='覆盖', novelty='差异', length='长度')
                    texts.append(' / '.join(f'{labels.get(k,k)} {v}' for k,v in assign['score_breakdown'].items()))
                texts.extend(assign['fact_evidence'].get('review_notes', []))
                for k,v in assign['fact_evidence']['features'].items():
                    texts.append(f'{k} · {v}')
            else:
                texts.append(f'本地预筛候选 {assign.get("candidate_count",0)} 条 / 词库 {assign.get("bank_count",0)} 条；仅发送 1 张主图')
            texts += ['校验结果：'] + (self._fresh_draft_validation(d) or d['issues'] or ['请人工核对商品事实'])
            self.review_details.setPlainText('\n'.join(texts))
            return
        if assign.get('writer_rule_version') in PYJAMAS_VERSIONS:
            texts.append('【英国站女士睡衣】全品类统一180–195字符硬性要求；优先选有来源的双长尾，禁止为凑数复用同义核心词。')
            texts.append('规则：实际图片证据优先；两件套和节日特征核实后优先；材质、尺码、包装数量必须另有可信资料。')
            texts.append('代表图链接：'+str(assign.get('image_evidence_url','未记录')))
            for key,observation in (assign.get('vision_facts') or {}).items():
                if isinstance(observation,dict):
                    texts.append('主图观察 '+str(key)+'：'+str(observation.get('value',''))+
                                 ' / '+str(observation.get('confidence',''))+
                                 ' / '+str(observation.get('evidence','')))
            pool_audit=assign.get('v095_pair_pool_audit') or {}
            special=pool_audit.get('product_theme_signal') or {}
            if special:
                texts.append('【图片确证热点】'+', '.join(special.get('verified') or [])+
                             '；原标题提示只参与排序，不视为图片证据')
            if assign.get('v098_category_review_required'):
                texts.append('【需人工核实】图片仅确认家居服，不能自动认定睡衣；当前标题为草稿，不可自动审核成功')
            if assign.get('v098_tail_separator')==', ':
                texts.append('【179字符补救】双长尾间添加一个自然逗号，不改变词库词组与商品事实')
            texts.append('候选词来源：'+', '.join(x.get('phrase','') for x in (assign.get('keyword_sources') or [])[:15]))
            if assign.get('v097_fact_plan'):
                texts.append('【图片事实有据补救】严格词槽组合不足时，改用有识图证据的自然英文描述；不增加无依据的核心词。')
                texts.append('已证实字段：'+', '.join(assign.get('v097_audited_fields') or []))
                texts.append('锁定的自然描述：'+str(assign.get('v097_fact_plan')))
                texts.append('双长尾搜索未通过的诊断仍完整保留；人工核图后确认。')
        if assign.get('writer_rule_version') == OUTERWEAR_VERSION:
            texts.append('【英国女士外套】统一180–195字符，双长尾＋两属性一核心词；词库优先，图像补词最后。')
            texts.append('【细分类目】'+str(assign.get('visual_subtype_used','待识别')))
            sel=assign.get('selected_composition') or {}
            for i,row in enumerate(sel.get('tails') or [],1):
                texts.append('长尾'+str(i)+'：'+str(row.get('phrase'))+' 来源：'+str(row.get('source')))
            for i,grp in enumerate(sel.get('cycle_groups') or [],1):
                for j,row in enumerate(grp.get('attribute_rows') or [],1):
                    texts.append(f'第{i}组属性{j}：'+str(row.get('phrase'))+' 來源类型：'+str(row.get('origin_kind'))+' 来源：'+str(row.get('source'))+'；证据：'+str(row.get('evidence')))
                core=grp.get('core_row') or {}
                texts.append(f'第{i}组核心词：'+str(core.get('phrase'))+' 来源：'+str(core.get('source')))
            texts.append('检索与停止原因：'+str(assign.get('composition_diagnostics') or {}))
            texts.append('图片：'+str(assign.get('inspection_image_urls') or []))
        if assign.get('writer_rule_version') in WINTER_VERSIONS:
            texts.append('【英国女士裤装】当前品类：'+str(assign.get('selected_keyword_category','未知')))
            from .winter_bottoms_v101 import _verified as _winter_verified
            from .winter_visual_signature_v103 import observed_signature as _winter_observed_signature
            hero=_winter_observed_signature(_winter_verified(assign.get('vision_facts') or {}))
            old_hero=assign.get('verified_visual_signatures') or []
            if {x.get('signature_key') for x in old_hero}!={x.get('signature_key') for x in hero}:
                texts.append('【旧版错误识图已纠正】当前重新解析AI文字证据；旧的格纹/裤型标签不再直接沿用。')
            if hero:
                texts.append('【主图优先卖点】'+', '.join(str(x.get('phrase','')) for x in hero))
                for item in hero:
                    texts.append('  识图证据：'+str(item.get('source',''))+' / '+str(item.get('evidence','')))
                texts.append('【优先级】节日图案、刺绣字样、可见绒里、格纹和表面毛绒优先；任何具体图案必须有对应主图证据，不能靠通用毛绒长尾夹带动物印花。')
            else:
                texts.append('【主图优先卖点】未获取高可信的独特图案/毛绒特征；不能借用热搜词编造。')
            texts.append('统一180–195字符；两条有来源的长尾优先；默认属性1+属性2+核心词1循环并以核心词结尾；仅核心词不足且标准循环未满180字符时可插入额外已证实属性；不得重复使用具体卖点。')
            texts.append('用户选择品类作为分类依据；高可信图片冲突仍提醒；原标题仅作检索线索，颜色/尺码/包装/材质须独立核实。')
            texts.append('实际标题：'+str(len(d.get('title','')))+'字符；代表图：'+str(assign.get('image_url','未记录')))
            if assign.get('writer_rule_version','').startswith(('v104_uk_winter','v105_uk_winter','v106_uk_winter')):
                texts.append('保暖裤三图送检：'+str(assign.get('inspection_image_count',0))+
                             '张；核心词结尾：必需；类目保暖属性：'+
                             ('已启用' if assign.get('thermal_category_bound') else '未启用'))
            for key,obs in (assign.get('vision_facts') or {}).items():
                if isinstance(obs,dict):
                    texts.append('视觉 '+str(key)+'：'+str(obs.get('value',''))+' / '+str(obs.get('confidence',''))+
                                 ' / '+str(obs.get('evidence','')))
            if assign.get('category_review_required'):
                texts.append('【人工核查类目】高可信图片和所选品类存在构造冲突，不能自动认定标题通过')
            selected_w=assign.get('selected_composition') or {}
            for idx,tail in enumerate(selected_w.get('tails') or [],1):
                texts.append(f'双长尾{idx}：'+str(tail.get('phrase',''))+'【来源】'+str(tail.get('source','')))
                deriv=tail.get('derivation') or {}
                if deriv.get('deleted'):
                    texts.append('  原词：'+str(deriv.get('original','')))
                    texts.append('  删减：'+', '.join(str(x.get('fragment',''))+'('+str(x.get('reason',''))+')'
                                               for x in deriv['deleted']))
            for idx,item in enumerate(selected_w.get('attributes') or [],1):
                origin=item.get('origin_kind','')
                origin_label={'excel_attribute':'【Excel属性列】',
                              'excel_longtail_fragment':'【长尾/热搜词提取】',
                              'ai_visual':'【AI识图补充】'}.get(origin,'【既有规则属性】')
                texts.append(f'属性{idx}：'+str(item.get('phrase',''))+origin_label+
                             '；来源：'+str(item.get('source','')))
                if len(item.get('sources') or [])>1:
                    texts.append('  多份源词库：'+'；'.join(map(str,item['sources'])))
                if origin=='excel_longtail_fragment':
                    texts.append('  提取自：'+str(item.get('derived_from',''))+
                                 '；区间：'+str(item.get('span')))
                if item.get('evidence'):
                    texts.append('  属性证据：'+str(item.get('evidence',''))[:260])
            for idx,item in enumerate(selected_w.get('cores') or [],1):
                texts.append(f'核心词{idx}：'+str(item.get('phrase',''))+'；来源：'+str(item.get('source','')))
            diag=assign.get('composition_diagnostics') or {}
            src_counts=diag.get('attribute_sources') or {}
            if src_counts:
                texts.append('【全源属性候选】已扫描 '+str(src_counts.get('source_terms_scanned',0))+
                    ' 条源词；Excel属性列 '+str(src_counts.get('excel_attribute',0))+
                    ' 条；长尾/热搜提取 '+str(src_counts.get('excel_longtail_fragment',0))+
                    ' 条；AI补充 '+str(src_counts.get('ai_visual',0))+' 条')
            texts.append('候选审计：双长尾组 '+str(diag.get('scored_longtail_pairs',0))+
                        '；实际组合 '+str(diag.get('evaluated_compositions',0))+
                        '；词库适配候选 '+str(diag.get('eligible_keywords',0)))
            if diag.get('reason'):texts.append('未成稿原因：'+str(diag.get('reason')))
        if manual_override_valid(d):
            texts.append('【人工强制确认】已生效；自动审核错误保留用于追溯，不阻止此标题导出。')
        selected=assign.get('title_longtails') or []
        if assign.get('writer_rule_version') not in (WRITER_VERSION,*PYJAMAS_VERSIONS,*WINTER_VERSIONS,OUTERWEAR_VERSION):
            texts.append('【历史版本草稿】可人工复核现有标题，保留原始审计问题。')
        if selected and assign.get('copy_mode')!=COPY_MODE:
            for i,x in enumerate(selected,1):
                texts.append(f'旧版选词 {i}：'+x.get('phrase',''))
        if assign.get('copy_mode') == COPY_MODE:
            texts.append('生成方式：单张主图识别；全词库本地预筛；双长尾重复Women/Womens会追溯删词，类目词从当前核实核心词池动态替换；词库原词AI不足补全；Python全局规划及品牌硬审')
            for n,tail in enumerate(selected,1):
                origin=tail.get('derived_from','')
                marker=('【AI有据自拟】' if tail.get('custom') else
                        '【词库核心词替换】' if tail.get('category_replacement') else
                        '【来源追溯性别删词】' if tail.get('v080_operations') else
                        '【词库删去颜色尺码】' if origin else '【原词库】')
                texts.append(f'精准长尾{n} {marker}：'+str(tail.get('phrase','')))
                if origin:texts.append('  原词库短语：'+origin)
                if (tail.get('v080_operations') or {}).get('gender_removed'):
                    texts.append('  移除重复性别词：'+', '.join(tail['v080_operations']['gender_removed'])+
                        '（保留原长尾来源，最终标题仅出现一个人群词）')
                if tail.get('category_replacement'):
                    repl=tail['category_replacement']
                    texts.append('  类目词替换：'+str(repl.get('from',''))+' → '+str(repl.get('to',''))+'（右侧核心词必须来自当前品类A列）')
                if tail.get('custom'):texts.append('  主图/可信字段证据：'+str(tail.get('evidence_quote','')))
            if assign.get('core_reuse_exception'):
                texts.append('【关键词受限复用】仅在全部不重复组合无法合格时启用；需人工检查结尾是否自然')
            texts.append(f'实际标题：{len(d.get("title", ""))} 字符 / 合格180–195字符')
            texts.append('词库匹配结果：属性 {} 条 · 核心词 {} 条 · 补充长尾 {} 条'.format(
                assign.get('matched_attribute_count',0),assign.get('matched_core_count',0),
                assign.get('matched_supporting_longtail_count',0)))
            texts.append('软件实际使用：属性 {} 条 · 补充长尾 {} 条 · 中间核心词 {} 条'.format(
                len(assign.get('used_bank_attributes') or []),len(assign.get('used_supporting_longtails') or []),
                len(assign.get('used_core_terms') or [])))
            texts.append('AI匹配摘要：'+str(assign.get('match_summary') or '无'))
            counters=assign.get('bank_diagnostics') or {}
            if counters:
                texts.append('词库传递检查：长尾库 {longtail_catalog} 条 / 属性原词总库 {attribute_catalog} 条 / 核心词库 {core_catalog} 条'.format(**counters))
                texts.append('单张主图识别；Python组合和复核；组合仍不足时可额外AI纯文字词库属性补全')
                texts.append('本次识图图片：{} 张；代表图片SKU：{}'.format(
                    (assign.get('evidence') or {}).get('image_count',0),
                    (assign.get('evidence') or {}).get('image_representative_sku','未记录')))
            texts.append('最突出商品卖点：'+str(assign.get('hero_feature') or '未单独提取'))
            texts.append('锁定品类：'+str(assign.get('selected_keyword_category','未记录')))
            texts.append('锁定语言：'+str(assign.get('selected_site_locale','未记录')))
        elif selected:
            texts.append('旧版组装结构：'+str(assign.get('extension_groups') or []))
        elif assign.get('writer_rule_version') in PYJAMAS_VERSIONS:
            texts.append('当前睡衣生成结构：'+('图片事实自然英文修订' if assign.get('v097_fact_plan') else '词库来源双长尾＋属性核心词循环'))
            if assign.get('v097_specificity_comparison'):
                texts.append('图片特征覆盖比较：'+str(assign['v097_specificity_comparison']))
        else:
            title=assign.get('title') or {}
            texts.append('旧版标题长尾：'+title.get('phrase','未匹配'))
        fresh_issues=(validate_outerwear_title(d.get('title',''),assign)
                      if assign.get('writer_rule_version')==OUTERWEAR_VERSION
                      else validate_winter_title(d.get('title',''),assign)
                      if assign.get('writer_rule_version') in WINTER_VERSIONS else [])
        if fresh_issues:
            texts.append('【当前版本重新审查】原保存的0项问题记录已作废；发现 '+str(len(fresh_issues))+' 项待纠正。')
        texts+=['校验结果：']+(fresh_issues or d['issues'] or ['程序未发现明显问题；商品真实性仍需人工核对'])
        self.review_details.setPlainText('\n'.join(texts))

    def update_chars(self):
        title=self.title_edit.toPlainText().strip()
        n=len(title)
        draft=self.store.draft(self.current_sku) if self.current_sku else None
        is_short_pair=pair_contract.is_pair(draft.get('assigned')) if draft else False
        if is_short_pair:
            if 65<=n<=75:
                self.title_chars.setObjectName('reviewCharOk')
                self.title_chars.setText(f'{n} / 65–75 字符  ✓')
                self.title_chars.setStyleSheet('color:#167348;font-weight:700;')
            else:
                self.title_chars.setObjectName('reviewCharError')
                self.title_chars.setText(f'{n} 字符 · '+(f'超出 {n-75}' if n>75 else f'还差 {65-n}'))
                self.title_chars.setStyleSheet('color:#b02f38;font-weight:700;')
        elif 180<=n<=195:
            self.title_chars.setObjectName('reviewCharOk')
            self.title_chars.setText(f'{n} / 180–195 字符  ✓')
            self.title_chars.setStyleSheet('color:#167348;font-weight:700;')
        else:
            self.title_chars.setObjectName('reviewCharError')
            self.title_chars.setText(f'{n} 字符 · '+(f'超出 {n-195}' if n>195 else f'还差 {180-n}'))
            self.title_chars.setStyleSheet('color:#b02f38;font-weight:700;')
        if is_short_pair:
            m=len(' '.join(self.highlight_edit.toPlainText().split()))
            low = pair_contract.highlight_min(draft['assigned'])
            if low<=m<=125:
                self.highlight_chars.setObjectName('reviewCharOk')
                self.highlight_chars.setText(f'{m} / {low}–125 字符  ✓')
                self.highlight_chars.setStyleSheet('color:#167348;font-weight:700;')
            else:
                self.highlight_chars.setObjectName('reviewCharError')
                self.highlight_chars.setText(f'{m} 字符 · '+(f'超出 {m-125}' if m>125 else f'还差 {low-m}'))
                self.highlight_chars.setStyleSheet('color:#b02f38;font-weight:700;')
        else:
            self.highlight_chars.setText('')
        self.update_integrity_checks(title)

    def update_integrity_checks(self,title=None):
        sku=self.current_sku
        if not sku or not self.store.draft(sku):
            for lab in (self.source_check_label,self.length_check_label,self.duplicate_check_label):
                lab.setText(lab.text().split('：')[0]+'：未检查')
                lab.setStyleSheet('padding:5px 9px;border:1px solid #d7e0ea;border-radius:6px;color:#65758a;background:#f7f9fc;font-weight:600;')
            self.approve_button.setEnabled(False)
            return
        draft=self.store.draft(sku)
        assigned=draft.get('assigned') or {}
        title=(title if title is not None else self.title_edit.toPlainText()).strip()
        if pair_contract.is_pair(assigned):
            low = pair_contract.highlight_min(assigned)
            hl = ' '.join(self.highlight_edit.toPlainText().split())
            saved = hl == (draft.get('bullets') or [''])[0]
            preview = assigned if saved else dict(assigned, highlight_edited=True)
            errs = pair_contract.errors(title, [hl], preview)
            self.source_check_label.setText('来源/事实：'+('有记录' if assigned.get('source_notes')
                                                      and not assigned.get('manually_edited') else '待核对'))
            self.length_check_label.setText(f'标题 {len(title)} 字符 · 亮点 {len(hl)} 字符（要求 65–75 / {low}–125）')
            self.duplicate_check_label.setText('基础审核：'+str(len(errs))+' 项问题')
            self.approve_button.setEnabled(saved and not errs and bool(draft.get('title')) and
                                            title==' '.join(str(draft.get('title') or '').split()))
            return
        if assigned.get('writer_rule_version')==OUTERWEAR_VERSION:
            errs=validate_outerwear_title(title,assigned)
            saved=title==' '.join(str(draft.get('title') or '').split())
            self.source_check_label.setText('外套证据与来源：'+('通过' if not errs else '有误'))
            self.length_check_label.setText(f'标题：{len(title)}字符 · '+('通过' if 180<=len(title)<=195 else '超限'))
            self.duplicate_check_label.setText('结构/重复校验：'+str(len(errs))+'项问题')
            self.approve_button.setEnabled(bool(draft.get('title')) and saved and not errs)
            return
        is_winter=assigned.get('writer_rule_version') in WINTER_VERSIONS
        if is_winter:
            errs=[x for x in validate_winter_title(title,assigned) if x.startswith('错误：')]
            saved=title==' '.join(str(draft.get('title') or '').split())
            self.source_check_label.setText('来源与图片证据：'+('待核对' if errs else '有记录'))
            self.length_check_label.setText(f'标题：{len(title)}字符 · '+('符合180–195' if 180<=len(title)<=195 else '不符合180–195'))
            self.duplicate_check_label.setText('词槽/重复占用校验：'+str(len(errs))+'项硬问题')
            self.approve_button.setEnabled(bool(draft.get('title')) and saved)
            return
        is_sleepwear=assigned.get('writer_rule_version') in PYJAMAS_VERSIONS
        if is_sleepwear:
            errs=[x for x in validate_pyjamas_title(title,assigned) if x.startswith('错误：')]
            saved=title==' '.join(str(draft.get('title') or '').split())
            self.source_check_label.setText('来源与事实：'+('建议人工复核' if errs else '无明显冲突'))
            self.length_check_label.setText(f'标题：{len(title)}字符 · '+('符合180–195' if 180<=len(title)<=195 else '不符合180–195'))
            self.duplicate_check_label.setText('人工确认优先；'+str(len(errs))+'条自动提示保留')
            self.approve_button.setEnabled(bool(draft.get('title')) and saved)
            return
        # Manual approval is the final reviewer decision for an existing title;
        # automatic hard/soft gate labels remain informational for old drafts too.
        if assigned.get('writer_rule_version')!=WRITER_VERSION:
            self.source_check_label.setText('旧规则：可由人工复核覆盖')
            self.length_check_label.setText(f'标题：{len(title)}字符')
            self.duplicate_check_label.setText('原自动校验仍留档')
            self.approve_button.setEnabled(bool(draft.get('title')) and
                title==' '.join(str(draft.get('title') or '').split()))
            return
        locale=assigned.get('selected_site_locale') or (self.store.product(sku).get('attributes') or {}).get('site_locale','en_GB')
        family=set(assigned.get('family_skus') or [sku])
        others=[x for x in self.store.drafts() if x.get('sku') not in family]
        all_errors,_=validate_v073_title(title,assigned,locale,[x.get('title','') for x in others])
        source_errors=validate_source_provenance(assigned)
        source_markers=('当前品类词库原词','不是词库','来源校验','完整出现在标题',
                        '组合序列','Hero不是','结尾核心商品词','精准长尾','自拟属性','自拟关键词',
                        '缺少“仅使用词库原词”')
        source_errors += [x for x in all_errors if any(m in x for m in source_markers)]
        length_ok=180<=len(title)<=195
        duplicate_markers=('重复','复用','完全相同','高度相似')
        duplicate_errors=[x for x in all_errors if any(m in x for m in duplicate_markers)]
        for other in others:
            other_title=other.get('title','')
            if other_title and too_similar(title,other_title,0.90):
                duplicate_errors.append(f'与主体 {other.get("sku","")} 标题高度相似')
        source_ok=not source_errors and assigned.get('copy_mode')==COPY_MODE and assigned.get('writer_rule_version')==WRITER_VERSION
        duplicate_ok=not duplicate_errors
        def paint(label,caption,ok,detail=''):
            label.setText(f'{caption}：'+('通过 ✓' if ok else '未通过 ✕')+(f'（{detail}）' if detail else ''))
            label.setStyleSheet('padding:5px 9px;border:1px solid '+('#b9e2cd' if ok else '#efc3c5')+';border-radius:6px;color:'+('#167348' if ok else '#b02f38')+';background:'+('#f2fbf6' if ok else '#fff5f5')+';font-weight:700;')
        paint(self.source_check_label,'来源校验',source_ok,
              '词库原词及来源记录' if source_ok else (source_errors[0] if source_errors else '旧版本或组合来源不一致')[:54])
        paint(self.length_check_label,'长度校验',length_ok,f'{len(title)} / 180–195 字符')
        paint(self.duplicate_check_label,'重复校验',duplicate_ok,
              '未发现词根/跨主体重复' if duplicate_ok else duplicate_errors[0][:54])
        semantic=assigned.get('semantic_review') or {}
        semantic_ok=(semantic.get('pass') is True and not semantic.get('problems')
                     and not semantic.get('unsupported_claims') and title==draft.get('title'))
        length_markers=('字符，必须','字符必须','字符；')
        other_errors=[x for x in all_errors
                      if x not in duplicate_errors
                      and not any(m in x for m in source_markers)
                      and not any(m in x for m in length_markers)]
        other_hard=[x for x in draft.get('issues',[]) if x.startswith('错误：')]
        self.approve_button.setEnabled(bool(draft.get('title')) and
                                        title==' '.join(str(draft.get('title') or '').split()))

    def on_save_review(self):
        if not self.current_sku:return
        sku=self.current_sku; p=self.store.product(sku);d=self.store.draft(sku)
        title=' '.join(self.title_edit.toPlainText().split())
        members=family_groups(self.store.products()).get(sku,[p])
        group=common_facts(members,sku)
        others=[x for x in self.store.drafts() if x['sku']!=sku]
        assigned=dict(d['assigned'])
        if pair_contract.is_pair(assigned):
            # Short-pair drafts: title and highlight are both editable by reviewer.
            highlight=' '.join(self.highlight_edit.toPlainText().split())
            bullets=[highlight] if highlight else []
            assigned.pop('human_review', None)
            if title != d['title'] or bullets != d.get('bullets'):
                assigned['manually_edited'] = True
                if bullets != d.get('bullets'):
                    assigned['highlight_edited'] = True
            issues = pair_contract.errors(title, bullets, assigned)
            issues += [x for x in d.get('issues', []) if not str(x).startswith('错误：')]
            if str(assigned.get('writer_rule_version','')).startswith('v150'):
                from .keywords import normalized
                if any(normalized(title) == normalized(o['title']) and
                       (o.get('assigned') or {}).get('selected_keyword_category') == assigned.get('selected_keyword_category')
                       for o in others if o['approved'] or not o['issues']):
                    issues.append('错误：标题与同类目其他父体重复')
                from .uk_facts import REVISIONS
                if assigned.get('writer_rule_version') in REVISIONS and highlight:
                    from .uk_audit import keyword_combo
                    if any(keyword_combo(highlight) == keyword_combo(o['bullets'][0])
                           for o in others if (o['approved'] or not o['issues']) and o.get('bullets')
                           and o['assigned'].get('writer_rule_version') in REVISIONS
                           and o['assigned'].get('selected_keyword_category') == assigned.get('selected_keyword_category')):
                        issues.append('错误：亮点关键词组合与同类目其他父体重复')
            self.store.save_draft(sku,title,bullets,assigned,issues,approved=False)
            self.refresh_reviews();self.show_draft_details(self.store.draft(sku));self.refresh_products()
            self.update_chars();self.set_status(f'{sku} 短标题亮点已保存，{len(issues)} 项待人工复核')
            return
        if assigned.get('writer_rule_version')==OUTERWEAR_VERSION:
            issues=validate_outerwear_title(title,assigned)
            if title!=d['title']:
                issues.append('错误：外套标题已人工修改；旧词槽来源无法证明当前文本，须重新生成')
            self.store.save_draft(sku,title,[],assigned,issues,approved=False)
            self.refresh_reviews();self.show_draft_details(self.store.draft(sku));self.refresh_products()
            self.update_chars();return
        if assigned.get('writer_rule_version') in WINTER_VERSIONS:
            issues=validate_winter_title(title,assigned)
            if title!=d['title']:
                issues.append('提醒：裤装标题已人工修改，原始词槽证据不再自动适用')
            self.store.save_draft(sku,title,[],assigned,issues,approved=False)
            self.refresh_reviews();self.show_draft_details(self.store.draft(sku));self.refresh_products()
            self.update_chars();self.set_status(f'{sku} 裤装标题已保存，来源/长度可复核')
            return
        if assigned.get('writer_rule_version') in PYJAMAS_VERSIONS:
            issues=validate_pyjamas_title(title,assigned)
            if title!=d['title']:
                assigned['semantic_review']={'pass':False,'problems':['标题经过人工编辑，需人工复核']}
                issues.append('提醒：人工已编辑标题，需重新核图、核实实际商品内容')
            self.store.save_draft(sku,title,[],assigned,issues,approved=False)
            self.refresh_reviews();self.show_draft_details(self.store.draft(sku));self.refresh_products()
            self.update_chars();self.set_status(f'{sku} 睡衣标题已保存，自动校验仅作诊断，仍可人工确认')
            return
        # The language chosen at generation takes precedence over the old Excel
        # header language stored on the unmodified SKU record.
        group['attributes']=dict(group.get('attributes') or {})
        if assigned.get('selected_site_locale'):
            group['attributes']['site_locale']=assigned['selected_site_locale']
        if (assigned.get('copy_mode') != COPY_MODE or assigned.get('writer_rule_version') != WRITER_VERSION):
            issues=['错误：旧版文案不可按新版规则审核，请重新生成大标题']
        else:
            # If user edited the joined title, the original section split might
            # no longer apply. The 75-char window remains enforced regardless.
            mobile=assigned.get('mobile_title')
            extension=assigned.get('extension')
            if mobile and title.startswith(mobile+' ') and title==mobile+' '+extension:
                issues=validate_long_title(group,title,assigned,others,mobile,extension)
                locale=assigned.get('selected_site_locale') or group.get('attributes',{}).get('site_locale','en_GB')
                other_titles=[x.get('title','') for x in others if x.get('title')]
                source_errors=validate_source_provenance(assigned)
                source_errors += validate_v073_title(title,assigned,locale,other_titles)[0]
                issues += ['错误：'+x for x in source_errors]
            else:
                assigned['mobile_title']='';assigned['extension']=''
                # Slot boundaries may move after manual edits. Old groups cannot
                # be trusted for unrelated text; reviewer must redo slot mapping.
                issues=validate_long_title(group,title,assigned,others)
                assigned['semantic_review']={'pass':False,'problems':['人工修改了标题，原AI审校结论已失效']}
                issues.append('错误：人工修改标题后原AI自然度审校失效，请重新生成并审校后确认')
        if (title==d['title'] and (assigned.get('copy_mode') == COPY_MODE and assigned.get('writer_rule_version') == WRITER_VERSION) and
            ((assigned.get('semantic_review') or {}).get('pass') is not True or
             (assigned.get('semantic_review') or {}).get('problems') or
             (assigned.get('semantic_review') or {}).get('unsupported_claims'))):
            issues.append('错误：AI 语义审查尚未通过；不能仅保存原草稿就解除旧错误')
        if title==d['title']:
            issues += [x for x in d['issues'] if 'AI 语义审校未通过' in x or '语义审查' in x or '商品事实已修改' in x]
        elif any('AI 语义审校未通过' in x for x in d['issues']):
            issues.append('提醒：人工修改此前语义审校不合格的标题，需重新核图确认')
        issues=list(dict.fromkeys(issues))
        self.store.save_draft(sku,title,[],assigned,issues,approved=False)
        self.refresh_reviews();self.show_draft_details(self.store.draft(sku));self.refresh_products()
        self.update_chars()
        self.set_status(f'{sku} 大标题已保存 · {len(issues)} 项问题/提醒；来源、长度、重复三项必须全部通过')

    def _record_manual_approval(self,draft,method):
        return self.store.manual_approve_draft(draft['sku'],method,
                            expected_title=draft['title'], expected_bullets=draft.get('bullets'))

    def on_approve(self):
        if not self.current_sku:return
        sku=self.current_sku
        draft=self.store.draft(sku)
        if not draft or not str(draft.get('title') or '').strip():
            self.warn('不能确认','该主体没有已保存的大标题');return
        displayed=' '.join(self.title_edit.toPlainText().split())
        if pair_contract.is_pair(draft.get('assigned')) and (
                ' '.join(self.highlight_edit.toPlainText().split()) != (draft.get('bullets') or [''])[0]):
            self.warn('请先保存编辑','当前亮点尚未保存');return
        if displayed!=' '.join(draft['title'].split()):
            self.warn('请先保存编辑','编辑框的标题尚未保存；先点击「保存并校验」，再人工确认当前保存的标题。');return
        problems=self._fresh_draft_validation(draft,self.store.drafts(),human_review=True)
        from .universal_title_contract import validate_universal_title
        assigned_v=draft.get('assigned') or {}
        if pair_contract.is_pair(assigned_v):
            hard_contract=problems
        else:
            hard_contract=validate_universal_title(draft.get('title',''),assigned_v)
            if assigned_v.get('writer_rule_version')==OUTERWEAR_VERSION:
                hard_contract+=validate_outerwear_title(draft.get('title',''),assigned_v)
        if hard_contract:
            self.warn('不能确认不符合统一标题规范的标题','\n'.join(hard_contract[:12])+'\n请重新生成，人工确认不能覆盖全品类硬性结构规则。')
            return
        msg=(f'即将人工确认主体 {sku} 的现有标题。\n'
             f'自动检查报告：{len(problems)}项；结构硬规则必须通过，商品事实提醒可由人工核验。'
             f'其中错误 {sum(str(x).startswith("错误：") for x in problems)}项。\n'
             '确认代表你已经亲自核对图片、标题和商品事实；原诊断仍将留档。是否确认？')
        if QMessageBox.question(self,'人工确认最高优先级',msg)!=QMessageBox.StandardButton.Yes:return
        try:
            result=self._record_manual_approval(draft,'single_review')
        except Exception as e:
            self.warn('确认未保存成功',str(e));return
        self.refresh_everything()
        self.review_sku.setText('SKU：'+sku+' · 成功（人工确认）')
        self.set_status(f'{sku} 成功（人工确认），已覆盖 {result["overridden_issues"]} 条自动诊断，但保留原记录')

    def _fresh_draft_validation(self,draft,all_docs=None,human_review=False):
        sku=draft.get('sku','');assigned=draft.get('assigned') or {}
        if pair_contract.is_pair(assigned):
            errors=pair_contract.errors(draft.get('title'),draft.get('bullets'),assigned)
            return errors + [x for x in draft.get('issues',[]) if str(x).startswith('错误：')]
        from .universal_title_contract import validate_universal_title
        universal_errors=validate_universal_title(draft.get('title',''),assigned)
        if universal_errors:
            return universal_errors
        if assigned.get('writer_rule_version')==OUTERWEAR_VERSION:
            return validate_outerwear_title(draft.get('title',''),assigned)
        if manual_override_valid(draft):
            # Fail technical checks only. Manual review is bound to the exact title
            # and survives optional source/naturalness/length failures.
            return [] if self.store.product(sku) else ['错误：人工确认对应商品记录已不存在']
        if assigned.get('writer_rule_version')==OUTERWEAR_VERSION:
            return validate_outerwear_title(draft.get('title',''),assigned)
        if assigned.get('writer_rule_version') in WINTER_VERSIONS:
            return validate_winter_title(draft.get('title',''),assigned)
        if assigned.get('writer_rule_version') in PYJAMAS_VERSIONS:
            return validate_pyjamas_title(draft.get('title',''),assigned)
        if assigned.get('copy_mode')!=COPY_MODE or assigned.get('writer_rule_version')!=WRITER_VERSION:
            return ['错误：旧版本文案不能通过新版来源、长度和重复校验']
        product=self.store.product(sku)
        if not product:return ['错误：找不到对应商品记录']
        members=family_groups(self.store.products()).get(sku,[product])
        group=common_facts(members,sku)
        group['attributes']=dict(group.get('attributes') or {})
        if assigned.get('selected_site_locale'):
            group['attributes']['site_locale']=assigned['selected_site_locale']
        family=set(assigned.get('family_skus') or [sku])
        docs=all_docs if all_docs is not None else self.store.drafts()
        others=[x for x in docs if x.get('sku') not in family]
        mobile=assigned.get('mobile_title') or None
        extension=assigned.get('extension') if mobile else None
        issues=validate_long_title(group,draft.get('title',''),assigned,others,mobile,extension)
        issues.extend('错误：'+x for x in validate_source_provenance(assigned))
        locale=assigned.get('selected_site_locale','en_GB')
        others=[x.get('title','') for x in docs if x.get('sku') not in family and x.get('title')]
        issues.extend('错误：'+x for x in validate_v073_title(draft.get('title',''),assigned,locale,others)[0])
        semantic=assigned.get('semantic_review') or {}
        if not human_review and (semantic.get('pass') is not True or semantic.get('problems') or semantic.get('unsupported_claims')):
            issues.append('错误：AI 英文自然度审稿未通过，等待人工审核')
        if assigned.get('rule_exception_review_required'):
            issues.append('错误：存在规则例外，必须人工处理后重新校验')
        return list(dict.fromkeys(issues))

    def on_bulk_approve(self):
        checked=[self.review_table.item(i,0).text()
                 for i in range(self.review_table.rowCount())
                 if self.review_table.item(i,0) is not None and
                    self.review_table.item(i,0).checkState()==Qt.CheckState.Checked]
        checked=list(dict.fromkeys(checked))
        if not checked:
            self.warn('请先勾选','批量确认只作用于左侧实际勾选的主体；至少勾选一条。');return
        drafts={d['sku']:d for d in self.store.drafts()}
        eligible=[drafts[sku] for sku in checked if sku in drafts and str(drafts[sku].get('title') or '').strip()]
        invalid=[sku for sku in checked if sku not in drafts or not str(drafts[sku].get('title') or '').strip()]
        if not eligible:
            self.warn('无可确认标题','勾选项中没有已保存且非空的标题');return
        message=(f'仅人工确认实际勾选且有已保存标题的 {len(eligible)} 个主体。\n'
                 f'无标题/缺失 {len(invalid)} 项将跳过。所有原自动审核错误仍留档，但不阻止你确认。\n'
                 '请确认已逐个核实实物主图与对应标题，是否继续？')
        if QMessageBox.question(self,'人工批量确认最高优先级',message)!=QMessageBox.StandardButton.Yes:return
        success=[];failure=[]
        from .universal_title_contract import validate_universal_title
        for draft in eligible:
            assigned_b=draft.get('assigned') or {}
            if pair_contract.is_pair(assigned_b):
                contract_errors=self._fresh_draft_validation(draft)
            else:
                contract_errors=validate_universal_title(draft.get('title',''),assigned_b)
                if assigned_b.get('writer_rule_version')==OUTERWEAR_VERSION:
                    contract_errors+=validate_outerwear_title(draft.get('title',''),assigned_b)
            if contract_errors:
                failure.append(f'{draft["sku"]}: 统一标题合同未通过：{contract_errors[0]}')
                continue
            try:self._record_manual_approval(draft,'checked_batch');success.append(draft['sku'])
            except Exception as e:failure.append(f'{draft["sku"]}: {e}')
        self._checked_review_skus.difference_update(success)
        self.refresh_everything()
        self.set_status(f'成功人工确认 {len(success)} 个勾选主体；失败 {len(failure)} 个，未勾选项不受影响')
        if failure:self.warn('部分确认未成功','\n'.join(failure[:12]))

    def load_image_previews(self,sku):
        product=self.store.product(sku)
        members=family_groups(self.store.products()).get(sku,[product])
        group=common_facts(members,sku)
        draft=self.store.draft(sku) or {}
        assigned=draft.get('assigned') or {}
        inspected_sku=assigned.get('image_representative_sku') or group.get('image_representative_sku')
        representative=next((m for m in members if m and m.get('sku')==inspected_sku),None)
        images=(representative.get('images') if representative else None) or group.get('image_candidates') or group.get('images') or []
        images=images[:6]  # Review the actually inspected SKU, with same-SKU fallback
        self._review_preview_request+=1
        request=self._review_preview_request
        for label in self.preview_labels:
            label.clear();label.setText('暂无主图')
        if not images:return
        def display(data,error=''):
            if self.current_sku!=sku or self._review_preview_request!=request:return
            label=self.preview_labels[0]
            if not data:
                label.setText('图片无法加载');label.setToolTip(error);return
            pix=QPixmap()
            if pix.loadFromData(data):
                label.setPixmap(pix.scaled(194,170,Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
            else:label.setText('图片格式不支持')
        main=images[0]
        cached=self._thumbnail_cache.get(main)
        if cached is not None:
            display(cached);return
        def done(result):
            used,data,failures=result
            self._thumbnail_cache[main]=data or None
            display(data,'; '.join(x['reason'] for x in failures)[:240])
        self.launch_background(read_first_preview,(images,),done,'读取商品缩略图')

    def on_save_golden(self):
        sku=self.current_sku
        if not sku:return
        d=self.store.draft(sku)
        if not d or not d['approved']:
            self.warn('需要审核','请先完成大标题人工确认，再保存为黄金范例');return
        product=self.store.product(sku)
        assigned=d.get('assigned') or {}
        category=assigned.get('selected_keyword_category') or product.get('category','')
        if not category.strip():
            self.warn('缺少品类','请先在商品管理中填写商品品类，避免范例跨品类污染');return
        rationale,ok=QInputDialog.getMultiLineText(self,'黄金范例拆解','为什么这条写得好？（如抓住的视觉卖点、词序）')
        if not ok:return
        locale=assigned.get('selected_site_locale') or (product.get('attributes') or {}).get('site_locale','en_GB')
        self.store.add_example(sku,category,locale,d['title'],'',rationale)
        self.info('保存成功','已加入本地黄金范例库。同品类同站点的文字匹配/审核阶段最多参考3条仍经确认的范例；识图不引用其他商品标题。')

    def on_suggest_auxiliary(self):
        sku=self.current_sku
        if not sku:return
        product=self.store.product(sku)
        members=family_groups(self.store.products()).get(sku,[product])
        group=common_facts(members,sku)
        attrs=product.get('attributes') or {}
        prev=[next((m.get('attributes',{}).get(f'原亮点{n}') for m in members
                    if m.get('attributes',{}).get(f'原亮点{n}')), '') for n in range(1,6)]
        locale=attrs.get('site_locale','en_GB')
        cfg=self.config()
        def work():
            evidence=collect_evidence(cfg,group,self.store)
            from .keywords import rank_keywords
            candidates=[k['phrase'] for k in rank_keywords(group,self.store.keywords())[:70]]
            refs=select_refs(self.store.auxiliary_references(),group)
            return suggest_auxiliary(cfg,evidence,prev,attrs.get('原后台埋词',''),candidates,locale,refs)
        def done(aux):
            d=self.store.draft(sku)
            if not d:return
            assigned=d['assigned'];assigned['auxiliary']=aux
            self.store.save_draft(sku,d['title'],d['bullets'],assigned,d['issues'],approved=False)
            if self.current_sku==sku:
                self.aux_editor.setPlainText(json.dumps({k:aux[k] for k in ('bullet_points','search_terms')},ensure_ascii=False,indent=2))
            self.set_status('AI 修复建议已生成，须人工检查并单独批准后才可导出')
        self.launch_background(work,(),done,'AI 生成 AG–AL 修复建议（额外消耗 Token）')

    def on_approve_auxiliary(self):
        sku=self.current_sku
        if not sku:return
        d=self.store.draft(sku)
        try:changed=json.loads(self.aux_editor.toPlainText())
        except ValueError:self.warn('格式错误','请将修复建议填写为 JSON 对象');return
        bullets=changed.get('bullet_points');terms=changed.get('search_terms')
        if not isinstance(bullets,list) or len(bullets)!=5 or any(not isinstance(x,str) or not x.strip() for x in bullets):
            self.warn('五点不完整','需要完整的五条非空文字');return
        if not isinstance(terms,str) or len(terms.encode('utf-8'))>249:
            self.warn('埋词长度','请填写 UTF-8 长度不超过 249 字节的后台搜索词');return
        if QMessageBox.question(self,'人工确认辅助字段',
            '你已核对五点描述、埋词与实际商品和站点规范一致吗？\n确认后可在导出页面勾选覆盖 AG–AL。')!=QMessageBox.StandardButton.Yes:return
        assigned=d['assigned'];assigned['auxiliary']={'bullet_points':bullets,'search_terms':terms,
                       'approved':True,'issues':[],'reviewed_at':'manual'}
        self.store.save_draft(sku,d['title'],d['bullets'],assigned,d['issues'],approved=False)
        self.set_status('AG–AL 修复已单独审核；G 列大标题需再次确认后才可一起导出')

    def on_regenerate(self):
        if not self.current_sku:return
        p=self.store.product(self.current_sku)
        self.start_task([self.current_sku],'单个 SKU 重生成：'+self.current_sku,force=True)

    def on_choose_template(self):
        path,_=QFileDialog.getOpenFileName(self,'选择后台上架表','','Excel (*.xlsx *.xlsm)')
        if not path:return
        self.template_path.setText(path)
        p=Path(path);self.output_path.setText(str(p.with_name(p.stem+'_AI回填'+p.suffix)))
        self.store.save_setting('template',path)

    def on_choose_output(self):
        path,_=QFileDialog.getSaveFileName(self,'保存回填表',self.output_path.text(),'Excel (*.xlsx *.xlsm)')
        if path:self.output_path.setText(path)

    def on_export(self):
        src=self.template_path.text().strip();dest=self.output_path.text().strip()
        if not src or not dest:self.warn('缺少路径','请选择后台上架表和导出文件');return
        docs=self.store.drafts()
        if not docs:self.warn('没有文案','请先生成并审核文案');return
        # Hard gates cannot be bypassed by unchecking the human-approval option.
        approved=self.export_approved.isChecked()
        export_candidates=[d for d in docs if (d.get('approved') if approved else True)]
        if not export_candidates:self.warn('没有可导出文案','当前没有符合筛选条件的文案');return
        invalid=[]
        for d in export_candidates:
            fresh=self._fresh_draft_validation(d,docs)
            if manual_override_valid(d) and not pair_contract.is_pair(d.get('assigned')):
                continue
            if blocking(fresh):
                invalid.append((d['sku'],fresh))
                warnings=[x for x in d.get('issues',[]) if x.startswith('提醒：')]
                self.store.save_draft(d['sku'],d['title'],d.get('bullets',[]),d['assigned'],
                                      list(dict.fromkeys(fresh+warnings)),approved=False)
        if invalid:
            self.refresh_everything()
            details='\n'.join(f'{sku}：{next((x for x in issues if x.startswith("错误：")), "校验失败")}'
                                for sku,issues in invalid[:8])
            self.warn('导出已阻止','以下文案未通过来源、长度、重复或语义校验，已取消确认状态：\n'+details)
            return
        # Human approval may be optionally skipped, but provenance/length/duplicate checks never are.
        if not approved and QMessageBox.question(self,'未审核文案导出','选中未人工确认文案可能仍有自动诊断提醒。是否继续回填？')!=QMessageBox.StandardButton.Yes:return
        config=None
        def work():return export_template(src,dest,docs,approved_only=approved,
                                          config_path=config,inherit_parent=self.inherit_parent.isChecked(),
                                          copy_mode='long_title',sync_variations=self.inherit_parent.isChecked(),
                                          repair_bullets=self.export_repair_bullets.isChecked(),
                                          repair_search_terms=self.export_repair_terms.isChecked(),
                                          clear_item_highlight=self.export_clear_h.isChecked())
        def finished(report):
            text=f'导出成功！\n文件：{report["path"]}\n覆盖标题行数：{report["rows"]}\n辅助字段写入：{report["aux_field_writes"]}\n主体组数：{report["families_written"]}\n匹配 SKU：{report["matched_skus"]}'
            if report['warnings']:text+='\n\n'+'\n'.join(report['warnings'])
            self.export_log.setPlainText(text);self.info('回填完成',text[:1700])
        self.launch_background(work,(),finished,'标题导出')

    def on_clear_cache(self):
        if QMessageBox.question(self,'清除分析缓存',
            '只清除 AI 视觉分析与关键词筛选缓存，不删除商品、已生成标题或历史任务。确定？')!=QMessageBox.StandardButton.Yes:return
        n=self.store.clear_ai_cache()
        self.info('已清除',f'已清除 {n} 条缓存。下次生成将重新识图与选词。')

    def closeEvent(self,event):
        if getattr(self,'exp_running',False):
            self.warn('实验仍在执行','请等待当前请求结束后再关闭软件，以免中断付费请求。');event.ignore();return
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self,'退出确认','生成任务仍在执行，关闭将停止后续请求。确定退出？')!=QMessageBox.StandardButton.Yes:
                event.ignore();return
            self.worker.cancel()
            if not self.worker.wait(1000):
                self.set_status('正在等待当前请求结束，请稍后退出')
                event.ignore();return
        for job in list(self.background):
            if job.isRunning():
                if not job.wait(1000):
                    self.set_status('后台请求尚未结束，请稍后退出')
                    event.ignore();return
        self.bank_settings.stop()
        event.accept()
