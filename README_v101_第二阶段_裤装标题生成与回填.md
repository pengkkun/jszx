# v0.10.1 第二阶段：真实源码接入说明

## 接入位置

- `app/winter_category_v101.py`：按列来源与词组适用性导入**原关键词库**，并读取用户目前选定的分类词库。
- `app/winter_bottoms_v101.py`：真实多模态识图调用接口、视觉事实过滤、词组安全衍生、全库候选打分、合格双长尾择优、两属性一核心词排列、180–195字符校验、可追溯结果。
- `app/worker.py`：原批量任务按已选 UK 类目路由到三套新规则，仍一主体一标题，不重复处理变体。
- `app/category_engine_v091.py`：在原关键词导入入口识别新旧两份裤装Excel，按子类标记保存。
- `app/window.py`：使用原有页面提供新类别，审核详情显示长尾原始词/衍生词与已核实属性、失败原因。
- `app/excel_io.py`：生成成功且可追溯的裤装草稿才执行自动审计；保留人工确认流程与格式不变的 `.xlsm` 副本导出。
- `config/category_profiles/uk_womens_{thermal_trousers,leggings,tights}.json`：从第一阶段 draft 变为 selectable/ready，区分宽松裤、紧身裤、连脚袜；继承全局字符配置。

## 严格边界

这些是三个独立的*可选类目*，不是将所有 PANTS 自动变成 Leggings 或 Tights。连裤袜必须避免使用仅属于普通紧身裤的长尾；视觉已明确为无袜脚款与选定连裤袜发生冲突时要求人工核查。高风险材料/医疗/塑形/防水声称不由外观推断。颜色尺码在共用父体标题中默认排除。

原标题只可作为关键词择优提示；视觉和可信供应商字段才可作为真实具体属性的证据。长尾提取删词的操作有来源与不可重复占用记录。两条长尾不足或字数、结构无合格方案时保留失败诊断，不擅自放宽180–195硬限制。

## 主要离线测试

在项目根目录运行：

```bash
python -m unittest discover -s tests -p test_v101_phase2_winter_integration.py -q
python -m unittest discover -s tests -p test_v100_stage1_winter_bottoms.py -q
python -m unittest discover -s tests -p test_v088_phase1.py -q
python -m unittest discover -s tests -p test_v091_integrated_category.py -q
python -m unittest discover -s tests -p test_v092_keyword_column_import.py -q
```

这些是本机离线测试，不替代使用者的 Windows GUI 与真实AI/远端图片的完整上线验收。
