"""Parent queue for both title modes. Variants share their parent draft."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from threading import Event, Lock
from PySide6.QtCore import QThread,Signal
from . import RELEASE_VERSION, TITLE_CONTRACT_REVISION, pair_contract
from .families import family_groups,common_facts
from .ai_title_v065 import TitleDraftError
from .ai_title_v073 import generate_listing_v073
from .category_scope import scope_product
from .category_engine_v091 import PYJAMAS_CATEGORY,is_sleepwear_product,sleepwear_bank_from_catalogue
from .winter_category_v101 import CATEGORIES as WINTER_CATEGORIES, bank_from_catalogue
from .keyword_library_v102 import WINTER_CATEGORY
from .outerwear_policy_v123 import CATEGORY as OUTERWEAR_CATEGORY
from .title_v073 import COPY_MODE_V073 as COPY_MODE, VERSION_V087 as WRITER_VERSION, too_similar
from .llm import AIBalanceError, reset_balance_block
from .title_global_v093 import TITLE_MIN, TITLE_MAX, length_issues
from .title_policy_v133 import final_result_issues
from .title_v063 import COPY_MODE_V063  # legacy drafts remain readable
from .testlog_v078 import track_task, event as test_event, log_path

# Short-pair engine switch: 'v150' = closed-envelope vision tags + local
# controlled composition (model only emits tags, local bank slots assemble);
# 'v142' = legacy model-chosen phrases. Kimi hosted backend still routes to v142.
SHORT_PAIR_ENGINE = 'v150'

class GenerateWorker(QThread):
    progress=Signal(int,int,int,str)
    log=Signal(str)
    ended=Signal(int,str)
    bank_warning=Signal(str)

    def __init__(self,store,task_id,skus,config,force=False,parent=None,
                 selected_categories=None,fallback_locale='en_GB',selected_library_ids=None,
                 mode='long',backend='deepseek',kimi_cfg=None,use_xiyou_system=False,word_repo=None):
        super().__init__(parent)
        self.store=store;self.task_id=task_id;self.skus=list(dict.fromkeys(skus))
        self.config=config;self.force=force
        self.selected_categories=list(selected_categories or [])
        self.fallback_locale=fallback_locale
        self._category_only = selected_library_ids is None
        self.de_external = {}
        self.selected_library_ids=list(selected_library_ids or [])
        self.use_xiyou_system=bool(use_xiyou_system)
        self.word_repo=word_repo
        self.de_aba = {}
        self._de_board = {}
        self._de_candidates = []
        self._de_matches = {}
        self._plan_de_batch = False
        self.mode=mode
        self.backend=backend  # 'deepseek' compatible direct call or 'kimi' hosted agent
        self.kimi_cfg=kimi_cfg
        self.families=family_groups(store.products())
        self.resumable=Event();self.resumable.set();self.cancelled=Event();self.quota_exhausted=Event()
        self._title_lock=Lock();self._reserved_titles={}
        self._allocation_lock = Lock()

    def pause(self):
        self.resumable.clear();self.store.set_task_status(self.task_id,'暂停')

    def resume(self):
        self.resumable.set();self.store.set_task_status(self.task_id,'运行中')

    def cancel(self):
        self.cancelled.set();self.resumable.set()

    def process_one(self,sku,kw_rows):
        with track_task(self.task_id,sku):
            test_event('task_start',writer_rule_version=WRITER_VERSION,
                       release=RELEASE_VERSION,image_attribute_audit_enabled=True)
            try:
                status,detail=self._process_one(sku,kw_rows)
            except Exception as exc:
                test_event('result',status='失败',detail=str(exc)[:700],
                           exception_type=type(exc).__name__)
                raise
            if status == '待分配':
                return status, detail
            return self._verified_result(sku, status, detail)

    def _verified_result(self, sku, status, detail):
        if status=='完成':
            saved=self.store.draft(sku) or {}
            saved_assigned=saved.get('assigned') or {}
            if pair_contract.is_pair(saved_assigned):
                fresh=pair_contract.errors(saved.get('title'), saved.get('bullets'), saved_assigned)
            else:
                fresh=final_result_issues(saved.get('title',''),saved_assigned,
                    [] if saved.get('approved') else saved.get('issues') or [])
            blocking=[x for x in fresh if str(x).startswith('错误：')]
            if blocking:
                status,detail='失败','统一终审未通过：'+blocking[0]
        test_event('result',status=status,detail=detail)
        return status,detail

    def _process_one(self,sku,kw_rows):
        self.resumable.wait()
        if self.cancelled.is_set():return '跳过',('API余额不足，未继续调用' if self.quota_exhausted.is_set() else '任务已停止')
        members=self.families.get(sku,[])
        if not members:return '失败','找不到主体及关联变体商品'
        # All categories share the same product/keyword/batch UI. The batch-selected
        # category selects the policy; a pyjama must never be run as a sweatshirt.
        group=common_facts(members,sku)
        use_v150 = self.mode == 'short_pair' and SHORT_PAIR_ENGINE == 'v150' and self.backend != 'kimi'
        if use_v150 and self.selected_library_ids and not kw_rows:
            return '失败','所选源词库没有可用词，请在「词库识别与校正」查看待确认词，或补充词库'
        group,scoped_bank=scope_product(group,kw_rows,self.selected_categories,self.fallback_locale,
                                        require_pair=not use_v150)
        from .learning_memory_v135 import active_memory
        with active_memory(self.store,group['selected_keyword_category'],
                           group.get('attributes',{}).get('site_locale','en_GB'),sku):
            return self._process_scoped(sku,members,group,scoped_bank,kw_rows)

    def _process_scoped(self,sku,members,group,scoped_bank,kw_rows):
        if self.mode=='short_pair':
            return self._process_short_pair(sku,members,group,scoped_bank)
        if group['selected_keyword_category']==PYJAMAS_CATEGORY:
            return self._process_pyjamas(sku,members,scoped_bank)
        if group['selected_keyword_category']==OUTERWEAR_CATEGORY:
            return self._process_outerwear(sku,members,scoped_bank)
        if group['selected_keyword_category'] in WINTER_CATEGORIES or group['selected_keyword_category']==WINTER_CATEGORY:
            return self._process_winter(sku,members,scoped_bank,group['selected_keyword_category'])
        existing=self.store.draft(sku)
        if existing and existing['approved'] and existing.get('assigned',{}).get('copy_mode') == COPY_MODE and existing.get('assigned',{}).get('writer_rule_version') == WRITER_VERSION and not self.force:
            return '完成','保留主体商品已审核结果（变体共用）'
        self.store.set_item(self.task_id,sku,'运行中')
        group=common_facts(members,sku)
        group,bank=scope_product(group,kw_rows,self.selected_categories,self.fallback_locale)
        from .title_v063 import banks_by_role
        bank_roles=banks_by_role(bank)
        test_event('bank_scope',catalogue_rows=len(bank),category=group.get('selected_keyword_category'),
                   attributes=len(bank_roles['attribute']),cores=len(bank_roles['core']),
                   longtails=len(bank_roles['longtails']),main_image_count=min(1,len(group.get('images') or [])))
        self.log.emit(f'{sku}：已读取当前品类词库 {len(bank)} 条；长尾 {len(bank_roles["longtails"])} / 属性 {len(bank_roles["attribute"])} / 核心词 {len(bank_roles["core"])}；送AI识图 {min(1,len(group.get("images") or []))} 张（代表图SKU：{group.get("image_representative_sku") or sku}）。AI识图并匹配词库，亦可提出有主图证据的新增属性/商品词；标题由软件审核后组合。')
        others=self.store.drafts()
        existing=next((x for x in others if x.get('sku')==sku),None)
        locale=group.get('attributes',{}).get('site_locale','en_GB')
        examples=self.store.examples(group.get('category',''),locale,3)
        try:
            title,_,assigned,issues=generate_listing_v073(self.config,group,bank,others,examples,store=self.store,v081=True,v082=True,v083=True,v084=True,v085=True,v086=True,v087=True)
        except AIBalanceError as exc:
            self.quota_exhausted.set();self.cancelled.set()
            return '失败', str(exc)
        except TitleDraftError as exc:
            c=exc.candidate
            test_event('draft_failure',title=c.get('title',''),
                       title_characters=len(c.get('title','')),
                       issues=(c.get('issues') or [])[:12],
                       diagnostics=(c.get('assigned') or {}).get('bank_diagnostics') or {},
                       reason=str(exc)[:550])
            # A short/overlong candidate must not reserve a title or overwrite
            # an existing draft. Report the actual catalogue match counts.
            if length_issues(c.get('title','')) or c.get('title','')!=' '.join(str(c.get('title','')).split()):
                a=c.get('assigned') or {};d=a.get('bank_diagnostics') or {}
                return '失败',(f'AI已完成图片识别和词库匹配，但软件组合仅 {len(c.get("title", ""))} 字符，目标{TITLE_MIN}–{TITLE_MAX}；'
                    f'属性目录 {d.get("attribute_catalog",0)} / 匹配属性 {d.get("matched_attributes",0)}；'
                    f'核心词目录 {d.get("core_catalog",0)} / 匹配核心词 {d.get("matched_core_terms",0)}；'
                    f'补充长尾匹配 {d.get("matched_supporting_longtails",0)}；'
                    f'补充匹配轮次 {d.get("supplemental_match_passes",0)}。'
                    f'具体诊断：{str(exc)}；未覆盖已有标题。')
            with self._title_lock:
                conflicting=next((other for other,t in self._reserved_titles.items()
                                  if other!=sku and too_similar(t,c.get('title',''))),None)
                # A REJECTED draft must never reserve the title and poison subsequent SKUs.
            if conflicting:
                return '失败',f'与主体 {conflicting} 标题相同或高度近似，未保存重复文案'
            if existing and existing.get('approved'):
                return '失败','本次AI标题未通过来源/质量审核；已保留此前人工确认的标题，未覆盖它'
            c['assigned']['selected_keyword_category']=group['selected_keyword_category']
            c['assigned']['selected_site_locale']=locale
            c['assigned']['title_contract_revision']=TITLE_CONTRACT_REVISION
            c['assigned']['release_version']=RELEASE_VERSION
            self.store.save_draft(sku,c['title'],[],c['assigned'],c['issues'],approved=False)
            return '失败',str(exc)
        issues=final_result_issues(title,assigned,issues)
        if length_issues(title) or title!=' '.join(str(title or '').split()):
            test_event('title_v133_rejected',title_characters=len(title or ''),issues=issues,category=group.get('selected_keyword_category'))
            return '失败','字符数或空格格式未通过统一终审；保留已有标题；'+issues[0]
        hard=[x for x in issues if x.startswith('错误：')]
        if hard:
            # Never reserve or overwrite a human-approved draft on any failure.
            if existing and existing.get('approved'):
                return '失败','本次标题存在审核错误；保留此前人工确认的标题'
            assigned['selected_keyword_category']=group['selected_keyword_category']
            assigned['selected_site_locale']=locale
            assigned['title_contract_revision']=TITLE_CONTRACT_REVISION
            assigned['release_version']=RELEASE_VERSION
            self.store.save_draft(sku,title,[],assigned,issues,approved=False)
            return '失败',f'草稿保留但有 {len(hard)} 项硬规则错误，禁止导出'
        with self._title_lock:
            conflicting=next((other for other,t in self._reserved_titles.items()
                              if other!=sku and too_similar(t,title)),None)
            if not conflicting:self._reserved_titles[sku]=title
        if conflicting:
            return '失败',f'标题与主体 {conflicting} 高度相似；拒绝覆盖，请核实商品区别'
        assigned['selected_keyword_category']=group['selected_keyword_category']
        assigned['selected_site_locale']=locale
        assigned['title_contract_revision']=TITLE_CONTRACT_REVISION
        assigned['release_version']=RELEASE_VERSION
        self.store.save_draft(sku,title,[],assigned,issues,approved=False)
        return '完成',f'主体及 {len(members)-1} 个变体共用文案；{len(issues)} 项人工确认提醒'

    def _process_short_pair(self,sku,members,group,scoped_bank):
        """v150 tag-controlled local compose (or v142 legacy), into the review loop."""
        old=self.store.draft(sku)
        if old and old.get('approved'):
            return '完成','保留已确认的主体短标题亮点（变体共用）'
        self.store.set_item(self.task_id,sku,'运行中')
        cat = group.get('selected_keyword_category')
        use_v150 = SHORT_PAIR_ENGINE == 'v150' and self.backend != 'kimi'
        if not use_v150 and cat == 'DE男士运动鞋':
            return '失败','德国男士运动鞋短标题请使用 DeepSeek 兼容直连'
        if use_v150:
            from .short_pair_v150 import run_tagged_pair, prepare_tags
            from .uk_facts import CATEGORIES
            from . import de_shoes, uk_upper
            try:
                if cat in CATEGORIES or cat in uk_upper.CATEGORIES or cat == de_shoes.CATEGORY:
                    from .uk_vision import observe
                    if cat == de_shoes.CATEGORY:
                        from .de_allocation import Plan
                        from .de_shoes import source_heads
                        from .de_footwear import FactPlan
                        parent = next((m for m in members if m['sku'] == sku), {})
                        group['search_reference'] = (parent.get('attributes') or {}).get('原德语标题', '')
                        if len(source_heads(scoped_bank)) < 2:
                            return '失败','没有足够的德语鞋类大词，未调用识图'
                        from . import de_suggestions, de_traffic
                        group['de_suggestions'] = de_suggestions.load(self.store)
                        group['allow_xiyou'] = self.use_xiyou_system
                        group['de_external'] = self.de_external
                        group['de_traffic'] = de_traffic.load(self.store)
                        group['de_aba'] = self.de_aba
                    else:
                        from .uk_slots import compose
                    from .uk_facts import family_sizes
                    from .keywords import normalized
                    obs, meta = observe(self.config, group, members, self.store)
                    status = '复用识图缓存' if meta['cache_hit'] else '完成识图'
                    self.log.emit(f"{sku} {status}，同款 {meta['image_count']} 张图，准备标题和亮点候选")
                    if cat == de_shoes.CATEGORY:
                        if check := meta.get('shoe_review'):
                            result = '仅保留共同结构' if obs['category'] == 'neutral' else (
                                '已核实鞋型' if check['accepted'] else '未能核实鞋型')
                            self.log.emit(f"{sku} {check['reason']}，另取同款 {check['additional_images']} 张不同图片，{result}")
                        review = None if self.use_xiyou_system else lambda facts: self._review_expansion(sku, facts)
                        try:
                            plan = Plan.prepare(group, scoped_bank, obs, meta, review, config=self.config)
                        except AIBalanceError:
                            raise
                        except de_shoes.AIError as exc:
                            from .de_footwear import eligible
                            if not eligible(group.get('name', ''), obs):
                                raise
                            plan = FactPlan(group, obs, meta, source_heads(scoped_bank), str(exc), {})
                        if self._plan_de_batch:
                            self.log.emit(f'{sku} 有 {plan.pair_count} 种初始精准双长尾组合，等待跨款分配')
                            return '待分配', plan
                        return self._save_de_plan(sku, plan)
                    with self._allocation_lock:
                        highlights = {normalized(d['bullets'][0]) for d in self.store.drafts()
                                      if d['sku'] != sku and d.get('bullets') and
                                      d['assigned'].get('selected_keyword_category') == cat}
                        context = dict(group, family_sizes=family_sizes(members, sku))
                        rep = compose(context, scoped_bank, obs, meta, self._allocations(cat, sku),
                                      highlights, self.backend)
                        return self._save_pair(sku, members, rep)
                self.log.emit(f'{sku}：v150 一张主图，{len(scoped_bank)} 条候选词，本地组装')
                prepared = prepare_tags(self.config, group)
                # Keep network calls concurrent. Allocate and persist together so no
                # second parent can choose from a stale snapshot during this batch.
                with self._allocation_lock:
                    titles, keywords, combos = self._allocations(cat, sku)
                    rep = run_tagged_pair(self.config, group, scoped_bank, backend=self.backend,
                                          store=self.store, prepared=prepared, reserved_titles=titles,
                                          reserved_keywords=keywords, reserved_combos=combos)
                    return self._save_pair(sku, members, rep)
            except AIBalanceError as exc:
                self.quota_exhausted.set();self.cancelled.set()
                return '失败',str(exc)
            except Exception as exc:
                return '失败',f'短标题亮点生成失败：{str(exc)[:300]}'
        else:
            from .short_pair_v142 import run_short_pair
            self.log.emit(f'{sku}：短标题亮点（后端 {self.backend}），词库 {len(scoped_bank)} 条；仅发送 1 张主图；本地预筛候选，单次出稿。')
            try:
                rep=run_short_pair(self.config,group,scoped_bank,backend=self.backend,
                                   store=self.store,kimi_cfg=self.kimi_cfg)
            except AIBalanceError as exc:
                self.quota_exhausted.set();self.cancelled.set()
                return '失败',str(exc)
            except Exception as exc:
                return '失败',f'短标题亮点生成失败：{str(exc)[:300]}'
            return self._save_pair(sku, members, rep)

    def _review_expansion(self, sku, facts):
        if not self._de_candidates:
            return
        from . import de_expansion
        try:
            hits = de_expansion.matches(facts, self._de_candidates)
            with self._allocation_lock:
                self._de_matches[sku] = hits
            self.log.emit(f'{sku} 西柚扩展池匹配 {len(hits)} 条，入稿另查本批授权、原词下拉和商品证据')
        except Exception:
            self.log.emit(f'{sku} 扩展候选比对失败，继续按上传词表生成')

    def _save_de_plan(self, sku, plan):
        from .de_shoes import CATEGORY
        from .keywords import normalized
        with self._allocation_lock:
            drafts = self.store.drafts()
            highlights = {normalized(d['bullets'][0]) for d in drafts
                          if d['sku'] != sku and d.get('bullets')
                          and (d.get('assigned') or {}).get('selected_keyword_category') == CATEGORY}
            reserved = self._allocations(CATEGORY, sku, drafts)
            rep = plan.compose(drafts, sku, reserved, highlights, self.backend, self.config)
            choice = plan.facts.get('ai_choice', {})
            if choice:
                self.log.emit(f"{sku} " + (choice.get('warning') or
                              f"AI 已从 {choice['count']} 条候选中选稿"))
            return self._save_pair(sku, self.families[sku], rep)

    def _save_pair(self, sku, members, rep):
        old = self.store.draft(sku)
        res=rep.get('result') or {}
        assigned=rep.get('assigned') or {}
        issues=list(res.get('issues') or [])
        title=res.get('title','') or ''
        highlight=res.get('highlight','') or ''
        if old and old.get('approved'):
            return '失败','已确认短标题亮点不会被新生成结果覆盖'
        if (assigned.get('composition_tier') == 'facts' and old and old['assigned'].get('search_queries')
                and not pair_contract.errors(old['title'], old['bullets'], old['assigned'])):
            return '完成', '本次仅有商品事实稿，保留已有核验长尾及亮点'
        if assigned.get('reference_only') and title.strip():
            if old and not old['assigned'].get('reference_only'):
                return '失败', '仅有待核词参考稿，保留原稿。' + assigned['fallback_reason']
            self.store.save_draft(sku, title, [], assigned, pair_contract.errors(title, [], assigned), approved=False)
            return '待核词', assigned['fallback_reason']
        if not title.strip() or not highlight.strip():
            # 模型未产出标题/亮点：不落空壳草稿，避免审核列表出现无内容条目，也不覆盖旧草稿。
            return '失败','短标题亮点未生成：模型未返回标题或亮点（云端未出稿或输出解析失败），本次未保存草稿'
        hard = pair_contract.errors(title, [highlight], assigned)
        if hard and assigned.get('selected_keyword_category') == 'DE男士运动鞋':
            return '失败','德国男鞋终审未通过，未保存新稿。' + hard[0]
        issues = list(dict.fromkeys(issues + hard))
        self.store.save_draft(sku,title,[highlight],assigned,issues,approved=False)
        if res.get('mechanical_pass') and not hard:
            strategy = assigned['strategy'] + ' · ' if assigned.get('composition_tier') else ''
            return '完成',strategy + f'主体及 {len(members)-1} 个变体共用短标题亮点；{len(issues)} 项人工确认提醒'
        return '失败','短标题亮点未通过基础审核：'+('；'.join(issues[:3]) or '无具体诊断')

    def _allocations(self, category, sku, drafts=None):
        """Successful saved drafts survive retries. Replacing one's own draft releases its slots."""
        from .keywords import normalized
        from .short_pair_v150 import cross_sku_is_shared_keyword
        from .uk_facts import REVISIONS
        from .uk_heads import shared_core_phrase
        from . import uk_upper, slot_writer, de_footwear
        titles, keywords, combos = set(), set(), set()
        for draft in self.store.drafts() if drafts is None else drafts:
            data = draft.get('assigned') or {}
            if (draft['sku'] == sku or data.get('selected_keyword_category') != category
                    or not str(data.get('writer_rule_version', '')).startswith('v150')
                    or (not draft['approved'] and (draft['issues'] or data.get('needs_human_review'))
                        and (data.get('writer_rule_version') not in (uk_upper.REVISION, slot_writer.REVISION, de_footwear.REVISION) or
                             pair_contract.errors(draft['title'], draft['bullets'], data)))):
                continue
            titles.add(normalized(draft['title']))
            if data.get('highlight_edited'):
                if data.get('writer_rule_version') in REVISIONS and draft.get('bullets'):
                    from .uk_audit import keyword_combo
                    combos.add(keyword_combo(draft['bullets'][0]))
                continue  # The original keyword groups no longer describe the edited text.
            groups = (data.get('selected_composition') or {}).get('cycle_groups') or []
            terms = [g['keyword'] for g in groups if g.get('keyword')]
            uk = data.get('writer_rule_version') in REVISIONS
            keywords.update(k for k in terms if not cross_sku_is_shared_keyword(k)
                            and not (uk and shared_core_phrase(k)))
            if terms:
                combos.add(frozenset(normalized(k) for k in terms))
                spec = (data.get('fact_evidence') or {}).get('slots') or {}
                if spec.get('locale') == 'DE':
                    combos.add(slot_writer.group_signature(
                        spec, ((g['keyword'], g.get('attributes', [])) for g in groups if g.get('keyword'))))
        return titles, keywords, combos

    def _batch_bank(self):
        if (self.mode == 'short_pair' and self.selected_categories == ['DE男士运动鞋']
                and not self.selected_library_ids):
            if not self._category_only:
                raise ValueError('请至少选择一份上传词表')
            # The flat keyword list drops workbook placements. Keep them even
            # when the user picked a category instead of individual files.
            self.selected_library_ids = [lib['id'] for lib in self.store.libraries()
                                         if lib['writing_category'] == self.selected_categories[0]]
        rows = (self.store.keywords_from_libraries(self.selected_library_ids, self.selected_categories[0])
                if self.selected_library_ids else self.store.keywords())
        if (self.mode=='short_pair' and self.backend!='kimi' and SHORT_PAIR_ENGINE=='v150'
                and self.selected_library_ids and len(self.selected_categories)==1):
            from .keyword_index import apply_to_bank
            rows=apply_to_bank(self.store,rows,self.selected_categories[0])
        from .keyword_semantics import SelectionRules
        rules = SelectionRules(self.store, self.selected_library_ids or [])
        board = {}
        german = (self.mode == 'short_pair' and self.selected_categories == ['DE男士运动鞋']
                  and self.backend != 'kimi' and SHORT_PAIR_ENGINE == 'v150')
        if german and not self.selected_library_ids:
            raise ValueError('缺少本批上传词表')
        if german and self.word_repo:
            from . import de_aba, de_suggestions
            try:
                board = self.word_repo.aba_board(de_aba.CATEGORY)
                self.de_aba = de_aba.active(board)
                if self.de_aba:
                    hits = self.de_aba.keys() & de_suggestions.uploaded(rows).keys()
                    checked = hits & de_suggestions.load(self.store).keys()
                    self.log.emit(f"西柚 ABA 周榜截至 {board['end']}，共 {len(self.de_aba)} 条，"
                                  f"命中上传主副长尾候选 {len(hits)} 条，其中已查下拉 {len(checked)} 条。")
                else:
                    self.log.emit('德国站 ABA 周榜为空或已过期，可在西柚词库管理中更新。')
                from . import de_expansion
                self._de_candidates = [r for r in de_expansion.candidates(
                    board, de_suggestions.uploaded(rows)) if r['query']]
            except Exception:
                board = {}
                self.log.emit('德国站 ABA 周榜不可用，本批按原词及商品证据选词。')
        if german:
            from . import de_sources
            selected = rules.filter_bank(rows)
            if not selected:
                return []
            if self.use_xiyou_system:
                self._de_board = board
                return selected
            merged, self.de_external = de_sources.build(
                selected, self.store, board, self.word_repo, self.use_xiyou_system,
                self.cancelled, self.log.emit)
            return rules.filter_bank(merged)
        if not self.use_xiyou_system:
            return rules.filter_bank(rows)
        from .shared_bank import supplement
        try:
            if len(self.selected_categories) != 1 or self.word_repo is None:
                raise ValueError('请在关键词库页配置西柚连接并选择一个类目')
            merged, key, count, status = supplement(rows, self.word_repo, self.selected_categories[0],
                                                     self.fallback_locale)
            self.log.emit(f"西柚 {key} 已加入 {count} 条，合并后 {len(merged)} 条，有效至 {status['expires_at']}")
        except Exception as exc:
            message = f'{exc}。本批仅使用上传词库。'
            self.log.emit(message)
            self.bank_warning.emit(message)
            merged = rows
        return rules.filter_bank(merged)

    def _process_outerwear(self,sku,members,scoped_bank):
        """Existing task/parent grouping, independent outerwear source + photo review."""
        from .outerwear_sources_v123 import bank_from_catalogue
        from .outerwear_v123 import generate_outerwear_listing
        old=self.store.draft(sku)
        if old and old.get('approved') and not self.force:
            return '完成','保留已确认的主体标题（变体共用）'
        group=common_facts(members,sku)
        group['family_members']=members
        group['attributes']=dict(group.get('attributes') or {})
        group['attributes']['site_locale']='en_GB'
        bank=bank_from_catalogue(scoped_bank)
        if not bank:return '失败','UK女士外套没有选中的有效关键词，需在原关键词页导入两份外套词表'
        if not (group.get('image_candidates') or group.get('images')):
            return '失败','没有当前SKU可用的商品图片链接；不能从旧标题推断外套款式'
        self.store.set_item(self.task_id,sku,'运行中')
        self.log.emit(f'{sku}：UK女士外套 {RELEASE_VERSION}，词库 {len(bank)} 条；'
                      '同一代表SKU最多三图且允许部分图片失败；优先原生属性/长尾提取，双长尾＋标准循环。')
        title,assigned,issues=generate_outerwear_listing(self.config,group,bank)
        assigned['family_skus']=[m.get('sku') for m in members if m.get('sku')]
        assigned['image_representative_sku']=group.get('image_representative_sku') or sku
        assigned['title_contract_revision']=TITLE_CONTRACT_REVISION
        assigned['release_version']=RELEASE_VERSION
        if old and old.get('approved'):
            return '失败','已确认标题不会被新生成结果覆盖'
        if not title:
            diagnosis=(assigned.get('composition_diagnostics') or {}).get('reason','未知生成失败')
            test_event('outerwear_title_failure',sku=sku,reason=diagnosis)
            return '失败','外套搜索无合规标题：'+diagnosis
        issues=final_result_issues(title,assigned,issues)
        if length_issues(title) or title!=' '.join(str(title or '').split()):
            test_event('title_v133_rejected',title_characters=len(title or ''),issues=issues,category=OUTERWEAR_CATEGORY)
            return '失败','外套标题长度或空格未通过；未覆盖已有标题：'+issues[0]
        self.store.save_draft(sku,title,[],assigned,issues,approved=False)
        errors=[x for x in issues if str(x).startswith('错误：')]
        if errors:return '失败',f'已保存未通过审核的外套草稿；{len(errors)}项结构或事实错误：{errors[0]}'
        return '完成',f'外套主体及{len(members)-1}个变体共用标题；{len(title)}字符；独立审核通过'

    def _process_winter(self,sku,members,scoped_bank,category):
        """Existing batch page and family grouping, three separate trousers policies."""
        from .winter_bottoms_v101 import generate_winter_listing
        current=self.store.draft(sku)
        if current and current.get('approved') and not self.force:
            return '完成','保留原已人工确认的标题'
        group=common_facts(members,sku)
        # Only the UK thermal-bottoms task uses three photos. The shared
        # common_facts() still returns ONE main image for every other category.
        if category==WINTER_CATEGORY:
            from .winter_image_policy_v104 import winter_three_images
            photo_selection=winter_three_images(members,group.get('image_representative_sku') or sku)
            group['images']=photo_selection['images']
            group['image_candidates']=photo_selection['candidate_urls']
            group['image_representative_sku']=photo_selection['representative_sku']
            group['image_selection']=photo_selection
        group['family_members']=members
        group['attributes']=dict(group.get('attributes') or {})
        group['attributes']['site_locale']='en_GB'
        if not (group.get('image_candidates') or group.get('images')):
            return '失败','该主体未提供任何同款商品图片链接，无法完成真实视觉识别' 
        bank=bank_from_catalogue(scoped_bank,category)
        if not bank:
            return '失败',f'{category} 没有有效词库记录，请在原关键词库导入保暖裤新旧词表'
        self.store.set_item(self.task_id,sku,'运行中')
        self.log.emit(f'{sku}：{category} {RELEASE_VERSION}；{len(bank)}条当前类目词库候选；'
                      f'同一SKU最多尝试3张图片（{group["image_representative_sku"]}，允许成功1-2张继续）；' +
                      ('保暖类目语义已绑定；' if category==WINTER_CATEGORY else '') +
                      '标题必须180–195字符且以核心词结尾。')
        if category==WINTER_CATEGORY:
            test_event('winter_three_image_selection',category=category,sku=sku,
                       representative_sku=group['image_representative_sku'],
                       images_count=len(group['images']),images=group['images'],
                       fallback_links=group.get('image_candidates',[]),target_count=3)
        title,assigned,issues=generate_winter_listing(self.config,group,bank,category)
        assigned['family_skus']=[m.get('sku') for m in members if m.get('sku')]
        assigned['image_representative_sku']=group.get('image_representative_sku') or sku
        if current and current.get('approved'):
            return '失败','本次结果不覆盖原人工确认标题'
        assigned['title_contract_revision']=TITLE_CONTRACT_REVISION
        assigned['release_version']=RELEASE_VERSION
        issues=final_result_issues(title,assigned,issues)
        if length_issues(title) or title!=' '.join(str(title or '').split()):
            test_event('title_v133_rejected',title_characters=len(title or ''),issues=issues,category=category,diagnostics=assigned.get('composition_diagnostics') or {})
            return '失败','未生成长度合规标题；未覆盖已有标题：'+issues[0]
        self.store.save_draft(sku,title,[],assigned,issues,approved=False)
        diagnostics=assigned.get('composition_diagnostics') or {}
        test_event('winter_bottoms_composition',category=category,chars=len(title),
          verified_visual_signatures=[x.get('signature_key') for x in assigned.get('verified_visual_signatures') or []],
          keyword_bank=len(bank),category_review_required=assigned.get('category_review_required'),
          compared_compositions=diagnostics.get('evaluated_compositions',0),
          candidate_pairs=diagnostics.get('scored_longtail_pairs',0),
          selected_tails=[x.get('phrase') for x in
              (assigned.get('selected_composition') or {}).get('tails',[])],
          attribute_source_counts=(assigned.get('selected_composition') or {}).get('attribute_source_counts',{}),
          attribute_bank_scan=diagnostics.get('attribute_sources',{}),
          inspection_images_sent=assigned.get('inspection_image_count'),
          inspection_failed_links=assigned.get('inspection_failed_links') or [],
          issues=issues[:12])
        errors=[x for x in issues if str(x).startswith('错误：')]
        if errors:
            return '失败',f'已保存可复核草稿（{len(title)}字符）；{len(errors)}项校验未通过：'+errors[0]
        return '完成',f'主体及{len(members)-1}个子SKU共用标题；{len(title)}字符；来源/双长尾/图片证据通过'

    def _process_pyjamas(self,sku,members,scoped_bank):
        from .sleepwear_v089 import VERSION,generate_pyjamas_listing
        current=self.store.draft(sku)
        if current and current.get('approved') and not self.force:
            return '完成','保留既有人工确认的睡衣标题'
        group=common_facts(members,sku)
        # The user explicitly selected the sleepwear keyword category in the
        # batch scope. Keep that selection; the visual policy may require manual
        # category review, but must not silently override the user's choice.
        # The first real child SKU image is selected by the shared family layer.
        group['family_members']=members
        group['attributes']=dict(group.get('attributes') or {})
        group['attributes']['site_locale']='en_GB'
        if not group.get('images'):return '失败','该主体没有主图，无法做真实视觉分析'
        bank=sleepwear_bank_from_catalogue(scoped_bank)
        if not bank:return '失败','睡衣品类词库为空，请从原关键词库页面导入睡衣词表'
        self.log.emit(f'{sku}：UK女士睡衣规则 {RELEASE_VERSION}，当前品类词库 {len(bank)} 条；'
                      '从现有商品管理关联主图，图片核验后生成自然英文标题。')
        self.store.set_item(self.task_id,sku,'运行中')
        title,assigned,issues=generate_pyjamas_listing(self.config,group,bank,self.store.drafts())
        assigned['family_skus']=[m.get('sku') for m in members if m.get('sku')]
        assigned['image_representative_sku']=group.get('image_representative_sku') or sku
        if current and current.get('approved'):
            return '失败','新生成标题不会覆盖已有人工确认的文案'
        assigned['title_contract_revision']=TITLE_CONTRACT_REVISION
        assigned['release_version']=RELEASE_VERSION
        issues=final_result_issues(title,assigned,issues)
        if not length_issues(title) and title==' '.join(str(title or '').split()):
            self.store.save_draft(sku,title,[],assigned,issues,approved=False)
        count=sum(str(x).startswith('错误：') for x in issues)
        audit=assigned.get('v095_pair_pool_audit') or {}
        diag=assigned.get('v095_composition_diagnostics') or {}
        test_event('sleepwear_composition',title_characters=len(title),
                   holiday_signal=audit.get('holiday_signal'),
                   theme_signal=audit.get('product_theme_signal'),
                   factual_rescue=diag.get('v097_factual_rescue_failure'),
                   category_review_required=assigned.get('v098_category_review_required',False),
                   paired_candidates=audit.get('pair_pool_scored'),
                   compared_pairs=diag.get('pairs_tested'),
                   valid_candidates=diag.get('valid_candidates',0),
                   selected_tails=assigned.get('v095_selected_primary_tails'),
                   failure_reason=diag.get('reason'),
                   draft_only=bool(assigned.get('v095_unfinished')),
                   factual_copy_options=(assigned.get('v097_fact_copy_diagnostics') or {}).get('valid_options'),
                   title_mode=('verified_photo_details' if assigned.get('v097_fact_plan') else 'sourced_double_longtail'),
                   selected_title=title,issues=issues,slot_groups=assigned.get('v095_slot_groups'),
                   independent_rejections=diag.get('independent_rejections'),search_budget_exhausted=diag.get('search_budget_exhausted'))
        self.log.emit(f'{sku}：照片核实两件套={audit.get("two_piece_verified",False)}；'
                      f'节日主题={audit.get("holiday_signal",{}).get("verified",[])}；'
                      f'商品热点={audit.get("product_theme_signal",{}).get("verified",[])}；'
                      f'合格候选双长尾={audit.get("pair_pool_scored",0)}组；'
                      f'实测组合={diag.get("pairs_tested",0)}组；'
                      f'同义重复过滤={diag.get("semantic_rejections",0)}次；'
                      f'最终两条长尾={assigned.get("v095_selected_primary_tails",[])}')
        if count:
            if length_issues(title) or title!=' '.join(str(title or '').split()):
                return '失败','未找到180–195字符合规标题，已记录诊断且未覆盖原稿：'+(issues[0] if issues else '搜索失败')
            # An accurate 180-195-character factual draft awaiting garment-
            # category confirmation is not a short/invalid-cycle failure.
            # Keep the non-success status until a human verifies the category,
            # but explain the *actual* blocker instead of blaming keywords.
            non_category_errors=[x for x in issues if str(x).startswith('错误：') and
                '图片仅证实宽泛家居服' not in str(x)]
            if assigned.get('v098_category_review_required') and not non_category_errors:
                return '失败',(f'已保存{len(title)}字符完整待核查草稿；标题词句已通过自动校验，'
                    '但AI只能确认家居服，不能自动确认睡衣；请人工核对实际类目，'
                    '确认后再审核标题。未冒充自动生成成功。')
            reason=str(diag.get('reason') or '')
            return '失败',(f'已保留可人工修改的草稿（{len(title)}字符），尚不符合180–195字符/循环要求；'
                         f'实际比较 {diag.get("pairs_tested",0)} 组双长尾，原因：{reason}；'
                         f'请在文案审核中查看草稿与诊断；不会覆盖已人工确认的标题。')
        return '完成',f'标题 {len(title)} 字符；需人工审核；错误 0 项；提醒 {len(issues)} 项'

    def _expand_de_plans(self, waiting, kw_rows):
        from . import de_slots, de_sources, de_suggestions, de_traffic
        from .llm import AIError
        from .de_allocation import Plan
        from .keyword_semantics import SelectionRules
        from .title_cycle import category_rows
        category = self.selected_categories[0]
        selected = category_rows(kw_rows, category)
        rules = SelectionRules(self.store, self.selected_library_ids)
        known, prior = de_sources.known(selected, self.store, self._de_board)
        known = rules.filter_bank(known)
        evidence = dict(allow_xiyou=True, de_external=prior, de_aba=self.de_aba,
                        de_suggestions=de_suggestions.load(self.store), de_traffic=de_traffic.load(self.store))
        profiles = []
        for sku in sorted(waiting):
            if self.cancelled.is_set():
                return
            old = waiting[sku]
            try:
                profiles.append(de_slots.prepare(dict(old.group, **evidence), known, old.obs))
            except (AIError, ValueError, KeyError, TypeError) as exc:
                self.log.emit(f'{sku} 已有补词预筛失败（{type(exc).__name__}），按上传原词查缺。')
                profiles.append(old.facts)
        origins = {}
        rows, external = de_sources.build(
            selected, self.store, self._de_board, self.word_repo,
            True, self.cancelled, self.log.emit, profiles, self.selected_library_ids, origins)
        if self.cancelled.is_set():
            return
        rows = rules.filter_bank(rows)
        evidence = dict(allow_xiyou=True, de_external=external, de_aba=self.de_aba, de_competitors=origins,
                        de_suggestions=de_suggestions.load(self.store), de_traffic=de_traffic.load(self.store))
        for sku, old in waiting.items():
            if self.cancelled.is_set():
                break
            # Reuse this SKU's image observation. Never issue a second vision request.
            try:
                updated = Plan.prepare(dict(old.group, **evidence), rows, old.obs, old.meta)
            except (AIError, ValueError, KeyError, TypeError) as exc:
                self.log.emit(f'{sku} 补词重排失败（{type(exc).__name__}），保留上传词表组合。')
                continue
            self._review_expansion(sku, updated.facts)
            waiting[sku] = updated
            extra = sum('external' in q for q in updated.facts['search_anchors'])
            self.log.emit(f'{sku} 有 {extra} 条西柚补词符合商品证据，精准双长尾组合 {updated.pair_count} 种。')

    def _batch_results(self, pool, kw_rows):
        waiting = {}
        self._plan_de_batch = (self.mode == 'short_pair' and (len(self.skus) > 1 or self.use_xiyou_system)
                               and self.selected_categories == ['DE男士运动鞋'])
        futures = {pool.submit(self.process_one, sku, kw_rows): sku for sku in self.skus}
        try:
            for future in as_completed(futures):
                sku = futures.pop(future)
                try:
                    status, detail = future.result()
                except Exception as exc:
                    status, detail = '失败', str(exc)
                if status == '待分配':
                    waiting[sku] = detail
                else:
                    yield sku, status, detail
        finally:
            self._plan_de_batch = False
        if waiting and self.use_xiyou_system and not self.cancelled.is_set():
            from .de_allocation import Plan
            ordinary = {k: v for k, v in waiting.items() if isinstance(v, Plan)}
            if ordinary:
                self._expand_de_plans(ordinary, kw_rows)
                waiting.update(ordinary)
        if self.mode == 'short_pair' and self.selected_categories == ['DE男士运动鞋']:
            import json
            from . import de_expansion
            try:
                self.store.save_setting(de_expansion.REVIEW, json.dumps(
                    dict(task=self.task_id, matches=self._de_matches), ensure_ascii=False))
            except Exception:
                self.log.emit('未能保存扩展候选比对，不影响正式出稿')
        # Allocation must not depend on network completion order. Each success
        # is audited and saved before its two queries can affect another SKU.
        for sku in sorted(waiting, key=lambda k: (waiting[k].allocation_order(), k)):
            self.resumable.wait()
            if self.cancelled.is_set():
                yield sku, '跳过', '任务已中止'
                continue
            with track_task(self.task_id, sku):
                try:
                    status, detail = self._save_de_plan(sku, waiting.pop(sku))
                    status, detail = self._verified_result(sku, status, detail)
                except AIBalanceError as exc:
                    self.quota_exhausted.set()
                    self.cancelled.set()
                    status, detail = '失败', str(exc)
                except Exception as exc:
                    status, detail = '失败', f'短标题亮点生成失败：{str(exc)[:300]}'
                    test_event('result', status=status, detail=detail)
            yield sku, status, detail

    def run(self):
        total=len(self.skus);finished=failed=0
        completed = set()
        reset_balance_block(self.config)  # a new user-initiated batch may follow a top-up
        try:
            kw_rows = self._batch_bank()
            self.log.emit(f'任务 #{self.task_id}：{total} 组主体商品；选用{len(self.selected_library_ids)}份源词库；并发 {self.config.concurrency}；每组独立生成并校验（不按变体重复生成）')
            with ThreadPoolExecutor(max_workers=max(1,min(self.config.concurrency,10))) as pool:
                for sku, status, detail in self._batch_results(pool, kw_rows):
                    if status in ('完成', '待核词'):
                        completed.add(sku)
                    if status=='失败':failed+=1
                    if status=='跳过':detail='余额不足，已跳过未开始的商品' if self.quota_exhausted.is_set() else '任务已中止'
                    self.store.set_item(self.task_id,sku,status,detail if status!='完成' else '')
                    finished+=1
                    self.progress.emit(finished,total,failed,f'{sku}：{detail}')
            status='余额不足已停止' if self.quota_exhausted.is_set() else ('已停止' if self.cancelled.is_set() else ('部分失败' if failed else '已完成'))
            if self.mode == 'short_pair' and self.selected_categories == ['DE男士运动鞋']:
                from .de_allocation import batch_summary
                self.log.emit(batch_summary((d for d in self.store.drafts() if d['sku'] in completed), total))
            self.store.set_task_status(self.task_id,status);self.ended.emit(self.task_id,status)
        except Exception as exc:
            self.store.set_task_status(self.task_id,'异常终止')
            self.ended.emit(self.task_id,'异常终止：'+str(exc))
