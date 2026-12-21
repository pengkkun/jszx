# JSZX无敌标题王 v0.10.11 —— 任务67/68整体修复

## 本版重点

1. **实物证据 vs 宣传插图**：黑色喇叭裤的AI文字明确说“白色绒里只在说明插图里，实物裤内不可见”，新版不能把它作为 `Visible Fluffy Inner Lining`；圣诞Joggers真实翻出的白色绒里可以写，但不能因此把裤子外表写成 `Fluffy Joggers`。
2. **真实款式分类与核心词**：喇叭裤优先 `Flared Trousers`；运动裤使用 `Joggers`/`Sweatpants`；格纹家居裤保留 `Plaid`；毛绒休闲长裤不得无证据写成 `Sweatpants`。
3. **明确的多核心词循环**：词库中的真实不同商品搜索词意图（如 `Flared Trousers` vs `Womens Trousers`）可分别占据核心词槽；完整严格循环优先；只有2属性＋核心词的标准循环不足180字符时，才在最后一组核心词前增加独立已审属性。最后必须以真实核心商品词结尾。
4. **双长尾**：词库全库筛选，最贴合视觉卖点的长尾优先排列；不自然搜索残片、店铺标识词、无图案证据的格纹/动物纹被拒绝。
5. **Yoga瑜伽场景**：从上传表新增读取 `Apparel Fabric Stretch`、`Fabric Stretchability` 的原有结构化字段。仅当记录 `High Stretch` / 高弹力/经核实压缩弹力或明确的已核实Yoga适用属性时，开放Yoga候选；只有松紧腰、不具面料弹力证据时不允许。已选中的Excel词来源仍可追溯。卖家原始标题G/H是搜索线索，不能自动等同于实物功能事实。
6. 原七大页面、三图送检（仅统一UK女士保暖裤）、多Excel来源库、树形词类管理、180–195字符、空格无标点循环、父子体Excel回填未更换。

## 完整源码交付

- 入口：`PyCharm_直接运行.py`
- 验证版本：`PyCharm_检查当前版本.py`
- 回归：`python -m unittest tests.test_v111_task67_68_robust -q`
- 用户四商品原日志识图字段：`tests/fixtures/task67_68_confirmed_photo_words.json`（文字记录用于离线回放，不含原始图像像素/密钥）

## 边界

任务67/68为真实API已有的识图文字回放，不是本次重新调用实际图像识别接口。上架表1415行中原标题/亮点含Yoga线索490行，Stretch/Elastic/Compression线索1153行，但原结构化 `Apparel Fabric Stretch`、`Fabric Stretchability` 数据列均未填写；因此不能从原始标题猜测每件商品都已确证“高压弹力”。未经Windows桌面实机验证，旧数据库请先备份，旧草稿需重新生成后审核。旧版所有历史测试并非全量运行；目前执行了159项相关测试，均通过。部分搜索词英语自然度仍应人工审稿。
