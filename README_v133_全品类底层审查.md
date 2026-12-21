# v0.10.33 全品类底层审查与统一生成终审（整改测试版）

基于上传的 v0.10.32 完整项目；不重做界面、不改变用户已保存 API 配置、不更改 v0.10.32 的标题表导入与标题导出设计。本次修改的是四个真实执行分支和共享模块。尚不是生产全量验收版。

## 规则冲突与实际修改

- `app/title_policy_v133.py`：共享提示词、四类目补充提示词、实际标题终审、肯定/否定证据分离。视觉请求只要求证据 JSON，标题匹配请求才要求来源词槽。普通风格兼容不是性能或实拍场景证明。
- `app/universal_title_contract.py`、`app/two_stage_format_v117.py`、`app/worker.py`：原样字符串180–195字符（含普通空格）、前75字符完整双长尾、第一长尾含性别、按有序槽位重建、最后是核心。拒绝空白填充及结构错配；不合长度的生成结果不覆盖已有文案。审核失败不等于已生成合规文案。旧人工确认记录也不能免除硬性结构检查。
- `app/compose_v076.py`：卫衣标准循环每核心前恰好2属性，包括首组 hero 属性在内；不依靠核心词复用或未证明的例外出稿，候选选择前执行单词次数限制。
- `app/sleepwear_v089.py`、`app/title_rules_v095.py`、`app/sleepwear_semantics_v096.py`：消除前段105字符与统一75字符的冲突；按不同属性占用和核心意图保留候选，预算内动态深度、长度上界、来源词优先；不再把有限搜索当成核心词不足证明，不再以旧单核心事实补词稿替换合规标准稿。睡衣候选入选前执行生产独立审核，保留失败诊断；不得把单件上衣、睡袍等自动认定为整套睡衣。新增尺码残留、短款与长裤冲突、具体印花冲突、伪属性（仅商品类别名）检查。
- `app/longtail_rank_v093.py`、`app/longtail_attribute_v093.py`、`app/vision_attributes_v096.py`：特征与证据评分缓存；继续允许从长尾摘取有证据的原文片段；腰部、抽绳、裤脚、领口、印花等真实表达；同一事实的长度变体不能当多个特征。睡衣普通冬季风格可由长袖长裤等支持，不等于已证实保暖性能。
- `app/outerwear_policy_v123.py`、`app/outerwear_attributes_v123.py`、`app/outerwear_v123.py`：实际普通外套款式可使用 Casual/Everyday，不强制要求对应实拍场景；明确记录款式适配依据。专业运动、天气性能、罗纹/松紧、错误材质/款式继续受限。原 Top 末位资格保留。
- `app/winter_bottoms_v101.py`：候选去重保留不同来源角色，使用共用与裤装视觉专属提示；维持已确立瑜伽/运动适配及可见绒里规则。
- `app/ai_title_v073.py`：卫衣实际匹配、质量复审、补充匹配提示词加入同一现行合同；不将旧历史提示词完全删去。历史模块仍留存以兼容项目，未证明每个旧备用路径均符合新规则。

## 验证与限制

最后一组定向联合测试：80 passed, 3 deselected, 5 subtests passed。3项未运行的是历史任务83/82/73的较重真实词库组合测试，不算通过。包含共享硬合同、180/195边界、179/196拒绝、空格填充、角色和派生来源、v0.10.32导入与动态亮点清空、外套事实和袖口/防水、裤装场景/绒里、卫衣组合等。编译检查、版本检查通过。

较早一轮历史睡衣测试：22 passed, 7 failed。失败涉及三个未模拟真实图片下载的旧测试、两个旧长尾>75字符的期望、一个旧标点/文本重建断言、一个旧单核心事实补词路径期望。此轮之后有新增修改，不能将早期结果当最终全量测试。没有删除旧测试或把失败算成功。

对任务4日志三件已确认套装商品做本地离线回放，使用随包睡衣词库，并将保存的识图字段模拟为高置信度观察（不是重新取得图片或真实模型复核）。最终回放见本文件下附结果。历史任务3/4的实际数据库词库和当前随包词库不保证完全一致。未覆盖48件全部商品；单件衣服、睡袍、睡裙等仍需分类核实，不能直接套睡衣两件套规则。回放的程序审核不等于人工英文文案验收。

核心搜索仍有预算、候选数和 beam 限制，不能声称全组合穷尽。未取得有效标题时返回失败，不伪造标题，不能保证出稿率100%。卫衣/睡衣旧组合器未实现完整穷尽证明，不启用无证明补属性例外。Windows/PySide6实机、真实API、完整数据库及全历史性能测试未验收。保留 v0.10.32 DeepSeek 模型默认设置，未验证其真实图像能力。

### 最终代码任务4离线回放

- LJU220816003：输出 182 字符；最长搜索候选 195；程序问题 []；预算耗尽 True。
  - 候选：ladies button up pjs with pockets lounge sets 2 piece pants All Over Feather Print Relaxed Fit Silhouette long sleeve pyjamas Full Length Trousers Notched Lapel Collar Sexy Nightwear
- YSX230713505：输出 182 字符；最长搜索候选 190；程序问题 []；预算耗尽 True。
  - 候选：pyjamas bottoms for women with pockets lounge sets two piece outfits plus Full Length Trousers Relaxed Fit Silhouette button up pyjamas long sleeve Collared Neckline V-Neck Sleepwear
- WXM240712504：输出 0 字符；最长搜索候选 186；程序问题 ['错误：草稿未达到180–195字符或属性-关键词循环规范', '错误：bounded standard search found no verified 180-195-char title; do not solve by reusing Women/Pyjamas/Loungewear；可用核心词 74，独立属性 9。请检查图片证据和关键词库']；预算耗尽 True。
