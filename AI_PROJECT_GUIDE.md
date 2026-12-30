> 0.10.91 德国男鞋新增 de_footwear.FactPlan。普通鞋优先走 de_allocation.Plan。图证允许而长尾不可用时才尝试商品事实稿。facts 不参与补词、词对和原词命中统计，参与跨款标题与亮点去重。审核按 REVISION、原词表来源和结构记录重建双字段。对照 de_slots.search_rank、de_competition.replacements 检查稀少词重用和三词竞争。季节与非季节的榜单排序键须同型。保留旧版 reference_only 的导出限制。

> 0.10.90 德国男鞋新快照含 joint_highlight。de_highlights.choose 为每个标题状态分配一条亮点，de_choice.shortlist 将整套候选交给模型。ai_choice.pairs 记录模型推荐，selected_composition.highlight_plan 记录采用的亮点及来源。扩写只使用同款属性，由 slot_writer.audit 同源重建。亮点的完整查询、两词词表基础短语和属性组合须区分展示，不计入标题双长尾数。旧快照和英国类目继续走原分支。

> 0.10.89 德国男鞋在 slot_writer._compose 选稿前调用 de_competition.replacements。Plan.reports 保留当批可用的周报，仅在内存用于同周比较。胜出的三词组合仍属 short，slots.comparison 保存换词证据。de_slots.keyword_titles 也在复核和导出时限制主副原词与后段必留属性。补位三词、旧稿和英国类目不需要比较记录。

> 0.10.88 de_dropdown._berlin 适配德国站购物入口、两种拒绝可选 Cookie 按钮和新版 glowDoneButton。不要将页面默认城市视作邮编核验。提交后及每次采集前以可见配送地 10115 为准。此版不改变德国男鞋四级组稿顺序。

> 0.10.87 德国男鞋按 strict、support、short、sample 依次组稿。short 只放宽第二段的长度，仍须通过 de_search.short_tail、词源、下拉、独立意图和商品依据检查。主长尾继续由 pair_contract.precise_tail 限制为四词以上，英国规则不变。de_slots.rank_needs 按 35/25/15/15/10 评分，保留 AI 的 buyer_order 和每个需求的 need_scores。补词后使用同一批商品事实与 AI 判断重新评分。旧草稿没有评分时仍按快照审核。

> 0.10.86 德国男鞋用 de_competitors 按源文件内容摘要保存 ASIN 单元格。仅在启用西柚补词且本批有缺口时，经 ManagedWordRepository 获取同类商品的德国站自然流量词。只允许 de_sources.build 把这些原词送入现有下拉和周报校验。competitors 仅供审核，不替代 uploaded_sources、external 或商品证据。反查结果按七天周期缓存，所选 ASIN 列表不变时轮换下一批。不得将竞品标题解析成商品属性。

> 0.10.85 德国男鞋由 de_slots.search_rank 区分开头优先级和同档排序因素，de_choice.shortlist 按完整原词开头轮流选取同优先级候选。de_slots.attempts 先在原档重试有证据的标题属性，再降档。slot_writer.compose_prepared 按档位记录失败原因，同档重试成功时保留审核说明。补充属性只能用于后段，不能替换原词。旧草稿通过保存的 slots 快照进行校验。

> 0.10.84 德国男鞋通过 de_choice.buyer_order 单独排序可核实的购买需求，再组装及选稿。Plan.group 在初筛、补词和重排间传递 buyer_order。不可把模型自拟信息作为事实。新稿的 slots.lead_first 要求从完整原词开始，单长尾后段可用来自所选词表的 supplementary_core，不可把这段计入 search_queries。旧快照仍用原来的开头校验。批次统计中的独立词对指 pair_diagnosis.matched，核对范围仅限本批可用原词。

> 0.10.83 德国男鞋补词先用 de_sources.known 和本批过滤规则预估缺口，de_discovery.priorities 优先查尚缺的鞋类词。月度关联查询仅复用线索，按大词和筛选片段去重。matching_needs 仅用于判断词段结构，组合和导出仍走 compatible_pair、词源授权和下拉核验。Halbschuhe 需要已确认低帮和具体结构属性。de_sources.review_gaps 从本机当前记录读取周报缺数示例，仅在开启补词的单长尾审核详情显示，不能写回草稿或开放表外词。

> 0.10.82 在 uk_vision.observe 内用 inspect_structure 对同组图片单独复核穿脱或轮廓，两者使用不同提示和缓存键。de_shoes.check_silhouette 控制轮廓复核适用范围。通过复核只开放词表已有的 Sneaker 作为可用长尾鞋类，de_slots.prepare 在 title_only 中排除亮点用途。de_slots.pair_diagnosis 按无序原词对统计两个方向，配对判断共用 compatible_pair，最终仍须通过 slot_writer 与 pair_contract。双长尾的原词使用次数在需求去重、ABA 和同季比较后生效。

> 0.10.81 德国站两条长尾均由 de_search.parse_query 解析，仍须包含 Herren，不接英文整条长尾。SEASON_HEADS 内的季节计入属性，新增鞋类只用于完整原词。de_dropdown.inspect 在短前缀未命中时才查较长前缀。uk_vision.observe 在一脚蹬与系带冲突且满足 de_shoes.check_bands 时独立复核固定横带，传原图不传品名，不与换图复核叠加。de_slots.prepare 排除争议表述，保留套脚入口。补词开关、原始词表、网页下拉和整套导出限制不变。

> 0.10.80 德国男鞋用 de_shoes.review_reason 判断是否换图。uk_vision.observe 仅在同一变体还有至少两张不同的新图时复核一次，复核单独缓存。de_shoes.reviewed 在不能确认具体品类时使用 neutral，de_slots.keyword_titles 限制为命中卖点的 Schuhe 单长尾。首组疑似靴款时 de_allocation.Plan.compose 最多生成参考稿。reference_query 仅供查看原词出处，不能计入 search_queries 或绕过 pair_contract.errors。西柚补词开关与上传词表核验保持一致。

> 0.10.79 德国男鞋在 de_slots.prepare 内先验证原词，再对品名和有效周榜同时命中的属性加一次 4 分。lift 需品名明示且有厚底证据，和 chunky 共用排重组。de_allocation.Plan.allocation_order 先分精准、互补，再分单词组，优先每档组合少的款式。record_usage 按两个需求的无序集合统计。de_slots.search_rank 返回优先条件与细节排序，de_choice.shortlist 按优先条件限制 AI 的可选范围。selected_composition.allocation_review 附带同档标题原词集合及低频替代核对结果，不改变批准和导出标准。

> 0.10.78 德国男鞋勾选西柚补词后，GenerateWorker._expand_de_plans 在所有商品完成识图后按批查询，单款也走该流程。de_discovery 按当前商品事实查关联词，缓存按月份、大词和筛选片段隔离。de_sources.build 统一复查网页下拉、周报原词和站点，重新应用本批禁用词与商品证据，复用识图后再分配。未勾选补词不触发关联查询，不允许旧缓存授予表外词权限。关联查询仅产生线索，不要将年度数据当成周报。de_traffic.sparse 用于排序和审核提醒，不改变双长尾分档。

> 0.10.77 德国男鞋的选词权限以当前批次为准，覆盖旧版要求。de_sources.build 只对勾选补词的批次开放西柚德国外部原词，须有精确排名或正搜索量证据、Amazon.de 网页下拉和商品事实。de_suggestions.verified 区分上传与西柚来源，pair_contract.errors 复核授权和词源。de_choice 只能返回已授权候选的排序。先去重和筛亮点，再请求模型。无可用完整稿时仅保存可溯源的 reference_only 参考稿，不能确认或导出。不得将某个用户的工作簿、查验结果、模型密钥或商品缓存打包。

> 0.10.76 德国男鞋可在 app/de_dropdown.py 直接核对独立浏览器中的可见建议。不要把接口返回值写为网页证据。范本档重复使用同一原词时可在其前放有上传位置的鞋类词和独立商品属性，记录在 selected_composition.opening，search_queries 仍然只有一条。交界处不得出现连续 Herren。验证、审核、跨款分配需保留这个区分。

> 0.10.75 德国男鞋改为分档出稿，覆盖下文“缺一不出稿”的规则。de_allocation.Plan 不再因首轮零组合提前失败。de_slots.attempts 和 slot_writer.compose_prepared 在本轮没有完整可用稿时依次尝试 strict、support、sample。每档都使用相同的商品事实、四词原词和下拉记录。互补档至少一段直接命中前三卖点，范本档只记录一条原词和独立的属性插槽。旧稿没有 tier 时按精准双长尾审核。确认和导出必须通过 pair_contract.errors 和 slot_writer.audit 的原档复核。

> 0.10.74 德国男鞋的双长尾须经过 app/de_slots.py 的 precision_issue 和 distinct_points。两段从各自原词的 attrs 和品类隐含属性直接匹配前三卖点，不接受后补属性、亮点或 ABA 流量替代。仅有季节、轻便、透气或休闲等宽泛限定的 Schuhe 不合格。通过 app/pair_contract.py 对旧稿作相同复核。其他站点仍共用原四词长度检查。

> 0.10.73 德国男鞋在 app/de_season.py 解析供货品名中的适用季节，按近 52 周原词周报的周三归月。至少两周返回排名、明细完整且截止日在过去 28 天内才加权。缺值不计零。app/de_slots.py 在合格双长尾之间比较同季覆盖、当前周榜及商品匹配等条件。正式词源和扩展候选仍隔离。旧记录没有 weekly 时保留原排序。app/de_shoes.py 增加鞋面穿脱结构识别要求，自建标题只可提示冲突或作为选词参考。

> 0.10.72 德国男鞋扩展池在 app/de_expansion.py 中单独比对。西柚补充周报随共享词库返回，不能并入 de_aba.active 的当前周榜。搜索建议接口记录不属于 de_suggestions 的网页下拉证据。扩展候选不得写入上传词表、生成插槽或正式标题，产品匹配只供本机复核。

> 0.10.71 德国男鞋多款批次由 app/de_allocation.py 在识图后统计可行双长尾组合。先分配选择少的款，按已保存稿里的两条原词和解析后的鞋类、属性统计跨款使用，排除当前 SKU。跨款偏好在 ABA 和商品条件之后生效。单款仍走同一个选词及终审流程。不得从近似下拉或换序词自动推导原词查验记录。

> 0.10.70 德国男鞋通过双长尾硬性校验后，依次比较完整原词组合、后补属性和亮点。app/de_slots.py 的 search_rank 不接受后补属性，detail_rank 单独比较新增需求。德国站已有周榜仍优先。保留同款范本原词开头，取消泛场景结尾加分。选稿详情按原词显示需求和搜索证据。旧稿按各自保存的词形与插槽复核。

> 0.10.69 德国男鞋在满足双长尾硬性要求后优先命中西柚 ABA 周榜。app/de_aba.py 按周整批写入西柚数据库，主机通过只读 /api/v1/aba 共享。普通西柚词库开关不影响读取缓存周榜。下拉查验、Excel 原词坐标和商品证据仍独立核验。app/de_traffic.py 的 52 周历史仅用于辅助排序，未返回的周不可记作零。

> 0.10.68 德国男鞋短标题强制两条独立原词。覆盖下文所有允许单长尾补属性出稿的旧版说明。每条至少四词，分别保留上传词表坐标、下拉记录及对应商品依据；两段不得重叠，除 Herren 外不得复用单词。配对失败时不生成新稿，不覆盖旧记录。历史单长尾或缺少双份证据的旧稿不能确认或导出。英国规则不变。

> 0.10.67 模型密钥由 app/model_credentials.py 读写当前用户的系统凭据。正式界面和付费复测共用 MainWindow.config()，无需将密钥回填到输入框。不要在脚本中保存、打印或请求粘贴密钥。保存普通设置不能清除凭据，更换地址时先清空对应会话。

> 0.10.66 德国男鞋沿用同款范本中有独立依据的属性次序及措辞，并优先用有依据的场景或季节收尾。先保证四词以上长尾独立命中、无重叠及卖点覆盖，不能为模仿范本引入未经核实的属性。审核界面显示原稿中与范本一致的后段属性 sample_matches。品名明确松紧系带且识图确认鞋带时，允许在同一亮点组内细化 Schnürschuhe 的系带类型，系带属性仍只占用一次。

> 0.10.65 德国男鞋按具体属性统计三项优先卖点。属性组只用于去重，纹路底不算厚底，普通系带不算松紧系带。优先在长尾和标题里覆盖卖点，再尝试使用亮点补足。审核页的 point_locations 展示原稿中各卖点的实际位置。

> 0.10.64 德国男鞋的 Schuhe 长尾可表达夏季轻便、轻便透气或免系带。轻便透气需品名明确且有网面依据，免系带需识图确认套脚、且未发现鞋带或拉链。户外款的 Schuhe 只能作副长尾，Trekking Schuhe 另需户外鞋型、登山或徒步品名及纹路底。新稿两条长尾除 Herren 外不得重复独立单词，旧稿按其保存的规则审核。审核页列明未选候选的词表位置、下拉前缀、配送地和序号。查验记录随本机数据保存，不随代码分发。

> 0.10.63 德国男鞋优先组合两条完整的四词以上长尾。两条均须匹配本批词表、德国站下拉记录和商品证据。允许共用 Herren，品类词及卖点组各自独立。保留整条词序，在 65–75 字符内补足卖点。两条都占用对应品类词和属性，若无法同时完成 110–125 字符亮点，回退单长尾并保留 fallback_reason。search_queries 按主副顺序保存两份证据，search_query 保留第一条以兼容旧界面。编辑与导出时按同一顺序检查。跨款亮点按品类词与所搭配的属性组去重，复用品类词组合扣差异分。鞋型有冲突时只采用无争议的称呼，提示人工核对。英国类目及历史草稿沿用旧规则。

> 0.10.62 德国男士运动鞋主长尾必须在当前上传词表中出现，并且有 Amazon.de 搜索框完整下拉查验记录。词序、连字符和变音符号不改，只忽略大小写及空白差异。优先核心词开头。标题按品类、属性和场景插槽组合，不为通顺追加连接词，亮点单独评估语序。历史草稿按原规则审核。

在「关键词库 → 导入德国站下拉记录」导入 UTF-8 JSON 数组。每条记录提供 site（Amazon.de）、phrase（下拉原文）、prefix（实际输入的未完成前缀）、rank（该次建议序号，从 1 开始）、observed（YYYY-MM-DD）和 delivery（页面所示配送地区）。记录仅代表该次观察，不表示流量、德国本土排名或永久有效。导入按原词保留最近日期，不上传用户数据。未匹配到记录的候选不得用于新稿；在审核页或任务提示中查看待查原词。跨设备需要另行导入查验文件，已存草稿保留当时证据。早期导入可能合并连字符和空格写法，如有歧义请重新导入原词表。

> 0.10.61 德国男士运动鞋优先核心词开头的四词以上完整词库长尾，优先核心词后接 Herren。Outdoor Schuhe 计作一个品类名称，Low Top Sneaker 归为修饰词开头。先核对商品、属性和来源，合规原词按原序使用。仅在没有能成稿的核心词开头长尾时采用其他原词并提示复核。透气和帆布只按明确品名取证。旧标题只帮助排序。新稿保留 search_query.head_first、original、sources、selected_composition.title_suffix 和品名证据。

> 0.10.60 仅修正插槽文案来源标注。标题开头长尾和其后属性分开说明。每条亮点标注整组命中、词库原词加属性或仅品类词有依据。新生成稿 cycle_groups 中 exact 仅在整组与所引原词一致时为真，旧稿该字段表示用了词库短语。

> 0.10.59 英国插槽过滤人群和修饰词倒序的原词，保留合规原词边界。主长尾后接一到两个可核对的细节。亮点每组可用一个大词带出两个不同属性。新草稿保存 descriptions 以便复核，旧版插槽按原规则还原。德国处理品名提到登山鞋或徒步鞋、识图未确认户外鞋型的情况时提示人工复核。带复核提示的有效插槽草稿也参加跨款去重。

> 0.10.58 英国女士裤装、上衣和外套的 DeepSeek 短标题亮点流程使用 uk_slots 与 slot_writer。保留各品类证据和大词适用性判断，标题首词组必须是至少四词且有具体商品属性的原始搜索词，保留原词顺序、来源和拼写记录。仅人群、品类及站点的短语不能当主长尾。缺少证据、词库或可用组合时提示复核，不自动切换回双长尾。旧版草稿仍按各自版本审核。

> 0.10.57 德国男鞋在主流程改用 de_slots 和 slot_writer。标题只有一条与商品证据相符的四词以上完整词库长尾，后接独立属性。亮点按可用证据分一至四组，每组使用不同品类词。编辑、确认和导出复核同一套证据。没有合适原词或组合时提示复核。历史草稿保留原规则。

> 0.10.56 德国男鞋优先使用上传词库和西柚德国男鞋库中与商品证据相符的完整搜索短语。de_search.py 逐词核对词义，在同一商品能生成合规文案时，四词以上原词优先于短语扩展，最后才使用旧双大词句式。自建表父体行产品名后空表头列的德语标题只在本地用作开头排序参考。搜索式标题不要求短横线，按 assigned.selected_composition.tails 保存两组，每组至少四词。第二组可以是结构描述，不能把它计为另一条已验证的搜索词。编辑和导出由 de_shoes.audit 依据原词和属性重新检查。西柚 DE男士运动鞋 独立于女鞋缓存，按该类目两个种子各查询一页，保留词库顺序，不推算搜索量。

> 0.10.55 德国男士运动鞋按可见属性、鞋型和词库支持选出最多三个不同类的卖点。首要卖点必须进入标题，缺证据或无法满足长度时转复核。权重是本地规则，不能当作实际搜索量。每组大词及句式最多比较 48 个合规长度且未被占用的亮点。审核页显示卖点及匹配词。德国男鞋、英国上装与现行英国裤装的标题两段各至少四个词，按空格分词，连字符复合词算一个，单独数字不计。旧草稿重新审核时也检查同一写作版本的四词要求。当前西柚系统词库未开放德国男鞋。

> 0.10.54 在 de_shoe_bank.py 区分德国男鞋双语表的关键词、场景和竞品资料。DE男士运动鞋由 uk_vision.observe 复用三图缓存机制，单独使用 de_shoes 的提示和标签。GenerateWorker 在识图前检查品名和词库，de_shoes.compose 与 audit 共享词形、属性和文案规则。回归见 tests/test_de_shoes.py。

> 0.10.53 将英文词库索引升级到 VERSION 6。keyword_index.backfill 保存与工作簿无关的识别结果，indexed_rows 按当前所选源词库应用场景、禁用词、人工确认与上下文建议。keyword_semantics.SelectionRules 在 GenerateWorker._batch_bank 合并西柚后过滤，临时建议不写入 keyword_decisions。普通表场景词和禁用词分别保存为属性和其他的子类。详情见 tests/test_keyword_semantics.py。

> 0.10.52 的 uk_quality.Selection 在原有四项大词优先级之后加入亮点句式检查，再比较整套分数。quality_review.version 为 2，旧版按原字段显示。备选只在同一标题下尝试去重，替换前使用 pair_contract.errors 复核，推荐稿与导出路径不变。新增裤装和上装句式对应 uk_grammar.DETAIL_ENDINGS 和 uk_upper_pair.clauses。回归见 tests/test_uk_flow.py。

> 0.10.51 的 UK 短标题流程由 uk_quality.Selection 在生成过程中评估整套候选。保留大词覆盖与分级优先级，按六项分数排序，通过 pair_contract.errors 复核后最多留三个不同标题。assigned.quality_review 保存原稿的候选和比较信息，展示时不重算人工编辑稿。见 tests/test_uk_quality.py。

> 0.10.50 在 UK 短标题组装前按本款已核实事实和可用词源分级。uk_head_grades.py 生成 fact_evidence.head_grades，uk_upper_pair.py 与 uk_pair.py 比较整套文案的不同词根数量与分级，source_notes 保留原稿词级。审核与导出从实际文案解析词根，历史草稿没有分级字段时沿用旧校验。回归用例见 tests/test_uk_head_grades.py。

> 0.10.49 的英文导入入口为 keyword_library_v102.read_upload。Store 在导入和数据库升级时维护 keyword_analysis，keyword_decisions 按本地英文词根存放建议与确认结果。keyword_review.IndexDialog 展示选定源词库，批量生成前 keyword_index.apply_to_bank 仅在受支持的 UK 短标题流程中使用人工确认的标准词映射。导入不发起网络请求，不给单品定级。测试见 tests/test_keyword_index.py。

> 当前补充说明见 [西柚词库使用说明](docs/西柚词库使用说明.md)。桌面端已接入独立 xiyou.db，批次合并在 GenerateWorker._batch_bank。UK 女士裤装、上衣及外套在 uk_vision.observe 中调用视觉模型。上装由 uk_upper.py 解析可见特征并匹配词库大词，uk_upper_pair.py 负责本地组合以及编辑和导出的复核。其他 v150 类目沿用 prepare_tags。在分配锁内读取已保存的同类目草稿去重。短标题审核与导出共同使用 app/pair_contract.py。下文的旧接口和待办以实际代码为准。

# JSZX 无敌标题王 · AI 交接与项目全景说明

> 最后更新：2026-12-23　对应版本：`app/__init__.py` = **0.10.56**
> 本文档面向任何接手本仓库的 AI / 开发者，目标是不依赖历史对话也能理解项目、找到真正生效的代码、按既定规则修改并验证。
> 规则类结论以**当前代码常量与用户最新口头确认为准**；历史 `README_v*.md` 只记录演进过程，部分长度/结构口径已被 v150 取代，不要直接照搬旧 README 的数字。

---

## 1. 项目是做什么的

面向亚马逊跨境电商运营的 **Windows 本地桌面应用**（PySide6），核心能力：

1. 导入商品源表 / 上架表与多套关键词词库（本地清洗词库 + 西柚洞察 MCP 系统词库）。
2. 按 SKU/父体（变体组）生成英国站（UK）等站点的商品**标题（Title）**与**亮点（Bullet Points / Key Product Features）**。
3. 生成结果落 SQLite 草稿，经内置审核/人工复核后导出到亚马逊上架表（`.xlsm/.xlsx/.csv`）。
4. 预留局域网共享词库服务、客户端只读词库仓储与 Gitee/Git 在线更新骨架。

当前主攻类目：**UK 女士保暖裤 / 打底裤（bottoms）**，并规划外套、睡衣及 DE/FR/IT 多语言站点。

生成路线有两代，务必区分：

- **英国女士裤装短标题与亮点**由 `worker.py` 调用 `uk_vision.observe` 读取同一 SKU 的最多三张图，再运行 `uk_pair.compose`。商品证据在 `uk_facts.py`，本地英文句式及反向解析在 `uk_grammar.py`，生成、编辑与导出统一经过 `pair_contract.py` 和 `uk_audit.py`。新旧规则版本均需审核。优先运行 `tests/test_uk_joint.py`、`tests/test_shared_bank.py` 和 `tests/test_sync_uk.py`。
- **其他 v150 类目**：`app/short_pair_v150.py` + `app/fact_compose_v150.py` + `app/bottoms_vocab_v150.py`，由 `app/worker.py` 的短对流程调用。不依赖大模型即可稳定出稿，下文旧版说明主要介绍此路径。
- **历史/实验链路**：Kimi/DeepSeek 等 LLM 生成（`app/llm.py`、`app/kimi_*.py`、`app/short_writer_v136.py`、`app/short_pair_v142.py` 等）与大量 `title_v0xx.py / policy_v0xx.py / *_v1xx.py` 版本化模块。它们仍被部分旧测试和旧类目（外套/睡衣/冬装约束求解）引用，但**不是保暖裤 v150 主路径**。修 bug 前先确认调用方，不要默认改最新版本号文件就是生效文件。

---

## 2. 运行、测试与环境

- 操作系统：Windows；Shell 为 PowerShell 7（**不要用 Bash 语法**，`&&` 仅 PS7+ 可用）。
- Python：64 位 3.11–3.13；项目虚拟环境在 `.venv\Scripts\python.exe`（3.12）。
- 一键启动：`PyCharm_直接运行.py`（会自动 relaunch 到 `.venv`）；等价于 `python main.py`。
- 运行依赖：`requirements_runtime.txt`（PySide6、openpyxl、httpx、beautifulsoup4、keyring、Pillow、xlrd、scipy）。

PowerShell 下跑测试（中文输出建议设 UTF-8）：

```powershell
cd "C:\Users\Administrator\Desktop\JSZX无敌标题王_v0.10.41_PyCharm"
$env:PYTHONUTF8=1
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

只跑短对/组装/worker 相关（改动 v150 后至少跑这些）：

```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests/test_v150_category_noun_cap.py `
  tests/test_v150_cross_sku_unique.py `
  tests/test_v150_tagged_pair.py `
  tests/test_v142_worker_short_pair.py `
  tests/test_v142_short_pair.py -q
```

### 已知测试基线（不是你引入的失败）

截至 2026-12-21，大范围子集
`pytest -k "v150 or title or worker or highlight or compose or short_pair or cross_sku or noun_cap"`
约 **199 passed / 22 failed**。22 个失败集中在旧链路：`test_v073/v079/v080/v081/v084/v091/v095/v096/v097/v098/v099/v101/v102/v126/v128/v129/v130`，已用 `git stash` 对比确认在本轮改动前同样失败，根因包括：

- 旧用例仍断言 180–195 字符长标题（v150 已改为 65–75）；
- 外套/睡衣/冬装旧约束与当前词库/夹具不匹配；
- `test_v095` 等使用 `https://example.invalid/...` 测试图链，真实下载失败抛 `AIError`；
- `tests/test_xiyou_system.py` 的 TTL 用例依赖“当天日期”，跨日期会失败。

**判断是否新增回归的方法**：把改动文件 `git stash push <file>` 后在同一用例复跑，再 `git stash pop`；不要凭失败数量想当然。

---

## 3. 目录与关键文件地图

```
项目根/
├─ main.py                     # GUI 入口：QApplication + MainWindow
├─ PyCharm_直接运行.py          # 带 .venv 自举与环境诊断的启动器
├─ requirements*.txt
├─ app/
│  ├─ window.py                # PySide6 主界面、选词/词库/任务交互（体量很大）
│  ├─ worker.py                # QThread 批处理；v150 短对编排、草稿落库、跨父体占用桶
│  ├─ store.py                 # SQLite 持久化（商品/词库/草稿/任务/设置/AI缓存）
│  ├─ excel_io.py              # xlsx/xlsm/csv 导入导出、表头识别
│  ├─ catalog.py / families.py # 商品、变体父子结构与类目
│  ├─ title_cycle.py           # 词库按类目读取：category_rows(keywords, 类目名)
│  ├─ keywords.py              # 分词 tokens / normalized / stem / STOP
│  ├─ prefilter_v078.py        # 预筛、类目/词库混库治理
│  ├─ fact_compose_v150.py     # 中文品名→结构化事实、事实译法/合成候选槽 build_slots
│  ├─ bottoms_vocab_v150.py    # 裤装受控词表、槽位/特征词典
│  ├─ short_pair_v150.py       # ★标题+亮点确定性组装核心（本说明第 6 节）
│  ├─ short_pair_v142.py       # 上一版短对（保留）
│  ├─ xiyou_keywords.py        # 西柚 MCP 原始拉词/清洗/角色映射
│  ├─ xiyou_system.py          # 西柚系统词库：合并、30天TTL、开关、优先级、KV/批次表
│  ├─ lan/                     # 局域网只读词库：server.py / word_repo.py / updater.py（骨架）
│  ├─ locales.py               # 多站点（UK/DE/FR/IT/ES）本地化
│  └─ *_v0xx.py / *_v1xx.py    # 历史规则、类目约束、LLM、审核、导出模块（按需追溯）
├─ data/
│  ├─ uk_winter_bottoms/       # 英国保暖裤/冬装本地词库材料
│  ├─ uk_outerwear/            # 外套材料（有词库，缺真实商品源表）
│  └─ uk_pyjamas/              # 睡衣材料（尚未导入主库/缺商品）
├─ tests/                      # 105 个 test_*.py（pytest）
├─ docs/局域网共享与在线更新预留.md
└─ README_v*.md                # 历史版本说明（演进档案，非当前口径权威）
```

生产数据库**不在项目目录**，而在：

```
%LOCALAPPDATA%\AmazonCopyStudio\studio.db
```

`Store(path=None)` 默认连接该库；WAL 模式、`row_factory=Row`。调试时可用只读脚本连接，但**不要在未备份时写生产库**。

---

## 4. 数据模型与词库

### 4.1 SQLite 主要表（`app/store.py`）

- `products`：SKU 商品；`parent_sku` 为空表示父体，颜色/尺码子体挂父 SKU；`attributes` JSON 内含 `color/size/site_locale/title_sheet_import` 等。
- `keywords`：清洗后关键词，字段含 `phrase, normalized, kind, sources, volume, priority, product_category, major, subcategory, placements, updated_at`。
- `keyword_libraries` / `keyword_library_items`：多套词库及词条关联。
- `keyword_placements`：词与类目/投放位置关系。
- `drafts`：每个 SKU 生成稿（标题、亮点、assigned 组合 JSON、issues、审核状态）；`save_draft(...)` / `draft(sku)`。
- `tasks` / `task_items`：批处理任务与明细。
- `auxiliary_references`、`golden_examples`、`settings`、`ai_cache`。

类目取词示例（离线脚本常用）：

```python
from app.store import Store
from app.title_cycle import category_rows
store = Store()
rows = category_rows(store.keywords(), "UK女士保暖裤")  # 2026-12 约 3133 行
```

### 4.2 西柚洞察系统词库

- MCP 地址由用户在界面/配置提供（**URL 内含 token，禁止写进仓库、文档、日志或截图**）。
- `app/xiyou_keywords.py`：拉取与清洗；`app/xiyou_system.py`：
  - `TTL_DAYS = 30`，同步批次表 `xiyou_sync_batches`，原始快照表 `xiyou_keyword_snapshots`；
  - `SYSTEM_SOURCE = 'xiyou_system'`，合并去重保留更强 priority/volume；
  - 仅在功能开关与类目启用时合并，并在 v150 相关性排序**之后**做有限优先级提升（不允许不相关西柚词靠高优先级强行入稿）；
  - 轻量 KV 词库面向软件按键值调用；E 盘另有按国家/类目的 Excel 分表与 `_同步状态.json`（旧方案，未纳入 Git）。
- 规划国家目录：UK/DE/FR/IT，分管“属性词 / 长尾词 / 关键词”，DE/FR/IT 当前尚无商品与本地词库。

---

## 5. 端到端生成流水线

批处理入口：`GenerateWorker`（`app/worker.py`，QThread）。

1. **商品分组**：按父体聚合颜色/尺码子体；父体出稿、子体共用父稿；无变体单品按“Child 但父 SKU 为空”的独立在售品处理（图/价/色/尺寸等仍填全，仅父 SKU/Theme 留空）。
2. **类目与词库范围**：`selected_keyword_category` 决定 `category_rows` 取词；合并西柚系统词（开关开启时）。
3. **标签与事实**：
   - 视觉标签（可选，图片模型）+ 中文名解析 + 事实词典；
   - `fact_compose_v150.build_slots(rows, product, tags, category)` 产出 `attributes / tails`、`facts`、`color_policy`、`fit_policy`、`claim_policy`、`fact_roots`。
4. **标题**：`short_pair_v150.compose_title(...)`，目标 **65–75 字符**，双精准长尾或单精准长尾，节日款必须含对应节日词（只校验最终选中标题，搜索中间候选不得残留 issue）。
5. **亮点**：`short_pair_v150.compose_highlight(...)`，规则见第 6 节。
6. **落库与占用**：worker `_process_short_pair` 调 `run_tagged_pair`；仅 `mechanical_pass` 时保存草稿并把“非共享长尾 + 关键词组合签名”提交到**进程内**占用桶（`_used_hl_keywords` / `_used_hl_combos`，按类目隔离）。重启/跨任务不记忆，失败稿不占用。
7. **审核/导出**：界面审核、人工修改；`excel_io` 按当批上架表实际表头映射导出。

离线批量复验脚本（不在 Git 内，位于助手会话工作区）曾用名 `p0_category.py`，可作为“不启 GUI、直接对父体跑组装并出 CSV/MD”的参考；其统计口径需与最新 `compose_highlight` 返回字段同步。

---

## 6. v150 标题/亮点组装规则（修改前必读）

权威实现：`app/short_pair_v150.py` 顶部常量与 `compose_title` / `compose_highlight`。以下为 2026-12-21 用户确认口径。

### 6.1 标题

- 长度 `TITLE_LO=65`、`TITLE_HI=75`。
- 结构为双精准长尾或单精准长尾，长尾必须精准符合当前商品；核心品类词（如 leggings）标题出现 1 次即可，避免重复堆砌。
- 节日/材质/图案/颜色/版型/尺码等受对应一致性闸约束；功能与显著细节宣称（防水/蕾丝/抽绳等）需中文名证据（见 6.5）；节日缺失 issue 只能基于**最终返回标题**生成。

### 6.2 亮点长度与轮次

- 目标 `HL_LO=110` – `HL_TARGET_HI=120`，硬顶 `HL_HI=125`；`HL_MAX_ROUNDS=4`。
- 基础轮结构：**两个属性 + 一个关键词**，组成逗号分隔词组；词组之间加逗号，**末位无逗号**。
- 长度不足时由 DFS 动态加轮/单属性收尾轮，而不是固定组数。
- 关键词长度窗 `KW_MIN_LEN=5 / KW_TARGET_LEN=19 / KW_MAX_LEN=34`；属性上限 `ATTR_MAX_LEN=26`。
- 搜索有节点预算 `SEARCH_NODE_BUDGET`，属性对按第一属性锚点 round-robin 多样性采样（`KW_PAIR_CAP/KW_SINGLE_CAP`），避免头部属性被第一轮耗尽后无对可配。

### 6.3 关键词、跨稿去重与稿内品类词上限

- 同一亮点内关键词短语不得复用，也不得通过 `keyword_cluster_conflict` 的“换皮同簇”判定（仅受众词/UK 尾巴不同视为同词）。
- **跨父体（#49，用户拍板口径）**：
  - 短的公共核心需求词（品类/受众/站点/常见功能修饰，`cross_sku_is_shared_keyword`，修饰根数量 ≤ `SHARED_KW_MOD_ROOT_MAX=3`，或 role=core）**允许跨父体复用**，不做单词独占；
  - 多修饰精准长尾通过 `reserved_keywords` 按父体锁定（精确 norm + 同簇拦截）；
  - 整组关键词集合签名 `reserved_combos`（`frozenset` 归一化词）跨已提交父体唯一，防止公共词被整组复制。
  - `reserved_keywords=None` 表示关闭跨稿闸（兼容旧测试/单款调用）；传集合（即使空集）表示开启。
- **稿内品类中心词上限（2026-12-21 新增）**：
  - `HL_CATEGORY_NOUN_CAP=2`：同一品类名词（legging/tight/pant/trouser/jogger/jegging/pyjama 等，词干归一）在一条亮点的**关键词槽**最多 2 次；标题的 1 次不合并计数。
  - 计数与拦截在 DFS `_kw_blocked(..., noun_counts)` 内，递归回溯维护。
  - 提取函数 `highlight_category_nouns(phrase)`；注意 `short` 等歧义词不计入，避免“short sleeve”误判。

### 6.4 无关键词属性收尾组（长度补足）

当品类词上限/关键词供给使关键词轮差几个字符到 110 时，允许**最多一个**纯属性收尾组：

- 形态为 1–2 个属性、**不带关键词**，因此不新增品类名词、不引入易漂移的替代品类词（如紧身打底裤硬换 joggers/pajamas）。
- 收尾属性必须通过 `fill_attr_standalone()` 白名单（腰头/口袋/控制/提臀/裤长/裤脚/抽绳/版型/面料名词等**可独立成卖点**的名词性短语）。
- `fleece lined / printed / thermal / breathable` 等必须后接 garment 名词的裸修饰词**不能单独收尾**，否则会出现 `..., elasticated waist printed` 的悬空感。
- 收尾组复用属性根不重叠、槽位不冲突、`used_attr` 不重复等规则；返回 `groups[].keyword == ""` 与 `attr_fill_rounds`。
- 没有合法收尾属性且长度不足时，短稿转人工并给具体原因，不硬凑。

### 6.5 一致性与事实闸

关键词/属性候选在入池前经过（见 `compose_highlight._phrase_ok` 与 `fact_compose_v150`）：

- 材质冲突 `_material_conflict`、节日冲突 `_holiday_conflict`、品类冲突 `_category_conflict`、图案冲突 `_pattern_conflict`、颜色策略、版型策略；
- **版型默认与裤型冲突（2026-12-21 #59）**：`fit_policy` 在 `slim` 之外新增 `fitted_default`——中文名命中打底裤/紧身裤/小脚/铅笔/鲨鱼/芭比/瑜伽裤/裤袜等，或“打底”与裤类名词共现（可被“保暖/长裤”等词隔开，如“打底保暖裤”），且无阔腿/宽腿/直筒/喇叭/微喇/宽松等反证时，`block_loose=True`；`_fit_conflict` 拦截 `loose/baggy/flare/bootcut/boyfriend` 以及 `wide/straight` 与 `leg/legged/fit` 共现的裤型短语。明确宽松款（如睡裤“宽松大码”）`loose=True`，不拦。裸 `wide waistband` 不算阔腿。
- **证据宣称闸 `_claim_conflict` + `claim_policy`（2026-12-21 #59）**：`fact_compose_v150.CLAIM_RULES` 定义需中文名证据的词（当前 `waterproof` 防水/防雨/泼水、`lace` 蕾丝/花边、`drawstring` 抽绳）；无证据时其英文术语进入 `claim_policy['unsupported_terms']`，标题过滤链与亮点 `_phrase_ok`（属性池 + 关键词池）统一拦截。多词术语按 `_roots` 词干**子集**匹配，共享泛词（如单独 water）不误伤；中文名出现对应证据即豁免该词。新增“需证据宣称”只改 `CLAIM_RULES`。
- 悬空残词 `_dangling_phrase`（如 `fleece lined size`）、精确尺码码 `_exact_size_phrase`；
- 标签/事实相关性排序 `tag_match_score`、`_fact_hits`，真实词行优先于合成兜底。

### 6.6 返回结构（compose_highlight）

常用键：`ok, highlight, groups[{attributes,keyword}], chars, issues, review, composition, rounds, attr_fill_rounds, category_noun_cap, category_noun_counts, keyword_pool, keyword_available, longtail_pool, shared_pool, longtail_available, shared_available, cross_sku_blocked, combo_rejected, combo_signature`。

- `combo_rejected` 是 DFS 对撞回组合的**枚举尝试次数**，不是失败父体数，也不是“被占用词数”，对外报告不得直接当缺口解读。
- 短稿归因必须区分：真跨稿拦截（`cross_blocked_norms>0`）、无可用词、品类上限后缺中心词/可收尾属性、纯长度编排；词库全是共享短词（`longtail_pool=0`）不等于“长尾被别人占满”。

---

## 7. 局域网共享与在线更新（预留）

- `app/lan/word_repo.py`：只读词库仓储；`server.py`：局域网 HTTP 只读服务；`updater.py`：在线更新器骨架。设计与接口见 `docs/局域网共享与在线更新预留.md`。
- 目标：局域网客户端按国家/类目/键值读取主机 SQLite 词库；主机词库 30 天刷新；通过 Git 远程（Gitee/GitHub）拉取程序更新。**这些目前是骨架，未完成鉴权、打包与真实更新闭环。**

---

## 8. 多站点 / 类目就绪状态（2026-12-21）

| 站点/类目 | 商品 | 本地词库 | 西柚 KV | 状态 |
|---|---|---|---|---|
| UK 女士保暖裤 | 有（约 1304 SKU = 41 父体 + 颜色尺码子体） | 有（约 3133 行） | 有（keyword/longtail，attribute 曾为 0） | 可离线复算，主调试类目 |
| UK 外套 | 主库无外套 SKU，需真实源表 | 约 3305 行 | 无 | 等商品源表 |
| UK 睡衣 | 未导入主库、无独立商品（`data/uk_pyjamas` 有文件） | 待导入 | 无 | 等导入与商品确认 |
| DE/FR/IT | 无 | 无 | 无 | 等商品、本地词库与首次西柚拉词 |

用户要求“缺词库/缺源表直接说明”，不要用别的类目词硬凑。

---

## 9. Git 与协作

- 分支：`master`。
- 远程：
  - Gitee `origin`：`https://gitee.com/JXXJSZX/jszx-title-generation.git`
  - GitHub `github`：`https://github.com/pengkkun/jszx.git`
- 本机便携 Git：`C:\Users\Administrator\AppData\Local\Programs\MinGit\cmd\git.exe`（可能未加入 PATH）。
- 提交身份：`JXXJSZX <JXXJSZX@users.noreply.gitee.com>`；`core.quotepath=false`、`core.autocrlf=false`。
- 凭据/token 存 Windows 凭据管理器；**严禁把 PAT、MCP token、数据库、商品源表、含隐私的截图写入提交或文档**。GitHub 远程为公开仓库，提交前检查 `git status` 与 `.gitignore`。
- 未配置“一条命令双推”，需要分别 `git push origin master` 与 `git push github master`。
- 提交信息建议沿用中文短句 + 版本/任务号（如 `v150: 亮点品类词上限与名词性属性收尾组`）。

---

## 10. 给接手 AI 的工作守则

1. **先读真实代码与数据，不凭记忆行号改。** 本文件的函数/常量可能随提交变化；用搜索定位并读上下文。
2. **口径冲突或改变用户已定结构时，先给数据与选项让用户拍板**，不要擅自放宽长度、删关键词槽或改埋词位置。用户对“读错规则”非常敏感。
3. **区分两类 Listing 业务**：
   - 本仓库的**服装标题/亮点是本地确定性组装生成**，允许按规则拼装；
   - 用户另有**非服装 Listing（烤盘等）业务**，其标题/描述/五点要求从标题表定稿**逐字搬运**，不得重新生成或自行塞词，埋词只走后台 Search Terms 与受控属性槽。两套偏好不要混用。
4. **UK 上架表列映射按每批 Template 第 4/5 行实际表头重新定位**，禁止套用上一批品类列号；固定合规值、父体清空项、无变体单品判定等以用户当批模板与历史确认为准。
5. 学习/核验阶段**不得擅自修改用户原始参考表、源数据表、E 盘词表**；产出写到交付目录并另存。
6. 成本敏感：优先本地规则与词库，减少 LLM token；任何云端批量调用前说明量级。
7. 改动 v150/worker 后至少跑第 2 节相关测试；大范围失败先比对基线。离线 P0 复验按父体去重，并统计长度达标率、稿内/跨稿词重复、组合签名、转人工原因。
8. 报告数字要可复算：区分“枚举/尝试次数”和“父体失败数”，区分“词库无长尾”和“长尾被跨稿占用”，不把编排问题误诊为缺词。
9. 用户已授权本项目每次完成源码修改和验证后，直接提交并推送到 GitHub 的 `pengkkun/jszx` 仓库 `master` 分支。推送前检查远端新提交、文件范围和敏感信息，保留他人改动，禁止强制推送。推送后核对远程提交并报告测试结果。其他远程仅在用户明确要求时推送。保留用户文件和远程设置。

---

## 11. 当前已知问题与下一步（截至本文）

- **标题侧跨父体撞稿（任务 #49 剩余）**：历史基线存在多组完全相同标题与高词根 Jaccard 相似；亮点侧已做共享词豁免 + 长尾独占 + 组合签名唯一 + 稿内名词上限，标题侧尚未做批次占用/差异标签强制入题。标题核心品类词必然重复与整句撞稿的边界需用户确认。
- **亮点组内语序与属性相关性（任务 #59，第一轮已落地，仍有剩余）**：已修版型自相矛盾（贴身默认 + `straight/wide/bootcut/flare` 闸）与无证据 `waterproof/lace/drawstring`；UK 保暖裤 41 父体重跑后这些词仅保留在有明确宽松依据的睡裤款，亮点仍全部 115 字符、40 commit、0 硬缺口，测试见 `tests/test_v150_fit_claim_relevance.py`。**未做/待拍板**：① 词库长尾短语**内部**词序（如 `elasticated waist printed ...`）为保留检索命中而原样使用，未做改写，若要模板化重排需用户确认改写埋词风险；② 跨组同根属性重复（多组 `fleece/waist`、关键词 `lined` 与收尾 `lining`）目前只走排序软惩罚，是否设“属性跨组重复上限”需用户定口径；③ `petite/tall/pockets` 等可能因中文名漏写而误杀/漏放的细节词暂未纳入证据闸，按真实误配反馈再扩 `CLAIM_RULES`。
- **节日缺口**：个别万圣节款（如 `SCN250908501`）标题含节日词但亮点节日候选不足，转人工；需补节日关键词或调整标题→亮点逐字复制闸。
- **性能**：组合门控在 DFS 中会产生大量 `combo_rejected` 枚举计数；离线约数秒/父体，worker 实时单条延迟未实测，必要时在关键词集合/轮次层提前剪枝或缓存可行性。
- **占用持久化**：worker 的跨父体占用仅进程内单次任务有效；重启、补跑、跨任务不记忆，是否从 `drafts.assigned.selected_composition` 恢复或落批次表未定。
- **类目/国家扩展**：外套等商品源表、睡衣词库导入、DE/FR/IT 词库与西柚首次拉词均待补。
- **提交状态**：v150 名词上限/属性收尾/combo、跨稿测试与本交接文档已在提交 `60e4b3b` 推送 Gitee 与 GitHub；任务 #59 的版型默认/证据宣称闸及 `tests/test_v150_fit_claim_relevance.py` 为其后的工作区改动，以最新 Git 提交记录为准。

---

## 12. 最快上手路径（建议阅读顺序）

1. 本文档第 1、5、6 节。
2. `app/short_pair_v150.py`：常量区 → `compose_title` → `compose_highlight`（含 `_kw_blocked`、`dfs`、`_emit`）。
3. `app/worker.py`：`_process_short_pair` 与 `_commit_hl_keywords` / `_reserved_hl_*`。
4. `app/fact_compose_v150.py` 的 `build_slots` 与 `app/bottoms_vocab_v150.py`。
5. `tests/test_v150_*.py`：把已确认口径当作可执行规格阅读。
6. 需要词库/存储时再看 `app/store.py`、`app/title_cycle.py`、`app/xiyou_system.py`。
