# 方案B：OpenAI Agents SDK + 自定义 KimiModel 实施计划

## 一、核心思路

实现 `KimiModel` 类继承 `agents.models.interface.Model`，内部用 **anthropic SDK** 发送请求（绕过 Kimi Code 白名单），返回 **OpenAI 格式**的 `ModelResponse`。这样既能使用 Agents SDK 的 `Agent/Runner/Handoff/Guardrails`，又不会被 openai 库的 User-Agent 拦截。

## 二、技术要点（已调研确认）

1. **Model 接口**：需实现 `get_response()` 和 `stream_response()` 两个抽象方法
2. **get_response 返回**：`ModelResponse(output, usage, response_id)`
   - `output`: `list[ResponseOutputItem]` → 构造 `ResponseOutputMessage` + `ResponseOutputText`
   - `usage`: `Usage` → 构造 `Usage(requests=1, input_tokens=est, output_tokens=est, total_tokens=est)`
   - `response_id`: `str | None` → 设为 None
3. **类型依赖**：`openai` 库已安装（仅用于类型导入，不用于发送 HTTP 请求）
4. **stream_response**：调用 `get_response` 后返回单个事件的异步迭代器
5. **Tracing**：调用 `agents.set_tracing_disabled(True)` 禁用

## 三、实施步骤（TDD）

### 阶段1：KimiModel 实现（TDD）

**先写测试 `test_kimi_model.py`：**
- 测试 `KimiModel` 实例化
- 测试 `get_response` 返回 `ModelResponse`
- 测试 `output` 包含有效的 `ResponseOutputMessage` + `ResponseOutputText`
- 测试文本内容可正确提取

**后实现 `KimiModel` 类：**
```python
class KimiModel(Model):
    def __init__(self, api_key, base_url, model):
        self._client = AsyncAnthropic(...)

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs, tracing, *, previous_response_id, conversation_id, prompt):
        # 1. 提取 system prompt 和 user message
        # 2. 调用 anthropic messages.create
        # 3. 包装为 ResponseOutputMessage + ResponseOutputText
        # 4. 构造 Usage
        # 5. 返回 ModelResponse

    def stream_response(self, ...):
        # 非流式：调用 get_response，包装为异步迭代器
```

### 阶段2：Stage Agent 定义

- 为 S1-S8 定义 Pydantic `output_type`
- 每个 Stage 创建一个 `Agent`：
  - `name`: Stage 标识（如 "宏观分析师"）
  - `instructions`: system prompt（复用现有 `_SYSTEM_PROMPTS`）
  - `model`: `KimiModel` 实例
  - `output_type`: 对应 Pydantic model
- 定义 Handoff 关系：S1 → S2 → S3 → S4 → S6 → S7 → S5 → S8

### 阶段3：StockAI Runner 重构

- 用 `Runner.run(agent, input)` 替代手动 StateMachine
- 保留 ValidationEngine 作为 Guardrails（Agent 的 `output_guardrails`）
- 保留 Auditor 作为后处理
- 每个 Stage 执行后保存 checkpoint

### 阶段4：流水线测试 + 前端联调

- 运行完整 S1→S8 流水线
- 验证产物 JSON 格式正确
- API + 前端联调

## 四、关键文件变更

| 文件 | 动作 | 说明 |
|------|------|------|
| `agent_runtime/kimi_model.py` | 新建 | KimiModel 实现 |
| `agent_runtime/stockai_agents.py` | 新建 | Stage Agent 定义 + Handoff |
| `run.py` | 修改 | 切换为 Agents SDK Runner |
| `api/main.py` | 修改 | 切换为 Agents SDK |
| `tests/test_kimi_model.py` | 新建 | TDD 测试 |

## 五、风险评估

| 风险 | 缓解措施 |
|------|----------|
| openai 库导入触发副作用 | 只导入类型，不创建 AsyncOpenAI 实例 |
| stream_response 事件类型不匹配 | 返回单个 `RawResponseStreamEvent` |
| Usage token 估算不准确 | 用 len(text) 粗略估算，后续可优化 |
| Guardrails 依赖 openai 响应格式 | 保持 JSON 输出，在自定义 Model 中处理 |
