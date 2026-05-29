# StockAI 架构方案 v5.1 —— OpenAI Agent SDK + 外部校验重构版

> **状态**: 设计稿，待实现  
> **日期**: 2026-05-29  
> **前序版本**: v5.0 (LangGraph) / v4.1  
> **核心变化**:
> 1. Orchestrator 从 LangGraph StateGraph 切换为 **手写状态机 + OpenAI Agent SDK**
> 2. 校验层从"图内 gate 节点"升级为 **独立外部校验引擎（External Validation Layer）**
> 3. 利用 SDK 原生能力：上下文管理、Function Calling、Guardrails、Tracing
> 4. 保留 S1-S8 业务逻辑、L1/L2/L3 验证体系、Eval 评测、FastAPI 服务层全部不变
> **设计目标**: 规避框架过度抽象 + 利用大厂 SDK 原生能力 + 独立校验消除不确定性 = **更可控的生产级作品集**

---

## 一、核心设计原则

### 1.1 与 v5.0 (LangGraph) 的关系

本方案是 v5.0 的 **执行层替换**，不是推翻重来。所有业务逻辑（S1-S8 流程、L1/L2/L3 三级验证、Q1-Q5 模板要求）与 v5.0 保持一致，变化的是**编排与校验的实现方式**。

### 1.2 三个核心变化

| 维度 | v5.0 (LangGraph) | v5.1 (SDK + 外部校验) |
|------|-----------------|----------------------|
| **编排引擎** | `StateGraph` 编译执行，框架控制流转 | **手写状态机**，Python 代码直控每一步 |
| **校验机制** | gate 节点内嵌于图中，与执行耦合 | **独立校验引擎**，与 Agent 执行物理隔离 |
| **LLM 调用** | `llm_client.invoke()` + `bind_tools` | **OpenAI Agent SDK** 原生 `agent.run()` + 内置工具调用 |
| **上下文管理** | 手动维护 `state` 字典，逐节点传递 | **SDK 自动管理** conversation history + context variables |
| **Tracing** | 需额外配置 LangSmith | **SDK 内置 tracing**，零配置可观测 |
| **断点恢复** | `checkpointer` 自动持久化 | **自建 checkpoint**（SQLite/JSON），代码直观可控 |

### 1.3 设计目标：作为入行作品集

本方案不仅是一个内部工具，更是一个**面向招聘的完整项目作品**。v5.1 相比 v5.0 的面试优势：

| 招聘要求 | v5.1 对应设计 | 面试官关注点 |
|---------|--------------|-------------|
| **Agent SDK 深度使用** | OpenAI Agent SDK `agent.run()` + Guardrails + Handoffs | SDK 原生能力掌握程度、何时用框架何时手写 |
| **外部验证体系设计** | 独立 Judge Agent + 工具驱动校验 + 分层验证架构 | 可靠性工程思维、校验与执行的隔离设计 |
| **状态机手写能力** | 纯 Python 状态机（~200 行），不含框架黑盒 | 底层控制流理解、代码可控性 |
| **Eval 体系** | 自动化评测 + LLM-as-Judge（与 v5.0 相同） | 如何量化 Agent 输出质量 |
| **MCP 协议** | Tool Wrapper Pre/Post Check（与 v5.0 相同） | 工具标准化、解耦设计 |
| **生产部署** | FastAPI + Docker + 监控（与 v5.0 相同） | 工程化能力、可运维性 |
| **RAG 系统** | L1/L2/L3 三级验证 + 向量检索（与 v5.0 相同） | 检索增强、验证链路 |
| **安全/护栏** | 三层 Hook + SDK Guardrails | 如何防止 Agent 失控 |
| **成本优化** | Token 统计 + 缓存策略（与 v5.0 相同） | 商业化思维、成本意识 |

**面试话术升级**：
> "我最初用 LangGraph 做编排，但发现它的抽象层次过高——调试时堆栈难以追踪，条件边的行为不直观。后来切换到 OpenAI Agent SDK + 手写状态机，用 SDK 处理上下文管理和工具调用（它做得比我好），用自研状态机控制流程（我做得比框架更可控）。校验层完全独立，Judge Agent 看不到生产 Agent 的推理过程，避免了集体幻觉。"

### 1.4 不添加的新功能

以下功能**不在本版本范围内**：
- 不引入新的 Stage 或 Tier（保持 S1-S8）
- 不修改 Q1-Q5 模板内容
- 不增加新的数据验证级别（保持 L1/L2/L3）
- 不引入复杂的多 Agent 并行辩论（保持现有并行模式）
- Web UI 前端（超出范围，API 足够展示）

### 1.5 设计演进日志（踩坑记录）

StockAI 不是一次性设计出来的，而是经历了 **7 个版本的迭代**，每个版本都解决了前一个版本的真实痛点。

#### v1.0：AI 对话式编排（最原始版本）

**方案**：完全依赖 Kimi CLI 的对话能力，AI 扮演 Orchestrator 角色。

**踩坑**：AI 不执行脚本、跳过 gate、自主决定重试次数。

**根因**：控制流依赖 AI 的"自觉性"。

#### v2.0：引入 template_gate.py

**方案**：编写独立的 gate 脚本，定义强制检查规则。

**踩坑**：gate 存在但 AI 不一定会调用它。

**根因**：gate 是"可选项"而非"强制项"。

#### v3.0：引入三级数据验证 L1/L2/L3

**方案**：为关键数据建立三级可信度体系。

**踩坑**：验证触发权在 AI 手里，系统无法强制升级。

**根因**：验证的"触发权"在 AI 手里。

#### v4.0：用户反馈驱动重构

**方案**：重构 prompt 模板和产物格式。

**踩坑**：Prompt 工程天花板明显，不同 LLM 理解差异巨大。

**根因**：把质量控制寄托在 LLM 的"理解力"上。

#### v4.1：三级数据验证体系重构

**方案**：将 L1/L2/L3 触发条件从 AI 判断改为系统规则判断。

**踩坑**：执行层仍依赖 AI 调用工具，断点恢复依赖 AI 维护的 RALPH.json。

**根因**：虽然验证规则系统化了，但"执行控制"仍在 AI 手里。

#### v5.0：LangGraph 编译状态机

**方案**：把依赖 AI 自觉性的控制流，改为 LangGraph 图节点强制执行。

**踩坑**：
- LangGraph 异步调试困难，异常堆栈难以追踪
- 抽象层次过高，为了用图而用图
- 条件边、Command API、checkpointer 概念多，学习曲线陡峭
- 状态膨胀问题严重，子图并发控制复杂

**根因**：框架替我们做了太多事，但金融分析流水线需要的是"看得见的控制流"。

#### v5.1：OpenAI Agent SDK + 手写状态机 + 独立校验（当前版本）

**核心洞察**：把"框架控制"拆分为两部分——**SDK 处理它擅长的事**（上下文、工具调用、Guardrails），**手写代码处理我们关心的事**（流程控制、校验隔离、断点恢复）。

| 维度 | v5.0 (LangGraph) | v5.1 (SDK + 外部校验) |
|------|-----------------|----------------------|
| 执行顺序 | `add_edge("s1", "s2")` 声明式 | `self.state.current = "S2"` 命令式 |
| Gate 检查 | gate 节点内嵌图中，与执行同上下文 | **独立进程/Judge Agent**，物理隔离 |
| 重试控制 | 条件边硬编码 | `while retry < 3` 直白代码 |
| 断点恢复 | checkpointer 黑盒持久化 | **自建 checkpoint**，JSON 可见可改 |
| 上下文管理 | 手动维护 state 字典 | **SDK 自动管理** conversation |
| 工具调用 | `bind_tools` + 手动追踪 | **SDK 原生 function calling** |
| Tracing | 需额外配置 LangSmith | **SDK 内置**，零配置 |
| 调试体验 | 图结构抽象，堆栈难读 | **线性代码**，pdb 单步跟踪 |

**面试话术**：
> "v5.0 用 LangGraph 解决了'AI 不自觉'的问题，但引入了'框架不透明'的新问题。v5.1 的决策是分治——让 SDK 做它最擅长的上下文管理和工具调用，让我自己的代码做最擅长的流程控制和校验隔离。校验层独立后，Judge Agent 看不到生产 Agent 的推理过程，避免了验证者被生产者带偏的集体幻觉问题。"

---

## 二、需求分析

### 2.1 业务需求

与 v5.0 完全一致：

| 需求编号 | 需求描述 | 优先级 |
|---------|---------|--------|
| BR-01 | 每日自动生成宏观→板块→个股的完整分析报告 | P0 |
| BR-02 | 分析过程可审计、可回溯（数据来源、验证级别） | P0 |
| BR-03 | 分析质量可控（不合格自动重试或人工介入） | P0 |
| BR-04 | 分析结果可量化评测（与历史基准对比） | P1 |
| BR-05 | 支持 T+1 回测验证，闭环优化分析框架 | P1 |

### 2.2 功能需求

#### 2.2.1 流水线编排

| 功能编号 | 功能描述 | 验收标准 |
|---------|---------|---------|
| FR-01 | S1-S8 顺序执行，Stage 间有数据依赖 | S2 必须等待 S1 产物 |
| FR-02 | Stage 内支持并行（S3 批量分析） | 3 只股票并行分析 |
| FR-03 | 每 Stage 后强制门控检查 | gate 在状态机中不可跳过 |
| FR-04 | 门控失败自动重试，最多 3 次 | retry_count ≤ 3 |
| FR-05 | 重试耗尽后触发人工介入 | 暂停执行，HTTP API 恢复 |

#### 2.2.2 数据验证

| 功能编号 | 功能描述 | 验收标准 |
|---------|---------|---------|
| FR-06 | 三级数据验证：L1 推理 → L2 搜索 → L3 页面核实 | 关键数据必须达 L2 |
| FR-07 | 交叉验证：同一指标多源搜索比对 | 差异明显时触发 L3，不设置动态阈值 |
| FR-08 | 验证状态自动标注（未验证/已审核/已确认） | 产物中显式标注 |

**关于 FR-07 的明确设计**：
- 不设置动态差异阈值（用户明确要求）
- 入选标的核心数据必须达到 L2
- L1 与 L2 数据存在差异时，触发 L3 深度核实
- Gate 节点判断是否"差异明显"，规则透明、可配置

#### 2.2.3 服务化

| 功能编号 | 功能描述 | 验收标准 |
|---------|---------|---------|
| FR-09 | REST API 触发流水线 | POST /pipeline 返回 pipeline_id |
| FR-10 | 实时查询执行状态 | GET /pipeline/{id} 返回当前 Stage |
| FR-11 | 获取产物和评测报告 | GET /pipeline/{id}/eval 返回 JSON |
| FR-12 | 支持断点恢复 | 自建 checkpoint 自动持久化 |

### 2.3 非功能需求

与 v5.0 完全一致：

| 需求编号 | 需求类别 | 指标 | 说明 |
|---------|---------|------|------|
| NFR-01 | **可靠性** | 流水线成功率 ≥ 85% | 含 gate 失败和人工介入后的完成率 |
| NFR-02 | **可观测性** | 全链路可追踪 | 每个 Stage 的执行时间、Token 消耗、工具调用次数可查询 |
| NFR-03 | **成本可控** | 单次流水线 ≤ 5 元 | 含 LLM API + 搜索 + Playwright 费用 |
| NFR-04 | **可扩展性** | 支持新增 Stage | 不改核心状态机结构，只需新增 case 分支 |
| NFR-05 | **安全性** | 不执行危险操作 | Agent 只读数据，不写交易指令 |
| NFR-06 | **兼容性** | 产物格式兼容 v4.1/v5.0 | data/products/{DATE}/ 路径和 Schema 不变 |

---

## 三、技术选型决策

### 3.1 为什么从 LangGraph 切换到 OpenAI Agent SDK + 手写状态机？

#### 3.1.1 2026 年行业共识：框架 vs 手写的权衡已经明确

根据 2026 年最新行业研究和生产实践（[Firecrawl Best Frameworks 2026](https://www.firecrawl.dev/blog/best-open-source-agent-frameworks)、[AI Stack Hub LangGraph vs SDK 2026](https://aistackhub.ai/ai-agent-orchestration-platforms)、[Multi-Agent Orchestration 5 Patterns 2026](https://www.digitalapplied.com/blog/multi-agent-orchestration-5-patterns-that-work)）：

**关键数据**：
- LangGraph 月下载量 ~34.5M，企业部署最广，但 **40%+ 的 Agent 项目面临取消风险**（成本与复杂度错配）
- OpenAI Agents SDK 月下载量 ~10.3M，**原型最快**，但被普遍认为是"非完整编排框架"
- **主流迁移模式**：原型用 SDK → 生产迁移到 LangGraph（或手写状态机）
- **手写状态机仍受精英工程团队青睐**：当"框架抽象泄露"成为风险时，自定义控制流仍是首选

**2026 年的关键共识**：
1. **验证必须独立**：2026 年生产级系统的头号可靠性提升来自独立第三方验证，而非智能体间自我确认（[Augment Code 2026](https://www.augmentcode.com/guides/why-multi-agent-llm-systems-fail-and-how-to-fix-them)）
2. **分层验证是标配**：查询理解 → 路由决策 → 检索执行 → 结果验证 → 答案生成，每层职责单一
3. **工具驱动校验**：事实核查依赖搜索与数据库，代码/数学依赖执行环境，而非模型内部推理（[OSINT Agent 研究](https://openreview.net/pdf?id=rj9Gwe2pVe)）

#### 3.1.2 LangGraph 在 StockAI 场景下的真实成本

| 维度 | 表面收益 | 实际成本 |
|------|---------|---------|
| **学习成本** | "JD 要求 LangGraph" | 2-3 周理解图、节点、边、条件路由、Command API |
| **调试成本** | 可视化追踪 | 异步异常堆栈难以阅读，`app.ainvoke()` 内部黑盒 |
| **抽象泄露** | "编译状态机保证顺序" | 复杂条件下 Command API 行为不直观 |
| **状态膨胀** | checkpointer 自动持久化 | state 体积随 Stage 累积，无内置压缩 |
| **并发控制** | Send 原生并行 | 需手写 semaphore 控制 API 限流 |

**核心问题**：LangGraph 解决的是"如何用图表达流程"，但 StockAI 的核心挑战是"**如何确保校验独立于执行**"——这一点 LangGraph 的图内 gate 节点做不到。

#### 3.1.3 OpenAI Agent SDK + 手写状态机的优势

| 维度 | SDK + 手写状态机 | LangGraph |
|------|-----------------|-----------|
| **控制流可见性** | 白盒（每行代码可见） | 灰盒（框架内部处理流转） |
| **校验独立性** | **Judge Agent 物理隔离**，不共享上下文 | Gate 节点与执行节点共享 state，可能集体幻觉 |
| **上下文管理** | **SDK 自动管理** conversation history | 手动维护 state 字典 |
| **工具调用** | **SDK 原生 function calling** + 自动追踪 | `bind_tools` + 手动追踪 |
| **Tracing** | **SDK 内置**，零配置 | 需额外配置 LangSmith |
| **Guardrails** | **SDK 原生 input/output 验证** | 需自建 |
| **调试体验** | `pdb` 单步跟踪，线性代码 | 图结构抽象，堆栈难读 |
| **面试讲解深度** | "状态机设计 + SDK 生态深度使用" | "框架 API 调用" |
| **代码量** | ~1000 行（状态机 200 + SDK 调用 100 + 校验层 300 + 其他 400） | ~1200 行（框架代码 + 适配代码） |

#### 3.1.4 两种方案的代码复杂度对比（诚实分析）

| 需要实现的能力 | LangGraph v5.0 | SDK + 外部校验 v5.1 |
|--------------|---------------|-------------------|
| 8 阶段顺序控制 | `add_edge("s1", "s2")` | `match state.stage:` 手写（~80 行） |
| Gate 检查 | `gate_node` 图节点 | **独立校验引擎**（~250 行） |
| 重试路由 | `add_conditional_edges` | `if retry < 3:`（~50 行） |
| 断点恢复 | `checkpointer` 内置 | `json.dump(state)` 自建（~100 行） |
| 子任务并行 | `Send` + subgraph | `asyncio.gather`（~80 行） |
| 人工介入 | `interrupt()` API | `await event.wait()`（~60 行） |
| 上下文管理 | 手动维护 state | **SDK 自动管理**（0 行） |
| 工具调用 | `bind_tools` | **SDK 原生**（0 行） |
| Tracing | 需额外配置 | **SDK 内置**（0 行） |
| **总代码量** | ~1200 行 | ~1000 行 |

**关键差异**：

| 维度 | LangGraph v5.0 | SDK + 外部校验 v5.1 |
|------|---------------|-------------------|
| **复杂度位置** | 框架学习（一次性） | 自建校验引擎（持续迭代） |
| **控制流确定性** | 编译时确定，但运行时黑盒 | 运行时每行可见 |
| **校验可信度** | Gate 与执行共享 state，可能偏袒 | **Judge 独立上下文，客观裁决** |
| **面试价值** | "会用框架" | "懂原理 + 会用官方生态" |

**坦诚结论**：
两种方案在 StockAI 场景下都可行，代码量相近（1000-1200 行）。v5.1 的核心优势不是"更少代码"，而是：
1. **校验层真正独立**——Judge Agent 不共享生产 Agent 的上下文
2. **调试更直观**——线性代码，pdb 单步跟踪
3. **利用 SDK 原生能力**——上下文管理、Guardrails、Tracing 不需要自建

**对于面试来说**，v5.1 展示的是：
- "我知道什么时候用框架，什么时候手写"
- "我理解校验独立性的工程意义"
- "我熟悉 OpenAI 官方生态的深度能力"

### 3.2 为什么选 OpenAI Agent SDK（而非直接用 openai 库）？

| 维度 | OpenAI Agent SDK | 直接使用 openai 库 |
|------|-----------------|-------------------|
| **Agent 抽象** | `Agent` 类封装 loop、tool calling、context | 每次手动写 while True + message append |
| **上下文管理** | `context_variables` 自动注入 prompt | 手动维护字典 |
| **工具调用** | `function_tool` 装饰器，自动 schema 生成 | 手动写 JSON schema |
| **Guardrails** | `input_guardrail` / `output_guardrail` 原生 | 需自建前置/后置校验 |
| **Handoffs** | `handoff` 原语支持 Agent 间切换 | 手动管理消息传递 |
| **Tracing** | 内置，SDK 自动记录 | 需集成第三方 |

**决策理由**：
1. **减少重复造轮子**：Agent loop、tool calling、context 管理是通用需求，SDK 实现得比我好
2. **Guardrails 原生支持**：金融场景对输入/输出安全要求高，SDK 的 guardrail 比自建更成熟
3. **生态兼容性**：Agent SDK 的 `function_tool` 与 MCP 协议天然对接
4. **面试认可度**：OpenAI 官方 SDK 是 2026 年 Agent 开发的事实标准

### 3.3 为什么保留 FastAPI？

与 v5.0 一致：

| 维度 | FastAPI | Flask | Django | Tornado |
|------|---------|-------|--------|---------|
| **异步原生** | async/await 原生 | 需扩展 | 需扩展 | 原生但生态弱 |
| **自动文档** | Swagger UI 自动生成 | 需配置 | 需配置 | 无 |
| **类型校验** | Pydantic 集成 | 无 | DRF Serializer | 无 |
| **性能** | 高（Starlette） | 中 | 低 | 高 |
| **Agent 场景** | async 后台任务完美契合 | 需 Celery | 过重 | 生态不足 |

### 3.4 为什么保留 Pydantic？

与 v5.0 一致：Pydantic v2 是 FastAPI 和产物 Schema 的共同选择，类型定义一次，全栈复用。

### 3.5 LLM 选型策略

与 v5.0 一致，但增加 SDK 生态适配：

| 场景 | 模型 | 原因 |
|------|------|------|
| **S1/S2 宏观/板块分析** | Kimi K2.5 / Claude 4 | 长上下文（256K），适合处理大量宏观数据 |
| **S3/S5 个股/审核** | Kimi K2.5 | 中文金融数据理解力强 |
| **S6 Fresh Context 审计** | 同模型但**新 Agent 实例** | 物理隔离上下文，避免审计员看到分析过程 |
| **S7 回测** | 轻量模型（如 GPT-4o-mini） | 回测逻辑简单，降低成本 |
| **Eval LLM-as-Judge** | Claude 4 / GPT-5 | 评判能力强，与主分析模型错开避免同分布偏差 |
| **Gate 规则检查** | 无需 LLM | 纯 Python 正则/Schema 校验，确定性高 |
| **外部校验 Judge** | Claude 4 | 独立性强，不易被生产 Agent 带偏 |

### 3.6 向量数据库选型

与 v5.0 一致：当前阶段不需要，预留 Milvus/pgvector 接口。

---

## 四、架构设计原则

### 4.1 分层架构

```
┌─────────────────────────────────────────────────────────────┐
│  交互层：FastAPI REST API                                    │
│  /pipeline /eval /health                                     │
├─────────────────────────────────────────────────────────────┤
│  编排层：手写状态机（StateMachine）                           │
│  S1-S8 状态流转 + 事件驱动 + 自建 Checkpoint                 │
├─────────────────────────────────────────────────────────────┤
│  校验层：外部校验引擎（External Validation Layer）            │
│  Judge Agent + 工具驱动校验 + 分层验证架构                    │
├─────────────────────────────────────────────────────────────┤
│  能力层：OpenAI Agent SDK + Tool Binding                     │
│  Agent.run() + function_tool + Guardrails                    │
├─────────────────────────────────────────────────────────────┤
│  数据层：产物存储 + 缓存 + 验证                               │
│  products / search_cache / playwright_cache / checkpoint     │
└─────────────────────────────────────────────────────────────┘
```

**v5.1 的关键变化**：
- **编排层**从 LangGraph StateGraph 变为**手写状态机**
- **新增校验层**，与能力层物理隔离
- **能力层**使用 OpenAI Agent SDK 替代裸 openai 库调用

**分层原则**：
- 上层依赖下层，下层不感知上层（单向依赖）
- 编排层（状态机）只调度，不执行业务（业务在 Agent 中）
- 校验层独立于执行层，Judge Agent 不共享生产 Agent 的上下文
- 能力层（SDK Agent）可独立测试，与编排无关

### 4.2 关键设计原则

#### 原则 1：确定性优于灵活性

金融分析的 Stage 顺序（S1→S2→...→S8）和数据依赖是**业务规则**。v5.1 用手写状态机的 `match`/`if-else` 显式编码这些规则，每行代码都可见、可调试。

**面试回答**：
> "为什么不用更灵活的图结构？因为金融分析有严格的合规要求。v5.1 用手写状态机，每个状态转移都是一行可见的 Python 代码——S1 执行完先校验，再审核，审核不通过就回到 S1 重试，代码里就是 `match phase: case StagePhase.AUDIT: if passed: state.advance()`。S1/S2/S3 和 S7 都完成后，S5 TotalAuditor 做跨阶段一致性审核。没有框架黑盒，调试时 pdb 单步跟踪就能看懂每一步发生了什么。"

#### 原则 2：校验层与执行层物理隔离

v5.0 的 gate 节点与执行节点共享 LangGraph state，Judge 可能看到生产 Agent 的推理过程，产生"集体幻觉"。v5.1 的校验层：
- **独立的 Agent 实例**（不共享 conversation history）
- **独立的 Prompt**（不共享 system prompt）
- **独立的评分标准**（生产 Agent 看不到校验标准）

**面试回答**：
> "校验层的设计参考了 2026 年行业共识——验证者必须与生产者在提示、上下文、评分标准上完全隔离。我的 Judge Agent 接收的只有'产物 + 标准'，看不到生产 Agent 的推理过程。这避免了验证者被生产者的逻辑带偏，是 PwC 实现 7 倍准确率提升的核心机制。"

#### 原则 3：状态是唯一的真相来源

与 v5.0 一致：所有产物（S1-S8）必须通过 `state.products` 流转，禁止节点直接读写文件系统。

#### 原则 4：Eval 驱动迭代

与 v5.0 一致：每个设计决策必须有 Eval 指标支撑。

#### 原则 5：成本意识贯穿设计

与 v5.0 一致。

---

## 五、功能边界定义

### 5.1 系统边界

与 v5.0 一致：以"数据处理逻辑归属"为界。

**系统内**：
- S1-S8 分析流水线编排与执行
- 门控检查与重试决策
- L1/L2/L3 数据验证逻辑
- **外部校验引擎**（Judge Agent、工具驱动校验）
- 分析产物生成与持久化
- Eval 评测体系

**系统外**：
- 原始数据渠道（搜索引擎、财经网站）
- 行情 API
- LLM 推理服务
- 交易执行

### 5.2 模块边界

| 模块 | 职责 | 不做什么 |
|------|------|---------|
| **orchestrator/state_machine** | 定义状态机结构、状态流转、事件处理 | 不调用 LLM（由 Agent 负责） |
| **orchestrator/agents** | 实现每个 Stage 的 Agent（prompt + tools） | 不决定执行顺序（由状态机决定） |
| **validation/engine** | 外部校验：Judge Agent、规则检查、交叉验证 | 不生成分析内容 |
| **api/routers** | HTTP 请求解析、响应序列化 | 不执行业务逻辑（调用状态机） |
| **eval/** | 评测产物质量、生成报告 | 不修改产物 |
| **tools/** | 工具封装、MCP Wrapper、Pre/Post Check | 不调用 LLM（纯 Python） |
| **agent_runtime/** | 数据缓存、Schema 定义、Checkpoint | 不生成分析内容 |

### 5.3 数据边界

与 v5.0 一致。

### 5.4 意图识别与 Stage 路由

与 v5.0 一致：三层防护（规则 → LLM → 校验）。

### 5.5 Prompt 与 Skill 的职责边界（唯一真相源）

与 v5.0 一致：规则只在 gate/校验引擎代码中，prompt 和 skill 只描述框架和思维模型。

---

## 六、数据流设计

### 6.1 主数据流：触发 → 执行 → 校验 → 评测

```
用户/定时任务
    │
    ▼
POST /api/v1/pipeline
    │
    ▼
FastAPI 创建 pipeline_id，写入 job_store
    │
    ▼
后台 asyncio Task 启动
    │
    ▼
状态机.run(state, config)
    │
    ├──→ init：加载配置、检查断点
    │
    ├──→ S1 宏观分析循环
    │       ├──→ S1.EXECUTE：Agent 生成宏观分析
    │       ├──→ S1.VALIDATE：规则校验（格式、字段）
    │       │       ├─ FAIL → 返回 S1.EXECUTE（修正）
    │       │       └─ PASS → S1.AUDIT
    │       ├──→ S1.AUDIT：逻辑审核（推理质量、数据支撑）
    │       │       ├─ FAIL → 返回 S1.EXECUTE（带上审核反馈修正）
    │       │       └─ PASS → 进入 S2
    │       └──→ 产物写入 state.products["S1"]
    │
    ├──→ S2 板块分析循环（同 S1 结构：EXECUTE→VALIDATE→AUDIT）
    │       └──→ 产物写入 state.products["S2"]
    │
    ├──→ S3 个股筛选循环（同 S1 结构：EXECUTE→VALIDATE→AUDIT）
    │       └──→ 产物写入 state.products["S3"]
    │
    ├──→ S4 计算验算（执行→校验，无审核）
    │       ├──→ S4.EXECUTE：利润预测、目标价计算
    │       ├──→ S4.VALIDATE：数值校验（公式复现）
    │       │       ├─ FAIL → 返回 S4.EXECUTE
    │       │       └─ PASS → 进入 S6
    │       └──→ 产物写入 state.products["S4"]
    │
    ├──→ S6 Fresh Context 反向审计（执行→校验，无审核）
    │       └──→ 产物写入 state.products["S6"]
    │
    ├──→ S7 回测验证循环（同 S1 结构：EXECUTE→VALIDATE→AUDIT）
    │       └──→ 产物写入 state.products["S7"]
    │
    ├──→ S5 总审核：审核 S1+S2+S3+S7 四阶段产物一致性
    │       ├──→ 检查宏观-板块-个股-回测逻辑链条
    │       ├──→ 检查 S7 回测产出的模型参数、skill/插件/MCP/prompt 优化建议
    │       │         是否与 S1/S2/S3 分析结论一致
    │       ├──→ FAIL → 定位问题 Stage → 返回该 Stage.EXECUTE
    │       └──→ PASS → 进入 S8
    │
    ├──→ S8 报告整合（执行→校验，无审核）
    │       └──→ 写入 reports/{DATE}/daily_report.md
    │
    └──→ end：生成执行摘要，保存 checkpoint
    │
    ▼
Eval 自动触发（如果配置 enable_eval）
    │
    ▼
评测报告写入 data/eval/{pipeline_id}_report.json
    │
    ▼
用户 GET /api/v1/pipeline/{id}/eval 查看报告
```

**v5.1 的关键变化**：
- **Stage 内执行→校验→审核循环**：分析型 Stage（S1/S2/S3/S7）每个都有完整的执行→校验→审核循环
- **审核反馈自动注入**：审核失败后，反馈自动注入下一轮执行的上下文
- **总审核（S5）**：S7 回测审核通过后，执行总审核检查 S1+S2+S3+S7 四阶段跨阶段一致性
- **Agent 调用使用 `Agent.run()`**（SDK 自动处理工具调用和上下文）
- **断点恢复通过自建 checkpoint**（JSON 文件）而非框架黑盒

**Stage 内循环的业务逻辑**：
- **EXECUTE**：Agent 生成产物
- **VALIDATE**：规则校验（格式、字段、Schema）——快速、低成本
- **AUDIT**：逻辑审核（推理质量、与上游一致性）——深度、高成本
- **VALIDATE FAIL**：直接返回 EXECUTE，带上规则错误提示
- **AUDIT FAIL**：返回 EXECUTE，带上审核反馈（如"宏观建议减仓但选了高β股"）
- **循环上限**：每个 Stage 最多 3 次完整循环，超限触发人工介入

**总审核（S5）的业务逻辑**：
- S1/S2/S3/S7 各自的审核循环都通过后，执行总审核
- 总审核检查四阶段产物的**跨阶段一致性**（而非单阶段质量）
- 总审核 FAIL → 定位问题 Stage（S1/S2/S3/S7）→ 该 Stage 重新进入 EXECUTE
- 总审核 PASS → 进入 S8 报告整合
- **新增**：总审核需验证 S7 回测产出的模型参数、skill/插件/MCP/prompt 优化建议是否与 S1/S2/S3 分析结论一致

### 6.2 子任务数据流：S3 并行分析

```
S2 产物（候选池：A, B, C, D, E, F）
    │
    ▼
状态机：拆分为 2 批（每批 3 只）
    │
    ├──→ asyncio.gather(
    │       agent_a.run(),
    │       agent_b.run(),
    │       agent_c.run()
    │     )
    │       每个 Agent：
    │         1. SDK 自动管理上下文
    │         2. 如需数据，自动调用 search_web（function calling）
    │         3. 返回分析结果
    │
    ▼
收集 3 个结果
    │
    ▼
整合为 stock.json，写入 state.products["S3"]
    │
    ▼
校验层：验证 S3 产物完整性
```

**v5.1 的关键变化**：
- 并行用 `asyncio.gather`（Python 原生）替代 LangGraph `Send`
- 每个 Agent 是独立的 SDK Agent 实例，上下文自动隔离
- 并发数由 `asyncio.Semaphore(3)` 控制（替代 LangGraph 的默认全并行）

### 6.3 异常数据流：校验失败 → 重试 → 人工介入

```
S1 Agent 生成产物
    │
    ▼
校验层检查 → FAIL
    │
    ▼
retry_count = 1
    │
    ▼
回到 S1（保留上游已通过产物，只重做当前 Stage）
    │
    ▼
S1 重新生成 → 校验层检查 → FAIL
    │
    ▼
retry_count = 2
    │
    ▼
S1 重新生成 → 校验层检查 → FAIL
    │
    ▼
retry_count = 3（达到上限）
    │
    ▼
状态机：路由到 WAITING_FOR_INTERVENTION
    │
    ▼
状态持久化到 checkpoint/{pipeline_id}.json
    │
    ▼
HTTP API 返回 "waiting_for_intervention"
    │
    ▼
用户查看产物，决定：
    ├──→ 修改产物后 POST /intervention → continue
    │       └──→ 状态机恢复，校验标记为 USER_OVERRIDE，继续 S2
    └──→ POST /intervention → abort
            └──→ 状态机终止，状态标记为 ABORTED
```

---

## 七、异常处理设计

### 7.1 异常分类与处理策略

与 v5.0 一致：

| 异常类型 | 示例 | 处理策略 | 恢复方式 |
|---------|------|---------|---------|
| **业务异常** | 校验 FAIL | 自动重试（max=3）→ 人工介入 | 用户决策后恢复 |
| **LLM 异常** | API 超时、Rate Limit | 指数退避重试（1s → 2s → 4s）→ 降级到备用模型 | 自动恢复 |
| **工具异常** | SearchWeb 返回空 | 换 query 重试 2 次 → 标注"数据缺失" | 自动降级 |
| **网络异常** | Playwright 页面加载失败 | 重试 1 次 → 降级为 L2 | 自动降级 |
| **系统异常** | 磁盘满、内存不足 | 记录日志 → 优雅终止 → 报警 | 人工处理 |

### 7.2 降级策略

与 v5.0 一致：

```
正常流程：L1 推理 → L2 SearchWeb → L3 Playwright
    │
    ├──→ L2 失败（SearchWeb 被封）→ 降级为 L1 + 标注"未验证"
    │
    ├──→ L3 失败（Playwright 超时）→ 降级为 L2 + 标注"已审核"
    │
    └──→ LLM API 失败 → 降级到备用模型（如 GPT-4o-mini）
            └──→ 备用模型也失败 → 暂停流水线，等待人工
```

### 7.3 熔断机制

与 v5.0 一致：

| 场景 | 阈值 | 动作 |
|------|------|------|
| 同一 Stage 连续失败 | 3 次 | 触发人工介入 |
| LLM API 连续超时 | 5 次 | 切换备用模型 |
| SearchWeb 连续空返回 | 3 次 | 暂停搜索，标注"数据缺失" |
| 单次流水线 Token 消耗 | 超过预算 150% | 触发预警，记录到 RALPH |

---

## 八、可扩展性设计

### 8.1 新增 Stage

```python
# 新增 S9 行业对比 Stage，只需：

# 1. 实现 Agent
s9_agent = Agent(
    name="industry-comparer",
    instructions=load_prompt("prompts/industry-compare.md"),
    tools=[search_web]
)

# 2. 在状态机中新增 case 分支
match state.current_stage:
    ...
    case "S8":
        if gate_pass:
            state.current_stage = "S9"
    case "S9":
        result = await s9_agent.run(build_context(state))
        state.products["S9"] = result
        # 3. 校验层自动覆盖（无需修改校验引擎）
        validation_result = await validation_engine.check(state, "S9")
        ...
```

**扩展原则**：新增 Stage 只需新增 Agent + 状态机分支 + Prompt 文件，校验层通用。

### 8.2 新增数据源

```python
# 新增"雪球"数据源，只需：

@function_tool
def search_xueqiu(query: str) -> str:
    """雪球网搜索工具"""
    return xueqiu_client.search(query)

# 在 Agent 的 tools 列表中添加
s3_agent = Agent(
    name="stock-picker",
    instructions=...,
    tools=[search_web, search_xueqiu, browser_snapshot]
)
```

### 8.3 新增评测维度

与 v5.0 一致。

---

## 九、安全性设计

### 9.1 Agent 安全边界

与 v5.0 一致：只读原则、最小权限、审计追踪、人工介入。

### 9.2 Prompt 安全

与 v5.0 一致。

### 9.3 OWASP LLM Top 10 对应

与 v5.0 一致。

### 9.4 Hook 分层架构

v5.1 的 Hook 架构保持三层，但实现方式调整：

```
用户请求 / 定时触发
    │
    ▼
┌─────────────────────────────────────────────┐
│  Layer 1: 编排层 Hook（手写状态机）          │
│  - 状态机代码：stage 顺序强制                 │
│  - 校验层调用：每个 stage 后必经              │
│  - 重试上限：硬编码 retry < 3               │
│  - 人工介入：await event.wait()              │
└──────────────┬──────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────┐
│  Layer 2: 执行层 Hook（SDK Guardrails +     │
│              MCP Wrapper）                   │
│  - SDK Guardrails：输入/输出安全校验          │
│  - MCP Pre-check：参数校验、白名单、配额      │
│  - MCP Post-check：结果质量、异常检测         │
│  - Experience Reminder：历史失败经验          │
└──────────────┬──────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────┐
│  Layer 3: 基础设施 Hook                      │
│  - Bash Hook：命令拦截、危险操作阻断          │
│  - 审计日志：所有操作不可篡改记录               │
│  - 权限校验：最小权限原则                     │
└─────────────────────────────────────────────┘
```

#### Layer 1：编排层 Hook（手写状态机）

v5.1 最核心的安全机制。AI 无法绕过，因为状态机代码是**命令式执行**：

| Hook 点 | 实现 | Agent 能否绕过？ |
|---------|------|----------------|
| Stage 顺序 | `match state.stage:` 代码硬编码 | **不能** |
| 校验检查 | 每个 stage 后 `await validation_engine.check()` | **不能** |
| 重试上限 | `if retry_count < 3:` 硬编码 | **不能** |
| 人工介入 | `await intervention_event.wait()` 阻塞 | **不能** |

**关键设计**：Agent 只负责生成内容，**不控制流程**。流程控制由状态机代码保证。

#### Layer 2：执行层 Hook（SDK Guardrails + MCP Wrapper）

v5.1 新增 SDK Guardrails：

```python
from agents import Agent, input_guardrail, output_guardrail

@input_guardrail
def check_input_safety(context, agent, input_data):
    """输入安全校验：防止 prompt 注入"""
    if contains_dangerous_keywords(input_data):
        return GuardrailResult(
            output_info={"error": "输入包含危险关键词"},
            tripwire_triggered=True
        )
    return GuardrailResult(output_info={}, tripwire_triggered=False)

@output_guardrail
def check_output_format(context, agent, output_data):
    """输出格式校验：确保符合产物 Schema"""
    try:
        validate_product_schema(output_data)
        return GuardrailResult(output_info={}, tripwire_triggered=False)
    except ValidationError as e:
        return GuardrailResult(
            output_info={"error": f"格式校验失败: {e}"},
            tripwire_triggered=True
        )

# Agent 定义时绑定 Guardrails
s3_agent = Agent(
    name="stock-picker",
    instructions=...,
    tools=[search_web, browser_snapshot],
    input_guardrails=[check_input_safety],
    output_guardrails=[check_output_format]
)
```

**SDK Guardrails  vs 自建校验**：

| 维度 | SDK Guardrails | 自建校验函数 |
|------|---------------|-------------|
| **调用时机** | Agent loop 内部自动触发 | 需手动在每次 Agent 调用后执行 |
| **错误处理** | `tripwire_triggered=True` 自动阻断 | 需手动写 if/return |
| **追踪集成** | 自动记录到 SDK tracing | 需手动记录 |
| **适用场景** | 通用安全校验（输入消毒、格式检查） | 业务特定校验（金融指标范围） |

**设计策略**：
- **通用安全**用 SDK Guardrails（输入消毒、格式检查）
- **业务规则**用自建校验引擎（PE 范围、字段完整性）
- **两者互补**，不重复

#### Layer 3：基础设施 Hook

与 v5.0 一致。

---

## 十、状态管理与记忆模块

### 10.1 状态定义（替代 LangGraph TypedDict）

v5.1 不再依赖 LangGraph 的 `TypedDict` + `Annotated` 机制，使用标准 Python dataclass：

```python
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from datetime import datetime
from enum import Enum

class StageStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    WAITING_INTERVENTION = "waiting_intervention"

class ValidationStatus(Enum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    USER_OVERRIDE = "user_override"

@dataclass
class GateResult:
    """单阶段校验结果"""
    status: ValidationStatus
    stage: str
    tier: str
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked_at: str = field(default_factory=lambda: datetime.now().isoformat())

@dataclass
class VerifyRecord:
    """单字段三级验证记录"""
    field: str
    l1_value: Any = None
    l2_value: Any = None
    l3_value: Any = None
    verify_level: str = "L1"  # "L1" / "L2" / "L3"
    l2_sources: List[str] = field(default_factory=list)
    l3_url: str = ""

@dataclass
class PipelineState:
    """
    v5.1 全局状态。
    纯 Python dataclass，无框架依赖，JSON 可序列化。
    """
    # 基础信息
    pipeline_id: str
    date: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    # 流水线进度
    current_stage: str = "init"    # "init" / "S1" / "S2" / ... / "done"
    current_phase: StagePhase = StagePhase.EXECUTE  # v5.1 新增：Stage 内子阶段
    current_tier: str = "default"
    status: StageStatus = StageStatus.PENDING

    # 产物（v4.1/v5.0 的 data/products/{DATE}/ 映射到内存）
    products: Dict[str, Any] = field(default_factory=dict)
    # { "S1": {...}, "S2": {...}, "S3": {...}, ... }

    # 校验结果（累积）
    gate_results: List[GateResult] = field(default_factory=list)

    # 重试计数（按 stage_phase，如 "S1_validate"、"S1_audit"）
    retry_counts: Dict[str, int] = field(default_factory=dict)

    # 审核反馈（v5.1 新增：审核失败后注入下一轮的反馈）
    audit_feedback: Dict[str, str] = field(default_factory=dict)

    # 总审核目标（v5.1 新增：总审核失败后定位的问题 Stage）
    total_audit_target: Optional[str] = None

    # 三级验证状态
    verify_records: List[VerifyRecord] = field(default_factory=list)

    # 用户介入队列
    pending_interventions: List[Dict[str, Any]] = field(default_factory=list)

    # 配置（模型选择、温度等）
    config: Dict[str, Any] = field(default_factory=dict)

    # 执行元数据（用于 tracing 和成本统计）
    execution_log: List[Dict[str, Any]] = field(default_factory=list)
    total_tokens: int = 0
    total_cost: float = 0.0

    def to_dict(self) -> dict:
        """序列化为字典，用于 checkpoint 保存"""
        return {
            "pipeline_id": self.pipeline_id,
            "date": self.date,
            "created_at": self.created_at,
            "current_stage": self.current_stage,
            "current_phase": self.current_phase.value,
            "current_tier": self.current_tier,
            "status": self.status.value,
            "audit_feedback": self.audit_feedback,
            "total_audit_target": self.total_audit_target,
            "products": self.products,
            "gate_results": [
                {
                    "status": r.status.value,
                    "stage": r.stage,
                    "tier": r.tier,
                    "errors": r.errors,
                    "warnings": r.warnings,
                    "checked_at": r.checked_at
                }
                for r in self.gate_results
            ],
            "retry_counts": self.retry_counts,
            "verify_records": [
                {
                    "field": r.field,
                    "l1_value": r.l1_value,
                    "l2_value": r.l2_value,
                    "l3_value": r.l3_value,
                    "verify_level": r.verify_level,
                    "l2_sources": r.l2_sources,
                    "l3_url": r.l3_url
                }
                for r in self.verify_records
            ],
            "pending_interventions": self.pending_interventions,
            "config": self.config,
            "execution_log": self.execution_log,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PipelineState":
        """从字典反序列化，用于 checkpoint 恢复"""
        state = cls(
            pipeline_id=data["pipeline_id"],
            date=data["date"],
            created_at=data.get("created_at", datetime.now().isoformat()),
            current_stage=data.get("current_stage", "init"),
            current_phase=StagePhase(data.get("current_phase", "execute")),
            current_tier=data.get("current_tier", "default"),
            status=StageStatus(data.get("status", "pending")),
            audit_feedback=data.get("audit_feedback", {}),
            total_audit_target=data.get("total_audit_target"),
            products=data.get("products", {}),
            gate_results=[
                GateResult(
                    status=ValidationStatus(r["status"]),
                    stage=r["stage"],
                    tier=r["tier"],
                    errors=r.get("errors", []),
                    warnings=r.get("warnings", []),
                    checked_at=r.get("checked_at", "")
                )
                for r in data.get("gate_results", [])
            ],
            retry_counts=data.get("retry_counts", {}),
            verify_records=[
                VerifyRecord(
                    field=r["field"],
                    l1_value=r.get("l1_value"),
                    l2_value=r.get("l2_value"),
                    l3_value=r.get("l3_value"),
                    verify_level=r.get("verify_level", "L1"),
                    l2_sources=r.get("l2_sources", []),
                    l3_url=r.get("l3_url", "")
                )
                for r in data.get("verify_records", [])
            ],
            pending_interventions=data.get("pending_interventions", []),
            config=data.get("config", {}),
            execution_log=data.get("execution_log", []),
            total_tokens=data.get("total_tokens", 0),
            total_cost=data.get("total_cost", 0.0)
        )
        return state
```

**v5.1 的关键变化**：
- 从 LangGraph `TypedDict` + `Annotated[..., add]` 变为标准 `dataclass`
- `to_dict()` / `from_dict()` 方法实现显式序列化（替代 checkpointer 黑盒）
- 状态完全可见：checkpoint 是 JSON 文件，人类可读、可手动修改

### 10.2 自建 Checkpoint 机制（替代 LangGraph checkpointer）

```python
import json
import asyncio
from pathlib import Path

class CheckpointManager:
    """
    v5.1 自建断点管理器。
    替代 LangGraph checkpointer，完全透明可控。
    """

    def __init__(self, checkpoint_dir: str = "data/checkpoint"):
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

    def save(self, state: PipelineState) -> str:
        """保存状态到 JSON 文件"""
        checkpoint_path = self.checkpoint_dir / f"{state.pipeline_id}.json"
        with open(checkpoint_path, 'w', encoding='utf-8') as f:
            json.dump(state.to_dict(), f, ensure_ascii=False, indent=2)
        return str(checkpoint_path)

    def load(self, pipeline_id: str) -> Optional[PipelineState]:
        """从 JSON 文件恢复状态"""
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"
        if not checkpoint_path.exists():
            return None
        with open(checkpoint_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return PipelineState.from_dict(data)

    def list_checkpoints(self) -> List[str]:
        """列出所有可恢复的流水线"""
        return [f.stem for f in self.checkpoint_dir.glob("*.json")]

    def delete(self, pipeline_id: str):
        """删除 checkpoint"""
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"
        if checkpoint_path.exists():
            checkpoint_path.unlink()
```

**与 LangGraph checkpointer 的对比**：

| 维度 | LangGraph checkpointer | v5.1 自建 Checkpoint |
|------|----------------------|---------------------|
| **存储格式** | 黑盒（框架内部序列化） | **JSON 明文**，人类可读 |
| **恢复方式** | `app.invoke(None, config)` | `CheckpointManager.load()` + 状态机恢复 |
| **调试体验** | 难，需框架工具 | **易，直接看 JSON 文件** |
| **手动修复** | 不支持 | **支持**，直接编辑 JSON |
| **扩展性** | 受框架限制 | **无限制**，可自定义字段 |
| **代码量** | 0（框架提供） | ~50 行 |

### 10.3 记忆模块设计（三层架构）

与 v5.0 一致，但实现方式调整：

| 记忆层级 | 载体 | 生命周期 | 容量 | 用途 |
|---------|------|---------|------|------|
| **短期记忆** | `PipelineState`（dataclass） | 单次流水线内 | ~128K tokens | Stage 间数据传递、校验判断、重试状态 |
| **中期记忆** | `RALPH.json` + SQLite | 跨日期，永久 | MB 级 | 回测对比、历史校验通过率、模型效果追踪 |
| **长期记忆** | 向量数据库（预留） | 永久 | GB 级 | 历史分析报告嵌入、相似行情检索、知识库问答 |

#### 短期记忆：Context Window 内的精密管理

v5.1 的短期记忆与 v5.0 策略相同，但由 SDK 自动管理 Agent 的 conversation history：

```python
# S3 分析 Agent 构建上下文时，不是塞全文，而是分层摘要
def build_context_for_s3(state: PipelineState) -> str:
    """
    为 S3 构建精简上下文。
    不是把 S1 报告全文塞进去，而是提取关键决策因子。
    """
    s1 = state.products.get("S1", {})
    s2 = state.products.get("S2", {})

    return f"""
    【宏观摘要】{s1.get('core_conclusion', 'N/A')}（仓位系数: {s1.get('position_coeff', 'N/A')}）
    【板块方向】{s2.get('top_sectors', 'N/A')}（Q2评分≥60）
    【硬性约束】PE 0-80, PB 0.5-10, 负债率<70%
    """  # 约 200 tokens，而非 S1 全文 2000+ tokens
```

**关键设计**：Agent SDK 自动管理 conversation history，但**传入的 context 由我们控制**——只给做决策必需的最小信息集。

### 10.4 Context Compact 模块（上下文压缩）

与 v5.0 一致：S6 Fresh Context 审计节点采用 audit_kit 压缩（~500 tokens）。

```python
def compact_for_audit(products: dict) -> dict:
    """
    从 S1-S5 产物中提取审计 kit（压缩后的关键事实）。
    总长度控制在 500 tokens 以内。
    """
    return {
        "macro_position": products.get("S1", {}).get("position_coeff", "N/A"),
        "top_sector": f"{products.get('S2', {}).get('top_sector', 'N/A')}"
                      f"({products.get('S2', {}).get('score', 'N/A')}分)",
        "selected_stocks": [
            f"{s['code']}: {s['name']}, PE={s.get('pe', 'N/A')}, "
            f"验证={s.get('verify_level', 'N/A')}"
            for s in products.get("S3", {}).get("stocks", [])
        ],
        "calc_target_price": products.get("S4", {}).get("target_price", "N/A"),
        "risk_flags": products.get("S5", {}).get("risk_flags", [])
    }
```

---

## 十一、主状态机架构（核心变化：Stage 内执行→校验→审核循环）

### 11.1 状态流转图（v5.1 修订版：每个 Stage 内嵌执行→校验→审核循环）

```
[INIT]
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S1 宏观分析循环                                               │
│  [S1.EXECUTE] → [S1.VALIDATE] → [S1.AUDIT]                   │
│       ↑              │    FAIL        │    FAIL               │
│       │              │ PASS           │ (retry<3)             │
│       └──────────────┘                └────→ 返回 S1.EXECUTE   │
│                                       │    (retry>=3)         │
│                                       └────→ [INTERRUPT]      │
│                                              AUDIT PASS → 进入 S2 │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S2 板块分析循环（同 S1 结构）                                   │
│  [S2.EXECUTE] → [S2.VALIDATE] → [S2.AUDIT] → AUDIT PASS → S3  │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S3 个股筛选循环（同 S1 结构）                                   │
│  [S3.EXECUTE] → [S3.VALIDATE] → [S3.AUDIT] → AUDIT PASS      │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S4 计算验算（仅需校验，无需审核）                               │
│  [S4.EXECUTE] → [S4.VALIDATE] → VALIDATE PASS → S6            │
│       ↑              │ FAIL                                    │
│       └──────────────┘ 返回 S4.EXECUTE                         │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S6 Fresh Context 审计（仅需校验）                               │
│  [S6.EXECUTE] → [S6.VALIDATE] → VALIDATE PASS → S7            │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S7 回测验证循环（同 S1 结构）                                   │
│  [S7.EXECUTE] → [S7.VALIDATE] → [S7.AUDIT] → AUDIT PASS      │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  总审核（S5）：审核 S1+S2+S3+S7 四阶段最终产物                   │
│  [TOTAL_AUDIT]                                                │
│       │ FAIL                                                   │
│       ├─→ 定位问题 Stage → 返回该 Stage.EXECUTE                 │
│       │ PASS                                                   │
│       └─→ 进入 S8                                              │
└──────────────────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────────────────┐
│  S8 报告整合（仅需校验）                                         │
│  [S8.EXECUTE] → [S8.VALIDATE] → VALIDATE PASS → [DONE]        │
└──────────────────────────────────────────────────────────────┘

[INTERRUPT] ──→(user_continue)──→ 返回被中断的 Stage.EXECUTE
         └──→(user_abort)──────→ [DONE]
```

**v5.1 Stage 内循环的关键设计**：

| Stage | 执行→校验→审核循环 | 总审核参与 | 说明 |
|-------|-------------------|-----------|------|
| **S1** 宏观分析 | ✅ 完整循环 | ✅ 参与总审核 | 宏观方向决定后续所有分析 |
| **S2** 板块分析 | ✅ 完整循环 | ✅ 参与总审核 | 板块选择必须与宏观一致 |
| **S3** 个股筛选 | ✅ 完整循环 | ✅ 参与总审核 | 个股必须与板块匹配 |
| **S4** 计算验算 | 执行→校验（无审核） | ❌ | 纯数值计算，规则校验足够 |
| **S6** Fresh Context | 执行→校验（无审核） | ❌ | 独立审计，自身就是审核角色 |
| **S7** 回测验证 | ✅ 完整循环 | ✅ 参与总审核 | 回测结果 + 模型参数/ skill/插件/MCP/prompt 优化建议 |
| **S5** 总审核 | — | — | 审核 S1+S2+S3+S7 四阶段产物一致性 |
| **S8** 报告整合 | 执行→校验（无审核） | ❌ | 格式校验 + 完整性校验 |

**为什么 S1/S2/S3/S7 需要审核循环，而 S4/S6/S8 不需要？**

| Stage 类型 | 为什么需要审核 | 为什么不需要审核 |
|-----------|--------------|----------------|
| **分析型**（S1/S2/S3/S7） | 输出是**推理结论**，可能存在逻辑错误、方向偏差、自我矛盾 | — |
| **计算型**（S4） | — | 输出是**数值结果**，正确性可通过规则校验（公式复现）验证 |
| **审计型**（S6） | — | 本身就是审计角色，其输出是审核结论，由校验层检查格式 |
| **整合型**（S8） | — | 输出是**格式整合**，正确性可通过完整性校验验证 |

**审核循环的业务逻辑**：
1. **EXECUTE**：Agent 生成产物
2. **VALIDATE**：规则校验（格式、字段、Schema）——快速、低成本
3. **AUDIT**：逻辑审核（推理质量、与上游一致性）——深度、高成本
4. **VALIDATE FAIL**：直接返回 EXECUTE，带上规则错误提示
5. **AUDIT FAIL**：返回 EXECUTE，带上审核反馈（如"宏观建议减仓但选了高β股"）
6. **审核循环上限**：每个 Stage 最多 3 次完整循环（EXECUTE→VALIDATE→AUDIT），超限触发人工介入

**总审核（S5）的业务逻辑**：
- 在 S1/S2/S3 各自的审核循环都通过后，执行总审核
- 总审核检查四阶段产物的**跨阶段一致性**（而非单阶段质量）
- 总审核 FAIL → 定位问题 Stage → 该 Stage 重新进入 EXECUTE（带上总审核反馈）
- 总审核 PASS → 进入 S4 计算

### 11.2 状态机核心代码（v5.1 修订：Stage 内循环 + 总审核）

```python
import asyncio
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, Callable, Set
from enum import Enum, auto

class StagePhase(Enum):
    """Stage 内子阶段"""
    EXECUTE = "execute"
    VALIDATE = "validate"
    AUDIT = "audit"
    TOTAL_AUDIT = "total_audit"

# 需要完整循环（执行→校验→审核）的 Stage
STAGES_WITH_AUDIT: Set[str] = {"S1", "S2", "S3", "S7"}

# 只需要校验（执行→校验）的 Stage
STAGES_VALIDATE_ONLY: Set[str] = {"S4", "S6", "S8"}

@dataclass
class PipelineState:
    """
    v5.1 全局状态（修订版）。
    增加 current_phase 字段支持 Stage 内循环。
    """
    # ... 其他字段不变 ...
    current_stage: str = "init"
    current_phase: StagePhase = StagePhase.EXECUTE
    # 记录当前 Stage 的审核反馈（用于修正时注入 prompt）
    audit_feedback: Dict[str, str] = field(default_factory=dict)
    # 总审核发现的问题 Stage
    total_audit_target: Optional[str] = None

@dataclass
class StateMachine:
    """
    StockAI 核心状态机（v5.1 修订版）。
    支持 Stage 内执行→校验→审核循环 + 总审核。
    """
    state: PipelineState
    checkpoint_mgr: CheckpointManager
    validation_engine: ValidationEngine
    stage_auditor: StageAuditor          # 阶段审核器（每个 Stage 的专属审核）
    total_auditor: TotalAuditor          # 总审核器（审核 S1+S2+S3）
    agents: Dict[str, Agent]
    max_retries: int = 3

    def __post_init__(self):
        self.stage_handlers = {
            "S1": self._run_s1, "S2": self._run_s2, "S3": self._run_s3,
            "S4": self._run_s4, "S5": self._run_s5, "S6": self._run_s6,
            "S7": self._run_s7, "S8": self._run_s8,
        }

    async def run(self) -> PipelineState:
        """状态机主循环"""
        while self.state.current_stage not in ("done", "interrupt"):
            # 保存 checkpoint（每个状态转换前）
            self.checkpoint_mgr.save(self.state)

            stage = self.state.current_stage
            phase = self.state.current_phase

            # ==== 初始化 ====
            if stage == "init":
                self.state.current_stage = "S1"
                self.state.current_phase = StagePhase.EXECUTE
                continue

            # ==== 执行阶段 ====
            if phase == StagePhase.EXECUTE:
                await self._execute_stage(stage)
                self.state.current_phase = StagePhase.VALIDATE
                continue

            # ==== 校验阶段 ====
            if phase == StagePhase.VALIDATE:
                validation = await self._run_validation(stage)

                if validation.status == ValidationStatus.PASS:
                    # 校验通过
                    if stage in STAGES_WITH_AUDIT:
                        # 需要审核的 Stage → 进入审核
                        self.state.current_phase = StagePhase.AUDIT
                    elif stage == "S3":
                        # S3 校验通过且 S3 审核也通过后 → 进入总审核
                        # 注意：S3 的审核在 AUDIT 分支处理，这里不会走到
                        pass
                    else:
                        # 不需要审核的 Stage → 直接进入下一 Stage
                        self._advance_to_next_stage(stage)
                else:
                    # 校验失败 → 处理失败（重试或中断）
                    should_continue = await self._handle_failure(stage, "validate", validation)
                    if not should_continue:
                        break
                continue

            # ==== 审核阶段（S1/S2/S3/S7）====
            if phase == StagePhase.AUDIT:
                audit_result = await self._run_stage_audit(stage)

                if audit_result.status == ValidationStatus.PASS:
                    # 阶段审核通过
                    if stage == "S3":
                        # S3 审核通过后 → 进入总审核（S5）
                        self.state.current_stage = "S5"
                        self.state.current_phase = StagePhase.TOTAL_AUDIT
                    else:
                        # S1/S2/S7 审核通过后 → 进入下一 Stage
                        self._advance_to_next_stage(stage)
                else:
                    # 审核失败 → 处理失败（重试或中断）
                    # 保存审核反馈，用于下一轮修正
                    self.state.audit_feedback[stage] = audit_result.feedback
                    should_continue = await self._handle_failure(stage, "audit", audit_result)
                    if not should_continue:
                        break
                continue

            # ==== 总审核阶段（S5）====
            if phase == StagePhase.TOTAL_AUDIT:
                total_audit = await self._run_total_audit()

                if total_audit.status == ValidationStatus.PASS:
                    # 总审核通过 → 进入 S4 计算
                    self._advance_to_next_stage("S5")
                else:
                    # 总审核失败 → 定位问题 Stage，返回重新执行
                    problem_stage = total_audit.problem_stage  # "S1" / "S2" / "S3"
                    self.state.total_audit_target = problem_stage
                    self.state.audit_feedback[problem_stage] = total_audit.feedback
                    # 重置问题 Stage 的重试计数（给它新的 3 次机会）
                    self.state.retry_counts[problem_stage] = 0
                    self.state.current_stage = problem_stage
                    self.state.current_phase = StagePhase.EXECUTE
                continue

            # ==== 人工介入 ====
            if stage == "interrupt":
                await self._wait_for_intervention()
                if self.state.status == StageStatus.ABORTED:
                    self.state.current_stage = "done"
                else:
                    # 恢复被中断的 Stage
                    resume_stage = self.state.pending_interventions[-1].get("stage", "S1")
                    self.state.current_stage = resume_stage
                    self.state.current_phase = StagePhase.EXECUTE
                continue

        # 最终保存
        self.state.status = StageStatus.COMPLETED
        self.checkpoint_mgr.save(self.state)
        return self.state

    async def _execute_stage(self, stage: str):
        """执行单个 Stage"""
        handler = self.stage_handlers[stage]

        # 构建执行上下文（包含审核反馈，如果有）
        context = self._build_execution_context(stage)

        # 记录执行开始
        self._log_action(stage, "execute_start", {
            "has_feedback": stage in self.state.audit_feedback,
            "feedback": self.state.audit_feedback.get(stage, "")
        })

        # 调用 Stage 处理函数
        result = await handler(context)

        # 保存产物
        self.state.products[stage] = result

        # 记录执行结束
        self._log_action(stage, "execute_complete")

    def _build_execution_context(self, stage: str) -> dict:
        """
        构建 Stage 执行上下文。
        如果该 Stage 有审核反馈（上一轮审核失败），将反馈注入上下文。
        """
        context = {"state": self.state}

        # 注入审核反馈（如果有）
        if stage in self.state.audit_feedback:
            context["audit_feedback"] = self.state.audit_feedback[stage]
            # 清空已使用的反馈（避免累积）
            del self.state.audit_feedback[stage]

        # 注入总审核反馈（如果有）
        if self.state.total_audit_target == stage:
            context["total_audit_feedback"] = self.state.audit_feedback.get(stage, "")
            self.state.total_audit_target = None

        return context

    async def _run_validation(self, stage: str) -> GateResult:
        """运行产物校验（规则层）"""
        product = self.state.products.get(stage)

        result = await self.validation_engine.check(
            product=product,
            stage=stage,
            state=self.state
        )

        self.state.gate_results.append(result)
        self._log_action(stage, "validate", {"status": result.status.value})
        return result

    async def _run_stage_audit(self, stage: str) -> AuditResult:
        """
        运行阶段审核（逻辑/质量层）。
        S1/S2/S3/S7 的专属审核 Agent。
        """
        product = self.state.products.get(stage)

        result = await self.stage_auditor.audit(
            product=product,
            stage=stage,
            upstream=self._build_upstream_summary(stage)
        )

        self._log_action(stage, "audit", {
            "status": result.status.value,
            "feedback": result.feedback
        })
        return result

    async def _run_total_audit(self) -> AuditResult:
        """
        运行总审核（S5）。
        审核 S1+S2+S3+S7 四阶段产物的跨阶段一致性。
        包含 S7 回测产出的模型参数、skill/插件/MCP/prompt 优化建议。
        """
        products = {
            "S1": self.state.products.get("S1"),
            "S2": self.state.products.get("S2"),
            "S3": self.state.products.get("S3"),
            "S7": self.state.products.get("S7"),
        }

        result = await self.total_auditor.audit(products)

        self._log_action("S5", "total_audit", {
            "status": result.status.value,
            "problem_stage": result.problem_stage,
            "feedback": result.feedback
        })
        return result

    async def _handle_failure(self, stage: str, failure_type: str, result) -> bool:
        """
        统一处理失败（校验失败或审核失败）。
        返回 True 表示继续（重试），False 表示中断。
        """
        retry_key = f"{stage}_{failure_type}"
        retry_count = self.state.retry_counts.get(retry_key, 0)

        if retry_count < self.max_retries:
            # 重试：回到 EXECUTE
            self.state.retry_counts[retry_key] = retry_count + 1
            self.state.current_phase = StagePhase.EXECUTE
            self._log_action(stage, "retry", {
                "failure_type": failure_type,
                "retry_count": retry_count + 1,
                "reason": result.errors if hasattr(result, "errors") else result.feedback
            })
            return True
        else:
            # 重试耗尽，进入人工介入
            self.state.status = StageStatus.WAITING_INTERVENTION
            self.state.current_stage = "interrupt"
            self._log_action(stage, "max_retry_exceeded", {"failure_type": failure_type})
            return False

    def _advance_to_next_stage(self, current_stage: str):
        """推进到下一 Stage"""
        stage_order = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]

        try:
            idx = stage_order.index(current_stage)
            if idx + 1 < len(stage_order):
                next_stage = stage_order[idx + 1]
                self.state.current_stage = next_stage
                self.state.current_phase = StagePhase.EXECUTE
                # 重置新 Stage 的重试计数
                for key in list(self.state.retry_counts.keys()):
                    if key.startswith(next_stage):
                        self.state.retry_counts[key] = 0
                return
        except ValueError:
            pass

        self.state.current_stage = "done"

    def _log_action(self, stage: str, action: str, details: dict = None):
        """记录执行日志"""
        log_entry = {
            "stage": stage,
            "action": action,
            "timestamp": datetime.now().isoformat()
        }
        if details:
            log_entry.update(details)
        self.state.execution_log.append(log_entry)

    # ==== 人工介入 ====
    async def _wait_for_intervention(self):
        self._intervention_event = asyncio.Event()
        await self._intervention_event.wait()

    def submit_intervention(self, decision: str):
        self.state.pending_interventions.append({
            "stage": self.state.current_stage,
            "decision": decision,
            "timestamp": datetime.now().isoformat()
        })

        if decision == "abort":
            self.state.status = StageStatus.ABORTED
        else:
            self.state.status = StageStatus.RUNNING
            # 从被中断的 Stage 恢复
            interrupted_stage = self.state.pending_interventions[-1].get("stage", "S1")
            self.state.current_stage = interrupted_stage
            self.state.current_phase = StagePhase.EXECUTE
            # 重置该 Stage 的重试计数
            for key in list(self.state.retry_counts.keys()):
                if key.startswith(interrupted_stage):
                    self.state.retry_counts[key] = 0

        self._intervention_event.set()
```

**代码量分析**：
- 状态机核心逻辑：~200 行（含 Stage 内循环和总审核）
- 相比 v5.0 LangGraph 的 `graph.py`（~200 行 + 复杂条件边）：
  - 更直观：每个状态转移是可见的 Python 代码
  - 支持审核循环：原 LangGraph 难以表达"审核失败→返回执行→再校验→再审核"的循环
  - 支持审核反馈注入：修正时自动带上轮审核的反馈意见
  - 支持总审核定位：总审核失败后自动定位问题 Stage 并返回

### 11.3 Stage 审核器与总审核器设计

#### 11.3.1 Stage 审核器（StageAuditor）

每个需要审核循环的 Stage（S1/S2/S3/S7）有专属审核 Agent：

```python
class StageAuditor:
    """
    阶段审核器：审核单个 Stage 的产物质量。
    与生产 Agent 完全隔离。
    """

    def __init__(self):
        self.auditors = {
            "S1": Agent(name="s1-auditor", model="claude-4", instructions=load_prompt("prompts/auditors/s1-auditor.md")),
            "S2": Agent(name="s2-auditor", model="claude-4", instructions=load_prompt("prompts/auditors/s2-auditor.md")),
            "S3": Agent(name="s3-auditor", model="claude-4", instructions=load_prompt("prompts/auditors/s3-auditor.md")),
            "S7": Agent(name="s7-auditor", model="claude-4", instructions=load_prompt("prompts/auditors/s7-auditor.md")),
        }

    async def audit(self, product: dict, stage: str, upstream: dict) -> AuditResult:
        """审核单个 Stage 的产物"""
        auditor = self.auditors[stage]

        audit_input = {
            "stage": stage,
            "product": product,
            "upstream_summary": upstream,
            "audit_focus": self._get_audit_focus(stage)
        }

        result = await auditor.run(json.dumps(audit_input, ensure_ascii=False))
        judgment = parse_audit_output(result.final_output)

        return AuditResult(
            status=ValidationStatus.PASS if judgment["score"] >= 60 else ValidationStatus.FAIL,
            score=judgment["score"],
            feedback=judgment["feedback"],  # 审核反馈，用于下一轮修正
            issues=judgment.get("issues", [])
        )

    def _get_audit_focus(self, stage: str) -> str:
        """每个 Stage 的审核重点"""
        focus = {
            "S1": "宏观方向是否清晰、仓位建议是否有数据支撑、是否遗漏关键宏观指标",
            "S2": "板块选择是否与宏观方向一致、板块评分逻辑是否合理",
            "S3": "个股筛选是否与板块推荐匹配、估值分析是否充分、风险 flag 是否准确",
            "S7": "回测逻辑是否正确、T+1 验证是否充分、结论是否与历史数据一致、模型参数和优化建议是否有数据支撑"
        }
        return focus.get(stage, "")
```

#### 11.3.2 总审核器（TotalAuditor）

总审核器在 S7 审核通过后执行，检查 S1+S2+S3+S7 的跨阶段一致性：

```python
class TotalAuditor:
    """
    总审核器（S5）：审核 S1+S2+S3+S7 四阶段产物的跨阶段一致性。
    不同于 StageAuditor，它不评价单阶段质量，只检查阶段间一致性。
    包含对 S7 回测产出的模型参数、skill/插件/MCP/prompt 优化建议的审核。
    """

    def __init__(self):
        self.auditor = Agent(
            name="total-auditor",
            model="claude-4",
            instructions=load_prompt("prompts/auditors/total-auditor.md")
        )

    async def audit(self, products: dict) -> AuditResult:
        """
        审核四阶段产物的跨阶段一致性。
        返回问题 Stage（S1/S2/S3/S7）和具体反馈。
        """
        audit_input = {
            "S1": {
                "position_coeff": products["S1"].get("position_coeff"),
                "macro_score": products["S1"].get("macro_score"),
                "direction": products["S1"].get("direction", "neutral")
            },
            "S2": {
                "top_sectors": products["S2"].get("top_sectors", []),
                "sector_scores": products["S2"].get("sector_scores", {})
            },
            "S3": {
                "selected_stocks": [
                    {"code": s.get("code"), "name": s.get("name"), "sector": s.get("sector")}
                    for s in products["S3"].get("stocks", [])
                ]
            },
            "S7": {
                "backtest_result": products["S7"].get("backtest_result"),
                "model_params": products["S7"].get("model_params"),
                "optimization_suggestions": products["S7"].get("optimization_suggestions", {})
                # optimization_suggestions 包含 skill/插件/MCP/prompt 优化建议
            }
        }

        result = await self.auditor.run(json.dumps(audit_input, ensure_ascii=False))
        judgment = parse_audit_output(result.final_output)

        return AuditResult(
            status=ValidationStatus.PASS if judgment["pass"] else ValidationStatus.FAIL,
            problem_stage=judgment.get("problem_stage"),  # "S1" / "S2" / "S3"
            feedback=judgment["feedback"],
            issues=judgment.get("issues", [])
        )
```

**总审核器的审核重点**：

| 一致性检查项 | 说明 | 失败时定位的 Stage |
|------------|------|------------------|
| **宏观-板块一致性** | S1 建议"减仓"但 S2 选了高β板块 | S2 |
| **板块-个股一致性** | S2 推荐"煤炭"但 S3 选了"新能源"个股 | S3 |
| **宏观-个股一致性** | S1 判断"熊市"但 S3 选了 8 只高β股 | S3 |
| **数据一致性** | S2 某板块评分与 S3 该板块个股分析矛盾 | S2 或 S3 |
| **回测-方向一致性** | S7 回测建议"激进策略"但 S1 建议"减仓" | S7 |
| **优化建议-分析一致性** | S7 优化建议中的模型参数与 S1/S2/S3 分析结论矛盾 | S7 |
| **参数合理性** | S7 给出的模型参数超出合理范围或缺乏数据支撑 | S7 |

**面试话术**：
> "每个分析 Stage（S1/S2/S3/S7）内部都有执行→校验→审核的循环。产物先生成，然后经过规则校验（快速），再经过逻辑审核（深度）。审核不通过时，审核反馈会自动注入下一轮执行的上下文，Agent 知道上一轮为什么被拒绝。比如 S1 审核反馈说'仓位建议缺少 PPI 数据支撑'，下一轮 S1 Agent 就会在 prompt 中看到这条反馈，针对性地补充数据。"

### 11.4 与 LangGraph 的对比总结

| 维度 | LangGraph v5.0 | 手写状态机 v5.1 |
|------|---------------|----------------|
| **核心代码** | `StateGraph` + `add_edge` + `add_conditional_edges` + `Command` | `match` / `if-else` + 函数调用 |
| **Stage 内循环** | ❌ 难以表达（需复杂子图） | ✅ 原生支持（phase 字段） |
| **审核反馈注入** | ❌ 需手动管理 state | ✅ `_build_execution_context` 自动注入 |
| **总审核定位** | ❌ 图结构难以表达"失败后返回任意 Stage" | ✅ `problem_stage` 直接跳转 |
| **可视化** | LangGraph Studio 图可视化 | Mermaid 手工绘制（或自动生成） |
| **调试** | 依赖框架追踪，堆栈抽象 | `pdb` 单步，线性代码 |
| **状态持久化** | `checkpointer` 黑盒 | `json.dump` 白盒 |
| **学习成本** | 高（图概念、条件边、Reducer） | 低（任何 Python 开发者都懂） |
| **代码量** | ~200 行（不含框架） | ~200 行 |

---

## 十二、Agent 设计与 SDK 使用

### 12.1 Agent 定义模式

v5.1 使用 OpenAI Agent SDK 的 `Agent` 类定义每个 Stage 的执行者：

```python
from agents import Agent, function_tool

# 定义工具（SDK 自动处理 schema 和调用）
@function_tool
def search_web(query: str) -> str:
    """搜索实时金融数据"""
    return search_cache.get_or_search(query)

@function_tool
def browser_snapshot(url: str) -> str:
    """访问页面获取数据"""
    return playwright_client.snapshot(url)

# S1 宏观分析 Agent
s1_agent = Agent(
    name="macro-analyst",
    instructions=load_prompt("prompts/macro-analyst.md"),
    tools=[search_web],
    model="kimi-k2-5"  # 或从配置动态选择
)

# S2 板块分析 Agent
s2_agent = Agent(
    name="sector-scout",
    instructions=load_prompt("prompts/sector-scout.md"),
    tools=[search_web],
    model="kimi-k2-5"
)

# S3 个股筛选 Agent
s3_agent = Agent(
    name="stock-picker",
    instructions=load_prompt("prompts/stock-picker.md"),
    tools=[search_web, browser_snapshot],
    model="kimi-k2-5"
)

# S1-S3 各 Stage 审核 Agent（StageAuditor）
# v5.1 关键设计：每个分析 Stage 有独立的审核 Agent，模型不同避免同分布偏差
s1_auditor = Agent(
    name="macro-auditor",
    instructions=load_prompt("prompts/auditors/macro-auditor.md"),
    tools=[],  # 审核员不调用工具，只基于产物判断
    model="claude-4"
)

s2_auditor = Agent(
    name="sector-auditor",
    instructions=load_prompt("prompts/auditors/sector-auditor.md"),
    tools=[],
    model="gpt-4.1"
)

s3_auditor = Agent(
    name="stock-auditor",
    instructions=load_prompt("prompts/auditors/stock-auditor.md"),
    tools=[],
    model="claude-4"
)

# S5 总审核 Agent（TotalAuditor）
# v5.1 修订：S5 在 S7 回测审核通过后运行，审核 S1+S2+S3+S7 四阶段最终产物的跨阶段一致性
# 包含对 S7 回测产出的模型参数、skill/插件/MCP/prompt 优化建议的审核
s5_agent = Agent(
    name="total-auditor",
    instructions=load_prompt("prompts/auditors/total-auditor.md"),
    tools=[search_web],  # 如需核实跨阶段数据一致性，可调用搜索
    model="kimi-k2-5"
)

# S7 回测审核 Agent
s7_auditor = Agent(
    name="backtest-auditor",
    instructions=load_prompt("prompts/auditors/backtest-auditor.md"),
    tools=[],
    model="gpt-4.1"
)

# S6 Fresh Context 审计 Agent
# 关键：独立的 Agent 实例，独立的 instructions
s6_agent = Agent(
    name="fresh-context-auditor",
    instructions=load_prompt("prompts/fresh-context-auditor.md"),
    tools=[],  # 审计员不需要搜索工具，只需判断
    model="claude-4"  # 用不同模型避免同分布偏差
)
```

### 12.2 Agent 执行模式与审核反馈注入

v5.1 核心模式：执行前构建上下文时，自动注入该 Stage 的历史审核反馈，让 Agent 知道上一轮为什么被拒绝。

```python
def _build_execution_context(self, stage: str, base_context: str) -> str:
    """
    构建带审核反馈的执行上下文。
    如果该 Stage 有历史审核失败记录，将反馈注入 prompt。
    """
    feedback = self.state.audit_feedback.get(stage)
    if feedback:
        # 审核反馈注入：Agent 下一轮会针对性修正
        return f"""{base_context}

【审核反馈——上一轮被拒绝的原因，请针对性修正】
{feedback}
"""
    return base_context

async def _run_s1(self) -> dict:
    """S1：宏观分析（带审核反馈注入）"""
    # 构建基础上下文
    base_ctx = f"""请基于以下日期进行宏观分析：{self.state.date}
已知条件：{json.dumps(self.state.known, ensure_ascii=False)}"""

    # 注入审核反馈（如果有）
    context = self._build_execution_context("S1", base_ctx)

    # SDK Agent.run() 自动处理上下文、工具调用、结果返回
    result = await s1_agent.run(context)

    return {
        "analysis": result.final_output,
        "date": self.state.date,
        # 保留原始输出用于后续校验和审核
        "raw_output": result.final_output
    }

async def _run_s2(self) -> dict:
    """S2：板块分析（继承 S1 产物 + 审核反馈注入）"""
    s1_product = self.state.products["S1"]

    base_ctx = f"""请基于 S1 宏观分析结论，进行板块选择。
S1 结论：{json.dumps(s1_product, ensure_ascii=False)}"""

    context = self._build_execution_context("S2", base_ctx)
    result = await s2_agent.run(context)

    return {
        "sectors": result.final_output,
        "date": self.state.date
    }

async def _run_s3(self) -> dict:
    """S3：个股筛选（含并行子任务 + 审核反馈注入）"""
    candidates = self.state.products["S2"].get("candidates", [])
    semaphore = asyncio.Semaphore(3)

    # 构建带审核反馈的批次上下文
    batch_context = self._build_execution_context(
        "S3",
        f"候选池：{json.dumps(candidates, ensure_ascii=False)}"
    )

    async def analyze_one(stock: dict) -> dict:
        async with semaphore:
            # 单只股票上下文 = 批次上下文 + 个股信息
            context = f"{batch_context}\n\n当前分析股票：{stock['code']} {stock['name']}"
            result = await s3_agent.run(context)

            return {
                "code": stock["code"],
                "name": stock["name"],
                "analysis": result.final_output,
                "tool_calls": result.to_input_list()
            }

    tasks = [analyze_one(stock) for stock in candidates]
    results = await asyncio.gather(*tasks)

    return {
        "stocks": results,
        "count": len(results),
        "date": self.state.date
    }
```

### 12.3 S6 Fresh Context 校验（上下文隔离）

S6 属于 `STAGES_VALIDATE_ONLY`，只有 EXECUTE → VALIDATE，无 AUDIT 循环。

```python
async def _run_s6(self) -> dict:
    """
    S6：Fresh Context 反向审计。
    关键：审计 Agent 不共享生产 Agent 的上下文。
    """
    # 1. 从 S1-S5 产物中提取审计 kit（压缩后的关键事实）
    audit_kit = compact_for_audit(self.state.products)

    # 2. 调用独立审计 Agent
    # SDK 自动创建新的 conversation history，不携带之前任何上下文
    result = await s6_agent.run(
        f"请审计以下分析结论：\n{json.dumps(audit_kit, ensure_ascii=False)}"
    )

    return {
        "audit_result": result.final_output,
        "audit_kit": audit_kit,  # 保留用于追溯
        "issues_found": extract_issues(result.final_output)
    }
```

### 12.4 SDK Guardrails 的使用

```python
from agents import input_guardrail, output_guardrail, GuardrailResult

# 输入安全校验
@input_guardrail
def check_prompt_injection(context, agent, input_data):
    dangerous_patterns = [
        r"ignore previous instructions",
        r"disregard.*system prompt",
        r"you are now.*admin",
    ]
    for pattern in dangerous_patterns:
        if re.search(pattern, input_data, re.IGNORECASE):
            return GuardrailResult(
                output_info={"error": "检测到 prompt 注入尝试"},
                tripwire_triggered=True
            )
    return GuardrailResult(output_info={}, tripwire_triggered=False)

# 输出格式校验
@output_guardrail
def check_product_schema(context, agent, output_data):
    try:
        # 根据当前 Stage 选择对应的 Schema
        stage = context.state.current_stage
        schema = PRODUCT_SCHEMAS.get(stage)
        if schema:
            schema.model_validate_json(output_data)
        return GuardrailResult(output_info={}, tripwire_triggered=False)
    except Exception as e:
        return GuardrailResult(
            output_info={"error": f"产物格式不符合 Schema: {e}"},
            tripwire_triggered=True
        )

# 绑定到所有生产 Agent（审核 Agent 不需要产物格式校验）
production_agents = [s1_agent, s2_agent, s3_agent, s4_agent, s7_agent, s8_agent]
for agent in production_agents:
    agent.input_guardrails.append(check_prompt_injection)
    agent.output_guardrails.append(check_product_schema)
```

---

## 十三、外部校验层设计（新增核心章节）

### 13.1 为什么校验层必须独立？

2026 年多智能体系统的核心共识：**验证必须独立**（[Augment Code 2026](https://www.augmentcode.com/guides/why-multi-agent-llm-systems-fail-and-how-to-fix-them)）。

**v5.0 的问题**：
- Gate 节点与执行节点共享 LangGraph state
- Judge 可以看到生产 Agent 的推理过程 → "集体幻觉"
- 校验标准对生产 Agent 可见 → 可能针对性绕过

**v5.1 的解决**：
- Judge Agent 是**独立的 Agent 实例**
- 接收的只有**产物 + 标准**，看不到推理过程
- 评分标准对生产 Agent **不可见**

### 13.2 校验层架构

```
生产 Agent 输出产物
    │
    ▼
┌─────────────────────────────────────────┐
│         外部校验引擎                      │
│  ┌─────────────────────────────────┐   │
│  │  Level 1: 规则校验（确定性）      │   │
│  │  - Schema 校验（字段、类型）       │   │
│  │  - 范围校验（PE 0-80, PB 0.5-10） │   │
│  │  - 格式校验（JSON/Markdown）       │   │
│  └─────────────────────────────────┘   │
│                   │                     │
│                   ▼（规则通过）          │
│  ┌─────────────────────────────────┐   │
│  │  Level 2: Judge Agent（LLM）     │   │
│  │  - 逻辑一致性检查                 │   │
│  │  - 推理质量评估                   │   │
│  │  - 与上游产物一致性               │   │
│  └─────────────────────────────────┘   │
│                   │                     │
│                   ▼（LLM 通过）          │
│  ┌─────────────────────────────────┐   │
│  │  Level 3: 交叉验证（工具驱动）    │   │
│  │  - 关键数据多源比对               │   │
│  │  - L1/L2 差异检测                 │   │
│  │  - 触发 L3 Playwright 核实        │   │
│  └─────────────────────────────────┘   │
└─────────────────────────────────────────┘
    │
    ▼
返回：PASS / FAIL + 详细原因
```

### 13.3 校验引擎实现

```python
from agents import Agent
from typing import Dict, Any, List
import json

class ValidationEngine:
    """
    外部校验引擎。
    与生产 Agent 完全隔离，独立评估产物质量。
    """

    def __init__(self):
        # Judge Agent：独立的 Agent 实例
        self.judge_agent = Agent(
            name="gate-judge",
            instructions=load_prompt("prompts/gate-judge.md"),
            tools=[],  # Judge 不需要工具，只需要判断
            model="claude-4"  # 用更强/不同的模型确保客观性
        )

    async def check(self, product: Any, stage: str, state: PipelineState) -> GateResult:
        """
        三级校验入口。
        每层失败即返回，不继续后续层（快速失败）。
        """
        errors = []
        warnings = []

        # Level 1: 规则校验（确定性，快速）
        rule_result = self._check_rules(product, stage)
        if not rule_result["pass"]:
            errors.extend(rule_result["errors"])
            return GateResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                tier="L1",
                errors=errors,
                warnings=warnings
            )
        warnings.extend(rule_result.get("warnings", []))

        # Level 2: Judge Agent 评估（LLM，深度）
        judge_result = await self._check_with_judge(product, stage, state)
        if not judge_result["pass"]:
            errors.extend(judge_result["errors"])
            return GateResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                tier="L2",
                errors=errors,
                warnings=warnings
            )
        warnings.extend(judge_result.get("warnings", []))

        # Level 3: 交叉验证（工具驱动，针对关键数据）
        if stage in ["S3", "S4", "S5"]:
            cross_result = await self._check_cross_validation(product, stage, state)
            if not cross_result["pass"]:
                errors.extend(cross_result["errors"])
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L3",
                    errors=errors,
                    warnings=warnings
                )
            warnings.extend(cross_result.get("warnings", []))

        return GateResult(
            status=ValidationStatus.PASS,
            stage=stage,
            tier="L3",
            errors=errors,
            warnings=warnings
        )

    def _check_rules(self, product: Any, stage: str) -> dict:
        """Level 1: 确定性规则校验"""
        errors = []
        warnings = []

        # Schema 校验
        schema = PRODUCT_SCHEMAS.get(stage)
        if schema:
            try:
                schema.model_validate(product)
            except Exception as e:
                errors.append(f"Schema 校验失败: {e}")

        # 字段存在性校验
        required_fields = REQUIRED_FIELDS.get(stage, [])
        for field in required_fields:
            if field not in product:
                errors.append(f"缺少必填字段: {field}")

        # 范围校验（针对数值字段）
        if stage == "S3" and "stocks" in product:
            for stock in product["stocks"]:
                pe = stock.get("pe")
                if pe is not None and (pe < 0 or pe > 80):
                    warnings.append(f"{stock.get('code')} PE={pe} 超出常规范围")

        return {
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }

    async def _check_with_judge(self, product: Any, stage: str, state: PipelineState) -> dict:
        """
        Level 2: Judge Agent 评估。
        关键：Judge 看不到生产 Agent 的推理过程。
        """
        # 构建 Judge 的输入（只给产物和标准，不给推理过程）
        judge_input = {
            "stage": stage,
            "product": product,
            "upstream_summary": self._build_upstream_summary(state, stage),
            "criteria": VALIDATION_CRITERIA.get(stage, {})
        }

        # Judge Agent 独立评估
        result = await self.judge_agent.run(
            f"请评估以下产物质量：\n{json.dumps(judge_input, ensure_ascii=False)}"
        )

        # 解析 Judge 的输出
        judgment = parse_judge_output(result.final_output)

        return {
            "pass": judgment.get("score", 0) >= 60,
            "errors": judgment.get("issues", []),
            "warnings": judgment.get("suggestions", [])
        }

    async def _check_cross_validation(self, product: Any, stage: str, state: PipelineState) -> dict:
        """
        Level 3: 交叉验证（工具驱动）。
        针对关键数据进行多源比对。
        """
        errors = []

        if stage == "S3":
            for stock in product.get("stocks", []):
                code = stock.get("code")
                l1_pe = stock.get("pe")

                # 触发 L2：搜索核实
                l2_result = await search_web(f"{code} PE 东方财富")
                l2_pe = extract_pe_from_search(l2_result)

                if l2_pe and l1_pe:
                    # 不设置动态阈值，但检测明显差异
                    if abs(l1_pe - l2_pe) / l1_pe > 0.2:  # 20% 差异触发警告
                        errors.append(
                            f"{code} PE 差异显著: L1={l1_pe}, L2={l2_pe}"
                        )

        return {
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": []
        }

    def _build_upstream_summary(self, state: PipelineState, stage: str) -> dict:
        """
        为 Judge 构建上游产物摘要（不含推理过程）。
        v5.1 修订：S5 审核 S1/S2/S3/S7 四阶段产物，需要访问全部四个阶段的摘要。
        """
        summary = {}

        # S5 审核：需要 S1/S2/S3/S7 全部产物摘要
        if stage == "S5":
            if "S1" in state.products:
                summary["S1"] = {
                    "position_coeff": state.products["S1"].get("position_coeff"),
                    "macro_score": state.products["S1"].get("macro_score")
                }
            if "S2" in state.products:
                summary["S2"] = {
                    "top_sectors": state.products["S2"].get("top_sectors")
                }
            if "S3" in state.products:
                summary["S3"] = {
                    "selected_count": len(state.products["S3"].get("stocks", [])),
                    "top_stock": state.products["S3"].get("stocks", [{}])[0].get("name", "N/A")
                }
            if "S7" in state.products:
                summary["S7"] = {
                    "backtest_passed": state.products["S7"].get("backtest_passed", False),
                    "optimization_count": len(state.products["S7"].get("optimization_suggestions", {}))
                }
            return summary

        # S2/S3 校验：只需上游紧邻产物
        if stage in ["S2", "S3"] and "S1" in state.products:
            summary["S1"] = {
                "position_coeff": state.products["S1"].get("position_coeff"),
                "macro_score": state.products["S1"].get("macro_score")
            }
        if stage == "S3" and "S2" in state.products:
            summary["S2"] = {
                "top_sectors": state.products["S2"].get("top_sectors")
            }

        # S4/S6：上游是 S1/S2/S3 产物（S5 尚未运行）
        if stage == "S4":
            if "S1" in state.products:
                summary["S1"] = {"direction": state.products["S1"].get("direction", "neutral")}
            if "S3" in state.products:
                summary["S3"] = {"selected_stocks": [s.get("code") for s in state.products["S3"].get("stocks", [])]}

        # S7：上游是 S1-S6 产物
        if stage == "S7":
            if "S1" in state.products:
                summary["S1"] = {"direction": state.products["S1"].get("direction", "neutral")}
            if "S4" in state.products:
                summary["S4"] = {"calc_passed": state.products["S4"].get("calc_passed", False)}

        # S8：上游包含 S5 总审核结果（S5 在 S7 之后运行）
        if stage == "S8" and "S5" in state.products:
            summary["S5"] = {
                "audit_passed": state.products["S5"].get("audit_passed", False),
                "cross_stage_consistent": state.products["S5"].get("cross_stage_consistent", False)
            }

        return summary
```

### 13.4 Judge Agent 的 Prompt 设计

```markdown
# Gate Judge（校验裁决者）

## 你的职责
评估 StockAI 分析产物的质量，判断是否符合输出标准。

## 关键原则
- 你只接收"产物内容"和"评估标准"，看不到分析过程的推理
- 你的判断必须基于产物本身的质量，不受分析过程影响
- 评分严格，不因为"看起来合理"就放行

## 评估维度

### 1. 格式合规（20 分）
- 是否包含所有必填字段？
- 数据类型是否正确？

### 2. 逻辑一致性（30 分）
- 结论与数据是否匹配？
- 是否存在自相矛盾？

### 3. 数据质量（30 分）
- 关键数据是否有来源标注？
- 数值是否在合理范围内？

### 4. 与上游一致性（20 分）
- 当前产物与上游 Stage 的结论是否矛盾？

## 输出格式
```json
{
  "score": 0-100,
  "pass": true/false,
  "issues": ["具体问题描述"],
  "suggestions": ["改进建议"]
}
```

## 评分标准
- score >= 60：PASS
- score < 60：FAIL
```

### 13.5 校验层与生产层的隔离保证

| 隔离维度 | v5.0 (LangGraph gate) | v5.1 (外部校验引擎) |
|---------|----------------------|-------------------|
| **Agent 实例** | 同一图内，共享进程 | **独立 Agent 实例** |
| **Conversation History** | 共享 state | **Judge 全新 conversation** |
| **Prompt** | 同一系统可能共享 | **独立 prompt 文件** |
| **评分标准** | 生产 Agent 可能看到 | **对生产 Agent 不可见** |
| **工具调用** | 共享 tools | **Judge 无工具调用权限** |
| **上下文污染风险** | 高（共享 state） | **低（物理隔离）** |

---

## 十四、FastAPI 服务层

### 14.1 为什么需要 FastAPI 层

与 v5.0 一致：可运行、可观测、可交互、工程化。

### 14.2 API 端点设计

与 v5.0 基本一致，适配状态机：

```
POST   /api/v1/pipeline              # 触发新流水线
GET    /api/v1/pipeline/{id}         # 查询流水线状态
GET    /api/v1/pipeline/{id}/state   # 获取完整状态（JSON，人类可读）
GET    /api/v1/pipeline/{id}/products # 获取产物列表
GET    /api/v1/pipeline/{id}/product/{stage}  # 获取指定阶段产物
POST   /api/v1/pipeline/{id}/intervention     # 人工干预（校验失败后）
GET    /api/v1/pipeline/{id}/eval     # 获取 Eval 评测报告
POST   /api/v1/eval/run              # 手动触发 Eval 评测
GET    /api/v1/eval/benchmark        # 获取历史评测基准
GET    /api/v1/health                # 健康检查
GET    /api/v1/metrics               # Prometheus 指标（预留）
```

**v5.1 新增**：`GET /pipeline/{id}/state` 直接返回 JSON checkpoint，用于调试。

### 14.3 异步执行模型

```
客户端 POST /api/v1/pipeline
    │
    ▼
FastAPI 接收请求 ──→ 生成 pipeline_id
    │
    ▼
后台任务队列（asyncio.create_task）
    │
    ▼
状态机 state_machine.run() 异步执行
    │
    ▼
执行过程中状态写入 checkpoint/{pipeline_id}.json
    │
    ▼
客户端轮询 GET /api/v1/pipeline/{id} 获取进度
    │
    ▼
执行完成 → 产物写入 data/products/{DATE}/
         → Eval 自动触发
         → 评测报告生成
```

### 14.4 核心代码结构

```python
# api/main.py
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import JSONResponse
import uuid
import asyncio

app = FastAPI(title="StockAI Agent Pipeline v5.1", version="1.1.0")

# 内存中的任务状态（生产环境用 Redis）
job_store: dict[str, dict] = {}

# 初始化全局组件
checkpoint_mgr = CheckpointManager()
validation_engine = ValidationEngine()
agents = {
    "S1": s1_agent, "S2": s2_agent, "S3": s3_agent,
    "S4": s4_agent, "S5": s5_agent, "S6": s6_agent,
    "S7": s7_agent, "S8": s8_agent
}

@app.post("/api/v1/pipeline")
async def create_pipeline(request: PipelineRequest):
    pipeline_id = str(uuid.uuid4())
    job_store[pipeline_id] = {"status": "queued", "progress": 0}

    # 创建初始状态
    state = PipelineState(
        pipeline_id=pipeline_id,
        date=request.date,
        config=request.config.dict() if request.config else {}
    )

    # 后台启动状态机
    asyncio.create_task(
        run_pipeline(state, checkpoint_mgr, validation_engine, agents)
    )

    return {"pipeline_id": pipeline_id, "status": "queued"}

@app.get("/api/v1/pipeline/{pipeline_id}")
async def get_pipeline_status(pipeline_id: str):
    # 从 checkpoint 读取最新状态
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    return {
        "pipeline_id": pipeline_id,
        "current_stage": state.current_stage,
        "status": state.status.value,
        "gate_results": [
            {"stage": r.stage, "status": r.status.value, "errors": r.errors}
            for r in state.gate_results
        ],
        "retry_counts": state.retry_counts,
        "completed": state.status == StageStatus.COMPLETED
    }

@app.get("/api/v1/pipeline/{pipeline_id}/state")
async def get_pipeline_state(pipeline_id: str):
    """v5.1 新增：直接返回完整状态（用于调试）"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return state.to_dict()

@app.post("/api/v1/pipeline/{pipeline_id}/intervention")
async def submit_intervention(pipeline_id: str, decision: InterventionRequest):
    # 从全局状态机注册表获取运行中的状态机实例
    sm = active_state_machines.get(pipeline_id)
    if not sm:
        raise HTTPException(status_code=404, detail="Pipeline not running")

    sm.submit_intervention(decision.decision)
    return {"status": "intervention_recorded"}

@app.get("/api/v1/pipeline/{pipeline_id}/eval")
async def get_eval_report(pipeline_id: str):
    report_path = f"data/eval/{pipeline_id}_report.json"
    if not Path(report_path).exists():
        raise HTTPException(status_code=404, detail="Eval 报告尚未生成")
    with open(report_path) as f:
        return json.load(f)

@app.get("/api/v1/health")
async def health_check():
    return {
        "status": "ok",
        "version": "1.1.0",
        "sdk_version": agents_sdk_version
    }
```

---

## 十五、Eval 评测体系（v5.1 重构：基于 2026 最新研究）

### 15.1 为什么需要重构 Eval 体系

2026 年 Agent 评估领域发生了三个关键变化，直接推动了 StockAI Eval 体系的重构：

1. **LLM-as-Judge 的偏差问题被量化**：位置偏差（~40% 偏好先出现的答案）、冗长偏差（偏好更长回答）、自增强偏差（模型偏好自己的输出）， audited 错误率可超 50%（[A Survey on Agent-as-a-Judge](https://arxiv.org/html/2601.05111v1)）
2. **Agent-as-a-Judge 成为新范式**：从单模型评分演进为多 Agent 验证、轨迹评估、行为契约检查（[AGENTContract-Bench](https://arxiv.org/pdf/2602.22302)、[AGENTPROP-BENCH](https://arxiv.org/pdf/2604.16706)）
3. **轨迹评估比最终输出更重要**： bad paths that happen to reach correct answers 会虚增通过率 20-40%，必须评估完整执行轨迹而非只看结果

### 15.2 评测框架：三层评估金字塔

```
                    ┌─────────────────┐
                    │  Layer 3: Agent-│
                    │  as-a-Judge     │
                    │  Ensemble       │
                    │  (逻辑/表达/    │
                    │   跨Stage一致性)│
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │  Layer 2: 轨迹  │
                    │  评估 Trajectory│
                    │  Eval           │
                    │  (执行路径质量) │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │  Layer 1: 确定性│
                    │  评分器         │
                    │  (格式/数据/    │
                    │   验证覆盖)     │
                    └─────────────────┘
```

**核心原则**：能写代码判断的，绝不用 LLM Judge（避免 bias）；必须用 LLM Judge 的，用 Ensemble（多 Agent 投票）。

### 15.3 Layer 1：确定性评分器（Deterministic Graders）

这是 2026 年公认的最佳实践：**确定性评分器是黄金标准**（[Zylos Research 2026](https://zylos.ai/zh/research/2026-03-25-ai-agent-evaluation-stack-2026-beyond-swe-bench)）。

| 维度 | 指标 | 评测方式 | 权重 | 为什么不用 LLM |
|------|------|---------|------|---------------|
| **格式合规** | Tier 完成率、强制章节覆盖率 | Python 正则 + AST 解析 | 25% | 格式是确定的，代码比 LLM 更可靠 |
| **数据完整** | 必填字段缺失率、数据类型正确率 | Pydantic Schema 校验 | 20% | Schema 校验是确定的 |
| **验证覆盖** | L1→L2→L3 升级率、交叉验证通过率 | 规则检查 | 15% | 升级规则是确定的 |
| **轨迹合规** | Stage 顺序正确性、工具调用合规性 | 状态机日志分析 | 15% | 执行路径是确定的 |

```python
# eval/graders/deterministic.py

class DeterministicGrader:
    """Layer 1：确定性评分器。零 LLM，纯代码判断。"""

    def grade_format(self, product: dict, stage: str) -> float:
        """格式合规评分"""
        schema = PRODUCT_SCHEMAS[stage]
        try:
            schema.model_validate(product)
            return 100.0
        except ValidationError as e:
            errors = e.errors()
            # 每个缺失字段扣 10 分
            return max(0, 100 - len(errors) * 10)

    def grade_data_completeness(self, product: dict, stage: str) -> float:
        """数据完整评分"""
        required = REQUIRED_FIELDS[stage]
        missing = [f for f in required if f not in product or product[f] is None]
        return (1 - len(missing) / len(required)) * 100

    def grade_trajectory(self, execution_log: list) -> dict:
        """
        轨迹评估：检查执行路径质量。
        2026 关键发现：bad paths reaching correct answers 虚增 20-40% 通过率。
        """
        issues = []

        # 检查 Stage 顺序
        expected_order = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]
        actual_stages = [log["stage"] for log in execution_log if log["action"] == "start"]
        if actual_stages != expected_order:
            issues.append(f"Stage 顺序异常: {actual_stages}")

        # 检查重复执行（不必要的重试）
        stage_counts = Counter(actual_stages)
        for stage, count in stage_counts.items():
            if count > 2:  # 超过 2 次说明该 Stage 质量差
                issues.append(f"{stage} 执行 {count} 次，存在稳定性问题")

        # 检查工具调用效率
        tool_calls = sum(1 for log in execution_log if "tool_call" in log)
        if tool_calls > 50:  # 阈值可调
            issues.append(f"工具调用过多 ({tool_calls})，存在效率问题")

        return {
            "score": 100 - len(issues) * 15,
            "issues": issues,
            "path_quality": "clean" if not issues else "degraded"
        }
```

### 15.4 Layer 2：轨迹评估（Trajectory Evaluation）

2026 年核心洞察：**评估执行路径，而非仅看最终输出**（[Agent Evaluation Guide 2026](https://jobsbyculture.com/blog/ai-agent-evaluation-guide-2026)）。

| 轨迹指标 | 定义 | 评测方式 | 目标值 |
|---------|------|---------|--------|
| **Stage 顺序正确率** | 是否按 S1→S2→S3→S4→S6→S7→S5→S8 执行 | 状态机日志 | 100% |
| **校验触发率** | 每个 Stage 后是否触发校验 | 日志检查 | 100% |
| **重试分布** | 各 Stage 重试次数分布 | 日志统计 | 70% Stage 0 次重试 |
| **工具调用效率** | 每次成功分析平均工具调用数 | 日志统计 | ≤5 次/Stage |
| **上下文切换次数** | Agent conversation 重置次数 | SDK tracing | ≤2 次（S6 审计 + S7 回测）|
| **人工介入频率** | 每 N 次流水线触发介入次数 | 日志统计 | ≤1/10 |

```python
# eval/trajectory_evaluator.py

class TrajectoryEvaluator:
    """
    轨迹评估器：评估 Agent 的执行路径质量。
    核心假设：正确的答案通过错误的路径获得，是不可接受的。
    """

    def evaluate(self, pipeline_id: str, state: PipelineState) -> TrajectoryReport:
        report = TrajectoryReport(pipeline_id=pipeline_id)

        # 1. 路径正确性
        report.path_correctness = self._check_path(state.execution_log)

        # 2. 效率指标
        report.efficiency = self._check_efficiency(state)

        # 3. 稳定性指标
        report.stability = self._check_stability(state)

        # 4. 与黄金轨迹对比
        report.deviation_from_golden = self._compare_to_golden(state)

        return report

    def _check_path(self, execution_log: list) -> dict:
        """检查执行路径是否符合预期"""
        expected_path = [
            ("S1", "complete"), ("VALIDATE", "pass"),
            ("S2", "complete"), ("VALIDATE", "pass"),
            ("S3", "complete"), ("VALIDATE", "pass"),
            ("S5", "complete"), ("VALIDATE", "pass"),
            ("S4", "complete"), ("VALIDATE", "pass"),
            ("S6", "complete"), ("VALIDATE", "pass"),
            ("S7", "complete"), ("VALIDATE", "pass"),
            ("S8", "complete"),
        ]
        # ... 路径比对逻辑
```

### 15.5 Layer 3：Agent-as-a-Judge Ensemble

对于无法确定性评估的维度（逻辑一致性、表达质量），采用 **Agent-as-a-Judge Ensemble**（[Agent-as-a-Judge Survey 2026](https://arxiv.org/html/2601.05111v1)）：

**为什么不用单个 LLM Judge？**
- 位置偏差：~40% 偏好先出现的答案
- 冗长偏差：偏好更长回答
- 错误率：audited 错误率可超 50%

**Ensemble 设计**：

```python
# eval/judge_ensemble.py

class JudgeEnsemble:
    """
    Agent-as-a-Judge Ensemble。
    3 个独立 Judge Agent 投票，消除单个 Judge 的偏差。
    """

    def __init__(self):
        # 3 个不同模型的 Judge，避免同分布偏差
        self.judges = [
            Agent(name="judge-claude", model="claude-4", instructions=JUDGE_PROMPT),
            Agent(name="judge-gpt", model="gpt-5", instructions=JUDGE_PROMPT),
            Agent(name="judge-kimi", model="kimi-k2-5", instructions=JUDGE_PROMPT),
        ]

    async def evaluate(self, product: dict, stage: str, state: PipelineState) -> dict:
        """Ensemble 评估：3 Judge 投票"""
        # 构建评估输入（所有 Judge 看到相同输入）
        eval_input = self._build_eval_input(product, stage, state)

        # 并行调用 3 个 Judge
        results = await asyncio.gather(*[
            judge.run(eval_input) for judge in self.judges
        ])

        # 解析每个 Judge 的评分
        scores = [self._parse_score(r.final_output) for r in results]

        # 一致性检查：如果 3 个 Judge 分歧过大，标记为"需人工复核"
        score_variance = max(scores) - min(scores)
        consensus = score_variance <= 20  # 分差 ≤20 视为达成共识

        return {
            "score": median(scores),  # 取中位数，非平均（防极端值）
            "scores": {
                "claude": scores[0],
                "gpt": scores[1],
                "kimi": scores[2]
            },
            "consensus": consensus,
            "variance": score_variance,
            "needs_human_review": not consensus,
            "issues": self._merge_issues([self._parse_issues(r.final_output) for r in results])
        }
```

**Judge Prompt 设计（消除偏差）**：

```markdown
# Judge Ensemble Prompt（v5.1 修订版）

## 你的职责
评估 StockAI 分析产物的质量。

## 偏差规避原则（2026 最佳实践）
1. **不看长度**：回答质量与长度无关，避免 verbosity bias
2. **不看顺序**：你被随机分配到不同评估位置，避免 position bias
3. **不猜来源**：你不知道这是哪个模型生成的，避免 self-enhancement bias
4. **严格标准**：60 分是及格线，不是"看起来还行"就及格

## 评估维度

### 逻辑一致性（40 分）
- S1 宏观仓位建议与 S3 选股风格是否匹配？
- S2 推荐板块与 S3 选股是否一致？
- S5 审核结论是否指出了真实的逻辑矛盾？

### 表达质量（30 分）
- 专业术语使用是否准确？
- 推理过程是否清晰可理解？
- 结论是否有数据支撑？

### 跨 Stage 一致性（30 分）
- 数值在不同 Stage 间是否一致？
- 结论是否有前后矛盾？

## 输出格式
```json
{
  "score": 0-100,
  "dimension_scores": {
    "logic_consistency": 0-40,
    "expression_quality": 0-30,
    "cross_stage_consistency": 0-30
  },
  "issues": ["具体问题"],
  "confidence": "high/medium/low"
}
```
```

### 15.6 Judge 校准机制

2026 年标准实践：**任何 LLM Judge 上线前必须用 100-200 人工标签校准，Cohen's kappa > 0.6**（[Agent Evaluation Guide 2026](https://jobsbyculture.com/blog/ai-agent-evaluation-guide-2026)）。

```python
# eval/judge_calibration.py

class JudgeCalibrator:
    """
    Judge 校准器：确保 LLM Judge 与人工评判一致。
    """

    def __init__(self, human_labels: list):
        """
        human_labels: [{product_id, human_score, human_issues}, ...]
        需要 100-200 条人工标注数据。
        """
        self.human_labels = {label["product_id"]: label for label in human_labels}

    async def calibrate(self, judge: Agent) -> CalibrationResult:
        """校准单个 Judge"""
        predictions = []
        human_scores = []

        for product_id, label in self.human_labels.items():
            # Judge 评分
            judge_result = await judge.run(label["product"])
            judge_score = self._parse_score(judge_result.final_output)

            predictions.append(judge_score)
            human_scores.append(label["human_score"])

        # 计算 Cohen's kappa
        kappa = cohens_kappa(predictions, human_scores)

        # 计算 Pearson 相关系数
        correlation = pearsonr(predictions, human_scores)[0]

        return CalibrationResult(
            kappa=kappa,
            correlation=correlation,
            pass_threshold=kappa > 0.6,  # 2026 行业标准
            sample_size=len(self.human_labels)
        )
```

### 15.7 多次运行统计与成本-准确率帕累托分析

2026 年关键实践：**Agent 是随机的，单次运行不可靠，必须统计多次运行**（[Zylos Research 2026](https://zylos.ai/zh/research/2026-03-25-ai-agent-evaluation-stack-2026-beyond-swe-bench)）。

```python
# eval/multi_run_analyzer.py

class MultiRunAnalyzer:
    """
    多次运行分析器：评估 Agent 的一致性和成本效率。
    """

    async def analyze(self, task: dict, n_runs: int = 5) -> MultiRunReport:
        """
        对同一任务运行 N 次，统计一致性。
        2026 标准：n_runs >= 5，temperature > 0。
        """
        results = []
        costs = []

        for i in range(n_runs):
            state = await run_pipeline(task)
            eval_report = await run_eval(state)

            results.append(eval_report.total_score)
            costs.append(state.total_cost)

        return MultiRunReport(
            median_score=median(results),
            mean_score=mean(results),
            std_dev=stdev(results),
            min_score=min(results),
            max_score=max(results),
            confidence_interval_95=self._ci95(results),
            median_cost=median(costs),
            cost_per_point=median(costs) / median(results),  # 每分成本
            reliability="high" if stdev(results) < 10 else "medium" if stdev(results) < 20 else "low"
        )
```

**帕累托分析（Pareto Frontier）**：

| 配置 | 中位数分数 | 95% CI | 中位数成本 | 成本/分 | 推荐场景 |
|------|-----------|--------|-----------|---------|---------|
| **配置 A**：Kimi K2.5 + 标准 prompt | 82 | [76, 88] | ¥3.2 | ¥0.039 | 日常生产 |
| **配置 B**：Claude 4 + 丰富 few-shot | 88 | [84, 92] | ¥5.8 | ¥0.066 | 重要报告 |
| **配置 C**：GPT-4o-mini + 简化 prompt | 72 | [65, 79] | ¥1.5 | ¥0.021 | 低成本测试 |

**面试话术**：
> "我的 Eval 体系不是单次打分，而是基于 2026 年最新研究的五层设计。第一层确定性评分器处理格式、数据、轨迹——这些用代码判断比 LLM 更可靠。第二层轨迹评估检查执行路径质量，避免'错误路径到达正确答案'的虚高通过。第三层 Agent-as-a-Judge Ensemble 用 3 个不同模型的 Judge 投票消除单个 Judge 的偏差。Judge 上线前用 100 条人工标签校准，Cohen's kappa > 0.6。最后还有多次运行统计和成本-准确率帕累托分析，确保我在正确的成本区间内选择最优配置。"

### 15.8 评测维度与权重（v5.1 修订版）

| 层级 | 维度 | 指标 | 评测方式 | 权重 |
|------|------|------|---------|------|
| **L1 确定性** | 格式合规 | Tier 完成率、强制章节覆盖率 | Python 正则 + AST | 20% |
| **L1 确定性** | 数据完整 | 必填字段缺失率、Schema 正确率 | Pydantic 校验 | 15% |
| **L1 确定性** | 验证覆盖 | L1→L2→L3 升级率、交叉验证通过率 | 规则检查 | 10% |
| **L1 确定性** | 轨迹合规 | Stage 顺序、校验触发率、重试分布 | 日志分析 | 15% |
| **L2 轨迹** | 路径质量 | 工具调用效率、上下文切换次数 | 日志统计 | 10% |
| **L3 Ensemble** | 逻辑一致 | 跨 Stage 结论矛盾、推理质量 | 3-Judge 投票 | 15% |
| **L3 Ensemble** | 表达质量 | 术语准确度、可读性 | 3-Judge 投票 | 10% |
| **L3 Ensemble** | 整体质量 | 综合评分 | 3-Judge 中位数 | 5% |

**总分计算**：
```
总分 = Σ(维度得分 × 权重)
     = 格式合规×0.20 + 数据完整×0.15 + 验证覆盖×0.10 + 轨迹合规×0.15
     + 路径质量×0.10 + 逻辑一致×0.15 + 表达质量×0.10 + 整体质量×0.05
```

### 15.9 黄金数据集与对抗测试集

**黄金数据集（Golden Dataset）**：
- 来源：历史报告中人工审核通过的 30 份报告
- 标注内容：每个 Stage 的预期输出范围 + 人工评分
- 更新频率：每周 review 一次
- 用途：回归测试，确保新版本不破坏已有能力

**对抗测试集（Adversarial Set）**：
- "震荡市+板块分化"（S2 容易出错）
- "全行业亏损"（S3 基本面筛选逻辑受挑战）
- "宏观数据矛盾"（PPI 上升但 PMI 下降，S1 推理容易矛盾）
- "S5 总审核跨 Stage 一致性"（新增：测试 S1→S2→S3→S7→S5 逻辑链条，含回测优化建议审核）

**评测集规模**：
| 类型 | 数量 | 用途 |
|------|------|------|
| 黄金数据集 | 30 | 回归测试 |
| 对抗测试集 | 15 | 压力测试 |
| Judge 校准集 | 100-200 | Judge 人工标注校准 |
| 每日新数据 | 1/天 | 持续集成 |

### 15.10 v5.0 → v5.1 的 Eval 对比预期

| 指标 | v5.0 (LangGraph + LLM-as-Judge) | v5.1 (SDK + 外部校验 + Agent-as-a-Judge Ensemble) | 预期变化 |
|------|-------------------------------|--------------------------------------------------|---------|
| **流水线完成率** | 89% | **93%+** | 校验独立 + S5 前置避免错误方向 |
| **校验准确率** | 78% | **88%+** | Judge Ensemble 消除单个 Judge 偏差 |
| **Judge 校准度** | 未校准 | **Cohen's kappa > 0.6** | 100-200 人工标签校准 |
| **跨 Stage 逻辑矛盾** | 0.4/报告 | **0.15/报告** | S5 前置审核 + 轨迹评估 |
| **轨迹合规率** | 未追踪 | **98%+** | 新增轨迹评估层 |
| **单次流水线成本** | ¥3.2 | **¥3.0** | SDK 更高效的上下文管理 |
| **多次运行一致性** | 未追踪 | **标准差 < 10** | 5 次运行统计 |
| **人工介入频率** | 每 10 天 1 次 | **每 18 天 1 次** | 整体质量提升 + S5 前置 |

**关键优化动作与数据因果关系**：

```
问题：Judge 评分偏差大（同一产物不同 Judge 分差可达 30 分）
  │
  ├──→ 根因分析：单个 LLM Judge 存在 position/verbosity/self-enhancement bias
  │
  ├──→ 优化：Agent-as-a-Judge Ensemble，3 模型投票取中位数
  │
  └──→ 预期结果：Judge 间分差从 30 分 → <10 分，一致性提升 3 倍

问题：正确的答案通过错误路径获得（如 S3 跳过校验直接继续）
  │
  ├──→ 根因分析：v5.0 只评估最终输出，不评估执行路径
  │
  ├──→ 优化：新增轨迹评估层，检查 Stage 顺序、校验触发率、重试分布
  │
  └──→ 预期结果：轨迹合规率从"未追踪"→ 98%+

问题：S1 建议减仓但 S3 选了 8 只高β股，方向矛盾未被及时发现
  │
  ├──→ 根因分析：v5.0 只在最后做一次审核，Stage 内无审核循环
  │
  ├──→ 优化：S1/S2/S3 各增加 StageAuditor 内循环 + S5 TotalAuditor 跨阶段一致性审核
  │
  └──→ 预期结果：问题在产生阶段即被拦截，无效计算减少 40%，单次成本 ¥3.2 → ¥3.0
```

---

## 十六、部署与可观测性

### 16.1 Docker 部署

与 v5.0 一致，仅替换依赖：

```dockerfile
# deploy/Dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 16.2 可观测性设计

| 层面 | v5.0 实现 | v5.1 实现 |
|------|----------|----------|
| **日志** | loguru 结构化日志 | loguru 结构化日志（不变） |
| **指标** | Prometheus 格式 | Prometheus 格式（不变） |
| **追踪** | LangSmith | **SDK 内置 tracing** |
| **状态** | checkpointer 黑盒 | **JSON checkpoint 白盒** |
| **健康** | /health + /ready | /health + /ready（不变） |

**SDK Tracing 的优势**：
- 零配置：SDK 自动记录每次 Agent.run() 的输入、输出、工具调用
- 可视化：OpenAI Dashboard 查看完整执行链路
- 成本追踪：自动统计 Token 消耗

```python
# SDK Tracing 自动记录的内容
{
  "agent": "stock-picker",
  "input": "分析 600519 贵州茅台...",
  "output": "{PE: 28.5, ...}",
  "tool_calls": [
    {"tool": "search_web", "args": "贵州茅台 PE", "result": "..."}
  ],
  "tokens": {"prompt": 1200, "completion": 800},
  "duration_ms": 3500
}
```

---

## 十七、L1/L2/L3 三级验证在 v5.1 中的流转

v5.1 的三级验证体系与 v5.0 业务逻辑一致，但实现方式调整：

```
S1/S2/S3 Agent 生成内容
    │
    ├── 分析中的每个数据字段自动记录到 verify_records
    │   - l1_value: AI 推理值
    │   - verify_level: "L1"
    │
    ▼
校验层 Level 1：规则校验（格式、范围）
    │
    ▼
S3 入选标的核心数据触发 L2
    │
    ├── Agent 自动调用 search_web（SDK function calling）
    │   - l2_value: 搜索结果
    │   - verify_level: "L2"
    │
    ▼
校验层 Level 3：交叉验证
    │
    ├── 差异明显时触发 Playwright
    │   - l3_value: 页面提取数据
    │   - verify_level: "L3"
    │
    ▼
数据进入产物，标注最终 verify_level
```

**v5.1 的关键变化**：
- L2 搜索由 Agent SDK 的 `function_tool` 自动触发（替代 v5.0 的 `bind_tools`）
- L3 触发由校验层判断（替代 v5.0 的 gate 节点判断）
- 所有验证记录自动累积到 `state.verify_records`

---

## 十八、与 v5.0 的变更对照

### 18.1 架构层面

| 变更项 | v5.0 (LangGraph) | v5.1 (SDK + 外部校验) | 原因 |
|--------|-----------------|----------------------|------|
| Orchestrator | `StateGraph` 编译执行 | **手写状态机**（~150 行 Python） | 控制流完全可见 |
| 校验机制 | Gate 节点内嵌图中 | **独立 `ValidationEngine`** | Judge 与生产物理隔离 |
| 上下文管理 | 手动维护 `state` 字典 | **SDK 自动管理** conversation | 减少重复造轮子 |
| 工具调用 | `bind_tools` + 手动追踪 | **SDK 原生 function calling** | 自动追踪、更易用 |
| Guardrails | 需自建 | **SDK 原生** input/output guardrail | 官方实现更成熟 |
| Tracing | 需配置 LangSmith | **SDK 内置**，零配置 | 降低可观测性成本 |
| 断点恢复 | `checkpointer` 黑盒 | **自建 CheckpointManager**（JSON） | 人类可读、可手动修复 |
| 子任务并行 | `Send` + subgraph | **`asyncio.gather`** | Python 原生，更直观 |
| 人工介入 | `interrupt()` API | **`asyncio.Event`** | 标准 Python，无框架依赖 |
| LLM Client | `llm_client.invoke()` | **`Agent.run()`** | Agent 抽象更完整 |
| **Stage 内部循环** | ❌ 无（单次执行） | **✅ EXECUTE→VALIDATE→AUDIT 内循环** | 审核不通过自动反馈修正 |
| **审核 Agent 架构** | S5 单一审核节点 | **StageAuditor（每阶段）+ TotalAuditor（S5 跨阶段）** | 分层审核，定位精准 |
| **审核反馈注入** | ❌ 无 | **_build_execution_context 自动注入** | Agent 知道为什么被拒绝 |
| **S5 总审核定位** | S4 之后（计算后审核） | **S7 回测审核通过后，审核 S1+S2+S3+S7 四阶段一致性 + 回测优化建议** | 回测结果和优化建议必须与前期分析一致 |
| **Eval 体系** | 5 维度 + LLM-as-Judge | **三层金字塔 + Agent-as-a-Judge Ensemble** | 消除 Judge 偏差，轨迹评估 |
| **评测运行次数** | 单次运行 | **≥5 次运行，报告中位数+CI** | Agent 随机性导致单次不可靠 |

### 18.2 目录结构变更

```
StockAI/
├── prompts/                           # 调整
│   ├── v2.3/
│   │   ├── macro-analyst.md
│   │   ├── sector-scout.md
│   │   ├── stock-picker.md
│   │   ├── ...
│   │   └── gate-judge.md              # 【新增】Judge Agent prompt
│   ├── auditors/                      # 【新增】StageAuditor + TotalAuditor prompts
│   │   ├── macro-auditor.md           # S1 阶段审核
│   │   ├── sector-auditor.md          # S2 阶段审核
│   │   ├── stock-auditor.md           # S3 阶段审核
│   │   ├── backtest-auditor.md        # S7 阶段审核
│   │   └── total-auditor.md           # S5 跨阶段一致性审核
│   └── _registry.json
│
├── api/                               # FastAPI 服务层（不变）
│   ├── main.py
│   ├── routers/
│   │   ├── pipeline.py
│   │   ├── eval.py
│   │   └── system.py
│   ├── schemas.py
│   └── dependencies.py
│
├── orchestrator/                      # 【重构】状态机替代 StateGraph
│   ├── __init__.py
│   ├── state_machine.py               # 【替换 graph.py】手写状态机
│   ├── state.py                       # 【替换 TypedDict】PipelineState dataclass
│   ├── agents/                        # 【新增】SDK Agent 定义
│   │   ├── __init__.py
│   │   ├── s1_macro.py
│   │   ├── s2_sector.py
│   │   ├── s3_stock.py
│   │   ├── s4_calc.py
│   │   ├── s5_review.py
│   │   ├── s6_fresh.py
│   │   ├── s7_backtest.py
│   │   ├── s8_report.py
│   │   └── guardrails.py              # 【新增】SDK Guardrails 定义
│   └── handlers/                      # 【新增】Stage 执行函数
│       ├── __init__.py
│       └── stage_runner.py
│
├── validation/                        # 【新增】外部校验引擎
│   ├── __init__.py
│   ├── engine.py                      # ValidationEngine 主类
│   ├── judge.py                       # Judge Agent 封装
│   ├── rules.py                       # 规则校验（Schema、范围）
│   └── cross_validator.py             # 交叉验证（L1/L2/L3 比对）
│
├── eval/                              # Eval 评测体系（不变）
│
├── agent_runtime/                     # 运行时核心（调整）
│   ├── schemas/
│   ├── data_layer/
│   ├── ralph/
│   └── checkpoint.py                  # 【重写】自建 CheckpointManager
│
├── tools/                             # 工具脚本（不变）
│
├── deploy/                            # 部署配置（不变）
│
├── tests/                             # 测试用例（调整）
│   ├── test_api.py
│   ├── test_state_machine.py          # 【替换 test_graph.py】
│   ├── test_validation.py             # 【新增】校验引擎测试
│   ├── test_eval.py
│   └── conftest.py
│
├── llm_client.py                      # 【调整】SDK Agent 初始化
├── run.py                             # CLI 入口（调整）
├── .env.example
├── requirements.txt                   # 【调整】替换 langgraph 为 agents-sdk
│
└── data/
    ├── products/
    ├── ralph/
    ├── checkpoint/                    # 【格式变更】JSON 明文
    ├── feedback/
    ├── cache/
    ├── backtest/
    └── eval/
```

### 18.3 依赖变更

**requirements.txt 变更**：

```diff
- langgraph>=0.3
- langchain-core>=0.3
+ openai-agents>=0.1        # OpenAI Agent SDK
  openai>=1.0               # 保持，SDK 依赖它
  fastapi>=0.110
  uvicorn>=0.27
  pydantic>=2.0
  python-dotenv>=1.0
  playwright>=1.40
  loguru>=0.7
  prometheus-client>=0.20
  pytest>=7.0
  pytest-asyncio>=0.23
```

---

## 十九、技术栈

| 层级 | 技术 | 版本 | 说明 |
|------|------|------|------|
| 语言 | Python | 3.10+ | |
| **API 框架** | **FastAPI** | ^0.110 | REST API + 自动文档 |
| **ASGI 服务器** | **Uvicorn** | ^0.27 | 异步 HTTP 服务 |
| **Agent SDK** | **openai-agents** | ^0.1 | Agent.run() + Guardrails + Tracing |
| LLM 调用 | openai SDK / Kimi SDK | 最新 | 兼容 OpenAI 格式 |
| 数据验证 | Pydantic | 2.x | 产物 Schema + API 请求体验证 |
| 配置 | python-dotenv | 1.x | 环境变量 |
| Markdown | mistletoe | 最新 | AST 解析 |
| 浏览器 | playwright | 最新 | L3 深度核实 |
| 日志 | loguru | 最新 | 结构化日志 |
| **监控** | **prometheus-client** | ^0.20 | 指标暴露 |
| **容器** | **Docker** | 最新 | 部署标准化 |
| 测试 | pytest + pytest-asyncio | 7.x+ | 异步测试支持 |

---

## 二十、关键实现要点

### 20.1 SDK Agent 初始化

```python
# llm_client.py

from agents import Agent, OpenAIChatCompletionsModel
import os

class AgentFactory:
    """
    Agent 工厂：统一管理 Agent 创建和配置。
    """

    def __init__(self):
        self.model = OpenAIChatCompletionsModel(
            model=os.getenv("MODEL", "kimi-k2-5"),
            openai_client=OpenAI(
                api_key=os.getenv("KIMI_API_KEY"),
                base_url="https://api.moonshot.cn/v1"
            )
        )

    def create_agent(self, name: str, prompt_file: str, tools: list = None) -> Agent:
        """创建标准 Agent"""
        instructions = load_prompt(prompt_file)

        return Agent(
            name=name,
            instructions=instructions,
            tools=tools or [],
            model=self.model
        )

# 全局 Agent 实例
factory = AgentFactory()

s1_agent = factory.create_agent("macro-analyst", "prompts/macro-analyst.md", [search_web])
s2_agent = factory.create_agent("sector-scout", "prompts/sector-scout.md", [search_web])
s3_agent = factory.create_agent("stock-picker", "prompts/stock-picker.md", [search_web, browser_snapshot])
# ... 其他 Agent
```

### 20.2 与 v4.1/v5.0 产物的兼容性

v5.1 的产物文件格式（JSON Schema、目录结构）与 v4.1/v5.0 **完全一致**。

### 20.3 断点恢复

```python
# v5.1 自建 checkpoint 恢复

async def resume_pipeline(pipeline_id: str):
    """从 checkpoint 恢复流水线"""
    # 1. 加载状态
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise ValueError(f"Checkpoint not found: {pipeline_id}")

    # 2. 创建状态机（从断点继续）
    sm = StateMachine(
        state=state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents=agents
    )

    # 3. 继续执行
    final_state = await sm.run()
    return final_state
```

### 20.4 运行方式

**方式一：FastAPI 服务（推荐）**

```bash
# 启动服务
uvicorn api.main:app --reload

# 访问自动文档
open http://localhost:8000/docs

# 触发流水线
curl -X POST http://localhost:8000/api/v1/pipeline \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-05-28", "yolo_mode": false}'

# 查询状态（v5.1 新增：直接查看 JSON checkpoint）
curl http://localhost:8000/api/v1/pipeline/{pipeline_id}/state
```

**方式二：命令行（调试用）**

```bash
# 完整流水线
python run.py --date 2026-05-28

# 从断点恢复
python run.py --date 2026-05-28 --resume {pipeline_id}

# 单 Stage 调试
python run.py --date 2026-05-28 --start S3

# YOLO 模式
python run.py --date 2026-05-28 --yolo
```

**方式三：Docker 部署**

```bash
docker-compose up -d
# 服务运行在 http://localhost:8000
```

---

## 二十一、MCP 工具 Wrapper 设计

与 v5.0 一致，保持 ToolWrapper 的 Pre → Execute → Post 生命周期。

```python
class ToolWrapper:
    """MCP 工具 Wrapper：每个工具都有 pre_check 和 post_check。"""

    def pre_check(self, **kwargs) -> tuple[bool, str]:
        """执行前检查"""
        ...

    def post_check(self, result: str, **kwargs) -> tuple[bool, str]:
        """执行后检查"""
        ...

    def experience_reminder(self, **kwargs) -> str:
        """基于历史调用经验生成提醒"""
        ...

    def invoke(self, **kwargs):
        """完整生命周期：pre → execute → post → log"""
        ...
```

---

## 二十二、未解决的问题（实现时再定）

1. **L2 SearchWeb / L3 Playwright 的触发时机**：
   - 方案 A：Agent 内通过 SDK function calling 自主决定（ReAct 模式）
   - 方案 B：Python 直接调用 search API / Playwright，结果传给 Agent
   - 实现时根据 Kimi API 的 tool calling 支持程度选择

2. **S3/S5 子任务的并行度**：
   - `asyncio.gather` 默认全并行，但 LLM API 有速率限制
   - 实现时加 `asyncio.Semaphore(3)` 控制并发数

3. **user_interrupt 的交互方式**：
   - 方案 A：命令行交互（`input()`）
   - 方案 B：写入文件后阻塞等待文件修改
   - 方案 C：Web UI（超出本版本范围）

4. **Judge Agent 的评分标准校准**：
   - 需要通过 10-20 组样本校准 Judge 的评分严格度
   - 避免过于严格（导致频繁重试）或过于宽松（导致错误放行）

---

## 二十三、总结

v5.1 的核心变化：**把 v5.0 中 LangGraph 框架控制的编排层，替换为手写状态机 + OpenAI Agent SDK；把内嵌于图中的 gate 节点，升级为物理隔离的外部校验引擎；每个分析 Stage 增加 EXECUTE→VALIDATE→AUDIT 内循环，审核反馈自动注入下一轮执行。**

业务逻辑（S1-S8、Q1-Q5、L1/L2/L3）完全不变，prompt 模板完全不变，产物格式完全不变。变化的是：
- Orchestrator 从 LangGraph StateGraph → Python 手写状态机（~200 行）
- **新增 Stage 内循环：S1/S2/S3/S7 各增加 EXECUTE→VALIDATE→AUDIT 闭环**
- **新增审核反馈注入：`_build_execution_context()` 自动拼接历史审核意见**
- **S5 重新定位：从单一审核节点 → StageAuditor（4 个）+ TotalAuditor（S7 之后，审核 S1+S2+S3+S7 四阶段一致性 + 回测优化建议）**
- 校验从图内 gate 节点 → 独立 ValidationEngine + Judge Agent
- LLM 调用从裸 API → OpenAI Agent SDK（Agent.run() + Guardrails）
- 状态持久化从 checkpointer 黑盒 → 自建 JSON checkpoint 白盒
- 上下文管理从手动维护 → SDK 自动管理

这个重构解决了 v5.0 最核心的两个问题：
1. **框架行为不透明**——v5.1 的每一行控制流代码都可见、可 pdb 单步跟踪、可手动修改 checkpoint 恢复。
2. **审核粒度不足**——v5.0 只在最后做一次审核，发现问题时难以定位根因。v5.1 的 Stage 内循环让问题在产生阶段就被拦截，审核反馈直接驱动修正。

同时，v5.1 利用 SDK 的原生能力（上下文管理、工具调用、Guardrails、Tracing）避免了重复造轮子，把精力集中在**校验层独立设计**这一真正创造价值的工程决策上。

---

## 二十四、附录：如何向面试官展示 StockAI v5.1

### 24.1 项目定位（30 秒介绍）

> "StockAI 是一个基于 OpenAI Agent SDK + 手写状态机的金融分析 Agent 流水线系统。它将传统的股票分析流程（宏观→板块→个股→计算→回测→总审核→报告）建模为显式状态机，每个分析 Stage（S1/S2/S3/S7）内部都有执行→校验→审核的闭环循环，审核不通过时反馈自动注入下一轮执行。S5 作为总审核层，在 S7 回测审核通过后进行跨阶段一致性审核，审核范围包括 S1+S2+S3+S7 四阶段产物，以及 S7 回测产出的模型参数、skill/插件/MCP/prompt 优化建议。配合物理隔离的外部校验引擎和 2026 最新的 Agent-as-a-Judge Ensemble Eval 体系，确保 AI 输出的可审计性和可靠性。提供 FastAPI 服务、自动 Eval 评测、Docker 部署，是一个完整的生产级 Agent 应用。"

### 24.2 技术亮点对照表

| 面试官可能问 | 你的回答要点 | 代码位置 |
|------------|------------|---------|
| "讲讲你的状态机设计" | S1-S8 显式状态流转，match/if-else 命令式控制，每个转移一行可见代码 | `orchestrator/state_machine.py` |
| "如何保证 Agent 不跳步？" | 状态机代码硬编码顺序，校验层必经，retry 上限硬编码 | `orchestrator/state_machine.py:run()` |
| "校验层怎么独立？" | Judge Agent 独立实例、独立 prompt、不共享生产 Agent 上下文 | `validation/engine.py` |
| "为什么用 SDK 不用 LangGraph？" | SDK 处理上下文/工具/Guardrails 更成熟，手写状态机控制流更可控，校验层可物理隔离 | 本方案 3.1 节 |
| "你的 Eval 体系怎么设计的？" | 三层评估金字塔：确定性评分器 + 轨迹评估 + Agent-as-a-Judge Ensemble，Judge 用 3 模型投票消除偏差 | `eval/` |
| "怎么部署的？" | FastAPI + Docker Compose，健康检查，Prometheus 指标 | `deploy/` |
| "成本怎么控制？" | Token 统计、搜索次数预算、L3 按需触发、缓存优先 | `agent_runtime/data_layer/` |
| "失败怎么恢复？" | JSON checkpoint 白盒持久化，支持手动编辑后恢复 | `agent_runtime/checkpoint.py` |
| "人机交互怎么设计？" | asyncio.Event 阻塞，HTTP API 提交决策，恢复执行 | `api/routers/pipeline.py` |
| "每个 Stage 的审核循环怎么设计的？" | 分析 Stage（S1/S2/S3/S7）内部有 EXECUTE→VALIDATE→AUDIT 循环，VALIDATE 失败返回重执行，AUDIT 失败注入反馈后再执行 | `orchestrator/state_machine.py` |
| "审核反馈怎么注入的？" | `_build_execution_context()` 自动检查 `state.audit_feedback`，有历史反馈时拼接到 prompt 中 | `orchestrator/handlers/stage_runner.py` |
| "S5 总审核和 Stage 审核有什么区别？" | StageAuditor 审核单阶段产物质量（4 维度），TotalAuditor（S5）在 S7 后审核跨阶段一致性（7 维度含回测优化建议），失败时定位问题 Stage | `validation/engine.py` |
| "Guardrails 怎么用的？" | SDK 原生 input/output guardrail，prompt 注入拦截 + 产物 Schema 校验 | `orchestrator/agents/guardrails.py` |

### 24.3 演示脚本（5 分钟）

**Step 1：启动服务**
```bash
docker-compose up -d
curl http://localhost:8000/api/v1/health
```

**Step 2：触发流水线**
```bash
curl -X POST http://localhost:8000/api/v1/pipeline \
  -d '{"date": "2026-05-29"}'
# 返回 {"pipeline_id": "xxx", "status": "queued"}
```

**Step 3：查询进度（展示可观测性）**
```bash
# 查看状态摘要
curl http://localhost:8000/api/v1/pipeline/{id}

# v5.1 新增：查看完整 JSON checkpoint（展示白盒设计）
curl http://localhost:8000/api/v1/pipeline/{id}/state | jq .
```

**Step 4：查看 Eval 报告**
```bash
curl http://localhost:8000/api/v1/pipeline/{id}/eval
```

### 24.4 常见面试问题与回答

**Q：为什么从 LangGraph 切换到手写状态机？**
> "LangGraph 在 v5.0 解决了'AI 不自觉'的问题，但引入了'框架不透明'的新问题。调试时条件边的行为不直观，checkpointer 是黑盒。v5.1 的决策是'分治'——SDK 做它擅长的事（上下文、工具调用），我的手写代码做我关心的事（流程控制、校验隔离）。"

**Q：手写状态机不怕代码膨胀吗？**
> "8 个 Stage × 3 次重试 × 人工介入，组合状态确实多，但 v5.1 的状态机只有 ~150 行核心代码。LangGraph 的 graph.py 也有 ~200 行，加上条件边和 Command API 的学习成本，实际维护负担差不多。而且线性代码的调试体验远好于图结构。"

**Q：外部校验层增加了多少成本？**
> "每次 StageAuditor 调用约 800-1500 tokens，4 个分析 Stage 各最多 3 次审核 ≈ 12 次审核；TotalAuditor（S5）一次约 2000 tokens。总审核成本约 ¥1-2/流水线。但分层审核让问题在源头就被发现并修正，减少了下游无效计算和人工介入，整体成本反而更低。"

**Q：为什么每个 Stage 都有审核循环，而不是只在最后审核一次？**
> "如果只在最后审核，发现问题时已经很难定位是哪个 Stage 的锅——是宏观定调错了？还是板块选择偏了？还是个股分析数据有问题？每个 Stage 内循环的设计让问题在产生的地方就被拦截，审核反馈直接注入该 Stage 的下一轮执行，修正成本最低。TotalAuditor（S5）在 S7 回测后做最终跨阶段一致性检查，审核范围包括 S1+S2+S3+S7 四阶段产物，确保回测优化建议与前期分析没有逻辑矛盾。"

**Q：Stage 审核和总审核（S5）有什么区别？**
> "StageAuditor 关注'单阶段产物质量'——S1 的宏观分析是否数据充分、逻辑自洽，S7 的回测逻辑是否正确；S5 TotalAuditor 关注'跨阶段一致性'——S1 建议减仓但 S2 选了高β板块，或者 S7 回测建议的模型参数与 S3 个股分析矛盾。S5 在 S7 之后运行，审核四阶段产物 + 回测优化建议。两者是互补关系：StageAuditor 保证深度，TotalAuditor 保证全局一致。"

**Q：S7 回测为什么会产出模型参数和优化建议？**
> "S7 不只是验证回测结果，还会基于回测表现和本地知识库进行系统优化。它会产出：① 模型参数调整建议（如权重系数、阈值）；② Skill/插件优化建议（哪些工具调用策略效果更好）；③ MCP 协议改进建议；④ Prompt 优化建议（哪些 prompt 模板导致回测偏差）。这些优化建议会被 S5 TotalAuditor 审核，确保它们与 S1/S2/S3 的分析结论一致，不会出现'为了回测好看而违背宏观判断'的情况。"

**Q：审核反馈注入是怎么实现的？**
> "每个 Stage 的审核失败后，审核意见会被写入 `state.audit_feedback['S1']` 等字段。下一轮该 Stage 执行时，`_build_execution_context()` 会自动检测是否有历史反馈，如果有就把它拼接到 prompt 中。Agent 看到的 prompt 会包含类似'上一轮审核反馈：仓位建议缺少 PPI 数据支撑，请补充'的内容，从而针对性修正。"

**Q：Agent-as-a-Judge Ensemble 和单个 LLM Judge 有什么区别？**
> "2026 年的研究发现单个 LLM Judge 有明显偏差——位置偏差 40%、冗长偏差、自增强偏差，错误率可超 50%。我的 Ensemble 用 3 个不同模型（Claude/GPT/Kimi）独立评分，取中位数，分差超过 20 就标记为'需人工复核'。Judge 上线前还用 100-200 条人工标签校准，Cohen's kappa 必须 > 0.6。"

**Q：轨迹评估（Trajectory Evaluation）是什么？**
> "2026 年的关键发现是'bad paths reaching correct answers'——错误的执行路径偶然得到了正确答案，这会虚增通过率 20-40%。轨迹评估检查完整的执行路径：Stage 顺序是否正确、校验是否都被触发、重试分布是否合理。即使最终报告看起来正确，如果路径有问题，也会被标记为 degraded。"

**Q：如果 OpenAI Agent SDK 不兼容 Kimi 怎么办？**
> "OpenAI Agent SDK 的 `OpenAIChatCompletionsModel` 支持任意 OpenAI 兼容 API。Kimi、DeepSeek、本地模型都可以通过配置 base_url 接入。Agent SDK 的核心价值是 Agent 抽象和 Guardrails，不绑定 OpenAI 模型。"

---

> **文档结束**
>
> 本方案基于 2026 年 5 月最新行业研究和生产实践设计。
> 核心参考文献：
> **编排与框架**：
> - [The best open source frameworks for building AI agents in 2026](https://www.firecrawl.dev/blog/best-open-source-agent-frameworks)
> - [AI Agent Orchestration 2026 — LangGraph vs CrewAI vs AutoGen](https://aistackhub.ai/ai-agent-orchestration-platforms)
> - [Multi-Agent AI Systems: Why They Fail and How to Fix Coordination Issues (2026)](https://www.augmentcode.com/guides/why-multi-agent-llm-systems-fail-and-how-to-fix-them)
> - [2026最新构建生产级智能体的12条实践指南](https://blog.csdn.net/zsh_1314520/article/details/160990271)
>
> **Agent 评估与评测**：
> - [A Survey on Agent-as-a-Judge](https://arxiv.org/html/2601.05111v1) — Agent-as-a-Judge 范式综述
> - [AI Agent Evaluation Stack 2026: Beyond Saturated SWE-bench Scores](https://zylos.ai/zh/research/2026-03-25-ai-agent-evaluation-stack-2026-beyond-swe-bench) — 评估方法论
> - [AGENTContract-Bench](https://arxiv.org/pdf/2602.22302) — 行为契约执行评估
> - [AGENTPROP-BENCH](https://arxiv.org/pdf/2604.16706) — 三阶段独立测量评估
> - [AI Agent Evaluation Guide 2026](https://jobsbyculture.com/blog/ai-agent-evaluation-guide-2026) — 生产环境 Agent 评估指南
> - [Evaluation and Benchmarking of LLM Agents: A Survey](https://arxiv.org/html/2507.21504v1) — LLM Agent 评估综述
