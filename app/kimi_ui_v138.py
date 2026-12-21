"""Modal experiment within page eight. Kimi API key stays in dialog memory."""
from __future__ import annotations
import json
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QApplication,QDialog,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QMessageBox,QPlainTextEdit,QPushButton,QVBoxLayout,QFileDialog)
from .kimi_hosted_v138 import Config,new_probe,verify_memory,generate,PROBE_LABEL,infer_category,SessionRegistry,default_session_registry_path,inspect_pending_sessions
from .families import family_groups,common_facts
from .title_cycle import category_locale
from .keyword_library_v102 import WINTER_CATEGORY

class KimiDialog(QDialog):
    def __init__(self,main):
        super().__init__(main);self.main=main;self.job=None;self.report=None;self._close_requested=False
        self.setWindowTitle('C｜Kimi托管智能体 · 云端记忆验证与短标题亮点');self.resize(940,780)
        lay=QVBoxLayout(self)
        note=QLabel('独立实验，不写入正式文案。Kimi Key 与原 DeepSeek 配置分离。先在同项目创建智能体及环境，填入ID。API连接/验证/生成会产生真实费用；商品图会上传到该项目，云端会话与图片需在平台管理。');note.setWordWrap(True);lay.addWidget(note)
        form=QFormLayout();self.edits={}
        for key,label,default in [('api_key','Kimi API Key',''),('agent_id','智能体 ID',''),('environment_id','执行环境 ID',''),('memory_id','记忆库 ID',''),('memory_name','记忆库名称（精确）','标题用量token'),('rule_path','规则文件路径','data_1'),('probe','随机校验码（本地比较）','')]:
            w=QLineEdit(main.kimi_key138 if key=='api_key' else main.store.setting('kimi138_'+key,default));self.edits[key]=w
            if key=='api_key':w.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow(label,w)
        lay.addLayout(form)
        tip=QLabel('首次：点击生成校验码（自动复制整行），在Kimi控制台编辑 data_1，把复制内容放在文件第一行，保留全部规则，保存。此值不加入模型请求。不要把校验码放进README或智能体提示词。');tip.setWordWrap(True);lay.addWidget(tip)
        row=QHBoxLayout();self.buttons=[]
        def add(label,fn):
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b);self.buttons.append(b);return b
        add('生成校验码并复制',self.marker);add('保存配置',self.save);add('测试记忆库（付费）',lambda:self.start(False));add('生成当前SKU（付费）',lambda:self.start(True));self.save_btn=add('保存报告',self.save_report);self.save_btn.setEnabled(False);add('清除本地会话缓存',self.clear_sessions);lay.addLayout(row)
        self.status=QLabel('尚未验证');self.status.setWordWrap(True);lay.addWidget(self.status)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);lay.addWidget(self.output,1)
        self.context=QLabel('当前商品：'+main.exp_sku.text()+' | '+main.exp_scope_label.text());self.context.setWordWrap(True);lay.addWidget(self.context)
        close_row=QHBoxLayout();self.recover_btn=QPushButton('检查超时会话');self.recover_btn.clicked.connect(self.recover_pending);self.buttons.append(self.recover_btn);close_row.addWidget(self.recover_btn);close_row.addStretch(1)
        self.close_btn=QPushButton('关闭窗口');self.close_btn.clicked.connect(self.request_close);close_row.addWidget(self.close_btn)
        lay.addLayout(close_row)
    def marker(self):
        if self.edits['probe'].text() and QMessageBox.question(self,'更换校验码','新校验码必须重新写入Kimi规则文件，旧验证不再有效。继续？')!=QMessageBox.StandardButton.Yes:return
        self.edits['probe'].setText(new_probe());QApplication.clipboard().setText(PROBE_LABEL+'='+self.edits['probe'].text());self.save();self.status.setText('已复制校验行，请粘贴到规则文件第一行并保存（仅云端文件与本机知道此值）。')
    def cfg(self):return Config(**{k:v.text().strip() for k,v in self.edits.items()})
    def save(self):
        for k,v in self.edits.items():
            if k=='api_key':self.main.kimi_key138=v.text().strip()
            else:self.main.store.save_setting('kimi138_'+k,v.text().strip())
    def clear_sessions(self):
        if self.job is not None or self.main.exp_running:
            QMessageBox.information(self,'任务运行中','请等待当前任务结束后再清除会话缓存。');return
        answer=QMessageBox.question(self,'清除本地会话缓存',
            '只清除本机保存的会话ID映射，不会删除Kimi云端会话、图片或记忆库。下一次生成将新建会话并重新读取规则。如果上一次超时或限流，请先在Kimi控制台确认旧会话已停止，避免重复付费。规则文件更新后应执行此操作。普通超时优先使用「检查超时会话」，无需清除已验证会话。继续？')
        if answer!=QMessageBox.StandardButton.Yes:return
        SessionRegistry(default_session_registry_path()).clear()
        self.status.setText('本地会话缓存已清除；云端历史未删除。下次生成会建立新会话。')

    def recover_pending(self):
        if self.job or self.main.exp_running or (self.main.worker and self.main.worker.isRunning()):return
        try:
            cfg=self.cfg();cfg.validate()
            from functools import partial
            from .window import BackgroundCall
            self.report=None;self.output.clear();self.status.setText('查询云端会话状态，不提交新任务……')
            for b in self.buttons:b.setEnabled(False)
            for w in self.edits.values():w.setEnabled(False)
            self.main.exp_running=True
            self.job=BackgroundCall(partial(inspect_pending_sessions,cfg,registry_path=str(default_session_registry_path())),parent=self)
            self.job.done.connect(self.recovery_done);self.job.fail.connect(self.fail);self.job.finished.connect(self.finish);self.job.start()
        except Exception as exc:self.main.warn('检查会话失败',str(exc))
    def recovery_done(self,report):
        self.report=report;self.status.setText('仍有未结束的云端任务' if report.get('still_pending') else '无未结束任务锁；可继续生成。')
        self.output.setPlainText(json.dumps(report,ensure_ascii=False,indent=2));self.save_btn.setEnabled(True)

    def start(self,do_generate):
        m=self.main
        if self.job or m.exp_running or (m.worker and m.worker.isRunning()):return
        try:
            cfg=self.cfg();cfg.validate();args=[cfg]
            if do_generate:
                sku=m.exp_sku.text().strip();groups=family_groups(m.store.products());key=next((k for k,v in groups.items() if k==sku or any(x['sku']==sku for x in v)),None)
                if key is None:raise ValueError('请先在实验页输入有效SKU')
                if m.exp_scope is None:raise ValueError('请先在实验页选择商品类目与词库')
                cats,fallback,ids=m.exp_scope
                group=common_facts(groups[key],key)
                all_libraries=m.store.libraries();selected_libraries=[x for x in all_libraries if x['id'] in ids]
                # Site is selected by the user's writing scope, not guessed from a product image.
                selected_locale=category_locale(cats[0],fallback)
                selected_libraries=[x for x in selected_libraries if category_locale(x.get('writing_category'),fallback)==selected_locale]
                category,detection=infer_category(group,cats[0],selected_libraries)
                if category_locale(category,fallback)!='en_GB':raise ValueError('本次C实验仅验证UK类目；其他站点暂未接入对应语言审核')
                category_ids=[x['id'] for x in selected_libraries if x.get('writing_category')==category]
                if not category_ids:raise ValueError('识别类目为 '+category+'，但所选源词库没有该类目，请重新勾选对应词库')
                rows=m.store.keywords_from_libraries(category_ids,category)
                if not rows:raise ValueError('识别类目对应的词库为空')
                from .learning_memory_v135 import branch_for
                category_options={}
                for cat in sorted({str(x.get('writing_category') or '') for x in selected_libraries if x.get('writing_category')}):
                    branch=branch_for(cat)
                    cat_ids=[x['id'] for x in selected_libraries if x.get('writing_category')==cat]
                    if branch and cat_ids:
                        cat_rows=m.store.keywords_from_libraries(cat_ids,cat)
                        if cat_rows:
                            # Do not arbitrarily select between multiple distinct policy categories in one branch.
                            if branch in category_options:category_options[branch]=None
                            else:category_options[branch]={'category':cat,'rows':cat_rows}
                group['selected_keyword_category']=category;group['category_detection']=detection;group['attributes']['site_locale']='en_GB'
                if category==WINTER_CATEGORY:
                    from .winter_image_policy_v104 import winter_three_images
                    chosen=winter_three_images(groups[key],group.get('image_representative_sku') or key);group.update(images=chosen['images'],image_candidates=chosen['candidate_urls'])
                args.extend([group,rows]);desc=f'自动识别类目：{category}（{detection["method"]}）；匹配 {len(category_ids)} 份词库、{len(rows)} 条记录。优先复用同站点/类目/词库会话；最多3张图。类目冲突且有对应已选词库时可能自动重做一次，产生额外费用。'
            else:desc='仅创建新会话读取云端规则文件，校验码不发送，不上传商品或词库。'
            if QMessageBox.question(self,'Kimi付费调用',desc+'\n确定继续？')!=QMessageBox.StandardButton.Yes:return
            self.save();self.report=None;self.output.clear();self.status.setText('运行中：查找可复用会话、核对记忆与当前SKU……')
            for b in self.buttons:b.setEnabled(False)
            for w in self.edits.values():w.setEnabled(False)
            m.exp_running=True
            from .window import BackgroundCall
            if do_generate:
                from functools import partial
                fn=partial(generate,*args,registry_path=str(default_session_registry_path()),category_options=category_options)
                self.job=BackgroundCall(fn,parent=self)
            else:
                from functools import partial
                fn=partial(verify_memory,cfg,registry_path=str(default_session_registry_path()))
                self.job=BackgroundCall(fn,parent=self)
            self.job.done.connect(self.done);self.job.fail.connect(self.fail);self.job.finished.connect(self.finish);self.job.start()
        except Exception as exc:m.warn('Kimi配置/输入错误',str(exc))
    def done(self,report):
        self.report=report;v=report.get('verification',{});a=report.get('result')
        session=report.get('session') or {};self.status.setText(('记忆读取已验证' if v.get('verified') else '记忆读取未验证')+' | 会话：'+('复用' if session.get('reused') else '新建')+' | 服务器只读挂载：'+str(v.get('server_bound_read_only'))+' | 读文件证据：'+('历史已验证' if v.get('reused_session_proof') else str(v.get('actual_rule_read_event')))+' | 校验码匹配：'+str(v.get('random_marker_match'))+((' | 文案基础审核：'+('通过，待人工核图' if a.get('mechanical_pass') else '未通过')) if a else ''))
        self.output.setPlainText((f"标题（{a['characters']}字符）：{a['title']}\n亮点（{a['highlight_characters']}字符）：{a['highlight']}\n\n" if a else '')+json.dumps(report,ensure_ascii=False,indent=2,default=str));self.save_btn.setEnabled(True)
    def fail(self,error):self.status.setText('未验证 / 运行失败');self.output.setPlainText(str(error).replace(self.edits['api_key'].text(),'[REDACTED]') if self.edits['api_key'].text() else str(error))
    def finish(self):
        self.main.exp_running=False
        self.job=None
        for b in self.buttons:b.setEnabled(True)
        self.save_btn.setEnabled(self.report is not None)
        for w in self.edits.values():w.setEnabled(True)
        if self._close_requested:
            self.status.setText('本轮任务已结束，正在安全关闭窗口……')
            QTimer.singleShot(0,self._close_after_job)
    def save_report(self):
        if self.report:
            from .ai_experiment_v136 import save_report
            path,_=QFileDialog.getSaveFileName(self,'Kimi实验报告','Kimi_实验报告.json','JSON (*.json)')
            if path:self.main.guard(lambda:save_report(self.report,path))
    def request_close(self):
        # A running QThread is parented to this dialog; destroying the dialog
        # before the worker exits can crash Qt. Queue the close instead.
        if self.job is not None and self.job.isRunning():
            self._close_requested=True
            self.close_btn.setText('任务结束后自动关闭')
            self.status.setText('当前Kimi请求仍在后台运行。已安排本轮结束后自动关闭；不会重复发起请求。')
            return
        if self.job is not None:
            self._close_requested=True
            QTimer.singleShot(0,self._close_after_job)
            return
        self.save()
        super().reject()
    def _close_after_job(self):
        if not self._close_requested:return
        if self.job is not None and self.job.isRunning():return
        self._close_requested=False
        self.main.exp_running=False
        self.job=None
        self.save()
        super().reject()
    def reject(self):
        self.request_close()
    def closeEvent(self,event):
        if self.job is not None:
            self._close_requested=True
            if self.job.isRunning():
                self.close_btn.setText('任务结束后自动关闭')
                self.status.setText('当前Kimi请求仍在后台运行。已安排本轮结束后自动关闭；不会重复发起请求。')
            else:
                QTimer.singleShot(0,self._close_after_job)
            event.ignore()
            return
        self.save()
        event.accept()
