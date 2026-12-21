# v0.10.40｜Kimi Hosted Agents 工具 Schema 兼容修复

## 用户遇到的错误

```text
Kimi HTTP 400
unknown field "additionalProperties"
param: body.agent_overrides.tools[1].input_schema.additionalProperties
```

## 根因

v0.10.39 的 Kimi C 模式在构造自定义工具声明时，向 `input_schema` 根对象发送了 `additionalProperties: false`。当前 Hosted Agents 接口的工具参数 Schema 校验器不接受该字段，因此在创建会话阶段直接返回 HTTP 400；请求尚未进入商品识图、词库工具调用或标题生成。

## 修复

1. 移除工具 `input_schema` 中的 `additionalProperties`。
2. 为降低同类兼容风险，工具声明仅发送 `type`、`properties`、`required`，属性定义仅使用 `type`、`items`、`enum`（当前三个工具实际只需要 `type/items`）。
3. 将 `minimum`、`maximum`、`maxItems` 等边界约束放在本地 `Bank.call()` 执行器中校验，不依赖远端 Schema 约束。
4. 本地拒绝未知参数字段，避免移除 `additionalProperties` 后工具参数被静默放任。
5. 保留三个工具：`keyword_stats`、`search_keywords`、`keyword_details`，不删除词库检索能力。
6. 不改动记忆库挂载、只读权限、校验码验证、图片上传、标题/亮点规则、A/B模式和正式生产逻辑。

## 验证

- `py_compile`：通过。
- Kimi工具 Schema 序列化检查：确认所有工具声明中均无 `additionalProperties`。
- 本地工具参数安全校验：边界和未知字段测试通过。
- Kimi模拟传输、记忆库验证、图片与词库工具流程：定向测试通过。
- 尚未使用用户的真实Kimi Key调用云端，因此不能宣称真实API已验收；请用本版再点一次“测试记忆库”，若出现新的400，保留完整错误返回。

## 更新范围

基于v0.10.39完整项目，仅修复Kimi自定义工具Schema兼容并更新版本号为v0.10.40。
