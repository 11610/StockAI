# StockAI LangGraph 架构方案 v5.0

> **状态**: 设计稿，待实现  
> **日期**: 2026-05-26  
> **前序版本**: v4.1 / v5.0  
> **核心变化**: 
> 1. Orchestrator 从 AI 角色变为 Python StateGraph
> 2. 门控从 AI 主动调用变为图节点强制执行
> 3. LLM 调用从 Kimi CLI 交互变为 API 调用
> 4. **新增 FastAPI 服务层**：REST API + 异步任务队列
> 5. **新增 Eval 评测体系**：自动化评测 + LLM-as-Judge
> 6. **新增部署方案**：Docker + 监控 + 可观测性
> **设计目标**: 可运行的生产级服务 + 完整的 Eval 评测报告 = **完美的入行作品集**

---

## 一、核心设计原则

### 1.1 与 v4.1 的关系

本方案是 v4.1 的 **LangGraph 化重构**，不是新增功能版。所有业务逻辑（S1-S8 流程、L1/L2/L3 三级验证、Q1-Q5 模板要求）与 v4.1 保持一致，变化的是**执行控制层**。

### 1.2 三个核心变化

| 维度 | v4.1 | v5.0 (LangGraph) |
|------|------|-----------------|
| **调度器** | AI 在对话中扮演 Orchestrator | Python `StateGraph` 编译执行 |
| **门控执行** | AI "主动"调用 template_gate | 图节点**强制**执行，AI 无法跳过 |
| **LLM 调用** | Kimi CLI 内置交互 | 通过 Kimi API / OpenAI 兼容 API |
| **重试控制** | AI 自主决定重试 | 图条件边控制，最多 3 次硬限制 |
| **状态管理** | RALPH.json + AI 维护 | LangGraph `checkpointer` 自动持久化 |

### 1.3 设计目标：作为入行作品集

本方案不仅是一个内部工具，更是一个**面向招聘的完整项目作品**。每个设计决策都对应 2026 年 Agent 开发工程师 JD 中的核心要求：

| 招聘要求 | 本方案对应设计 | 面试官关注点 |
|---------|--------------|-------------|
| **精通 LangGraph** | S1-S8 StateGraph + 子图 + 条件边 | 状态机设计、为什么选择图而非链 |
| **Agent Orchestration** | gate 节点 + retry 路由 + interrupt | 可靠性设计、失败恢复策略 |
| **Eval 体系** | 自动化评测 + LLM-as-Judge | 如何量化 Agent 输出质量 |
| **MCP 协议** | Tool Binding（bind_tools）| 工具标准化、解耦设计 |
| **生产部署** | FastAPI + Docker + 监控 | 工程化能力、可运维性 |
| **RAG 系统** | L1/L2/L3 三级验证 + 向量检索 | 检索增强、验证链路 |
| **安全/护栏** | gate 强制执行 + retry 上限 | 如何防止 Agent 失控 |
| **成本优化** | Token 统计 + 缓存策略 | 商业化思维、成本意识 |

### 1.4 不添加的新功能

以下功能**不在本版本范围内**：
- 不引入新的 Stage 或 Tier（保持 v4.1 业务逻辑）
- 不修改 Q1-Q5 模板内容
- 不增加新的数据验证级别（保持 L1/L2/L3）
- 不引入复杂的多图编排（如 Parent Graph 管理多个独立流水线）
- Web UI 前端（超出范围，API 足够展示）

---

## 二、需求分析

### 2.1 业务需求

StockAI 服务于**个人投资者每日盘后分析场景**，核心诉求：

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
| FR-02 | Stage 内支持并行（S3 批量、S5 分组） | 3 只股票并行分析 |
| FR-03 | 每 Stage 后强制门控检查 | gate 节点在图中不可跳过 |
| FR-04 | 门控失败自动重试，最多 3 次 | retry_count ≤ 3 |
| FR-05 | 重试耗尽后触发人工介入 | interrupt() 暂停，HTTP API 恢复 |

#### 2.2.2 数据验证

| 功能编号 | 功能描述 | 验收标准 |
|---------|---------|---------|
| FR-06 | 三级数据验证：L1 推理 → L2 搜索 → L3 页面核实 | 关键数据必须达 L2 |
| FR-07 | 交叉验证：同一指标多源搜索比对 | 差异 < 5% 通过 |
| FR-08 | 验证状态自动标注（未验证/已审核/已确认） | 产物中显式标注 |

#### 2.2.3 服务化

| 功能编号 | 功能描述 | 验收标准 |
|---------|---------|---------|
| FR-09 | REST API 触发流水线 | POST /pipeline 返回 pipeline_id |
| FR-10 | 实时查询执行状态 | GET /pipeline/{id} 返回当前 Stage |
| FR-11 | 获取产物和评测报告 | GET /pipeline/{id}/eval 返回 JSON |
| FR-12 | 支持断点恢复 | checkpointer 自动持久化 |

### 2.3 非功能需求

| 需求编号 | 需求类别 | 指标 | 说明 |
|---------|---------|------|------|
| NFR-01 | **可靠性** | 流水线成功率 ≥ 85% | 含 gate 失败和人工介入后的完成率 |
| NFR-02 | **可观测性** | 全链路可追踪 | 每个 Stage 的执行时间、Token 消耗、工具调用次数可查询 |
| NFR-03 | **成本可控** | 单次流水线 ≤ 5 元 | 含 LLM API + 搜索 + Playwright 费用 |
| NFR-04 | **可扩展性** | 支持新增 Stage | 不改核心图结构，只需新增节点和边 |
| NFR-05 | **安全性** | 不执行危险操作 | Agent 只读数据，不写交易指令 |
| NFR-06 | **兼容性** | 产物格式兼容 v4.1 | data/products/{DATE}/ 路径和 Schema 不变 |

---

## 三、技术选型决策

### 3.1 为什么选 LangGraph？

#### 3.1.1 对比：LangGraph vs 其他编排方案

| 维度 | LangGraph | 纯 Python 脚本 | CrewAI | AutoGen | Dify |
|------|-----------|---------------|--------|---------|------|
| **控制流确定性** | 编译状态机，确定性执行 | 手写 if/else，易出错 | 角色驱动，非确定性 | LLM 选 Speaker，非确定性 | 可视化编排，适合非技术用户 |
| **状态持久化** | checkpointer 内置 | 自建文件/数据库 | 无内置 | 无内置 | 平台托管 |
| **子图/并行** | Send + 子图，原生支持 | asyncio 手写 | 流程图有限 | Group Chat | 拖拽配置 |
| **人机交互** | interrupt() 标准化 | input() 阻塞 | 无 | 无 | 内置 |
| **学习曲线** | 中等 | 低（但维护成本高） | 低 | 中 | 低 |
| **代码可控性** | 高（纯 Python） | 高 | 中 | 中 | 低（黑盒） |
| **面试认可度** | **高（JD 明确要求）** | 低 | 中 | 中 | 低 |

**决策理由**：
1. **确定性是金融分析刚需**：S1→S2→S3 顺序不可乱，gate 不可跳过，LangGraph 的编译图结构是唯一保证
2. **checkpointer 解决断点恢复**：金融分析流水线长达 30-60 分钟，断点后恢复是刚需
3. **JD 明确要求**：60%+ 的 Agent 开发 JD 直接点名 LangGraph
4. **纯 Python 可控**：不同于 Dify 的黑盒，LangGraph 的节点和边都是 Python 函数，面试可深入讲解

#### 3.1.2 不选 CrewAI / AutoGen 的原因

- **CrewAI**：角色驱动的流程图过于灵活，无法强制 gate 检查。S1 的宏观分析师可能"忘记"调用 gate 直接继续，CrewAI 没有编译时机制阻止这种行为
- **AutoGen**：Group Chat 模式中，下一个 Speaker 由 LLM 动态选择，本质上是非确定性的。金融分析要求 S1 必须在 S2 之前，AutoGen 无法保证这种刚性顺序
- **纯 Python 脚本**：初期开发快，但 8 个 Stage × 3 次重试 × 人工介入的组合状态爆炸，手写 if/else 维护成本极高，且没有内置断点恢复

### 3.2 为什么选 FastAPI？

| 维度 | FastAPI | Flask | Django | Tornado |
|------|---------|-------|--------|---------|
| **异步原生** | async/await 原生 | 需扩展 | 需扩展 | 原生但生态弱 |
| **自动文档** | Swagger UI 自动生成 | 需配置 | 需配置 | 无 |
| **类型校验** | Pydantic 集成 | 无 | DRF Serializer | 无 |
| **性能** | 高（Starlette） | 中 | 低 | 高 |
| **学习曲线** | 低 | 低 | 高 | 中 |
| **Agent 场景** | async 后台任务完美契合 | 需 Celery | 过重 | 生态不足 |

**决策理由**：
1. **异步原生**：LangGraph 的 `app.ainvoke()` 是异步的，FastAPI 的 `async def` 可直接调用，无需线程池转换
2. **自动文档**：Swagger UI 自动生成，面试官可直接在浏览器里调用 API，展示效果极佳
3. **Pydantic 集成**：与 LangGraph 的 TypedDict、产物 Schema 天然同构，类型安全贯穿全栈
4. **轻量高效**：比 Django 轻量，比 Flask 现代，是 2026 年 Python API 开发的事实标准

### 3.3 为什么选 Pydantic 做数据验证？

| 维度 | Pydantic v2 | Dataclasses | JSON Schema | 手动校验 |
|------|-------------|-------------|-------------|---------|
| **类型安全** | 强（运行时+IDE） | 弱 | 无 | 无 |
| **序列化** | 自动 JSON | 需手动 | 反向生成 | 手动 |
| **嵌套校验** | 原生支持 | 需扩展 | 复杂 | 代码膨胀 |
| **错误信息** | 结构化，字段级 | 无 | 不友好 | 不一致 |
| **FastAPI 集成** | 原生 | 需扩展 | 需适配 | 手写 |

**决策理由**：Pydantic v2 是 FastAPI 和 LangGraph 的共同选择，类型定义一次，API 请求体验证、产物 Schema、Eval 报告格式全部复用。

### 3.4 LLM 选型策略

| 场景 | 模型 | 原因 |
|------|------|------|
| **S1/S2 宏观/板块分析** | Kimi K2.5 / Claude 4 | 长上下文（256K），适合处理大量宏观数据 |
| **S3/S5 个股/审核** | Kimi K2.5 | 中文金融数据理解力强 |
| **S6 Fresh Context 审计** | 同模型但**新会话** | 物理隔离上下文，避免审计员看到分析过程 |
| **S7 回测** | 轻量模型（如 GPT-4o-mini） | 回测逻辑简单，降低成本 |
| **Eval LLM-as-Judge** | Claude 4 / GPT-5 | 评判能力强，与主分析模型错开避免同分布偏差 |
| **Gate 规则检查** | 无需 LLM | 纯 Python 正则/Schema 校验，确定性高 |

**成本优化策略**：
- 简单 Stage（S4 计算复核、S8 报告整合）用轻量模型
- 复杂 Stage（S3 深度分析、S5 风险审核）用强模型
- 预留模型路由层，未来可根据任务复杂度动态选择

### 3.5 向量数据库选型

| 维度 | Chroma | Milvus | pgvector | FAISS |
|------|--------|--------|----------|-------|
| **部署复杂度** | 低（嵌入式） | 高（独立服务） | 低（PostgreSQL 插件） | 低（库） |
| **持久化** | 文件/SQLite | 原生 | PostgreSQL | 需自建 |
| **并发性能** | 低 | 高 | 中 | 中 |
| **混合搜索** | 基础 | 强 | 中 | 需扩展 |

**决策理由**：StockAI 当前阶段**不需要向量数据库**（数据量小，搜索缓存用文件即可）。但预留 Milvus/pgvector 接口，未来扩展多行业知识库时直接接入。

---

## 四、架构设计原则

### 4.1 分层架构

```
┌─────────────────────────────────────────────┐
│  交互层：FastAPI REST API                     │
│  /pipeline /eval /health                      │
├─────────────────────────────────────────────┤
│  编排层：LangGraph StateGraph                 │
│  S1-S8 节点 + gate + 条件边 + 子图            │
├─────────────────────────────────────────────┤
│  能力层：LLM 调用 + Tool Binding              │
│  search_web / browser_snapshot / calc_engine  │
├─────────────────────────────────────────────┤
│  数据层：产物存储 + 缓存 + 验证               │
│  products / search_cache / playwright_cache   │
└─────────────────────────────────────────────┘
```

**分层原则**：
- 上层依赖下层，下层不感知上层（单向依赖）
- 编排层（LangGraph）只调度，不执行业务（业务在节点函数中）
- 能力层（Tool）可独立测试，与编排无关

### 4.2 关键设计原则

#### 原则 1：确定性优于灵活性

金融分析的 Stage 顺序（S1→S2→...→S8）和数据依赖（S2 依赖 S1 产物）是**业务规则**，不是可选优化。LangGraph 的编译状态机将这些规则编码为图结构，运行时不可违反。

**面试回答**：
> "为什么不用更灵活的对话式编排？因为金融分析有严格的合规要求。如果 S5 风险审核在 S4 计算验算之前执行，审核员就缺少验算数据，可能导致错误结论。图结构的编译时检查保证了这种顺序不可违反。"

#### 原则 2： gate 节点是安全边界

gate 节点不是"建议检查"，而是**强制阻塞点**。其设计遵循：
- **浅层检查用规则**（格式、字段、范围）—— 快速、确定性高
- **深层检查用 LLM**（逻辑一致性、推理质量）—— 慢但覆盖面广
- **检查权不可下放给 AI** —— 由 Python 节点强制执行

**面试回答**：
> "gate 节点的设计参考了编译器的 Pass 概念。每个 Pass 检查一种错误，早期 Pass 发现格式错误（成本低），晚期 Pass 发现逻辑错误（成本高）。所有 Pass 必须全部通过才能进入下一阶段。"

#### 原则 3：状态是唯一的真相来源

所有产物（S1-S8）必须通过 `state["products"]` 流转，禁止节点直接读写文件系统（S8 报告整合除外）。

**好处**：
- checkpointer 自动持久化 state，断点恢复时状态一致
- Eval 评测可直接读取 state，无需解析文件
- 测试时可注入 mock state，无需准备文件

#### 原则 4：Eval 驱动迭代

每个设计决策必须有 Eval 指标支撑：
- 引入 L3 Playwright → 验证 L2/L3 差异率下降
- 调整 gate 严格度 → 观察重试率和通过率的变化
- 更换模型 → 对比总分和成本的变化

**面试回答**：
> "没有 Eval 的 Agent 系统是盲人摸象。我们建立 5 维度评测体系，每次架构调整（如换模型、改 prompt）都必须通过 A/B 测试验证是否提升总分。"

#### 原则 5：成本意识贯穿设计

| 设计决策 | 成本影响 | 量化指标 |
|---------|---------|---------|
| L3 Playwright 按需触发 | 减少 70% 不必要的页面访问 | 单次流水线 L3 次数 ≤ 15 |
| search_cache 双层缓存 | 减少 50% 重复搜索 | 缓存命中率 ≥ 60% |
| S3 批量并行（每批 3 只） | 减少 40% 总耗时 | 并行度 = min(3, API 速率限制) |
| Gate 规则检查前置 | 减少 LLM 重试成本 | 70% 错误在规则层发现 |

---

## 五、功能边界定义

### 5.1 系统边界

**系统内（StockAI 负责）**：
- S1-S8 分析流水线编排与执行
- 门控检查与重试决策
- L1/L2/L3 数据验证与标注
- 产物生成与持久化
- Eval 评测报告生成

**系统外（不负责）**：
- 实时行情数据获取（由外部 API/搜索提供）
- 交易执行（只分析，不交易）
- 用户账户管理
- 前端界面（仅提供 API）

### 5.2 模块边界

| 模块 | 职责 | 不做什么 |
|------|------|---------|
| **orchestrator/graph** | 定义 StateGraph 结构、编译、执行 | 不调用 LLM（由节点负责） |
| **orchestrator/nodes** | 实现每个 Stage 的业务逻辑 | 不决定执行顺序（由图决定） |
| **orchestrator/subgraphs** | 封装并行子图（S3/S5/S6） | 不处理主图路由 |
| **api/routers** | HTTP 请求解析、响应序列化 | 不执行业务逻辑（调用 graph） |
| **eval/** | 评测产物质量、生成报告 | 不修改产物 |
| **tools/** | 门控规则、产物提取 | 不调用 LLM（纯 Python） |
| **agent_runtime/** | 数据缓存、Schema 定义、交叉验证 | 不生成分析内容 |

### 5.3 数据边界

| 数据类型 | 来源 | 归属 | 生命周期 |
|---------|------|------|---------|
| 实时行情 | SearchWeb / API | 外部 | 当天有效 |
| 分析产物（S1-S8） | LLM 生成 | 系统内 | 永久保留 |
| 验证记录（L1/L2/L3） | 系统自动 | 系统内 | 永久保留 |
| 搜索缓存 | 系统生成 | 系统内 | 15 分钟-1 天 |
| Eval 报告 | 系统生成 | 系统内 | 永久保留 |
| 用户干预记录 | 用户输入 | 系统内 | 永久保留 |

---

## 六、数据流设计

### 6.1 主数据流：触发 → 执行 → 评测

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
LangGraph app.ainvoke(state, config)
    │
    ├──→ init 节点：加载配置、检查断点
    │
    ├──→ S1 节点：调用 LLM → 生成宏观分析
    │       ├──→ 写入 state.products["S1"]
    │       └──→ 调用 search_web（如需实时数据）
    │
    ├──→ gate 节点：检查 S1 产物
    │       ├──→ PASS → 继续 S2
    │       ├──→ FAIL + retry < 3 → 回到 S1
    │       └──→ FAIL + retry ≥ 3 → user_interrupt
    │
    ├──→ S2 节点：读取 S1 摘要 → 生成板块分析
    │       └──→ 写入 state.products["S2"]
    │
    ├──→ ...（S3-S8 同理）...
    │
    ├──→ S8 节点：读取 S1-S7 产物 → 整合报告
    │       └──→ 写入 reports/{DATE}/daily_report.md
    │
    └──→ end 节点：生成执行摘要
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

### 6.2 子图数据流：S3 并行分析

```
S2 产物（候选池：A, B, C, D, E, F）
    │
    ▼
s3_split 节点：拆分为 2 批（每批 3 只）
    │
    ├──→ Send("s3_analyze", stock=A)
    ├──→ Send("s3_analyze", stock=B)
    ├──→ Send("s3_analyze", stock=C)
    │       并行执行（LangGraph Send）
    │       每个 s3_analyze：
    │         1. 读取 S1/S2 摘要
    │         2. 调用 LLM（带 search_web 工具）
    │         3. 返回分析结果
    │
    ▼
s3_merge 节点：收集 3 个结果
    │
    ▼
整合为 stock.json，写入 state.products["S3"]
```

### 6.3 异常数据流：gate 失败 → 重试 → 人工介入

```
S1 节点生成产物
    │
    ▼
gate 节点检查 → FAIL
    │
    ▼
retry_count = 1
    │
    ▼
回到 S1 节点（保留上游已通过产物，只重做当前 Stage）
    │
    ▼
S1 重新生成 → gate 检查 → FAIL
    │
    ▼
retry_count = 2
    │
    ▼
S1 重新生成 → gate 检查 → FAIL
    │
    ▼
retry_count = 3（达到上限）
    │
    ▼
路由到 user_interrupt 节点
    │
    ▼
interrupt() 暂停图执行
    │
    ▼
状态持久化到 SQLite
    │
    ▼
HTTP API 返回 "waiting_for_intervention"
    │
    ▼
用户查看产物，决定：
    ├──→ 修改产物后 POST /intervention → continue
    │       └──→ 图恢复，gate 标记为 USER_OVERRIDE，继续 S2
    └──→ POST /intervention → abort
            └──→ 图终止，状态标记为 ABORTED
```

---

## 七、异常处理设计

### 7.1 异常分类与处理策略

| 异常类型 | 示例 | 处理策略 | 恢复方式 |
|---------|------|---------|---------|
| **业务异常** | gate FAIL | 自动重试（max=3）→ 人工介入 | 用户决策后恢复 |
| **LLM 异常** | API 超时、Rate Limit | 指数退避重试（1s → 2s → 4s）→ 降级到备用模型 | 自动恢复 |
| **工具异常** | SearchWeb 返回空 | 换 query 重试 2 次 → 标注"数据缺失" | 自动降级 |
| **网络异常** | Playwright 页面加载失败 | 重试 1 次 → 降级为 L2 | 自动降级 |
| **系统异常** | 磁盘满、内存不足 | 记录日志 → 优雅终止 → 报警 | 人工处理 |

### 7.2 降级策略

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

**设计原则**：降级不是失败，而是**明确标注可信度下降**后继续前行。金融分析宁可慢一点，也不能用错误数据硬撑。

### 7.3 熔断机制

| 场景 | 阈值 | 动作 |
|------|------|------|
| 同一 Stage 连续失败 | 3 次 | 触发 user_interrupt |
| LLM API 连续超时 | 5 次 | 切换备用模型 |
| SearchWeb 连续空返回 | 3 次 | 暂停搜索，标注"数据缺失" |
| 单次流水线 Token 消耗 | 超过预算 150% | 触发预警，记录到 RALPH |

---

## 八、可扩展性设计

### 8.1 新增 Stage

```python
# 新增 S9 行业对比 Stage，只需：

# 1. 实现节点函数
def s9_industry_compare(state: StockAIState) -> dict:
    ...

# 2. 注册到图
workflow.add_node("s9", s9_industry_compare)

# 3. 添加边（在 S8 之前）
workflow.add_edge("s7", "s9")
workflow.add_edge("s9", "gate")

# 4. 更新路由表（gate 后路由到 S8）
# 无需修改其他节点
```

**扩展原则**：新增节点不影响已有节点，通过图的边关系自然接入。

### 8.2 新增数据源

```python
# 新增"雪球"数据源，只需：

@tool
def search_xueqiu(query: str) -> str:
    """雪球网搜索工具"""
    return xueqiu_client.search(query)

# 在 LLM 节点的 bind_tools 中添加
llm_with_tools = llm_client.bind_tools([
    search_web,      # 原有
    search_xueqiu,   # 新增
    browser_snapshot
])
```

**扩展原则**：工具即插即用，LLM 自行决定调用哪个工具。

### 8.3 新增评测维度

```python
# 新增"合规性"评测维度，只需：

# 1. 实现评测器
class ComplianceEvaluator:
    def evaluate(self, products: dict) -> float:
        ...

# 2. 注册到 Evaluator
evaluator.register_dimension("compliance", ComplianceEvaluator(), weight=0.15)

# 3. 调整权重（总和 = 1.0）
```

---

## 九、安全性设计

### 9.1 Agent 安全边界

| 边界 | 规则 | 实现 |
|------|------|------|
| **只读原则** | Agent 不执行交易、不修改账户 | 工具列表中无交易相关工具 |
| **最小权限** | 每个工具只有必要权限 | search_web 只读，不写数据 |
| **审计追踪** | 每次工具调用记录到日志 | search_logger + gate_results |
| **人工介入** | 高风险决策必须人工确认 | user_interrupt 节点强制暂停 |

### 9.2 Prompt 安全

| 威胁 | 防护策略 |
|------|---------|
| Prompt 注入 | 用户输入经过 sanitize，不直接进入 system prompt |
| 工具误用 | 工具描述明确限制用途，LLM 无法"发明"新工具 |
| 信息泄露 | API Key 存储在 .env，不进入代码或日志 |

### 9.3 OWASP LLM Top 10 对应

| 风险编号 | 风险描述 | 本方案防护措施 |
|---------|---------|--------------|
| LLM01 | Prompt Injection | system prompt 与 user input 分离，sanitize 处理 |
| LLM02 | Insecure Output Handling | Pydantic Schema 强制校验输出格式 |
| LLM06 | Excessive Agency | 工具白名单 + 人工介入 + 只读原则 |
| LLM07 | System Prompt Leakage | prompt 存储在服务端文件，不暴露给客户端 |

---

## 十、LangGraph 状态定义

```python
from typing import TypedDict, Annotated, List, Dict, Any
from operator import add

class GateResult(TypedDict):
    """单阶段门控结果"""
    status: str           # "PASS" / "FAIL" / "WARN"
    stage: str
    tier: str
    errors: List[str]
    warnings: List[str]
    checked_at: str

class VerifyRecord(TypedDict):
    """单字段三级验证记录"""
    field: str
    l1_value: Any
    l2_value: Any
    l3_value: Any
    verify_level: str     # "L1" / "L2" / "L3"
    l2_sources: List[str]
    l3_url: str

class StockAIState(TypedDict):
    """
    LangGraph 全局状态。
    每次节点执行后更新，checkpointer 自动持久化。
    """
    # 基础信息
    date: str
    session_id: str

    # 流水线进度
    current_stage: str    # "S1" / "S2" / ... / "done"
    current_tier: str     # 当前 Stage 内 Tier/Step

    # 产物（v4.1 的 data/products/{DATE}/ 映射到内存）
    products: Dict[str, Any]
    # { "S1": {...}, "S2": {...}, "S3": {...}, ... }

    # 门控结果（累积）
    gate_results: Annotated[List[GateResult], add]

    # 重试计数（按 stage_tier）
    retry_counts: Dict[str, int]

    # 三级验证状态
    verify_records: Annotated[List[VerifyRecord], add]

    # 用户介入队列
    pending_interventions: List[Dict[str, Any]]

    # 配置（模型选择、温度等）
    config: Dict[str, Any]
```

**关键设计**：
- `products` 字段在图中流转，同时在每个 Stage 完成后写入文件系统（与 v4.1 产物路径兼容）
- `gate_results` 使用 `Annotated[..., add]` 累加，保留完整审计历史
- `retry_counts` 由图节点硬编码维护，AI 无法篡改

---

## 十一、主图架构

### 3.1 图结构

```
[init] ──→ [s1] ──→ [gate] ──→(PASS)──→ [s2] ──→ [gate] ──→(PASS)──→ [s3]
              ↑                    │                  │
              └────(FAIL,retry<3)──┘                  └────(FAIL,retry<3)──┘
                                   │
                                   └──(FAIL,retry>=3)──→ [user_interrupt]

[s3] ──→ [gate] ──→(PASS)──→ [s4] ──→ [gate] ──→(PASS)──→ [s5]
  ↑       │                   │                  │
  └───────┘                   └────(FAIL,retry<3)──┘
                                │
                                └──(FAIL,retry>=3)──→ [user_interrupt]

[s5] ──→ [gate] ──→(PASS)──→ [s6] ──→ [gate] ──→(PASS)──→ [s7]
  ↑       │                                │
  └───────┘                                └──(FAIL,retry>=3)──→ [user_interrupt]

[s7] ──→ [gate] ──→(PASS)──→ [s8] ──→ [end]
  ↑       │
  └───────┘

[user_interrupt] ──→(user_continue)──→ [next_stage]
               └──→(user_abort)──────→ [end]
```

### 3.2 节点清单（14 个）

| 节点 | 类型 | 职责 | 对应 v4.1 |
|------|------|------|----------|
| `init` | Python | 初始化状态、加载配置、检查断点 | Orchestrator 启动自检 |
| `s1` | LLM | 加载 macro-analyst prompt，生成 S1 报告 | S1 macro_analyst |
| `s2` | LLM | 加载 sector-scout prompt，生成 S2 报告 | S2 sector_scout |
| `s3` | 子图 | 个股筛选（内部并行分析多只股票） | S3 stock_picker + 子Agent |
| `s4` | Python | 纯 Python 计算引擎，复现利润预测和目标价 | S4 calc_verifier |
| `s5` | 子图 | 风险审核（内部分组并行） | S5 stock_reviewer + 子Agent |
| `s6` | 子图 | Fresh Context 反向审计（独立上下文） | S6 fresh_context_auditor |
| `s7` | LLM | 回测验证（T+1 触发） | S7 backtest_feedback |
| `s8` | Python | 整合全部产物生成最终报告 | S8 report_generator |
| `gate` | Python | **通用门控节点**：检查当前 stage 产物，决定路由 | template_gate.py |
| `user_interrupt` | Python | 暂停执行，等待用户决策 | 用户介入点 |
| `end` | Python | 清理状态、生成执行摘要 | 流水线结束 |

### 3.3 条件边路由函数

```python
def route_after_gate(state: StockAIState) -> str:
    """
    门控后的统一路由逻辑。
    所有 stage 后的 gate 节点共用此函数。
    """
    stage = state["current_stage"]
    # 取最后一条门控结果
    last_gate = state["gate_results"][-1]

    if last_gate["status"] == "PASS":
        return "continue"

    # FAIL 或 WARN（WARN 视为需重试）
    retry_key = f"{stage}_{state.get('current_tier', 'default')}"
    retry_count = state["retry_counts"].get(retry_key, 0)

    if retry_count < 3:
        return "retry"
    else:
        return "interrupt"


def route_after_interrupt(state: StockAIState) -> str:
    """用户介入后的路由"""
    intervention = state["pending_interventions"][-1]
    if intervention["decision"] == "continue":
        return "continue"
    return "abort"
```

### 3.4 图构建代码（示意）

```python
from langgraph.graph import StateGraph, END

workflow = StateGraph(StockAIState)

# 注册节点
workflow.add_node("init", init_node)
workflow.add_node("s1", s1_node)
workflow.add_node("s2", s2_node)
workflow.add_node("s3", s3_subgraph)
workflow.add_node("s4", s4_node)
workflow.add_node("s5", s5_subgraph)
workflow.add_node("s6", s6_subgraph)
workflow.add_node("s7", s7_node)
workflow.add_node("s8", s8_node)
workflow.add_node("gate", gate_node)
workflow.add_node("user_interrupt", user_interrupt_node)

# 入口
workflow.set_entry_point("init")

# 固定边
workflow.add_edge("init", "s1")

# Stage → gate（所有 stage 统一）
for stage in ["s1", "s2", "s3", "s4", "s5", "s6", "s7"]:
    workflow.add_edge(stage, "gate")

# gate 条件分支
workflow.add_conditional_edges(
    "gate",
    route_after_gate,
    {
        "continue": "next_stage",   # 动态路由，见下文
        "retry": "current_stage",   # 动态路由回当前 stage
        "interrupt": "user_interrupt"
    }
)

# user_interrupt 条件分支
workflow.add_conditional_edges(
    "user_interrupt",
    route_after_interrupt,
    {
        "continue": "next_stage",
        "abort": END
    }
)

# 最后 gate → s8 → end
workflow.add_edge("gate", "s8")
workflow.add_edge("s8", END)

# 编译（启用检查点）
app = workflow.compile(checkpointer=MemorySaver())
```

**注**：`"next_stage"` 和 `"current_stage"` 是伪代码，实际实现中需要一个小型路由表映射 stage 到节点名。LangGraph 的 Command API（2025-2026 新增）允许节点返回 `Command(goto=...)` 实现动态路由。

---

## 十二、子图设计

### 4.1 S3 子图：个股筛选（并行分析）

```
输入: state["products"]["S2"] 的候选池 + S1/S2 摘要
    │
    ▼
[s3_split] ──→ Send("s3_analyze", stock_1)
           ──→ Send("s3_analyze", stock_2)
           ──→ Send("s3_analyze", stock_3)
           ...（每批 3 只）
    │
    ▼
[s3_merge] ←── 收集所有 s3_analyze 结果
    │
    ▼
输出: state["products"]["S3"]
```

**节点职责**：
- `s3_split`: 从 S2 产物中提取候选股票列表，拆分为批次
- `s3_analyze`: 对单只股票调用 LLM（加载 stock-picker prompt），返回分析结果
- `s3_merge`: 合并所有并行结果，生成统一 stock.json，写入文件

**关键设计**：
- 每个 `s3_analyze` 是独立的 LLM 调用，上下文隔离（等效于 v4.1 的子 Agent）
- 不创建真正的子进程，而是 LangGraph 的 `Send` 并行调度

### 4.2 S5 子图：风险审核（分组并行）

```
输入: S3/S4 产物 + S1/S2 摘要
    │
    ▼
[s5_split] ──→ Send("s5_group_a", modules_1_4)
           ──→ Send("s5_group_b", modules_5_8)
    │
    ▼
[s5_merge] ←── 收集两组结果
    │
    ▼
输出: state["products"]["S5"]
```

- `s5_group_a`: 审核 Module 1-4
- `s5_group_b`: 审核 Module 5-8
- `s5_merge`: 合并为 review.json

### 4.3 S6 子图：Fresh Context 审计（独立上下文）

```
输入: kit（原始事实 + S5 结论，无推理过程）
    │
    ▼
[s6_audit] ──→ 独立 LLM 调用（新 message list，无历史上下文）
    │           加载 fresh-context-auditor prompt
    │
    ▼
输出: state["products"]["S6"]
```

- `s6_audit` 是单节点子图
- **上下文隔离**：调用 LLM 时传入全新的 `messages` 列表，不携带父图的对话历史（等效于 v4.1 的物理隔离）

---

## 十三、节点详细设计

### 5.1 通用 LLM 节点模式

所有 AI 分析节点（s1, s2, s3_analyze, s5_group_a, s5_group_b, s6_audit, s7）遵循统一模式：

```python
from langchain_core.messages import SystemMessage, HumanMessage

def llm_analysis_node(state: StockAIState, prompt_file: str, output_key: str) -> dict:
    """
    通用 LLM 分析节点模板。

    1. 读取 prompt 文件
    2. 从 state 提取上游摘要/数据
    3. 调用 LLM API
    4. 解析输出，提取结构化数据
    5. 写入文件系统（兼容 v4.1 路径）
    6. 更新 state.products
    7. 返回 state 更新
    """
    # 1. 读取 prompt
    with open(prompt_file, 'r', encoding='utf-8') as f:
        system_prompt = f.read()

    # 2. 构建上下文（从 state 提取上游数据）
    context = build_context(state, output_key)

    # 3. 调用 LLM
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=context)
    ]
    response = llm_client.invoke(messages)

    # 4. 写入文件（兼容 v4.1 产物路径）
    product_path = f"data/products/{state['date']}/{output_key}.json"
    save_product(response.content, product_path)

    # 5. 更新 state
    return {
        "products": {output_key: parse_product(response.content)},
        "current_stage": output_key
    }
```

### 5.2 gate 节点（核心变化）

```python
def gate_node(state: StockAIState) -> dict:
    """
    通用门控节点。
    与 v4.1 的 template_gate.py 共用检查规则，但由图强制执行。
    """
    stage = state["current_stage"]
    tier = state.get("current_tier", "default")
    product = state["products"].get(stage)

    if not product:
        return {
            "gate_results": [{
                "status": "FAIL",
                "stage": stage,
                "tier": tier,
                "errors": [f"产物 {stage} 不存在"]
            }]
        }

    # 调用与 v4.1 相同的检查逻辑
    result = template_gate.check(product, tier, stage)

    # 更新重试计数
    retry_key = f"{stage}_{tier}"
    retry_count = state["retry_counts"].get(retry_key, 0)

    return {
        "gate_results": [result],
        "retry_counts": {retry_key: retry_count + 1} if result["status"] != "PASS" else {}
    }
```

**关键变化**：
- v4.1：AI 生成后"主动"调用 template_gate，可能跳过
- v5.0：图结构**保证** gate 节点在每次 stage 后执行，AI 无法绕过

### 5.3 user_interrupt 节点

```python
from langgraph.types import interrupt

def user_interrupt_node(state: StockAIState) -> dict:
    """
    用户介入节点。
    使用 LangGraph 内置 interrupt API（2025-2026 新增）。
    """
    last_gate = state["gate_results"][-1]
    stage = state["current_stage"]

    # 暂停图执行，等待用户输入
    decision = interrupt({
        "type": "gate_fail_max_retry",
        "stage": stage,
        "gate_result": last_gate,
        "message": f"{stage} 门控连续 3 次失败。请决定：\n"
                   f"1. [continue] 忽略错误，继续下一阶段\n"
                   f"2. [abort] 终止流水线\n"
                   f"3. 手动修改产物后回复 [continue]"
    })

    return {
        "pending_interventions": [{
            "stage": stage,
            "decision": decision,
            "timestamp": datetime.now().isoformat()
        }]
    }
```

---

## 十四、FastAPI 服务层（新增）

### 6.1 为什么需要 FastAPI 层

v5.0 原设计是命令行脚本（`python run.py`），但作为**作品集**需要展示：
- **可运行**：面试官可以直接 `curl` 调用
- **可观测**：实时查看流水线状态和产物
- **可交互**：HTTP API 触发、人工干预、获取评测报告
- **工程化**：异步任务、后台执行、健康检查

### 6.2 API 端点设计

```
POST   /api/v1/pipeline              # 触发新流水线
GET    /api/v1/pipeline/{id}         # 查询流水线状态
GET    /api/v1/pipeline/{id}/graph   # 获取图执行可视化（Mermaid）
GET    /api/v1/pipeline/{id}/products # 获取产物列表
GET    /api/v1/pipeline/{id}/product/{stage}  # 获取指定阶段产物
POST   /api/v1/pipeline/{id}/intervention     # 人工干预（gate 失败后）
GET    /api/v1/pipeline/{id}/eval     # 获取 Eval 评测报告
POST   /api/v1/eval/run              # 手动触发 Eval 评测
GET    /api/v1/eval/benchmark        # 获取历史评测基准
GET    /api/v1/health                # 健康检查
GET    /api/v1/metrics               # Prometheus 指标（预留）
```

### 6.3 异步执行模型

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
LangGraph app.ainvoke(state, config) 异步执行
    │
    ▼
执行过程中状态写入 SQLite（checkpointer）
    │
    ▼
客户端轮询 GET /api/v1/pipeline/{id} 获取进度
    │
    ▼
执行完成 → 产物写入 data/products/{DATE}/
         → Eval 自动触发
         → 评测报告生成
```

**关键设计**：
- 流水线执行是**异步后台任务**，API 立即返回 `pipeline_id`
- 客户端通过轮询或 WebSocket（预留）获取进度
- 支持同时运行多个流水线（不同日期或不同配置）

### 6.4 核心代码结构

```python
# api/main.py
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import JSONResponse
from orchestrator.graph import compiled_app
from eval.evaluator import run_eval
import uuid

app = FastAPI(title="StockAI Agent Pipeline", version="1.0.0")

# 内存中的任务状态（生产环境用 Redis）
job_store: dict[str, dict] = {}

@app.post("/api/v1/pipeline")
async def create_pipeline(request: PipelineRequest):
    pipeline_id = str(uuid.uuid4())
    job_store[pipeline_id] = {"status": "queued", "progress": 0}

    # 后台启动 LangGraph
    asyncio.create_task(
        run_pipeline(pipeline_id, request.date, request.config)
    )

    return {"pipeline_id": pipeline_id, "status": "queued"}

@app.get("/api/v1/pipeline/{pipeline_id}")
async def get_pipeline_status(pipeline_id: str):
    # 从 checkpointer 读取最新状态
    state = await load_state_from_checkpoint(pipeline_id)
    return {
        "pipeline_id": pipeline_id,
        "current_stage": state.get("current_stage"),
        "gate_results": state.get("gate_results", []),
        "retry_counts": state.get("retry_counts", {}),
        "completed": state.get("current_stage") == "done"
    }

@app.post("/api/v1/pipeline/{pipeline_id}/intervention")
async def submit_intervention(pipeline_id: str, decision: InterventionRequest):
    # 将人工决策写入状态，恢复图执行
    await resume_pipeline(pipeline_id, decision.decision)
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
    return {"status": "ok", "version": "1.0.0"}
```

### 6.5 PipelineRequest Schema

```python
from pydantic import BaseModel
from typing import Optional

class PipelineRequest(BaseModel):
    """触发流水线的请求体"""
    date: str                           # 分析日期，如 "2026-05-26"
    config: Optional[PipelineConfig]    # 可选配置覆盖
    skip_stages: list[str] = []         # 可跳过某些 Stage（调试）
    yolo_mode: bool = False             # 自动批准 user_interrupt

class PipelineConfig(BaseModel):
    """流水线运行配置"""
    model: str = "kimi-k2-5"            # LLM 模型
    temperature: float = 0.3
    max_search_per_stage: int = 20      # 每 Stage 搜索上限
    enable_l3: bool = True              # 是否启用 L3 Playwright
    gate_strictness: str = "normal"     # normal / strict / lenient
```

---

## 十五、Eval 评测体系（新增）

### 7.1 为什么需要 Eval

2026 年 JD 将 **Eval Design** 列为"生产经验最强信号"。StockAI 的 Eval 体系回答三个问题：
1. **格式合规性**：AI 输出是否符合 Q1-Q5 模板要求？
2. **数据质量**：关键字段完整率、L1/L2/L3 覆盖率是多少？
3. **逻辑一致性**：前后 Stage 结论是否矛盾？

### 7.2 评测维度与指标

| 维度 | 指标 | 评测方式 | 权重 |
|------|------|---------|------|
| **格式合规** | Tier 完成率、强制章节覆盖率 | 规则自动检查 | 30% |
| **数据完整** | 必填字段缺失率、数据类型正确率 | Schema 校验 | 25% |
| **验证覆盖** | L1→L2→L3 升级率、交叉验证通过率 | 规则检查 | 20% |
| **逻辑一致** | 跨 Stage 结论矛盾数、数值一致性 | LLM-as-Judge | 15% |
| **表达质量** | 报告可读性、专业术语准确度 | LLM-as-Judge | 10% |

**总分计算公式**：
```
总分 = 格式合规×0.30 + 数据完整×0.25 + 验证覆盖×0.20
     + 逻辑一致×0.15 + 表达质量×0.10
```

### 7.3 黄金数据集（Golden Dataset）

```python
# eval/golden_dataset.py

GOLDEN_DATASET = [
    {
        "date": "2026-05-20",
        "description": "标准牛市行情",
        "expected_outputs": {
            "S1": {"position_coefficient": (0.6, 0.9), "macro_score": (55, 80)},
            "S3": {"candidate_count": (3, 5), "avg_pe": (10, 40)},
        },
        "expected_gate_pass_rate": 0.85,
    },
    {
        "date": "2026-05-21",
        "description": "震荡市+板块分化",
        "expected_outputs": {
            "S1": {"position_coefficient": (0.3, 0.6)},
            "S2": {"sector_count": (3, 6)},
        },
    },
    # ... 更多基准案例
]
```

**设计原则**：
- 黄金数据集是**历史已验证**的分析报告（人工审核通过）
- 新流水线的输出与黄金数据集对比，差异过大则标记异常
- 数据集随时间积累，形成组织级评测基准

### 7.4 自动评测流水线

```python
# eval/evaluator.py

class StockAIEvaluator:
    """
    Eval 评测器：在流水线完成后自动运行。
    """

    def evaluate(self, pipeline_id: str, products: dict) -> EvalReport:
        report = EvalReport(pipeline_id=pipeline_id)

        # 1. 格式合规评测（规则自动）
        report.format_score = self._check_format(products)

        # 2. 数据完整评测（Schema 校验）
        report.completeness_score = self._check_completeness(products)

        # 3. 验证覆盖评测（规则自动）
        report.verify_score = self._check_verify_coverage(products)

        # 4. 逻辑一致评测（LLM-as-Judge）
        report.consistency_score = self._check_consistency_llm(products)

        # 5. 表达质量评测（LLM-as-Judge）
        report.quality_score = self._check_quality_llm(products)

        # 6. 与黄金数据集对比
        report.benchmark_diff = self._compare_golden(products)

        # 7. 计算总分
        report.total_score = (
            report.format_score * 0.30 +
            report.completeness_score * 0.25 +
            report.verify_score * 0.20 +
            report.consistency_score * 0.15 +
            report.quality_score * 0.10
        )

        return report

    def _check_consistency_llm(self, products: dict) -> float:
        """
        LLM-as-Judge：检查跨 Stage 逻辑一致性。
        例如：S1 建议"减仓"，但 S3 却选了 8 只高β股票 → 矛盾。
        """
        prompt = f"""
        请检查以下分析报告的逻辑一致性：

        S1 宏观结论：{products['S1']['core_conclusion']}
        S2 板块方向：{products['S2']['sector_direction']}
        S3 个股选择：{products['S3']['selected_stocks']}

        请回答：
        1. S1 的仓位建议与 S3 的选股数量/风格是否一致？
        2. S2 推荐的板块与 S3 选股是否匹配？
        3. 是否存在明显矛盾的推理？

        返回 JSON：{{"score": 0-100, "issues": ["问题描述"]}}
        """
        response = llm_client.invoke(prompt)
        return parse_score(response)
```

### 7.5 Eval 报告格式

```json
{
  "pipeline_id": "uuid-xxxx",
  "evaluated_at": "2026-05-26T14:30:00",
  "total_score": 82.5,
  "dimensions": {
    "format": {"score": 90, "weight": 0.30, "details": "9/10 Tier 完成"},
    "completeness": {"score": 85, "weight": 0.25, "details": "必填字段缺失 2 处"},
    "verify_coverage": {"score": 75, "weight": 0.20, "details": "L3 覆盖率 60%"},
    "consistency": {"score": 80, "weight": 0.15, "details": "发现 1 处轻微矛盾"},
    "quality": {"score": 88, "weight": 0.10, "details": "表达清晰"}
  },
  "benchmark_comparison": {
    "vs_golden_avg": "+5.2",
    "historical_rank": "前 30%"
  },
  "improvement_suggestions": [
    "S3 中 600519 的 PE 数据缺少 L3 核实",
    "S5 Module 3 的风险描述过于笼统",
    "建议增加 S6 颠覆性错误的具体案例"
  ]
}
```

---

## 十六、部署与可观测性（新增）

### 8.1 Docker 部署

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

```yaml
# deploy/docker-compose.yml
version: '3.8'
services:
  stockai:
    build: .
    ports:
      - "8000:8000"
    environment:
      - KIMI_API_KEY=${KIMI_API_KEY}
      - MODEL=kimi-k2-5
    volumes:
      - ./data:/app/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

### 8.2 可观测性设计

| 层面 | 实现 | 展示内容 |
|------|------|---------|
| **日志** | loguru 结构化日志 | 每个 Stage 执行时间、Token 消耗、工具调用次数 |
| **指标** | Prometheus 格式 | 流水线成功率、平均耗时、Stage 重试率、Gate PASS 率 |
| **追踪** | LangGraph 内置 checkpoint | 完整状态历史、可回放执行路径 |
| **健康** | /health + /ready | 服务状态、LLM API 可达性、磁盘空间 |

**关键指标**：

```python
# api/metrics.py
from prometheus_client import Counter, Histogram, Gauge

PIPELINE_TOTAL = Counter('stockai_pipeline_total', 'Total pipelines')
PIPELINE_SUCCESS = Counter('stockai_pipeline_success', 'Successful pipelines')
STAGE_DURATION = Histogram('stockai_stage_duration_seconds', 'Stage duration', ['stage'])
GATE_PASS_RATE = Gauge('stockai_gate_pass_rate', 'Gate pass rate', ['stage'])
TOKEN_USAGE = Counter('stockai_token_usage', 'Token usage', ['stage', 'model'])
```

---

## 十七、L1/L2/L3 三级验证在图中的流转

v4.1 的三级验证体系在 LangGraph 中通过状态字段自然表达：

```
S1/S2/S3 分析节点生成内容
    │
    ├── 分析中的每个数据字段自动记录到 state["verify_records"]
    │   - l1_value: AI 推理值
    │   - verify_level: "L1"
    │
    ▼
gate 节点检查（含 L1 合理性校验，如 PE 范围）
    │
    ▼
S3 入选标的核心数据触发 L2
    │
    ├── SearchWeb 节点（或 LLM 节点内调用 search 工具）
    │   - l2_value: 搜索结果
    │   - verify_level: "L2"
    │
    ▼
差异>阈值 或 关键决策数据触发 L3
    │
    ├── Playwright 节点（Python 调用 playwright）
    │   - l3_value: 页面提取数据
    │   - verify_level: "L3"
    │
    ▼
数据进入产物，标注最终 verify_level
```

**关键设计**：
- L1 标注在 LLM 节点内完成（AI 生成时自动标注 `[L1-未验证]`）
- L2 升级在 gate 节点或专用 verify 节点中完成
- L3 触发由 gate 节点判断（满足 v4.1 的 13.6.1 条件时触发）
- 所有验证记录自动累积到 `state["verify_records"]`，最终写入产物

---

## 十八、与 v4.1 的变更对照

### 7.1 架构层面

| 变更项 | v4.1 | v5.0 | 原因 |
|--------|------|------|------|
| Orchestrator | AI 角色（system prompt） | Python StateGraph | 确定性控制 |
| 执行环境 | Kimi CLI 交互对话 | Python 进程 + API | 门控可强制执行 |
| 门控触发 | AI "主动"调用 | 图节点强制执行 | 消除 AI 跳步风险 |
| 重试控制 | AI 自主决定 | 条件边硬编码（max=3） | 防止无限重试 |
| 状态管理 | RALPH.json + AI 维护 | LangGraph checkpointer | 自动持久化，AI 不可伪造 |
| 用户介入 | 文本提示等待 | `interrupt()` API | 标准化人机交互 |
| LLM 调用 | CLI 内置 | `llm_client.invoke()` | 脱离 CLI 绑定 |
| 子 Agent | Agent 工具启动独立实例 | 子图 + 独立 LLM 调用 | 等效隔离，更轻量 |

### 7.2 目录结构变更

```
StockAI/
├── prompts/                           # 原 .kimi/prompts/，去 Kimi 绑定
│   ├── daily-commander.md             # （保留，供参考）
│   ├── macro-analyst.md
│   ├── sector-scout.md
│   ├── stock-picker.md
│   ├── calc-verifier.md
│   ├── stock-reviewer.md
│   ├── fresh-context-auditor.md
│   ├── backtest-feedback.md
│   └── sub-agent/
│       ├── stock-batch-analyst.md
│       ├── module-group-a.md
│       ├── module-group-b.md
│       └── fresh-context-kit.md
│
├── api/                               # 【新增】FastAPI 服务层
│   ├── __init__.py
│   ├── main.py                        # FastAPI 应用入口
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── pipeline.py                # 流水线 API（触发/查询/干预）
│   │   ├── eval.py                    # Eval 评测 API
│   │   └── system.py                  # 健康检查/指标/配置
│   ├── schemas.py                     # Pydantic 请求/响应模型
│   ├── metrics.py                     # Prometheus 指标定义
│   └── dependencies.py                # 依赖注入（DB、LLM Client）
│
├── orchestrator/                      # LangGraph 主程序
│   ├── __init__.py
│   ├── graph.py                       # StateGraph 定义与编译
│   ├── state.py                       # StockAIState TypedDict
│   ├── nodes/                         # 节点实现
│   │   ├── __init__.py
│   │   ├── init.py
│   │   ├── s1_macro.py
│   │   ├── s2_sector.py
│   │   ├── s3_stock.py
│   │   ├── s4_calc.py
│   │   ├── s5_review.py
│   │   ├── s6_fresh.py
│   │   ├── s7_backtest.py
│   │   ├── s8_report.py
│   │   ├── gate.py
│   │   └── user_interrupt.py
│   ├── subgraphs/
│   │   ├── __init__.py
│   │   ├── s3_stock_subgraph.py
│   │   ├── s5_review_subgraph.py
│   │   └── s6_fresh_subgraph.py
│   └── routing.py
│
├── eval/                              # 【新增】Eval 评测体系
│   ├── __init__.py
│   ├── evaluator.py                   # 主评测器
│   ├── dimensions/                    # 各维度评测器
│   │   ├── format.py                  # 格式合规
│   │   ├── completeness.py            # 数据完整
│   │   ├── verify_coverage.py         # 验证覆盖
│   │   ├── consistency.py             # 逻辑一致（LLM-as-Judge）
│   │   └── quality.py                 # 表达质量（LLM-as-Judge）
│   ├── golden_dataset.py              # 黄金数据集
│   ├── report.py                      # 报告生成
│   └── benchmark.py                   # 历史基准统计
│
├── agent_runtime/                     # 运行时核心（保留）
│   ├── schemas/
│   ├── data_layer/
│   ├── ralph/
│   └── checkpoint.py
│
├── tools/                             # 工具脚本（保留）
│   ├── template_gate.py
│   ├── extract_outputs.py
│   ├── incremental_pipeline.py
│   ├── auto_scheduler.py
│   └── discipline_checker.py
│
├── 审计/                              # （保留）
│
├── deploy/                            # 【新增】部署配置
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── prometheus.yml                 # 监控配置（预留）
│
├── tests/                             # 【新增】测试用例
│   ├── __init__.py
│   ├── test_api.py                    # API 集成测试
│   ├── test_graph.py                  # LangGraph 单元测试
│   ├── test_eval.py                   # Eval 评测测试
│   └── conftest.py                    # pytest 配置
│
├── llm_client.py                      # LLM API 调用封装
├── run.py                             # CLI 入口（保留，用于调试）
├── .env.example                       # 环境变量模板
├── requirements.txt
│
└── data/
    ├── products/
    ├── ralph/
    ├── checkpoint/
    ├── feedback/
    ├── cache/
    ├── backtest/
    └── eval/                          # 【新增】Eval 报告存储
        ├── reports/
        └── benchmarks/
```

### 7.3 删除的目录/文件

- `.kimi/` → 改为 `prompts/`（prompt 内容不变，去 Kimi CLI 绑定）
- `agent_runtime/checkpoint.py` → 功能由 LangGraph `checkpointer` 替代，但保留 RALPH 格式兼容层
- `agent_runtime/ralph/state_manager.py` → 简化，RALPH 数据从 LangGraph state 导出

---

## 十九、技术栈

| 层级 | 技术 | 版本 | 说明 |
|------|------|------|------|
| 层级 | 技术 | 版本 | 说明 |
|------|------|------|------|
| 语言 | Python | 3.10+ | |
| **API 框架** | **FastAPI** | ^0.110 | REST API + 自动文档 |
| **ASGI 服务器** | **Uvicorn** | ^0.27 | 异步 HTTP 服务 |
| 工作流 | langgraph | ^0.3 | StateGraph + checkpointer |
| 消息类型 | langchain-core | ^0.3 | Message 类型定义 |
| LLM 调用 | openai SDK / Kimi SDK | 最新 | 通过 API 调用 |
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

### 9.1 LLM Client 设计

```python
# llm_client.py

from openai import OpenAI
import os

class LLMClient:
    """
    兼容 Kimi API（OpenAI 兼容格式）。
    支持模型切换、温度设置、重试机制。
    """
    def __init__(self):
        self.client = OpenAI(
            api_key=os.getenv("KIMI_API_KEY"),
            base_url="https://api.moonshot.cn/v1"
        )
        self.model = os.getenv("MODEL", "kimi-k2-5")
        self.temperature = float(os.getenv("TEMPERATURE", "0.3"))

    def invoke(self, messages, tools=None):
        return self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            tools=tools
        )
```

### 9.2 与 v4.1 产物的兼容性

v5.0 的产物文件格式（JSON Schema、目录结构）与 v4.1 **完全一致**。这意味着：
- v4.1 生成的产物可以被 v5.0 读取继续执行
- v5.0 生成的产物可以被 v4.1 的人工流程读取
- `data/products/{DATE}/` 和 `reports/{DATE}/` 路径不变

### 9.3 断点恢复

LangGraph 的 `checkpointer` 自动在每个节点后保存状态。恢复执行：

```python
# 从上次 checkpoint 恢复
config = {"configurable": {"thread_id": "session_20260524"}}
app.invoke(None, config=config)  # 自动从断点继续
```

### 9.4 运行方式

**方式一：FastAPI 服务（推荐，展示工程化能力）**

```bash
# 启动服务
uvicorn api.main:app --reload

# 访问自动文档
open http://localhost:8000/docs

# 触发流水线
curl -X POST http://localhost:8000/api/v1/pipeline \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-05-26", "yolo_mode": false}'

# 查询状态
curl http://localhost:8000/api/v1/pipeline/{pipeline_id}

# 获取 Eval 报告
curl http://localhost:8000/api/v1/pipeline/{pipeline_id}/eval
```

**方式二：命令行（调试用）**

```bash
# 完整流水线
python run.py --date 2026-05-26

# 从断点恢复
python run.py --date 2026-05-26 --resume

# 单 Stage 调试
python run.py --date 2026-05-26 --start S3

# YOLO 模式
python run.py --date 2026-05-26 --yolo
```

**方式三：Docker 部署**

```bash
docker-compose up -d
# 服务运行在 http://localhost:8000
```

---

## 二十一、LangChain 组件增强（可选引入）

以下 LangChain 复杂组件在特定场景下有价值，保持按需引入、不强制全用的原则。

### 9.5 Tool Binding（bind_tools）——让 AI 节点自主调用工具

**适用场景**：S3 深度分析、S5 风险审核等需要 AI 自主决定"什么时候搜索、什么时候核实"的节点。

**设计**：

```python
from langchain_core.tools import tool
from langchain_core.messages import ToolMessage

@tool
def search_web(query: str) -> str:
    """SearchWeb 工具：搜索实时金融数据"""
    # 调用搜索 API 或缓存
    return search_cache.get_or_search(query)

@tool
def browser_snapshot(url: str) -> str:
    """Playwright 工具：访问页面获取数据"""
    # 调用 Playwright
    return playwright_client.snapshot(url)

# S3 分析节点绑定工具
def s3_analyze(state: S3SubState) -> dict:
    llm_with_tools = llm_client.bind_tools([search_web, browser_snapshot])

    messages = build_messages(state, "prompts/stock-picker.md")
    response = llm_with_tools.invoke(messages)

    # LangChain 自动处理 tool calls：
    # 1. LLM 决定调用 search_web("贵州茅台 PE 东方财富")
    # 2. 工具执行，结果以 ToolMessage 返回
    # 3. LLM 继续生成分析
    # 4. 最终输出分析文本

    return {"analysis": response.content}
```

**与 v4.1 的对应**：
- v4.1：AI 在对话中自行决定调用 SearchWeb / browser（依赖自觉性）
- v5.0 + Tool Binding：LLM 通过 `bind_tools` 在生成过程中自动调用工具，调用记录可被 LangGraph 追踪，AI 无法"假装调用"

**保持简洁的原则**：
- 只在需要 AI 自主决策的节点使用（S3、S5、S6）
- 纯执行节点（S4 计算、S8 报告、gate 门控）不使用

### 9.6 ChatPromptTemplate —— Prompt 管理

**适用场景**：所有 LLM 节点，统一管理 system prompt + 上下文变量 + few-shot 示例。

```python
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

s1_prompt = ChatPromptTemplate.from_messages([
    ("system", "{system_prompt}"),           # 从文件加载
    ("human", "{context}"),                   # 上游摘要
    MessagesPlaceholder(variable_name="history"),  # 可选：历史修正记录
])

# 渲染时填充变量
messages = s1_prompt.invoke({
    "system_prompt": load_prompt("prompts/macro-analyst.md"),
    "context": build_context(state),
    "history": load_feedback_history("S1")
})
```

**价值**：比手动字符串拼接更规范，变量缺失时自动报错。

### 9.7 PydanticOutputParser —— 结构化输出

**适用场景**：extract_outputs 的 LLM 兜底提取、S4 计算引擎的参数解析。

```python
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel

class StockAnalysis(BaseModel):
    code: str
    pe: float
    pb: float
    target_price: float
    risk_level: str
    verify_level: str  # L1/L2/L3

parser = PydanticOutputParser(pydantic_object=StockAnalysis)

# LLM 被强制输出 JSON 格式，自动解析为 Pydantic 对象
structured_output = llm.with_structured_output(StockAnalysis).invoke(messages)
```

**价值**：减少正则提取的脆弱性，类型安全，与 `agent_runtime/schemas/` 天然对接。

---

## 二十二、未解决的问题（实现时再定）

1. **L2 SearchWeb / L3 Playwright 的工具调用方式**：
   - 方案 A：LLM 节点内通过 `tools` 参数让 LLM 自行调用 search/browser（ReAct 模式）
   - 方案 B：Python 节点直接调用 search API / Playwright，结果传给 LLM
   - 实现时根据 Kimi API 的 tool calling 支持程度选择

2. **S3/S5 子图的并行度**：
   - LangGraph 默认并行所有 `Send`，但 LLM API 有速率限制
   - 实现时需要加 semaphore 控制并发数

3. **user_interrupt 的交互方式**：
   - 方案 A：命令行交互（`input()`）
   - 方案 B：写入文件后阻塞等待文件修改
   - 方案 C：Web UI（超出本版本范围）

---

## 二十三、总结

v5.0 的核心变化只有一句话：**把 v4.1 中依赖 AI 自觉性的控制流，改为 LangGraph 编译状态机强制执行**。

业务逻辑（S1-S8、Q1-Q5、L1/L2/L3）完全不变，prompt 模板完全不变，产物格式完全不变。变化的是：
- Orchestrator 从 AI 角色 → Python 程序
- 门控从 AI 主动 → Python 强制
- 重试从 AI 自主 → 图条件边硬编码
- 状态从 AI 维护 → checkpointer 自动持久化

这个重构解决了 v4.1 最核心的可执行性问题：**AI 不一定会执行**。

---

## 二十四、附录：如何向面试官展示 StockAI（作品集指南）

### 14.1 项目定位（30 秒介绍）

> "StockAI 是一个基于 LangGraph 的金融分析 Agent 流水线系统。它将传统的股票分析流程（宏观→板块→个股→审核→回测）建模为编译状态机，通过 8 个 Stage 的强制门控和三级数据验证，确保 AI 输出的可审计性和可靠性。系统提供 FastAPI 服务、自动 Eval 评测、Docker 部署，是一个完整的生产级 Agent 应用。"

### 14.2 技术亮点对照表（按招聘要求组织）

| 面试官可能问 | 你的回答要点 | 代码位置 |
|------------|------------|---------|
| "讲讲你的 LangGraph 设计" | S1-S8 StateGraph，14 个节点，3 个子图，条件边控制重试和人工介入 | `orchestrator/graph.py` |
| "如何保证 Agent 不跳步？" | gate 节点在图结构中强制执行，AI 无法绕过；retry 上限硬编码 | `orchestrator/nodes/gate.py` |
| "你的 Eval 体系怎么设计的？" | 5 个维度、规则+LLM-as-Judge 混合评测、黄金数据集对比、总分计算 | `eval/evaluator.py` |
| "怎么部署的？" | FastAPI + Docker Compose，健康检查，Prometheus 指标 | `deploy/` |
| "成本怎么控制？" | Token 统计、搜索次数预算、L3 按需触发、缓存优先 | `agent_runtime/data_layer/` |
| "失败怎么恢复？" | LangGraph checkpointer 自动持久化，支持断点恢复 | `orchestrator/graph.py` |
| "人机交互怎么设计？" | interrupt() API 暂停，HTTP API 提交决策，恢复执行 | `api/routers/pipeline.py` |

### 14.3 演示脚本（5 分钟）

**Step 1：启动服务（展示工程化）**
```bash
docker-compose up -d
curl http://localhost:8000/api/v1/health
```

**Step 2：触发流水线（展示核心功能）**
```bash
curl -X POST http://localhost:8000/api/v1/pipeline \
  -d '{"date": "2026-05-26"}'
# 返回 {"pipeline_id": "xxx", "status": "queued"}
```

**Step 3：查询进度（展示可观测性）**
```bash
curl http://localhost:8000/api/v1/pipeline/{id}
# 返回当前 Stage、gate 结果、重试次数
```

**Step 4：查看 Eval 报告（展示质量把控）**
```bash
curl http://localhost:8000/api/v1/pipeline/{id}/eval
# 返回 5 维度评分、改进建议、历史对比
```

**Step 5：打开文档（展示规范性）**
```
浏览器打开 http://localhost:8000/docs
# 展示自动生成的 Swagger UI
```

### 14.4 常见面试问题准备

**Q1：为什么用 LangGraph 而不是直接写 Python 脚本？**
> "直接写脚本的话，S1→S2→S3 的顺序依赖、gate 检查、重试逻辑都要手写 if/else，代码量与业务逻辑相当，且容易出错。LangGraph 的状态机把这些控制流抽象为声明式的节点和边，让业务逻辑与控制流解耦。同时 checkpointer 自动解决了我最头疼的断点恢复问题。"

**Q2：gate 节点怎么设计才能有效发现错误？**
> "分三层：第一层是格式检查（正则匹配 Tier 标题），第二层是 Schema 校验（Pydantic 必填字段），第三层是逻辑检查（如 PE 范围、跨 Stage 一致性）。浅层检查用规则，深层检查用 LLM-as-Judge。关键是 gate 必须在图结构中强制执行，不能依赖 AI 自觉。"

**Q3：Eval 的 LLM-as-Judge 会不会也有幻觉？**
> "会。所以 Eval 不是单一裁判，而是多层验证：规则自动检查（确定性）+ LLM 评判（灵活性）+ 黄金数据集对比（历史基准）。LLM 评判只用于'逻辑一致性'这种难以规则化的维度，且评分会标注置信度。"

**Q4：如果 API 费用太高怎么优化？**
> "三个策略：① 缓存优先——search_cache 和 playwright_cache 避免重复查询；② L3 按需触发——只有入选标的核心数据才走 Playwright；③ 模型路由——简单 Stage 用 cheaper 模型，复杂 Stage 用 stronger 模型。"

### 14.5 GitHub README 结构建议

```markdown
# StockAI - 金融分析 Agent 流水线

## 核心特性
- LangGraph 状态机编排 S1-S8 八阶段流水线
- 强制门控检查（gate 节点）+ 自动重试 + 人工介入
- L1/L2/L3 三级数据验证体系
- FastAPI REST 服务 + 自动文档
- Eval 自动化评测（规则 + LLM-as-Judge）
- Docker 一键部署

## 快速开始
```bash
docker-compose up -d
curl -X POST http://localhost:8000/api/v1/pipeline \
  -d '{"date": "2026-05-26"}'
```

## 架构图
[Mermaid 图]

## Eval 报告示例
[截图或 JSON]

## 技术栈
LangGraph | FastAPI | Pydantic | Docker | Prometheus
```

### 14.6 项目规模参考

一个完整的作品集代码量：

| 模块 | 预估代码行数 | 说明 |
|------|------------|------|
| LangGraph 编排 | 800-1200 | 节点 + 子图 + 路由 |
| FastAPI 服务 | 400-600 | API + Schema + 依赖 |
| Eval 评测 | 500-800 | 5 维度 + 报告 + 基准 |
| 数据层 | 300-500 | 缓存 + 验证 + 提取 |
| 测试 | 300-500 | 单元 + 集成 |
| **总计** | **2300-3600** | 不含 Prompt 模板和产物 |

这个规模既展示了能力，又不会过于庞大导致维护困难。
