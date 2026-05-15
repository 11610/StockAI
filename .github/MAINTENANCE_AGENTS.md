# MAINTENANCE_AGENTS.md — 维护型 Agent 体系

> 本文档面向 AI Coding Agent，记录维护体系的事实、技术栈、运行方式与开发约束。阅读本文档前，不应假设任何未在代码中实际存在的目录或接口。

---

## 项目概述

维护型 Agent 体系是与业务 Agent 体系（A股每日行情分析）**完全独立**的代码维护与工程实现系统。定位为由多角色 Agent 协作完成“架构设计 → 测试方案 → 分任务实现 → 集成终审”的工程闭环。

- **核心产出**：架构文档、测试方案、集成测试代码、实现代码
- **运行模式**：以 VS Code 聊天 Agent 为主入口，本地 CLI 脚本为辅助
- **与业务体系隔离**：维护 Router 不调用业务 Agent，业务 Router 不调用维护 Agent

---

## 技术栈与运行环境

| 项 | 实际值 |
|---|---|
| Python 版本 | 3.9.9（与业务体系共享 `.venv/`） |
| 虚拟环境 | 项目根目录 `.venv/`，`include-system-site-packages = false` |
| 操作系统 | Windows（PowerShell 为默认 Shell） |
| 核心依赖 | `akshare`、`pandas`、`numpy`、`requests`（与业务体系共享） |
| 包管理 | **无** `requirements.txt`、`pyproject.toml`、`setup.py` |
| 测试框架 | **无** `pytest`、`unittest`；验证通过 CLI `--smoke` 和运行时日志 |

---

## 代码组织结构

```
d:\StockAI
├── .github/
│   ├── agents/                           # Agent 提示词与路由定义
│   │   ├── maintenance-router.agent.md   # 维护体系入口
│   │   ├── maintenance-architect.agent.md
│   │   ├── maintenance-test-engineer.agent.md
│   │   ├── maintenance-software-engineer.agent.md
│   │   ├── maintenance-code-reviewer.agent.md
│   │   └── _template-domain-expert.agent.md  # 架构师复制此模板创建领域 Agent
│   ├── process/                          # 业务过程文件（见 AGENTS.md）
│   │   └── maintenance/                  # 维护专用过程文件空间
│   │       ├── current.md
│   │       ├── summary/
│   │       ├── log/
│   │       └── tmp/
│   ├── MAINTENANCE_AGENTS.md             # 本文档
│   └── MAINTENANCE_CONTEXT.md            # 阅读顺序与工作流定义
├── agent_runtime/
│   ├── maintenance/                      # 维护体系运行实现层
│   │   ├── architect/                    # 架构师：service.py、entry.py
│   │   ├── test_engineer/                # 测试工程师：service.py、entry.py
│   │   ├── software_engineer/            # 软件工程师：service.py、entry.py
│   │   └── code_reviewer/                # 代码审核员：service.py、entry.py
│   └── [业务体系目录，与维护体系隔离] ...
├── run_maintenance.py                    # 维护体系 CLI 薄封装
└── [其他根级文件] ...
```

---

## Agent 角色与职责

### 固定核心 Agent（4个）

| Agent | 职责 | 可创建子 Agent |
|-------|------|--------------|
| **maintenance-architect** | 接收需求、生成架构方案、创建领域 Agent、任务分解 | 是（动态创建 domain-expert） |
| **maintenance-test-engineer** | 按模块生成测试方案、与软件工程师三轮讨论、生成集成测试代码 | 否 |
| **maintenance-software-engineer** | 参与测试方案讨论、按小任务生成代码、最终集成组装 | 否 |
| **maintenance-code-reviewer** | 正反审核（正面：完整性/最佳实践；反面：风险/边界/冲突） | 否 |

### 动态领域 Agent

- 由 **maintenance-architect** 根据具体需求识别领域后，复制 `_template-domain-expert.agent.md` 创建
- 每次维护任务至少创建 **2 个**领域 Agent
- 任务完成后，对应的领域 Agent 定义可删除或归档

---

## 入口与运行方式

### 真实主入口（VS Code 聊天）

- **维护总指挥路由**：`.github/agents/maintenance-router.agent.md`
- **子 Agent 定义**：`.github/agents/maintenance-*.agent.md`

### 可选本地 CLI 入口

| 脚本 | 说明 | 常用参数 |
|---|---|---|
| `python run_maintenance.py` | 运行维护体系 | `--smoke`（冒烟检查） |
| `python -m agent_runtime.maintenance.architect.entry --smoke` | 架构师模块可用性检查 | `--smoke` |
| `python -m agent_runtime.maintenance.test_engineer.entry --smoke` | 测试工程师模块可用性检查 | `--smoke` |
| `python -m agent_runtime.maintenance.software_engineer.entry --smoke` | 软件工程师模块可用性检查 | `--smoke` |
| `python -m agent_runtime.maintenance.code_reviewer.entry --smoke` | 代码审核员模块可用性检查 | `--smoke` |

---

## 构建与测试

- **无传统单元测试框架**：项目中没有 `pytest.ini`、`tests/` 目录或 `unittest` 用例。
- **可用性验证**：使用 CLI 的 `--smoke` 参数执行快速导入检查。
- **过程文件追踪**：通过 `.github/process/maintenance/current.md` 和 `summary/` 卡片追踪维护任务状态。

---

## 开发惯例与代码风格

- 文件头统一使用 `from __future__ import annotations`。
- 广泛使用类型注解（`typing` 模块）。
- 源码注释与文档以中文为主。
- 每个 `agent_runtime/maintenance/<role>/` 下包含 `README.md`（近端说明）、`service.py`（核心逻辑）、`entry.py`（CLI 入口）。

---

## 关键引用约束

- **优先引用范围**：`agent_runtime/maintenance/` 与 `analysis/` 下现存的脚本，不要扩散到不存在的目录。
- **禁止引用**：业务 Agent 体系的内部实现（`agent_runtime/daily_commander/`、`agent_runtime/macro_analyst/` 等）应通过明确的接口或事件交互，不要直接耦合。
- **主入口边界**：不要把 `run_maintenance.py` 写成 VS Code 聊天主入口；聊天主入口固定为 `.github/agents/maintenance-router.agent.md`。

---

## 最小阅读路径（新会话快速启动）

见 `.github/MAINTENANCE_CONTEXT.md` 的读取顺序。
