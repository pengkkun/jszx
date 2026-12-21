# v0.10.34 统一约束求解第一阶段验收

基线：用户提供的 v0.10.33 完整项目及任务87日志。保留桌面页面、数据库和原业务入口。不覆盖用户数据库。

## 改动
- `app/constraint_title_v134.py`：SciPy/HiGHS 二元整数规划，联合约束双长尾、动态 N、两属性一核心、180–195字符、前75字符双长尾、首长尾性别、已确认节日首长尾、词语次数、属性占用、来源及核心意图。独立审核拒绝后继续找解。超时、排列探索未完成、模型无解分别报告。模型只覆盖已通过类目准入的候选，不证明全部原始词库无解；排列最多24种/候选且有时间预算，不能宣称全局最优。模型不授权补属性或 Top 例外。
- OR-Tools 无法在本环境安装，使用已可运行的 SciPy/HiGHS；运行前用项目解释器安装 requirements_runtime.txt。
- 裤装、外套接入共享标准求解，睡衣在类目预选的配对与候选上求解；卫衣在原路径失败时对固定双长尾进行共享恢复。仍保留旧分支和有限回退，尚未完成彻底统一。原例外资格未放宽。
- 全品类通用终审及提示词增加已核实节日首长尾要求，不把普通冬季/Fair Isle图案自动视为圣诞。
- 裤装补充真实纹理、饰边、腰部、连脚等特征映射，阻止上下装套装及部分错误风格词；来源角色按词组和角色独立保留，已知两份历史保暖裤布局的混合来源按原列角色恢复。用户曾手工改动这些已知来源的词性时，新的来源追溯以表格原角色为准。建议备份数据库，重新导入对应原始词表，复核人工调整项。原词表未修改。其他品类自定义布局没有全面迁移。
- `testlog_v078.py` 新增 task_replay_snapshots.jsonl，用独立来源候选快照和 SHA256 支持下次回归。记录有白名单和脱敏，不专门保存API Key或图片。仍未实现全部分支的每条拒绝原因记录。

## 任务87离线回归
使用日志存档的视觉观察值构造高可信输入，重新解析项目自带两份裤装词表，共3363条按词性区分的候选记录。原日志3073条不是同一个精确快照；未重新调用真实视觉API。不能据此保证用户数据库必然复现。

- LQY241130001：180字符，模型状态 feasible，耗时 3.01秒。
  - 标题：Womens Leggings Long Comfy Fit Pants Irregular Block Stripe Print Thermal Yoga Leggings Full Length Athletic Leggings for Women UK Fitness Close Fitting Leg Silhouette Casual Pants
  - 审核问题：[]
- HQF211018779：0字符，模型状态 infeasible，耗时 7.77秒。
  - 标题：未出稿
  - 审核问题：["错误：无法生成合规标题：标准循环尚未穷尽，拒绝启动补属性例外；新模型状态：infeasible（仅针对已准入词槽）", "错误：标题 0 字符，统一要求 180–195（含空格与标点）"]
- HJT261019512：191字符，模型状态 feasible，耗时 5.05秒。
  - 标题：Christmas Leggings for Women UK Lady Pants Belt with Buckle Detail Fluffy Trim Detail Leggings Thermal Ornate Scroll Design Full Length Leggings Athletic Distinctive Floral Print Casual Pants
  - 审核问题：[]

连脚裤：当前已准入候选模型无解（首尾候选集中使用 Tights，单词次数上限与双长尾/标准循环共同约束；未发现可用的 Hosiery/Pantyhose 来源）。这只针对当前候选模型，不表示已证明全部来源无解，不授予例外。两条已出稿标题仅程序审核通过，仍存在英文自然度及场景重复改善空间，尤其 Lady Pants、Leggings Thermal 等词库表达。不得作为最终人工质量验收。

## 测试范围
- 来源修复前：定向50项通过/1项未选；真实外套词库和共用审核4项通过；卫衣基础4项通过（旧任务38整套生成未选）；任务87固定回归3项通过。
- 最后来源修复后重新运行共享求解器、来源角色及任务87固定回归；详见 regression_v134/js34sourcefinal.txt。任务87第三件测试允许明确失败，不等于三件均出稿。
- 旧睡衣测试9项通过、1项失败（example.invalid图片不可下载），基线同样失败。日志见 regression_v134/js34sleep.txt、js33sleep.txt。
- 原有按旧角色合并数量写死的测试预期不再适用，未对完整旧来源库测试组验收。全历史批量性能、Windows界面、真实API、原始DB、睡衣任务3/4全量及英文人工验收尚未完成。
- 版本脚本及Python语法编译检查通过。

本次是阶段测试版，不是稳定版，建议独立目录与备份库验证。先运行 PyCharm_安装依赖.py 安装 SciPy，再运行 PyCharm_检查当前版本.py 与 PyCharm_直接运行.py。测试任务87，导出包含快照的新日志供进一步核对。
