# 多Agent自动编排方案

> **目标**: 用户只需说"分析今日行情"，系统自动判断需要哪些Agent、自动启动、自动协调、不限数量。
> **版本**: v1.0
> **核心原则**: 总指挥Agent自动决策，子Agent自动执行，产物自动交换。

---

## 一、架构：三层动态编排

```
用户: "分析今日行情"
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  总指挥Agent（当前对话中的你）                                │
│  ├── 状态监控器: 读取 data/state/state_{DATE}.json           │
│  ├── 任务分解器: 根据状态决定需要哪些Agent                    │
│  ├── Agent调度器: 自动启动子Agent                            │
│  └── 产物聚合器: 收集产物，推进状态机                         │
└─────────────────────────────────────────────────────────────┘
    │
    ├── 启动 macro_analyst（Agent工具或subprocess）
    ├── 等待产物 → 自动启动 sector_scout
    ├── 等待产物 → 自动判断 stock_picker 数量 → 启动N个
    ├── 等待产物 → 自动启动 stock_reviewer
    ├── Stage3 PASS → 自动启动 4×fresh_context_auditor
    └── 收盘后 → 自动启动 backtest_feedback
```

---

## 二、自动判断规则（状态机驱动 + 事件驱动）

### 2.1 状态机驱动（主线流程）

| 当前状态 | 自动判断 | 启动Agent | 数量 |
|---------|---------|----------|------|
| idle / 用户说"分析今日" | 需要宏观分析 | macro_analyst | 1 |
| macro_done | 需要板块扫描 | sector_scout | 1（或每板块1个，见2.2） |
| sector_done | 需要个股筛选 | stock_picker | 1（或每N只候选1个，见2.2） |
| stock_done | 需要风险审核 | stock_reviewer | 1 |
| review_done + Stage3 PASS | 需要反向审计 | fresh_context_auditor | **4个（独立视角）** |
| review_done + Stage3 FAIL | 需要修正 | review_fixer | 1 |
| backtest_done | 需要整合交付 | report_assembler | 1 |
| report_done | 流程完成 | — | — |

### 2.2 事件驱动（动态扩量）

| 触发事件 | 自动判断 | 新增Agent | 数量公式 |
|---------|---------|----------|---------|
| 板块数量 > 3 | 并行分析加速 | sector_scout | +N（每板块1个） |
| 候选股数量 > 5 | 并行筛选加速 | stock_picker | +ceil(N/3) |
| Q3产出后 | 自动验算 | calc_verifier | 1（全部标的验算） |
| 发现数据矛盾 | 数据核实 + 红队 | data_validator + red_team | 各1个 |
| 估值模型复杂 | 专项深度分析 | deep_analyst（动态命名） | 1 |
| 每日15:30 | 回测验证 | backtest_feedback | 1 |
| 每周五 | 周度复盘 | weekly_reviewer | 1 |

---

## 三、Agent类型清单（不限量，可动态扩展）

### 核心Agent（必须）

| Agent | 职责 | 产物路径 | 隔离级别 |
|-------|------|---------|---------|
| macro_analyst | Q1宏观方向 | `data/products/macro_{DATE}.json` | 轻量 |
| sector_scout | Q2板块分析 | `data/products/sector_{DATE}.json` | 轻量 |
| stock_picker | Q3个股筛选 | `data/products/stock_{DATE}.json` | 轻量 |
| stock_reviewer | Q4风险审核 | `data/products/review_{DATE}.json` | 轻量 |
| backtest_feedback | Q5回测验证 | `data/products/feedback_{DATE}.json` | 轻量 |

### 辅助Agent（按需自动启动）

| Agent | 触发条件 | 职责 | 隔离级别 |
|-------|---------|------|---------|
| calc_verifier | Q3产出后 | 全部标的独立验算 | **深度** |
| data_validator | 发现数据矛盾 | 核实数据来源一致性 | 轻量 |
| red_team | Q4 Stage2后 / 数据矛盾 | 红队质疑，寻找反向证据 | **深度** |
| fresh_context_auditor | Q4 Stage3 PASS后 | 反向审计，独立视角 | **深度** |
| cross_validator | Q2产出后 | 板块间一致性检查 | 轻量 |
| review_fixer | Q4 Stage3 FAIL | 修正审核报告 | 轻量 |

### 动态Agent（运行时创建）

| 命名规则 | 触发条件 | 示例 |
|---------|---------|------|
| `{sector}_deep_analyst` | 某板块需要深度研究 | `semiconductor_deep_analyst` |
| `{stock}_valuation_expert` | 某标的估值复杂 | `sqm_valuation_expert` |
| `event_{event_name}_tracker` | 重大事件跟踪 | `event_fed_tracker` |

---

## 四、启动方式：两种隔离级别自动选择

### 4.1 轻量隔离（Agent工具）

**适用**: 常规分析任务（macro/sector/stock/review）
**原理**: Kimi Code CLI的Agent工具创建子Agent实例，独立上下文
**优点**: 启动快，无需新进程
**限制**: 上下文隔离不完全（共享底层环境变量）

```python
# 总指挥Agent自动调用
Agent(
    description="sector_scout_半导体",
    prompt="你是sector_scout Agent，专门分析半导体设备板块..."
)
```

### 4.2 深度隔离（subprocess独立进程）

**适用**: 反向审计、红队、验算（需要真正Fresh Context）
**原理**: 启动独立的Kimi CLI进程，完全独立的上下文
**优点**: 真正的进程隔离，零共享
**限制**: 需要Windows桌面环境，会弹出新cmd窗口

```python
# auto_multi_agent.py 自动调用
subprocess.Popen([
    "kimi", "--config-file", ".kimi/config.toml",
    "--agent-file", ".kimi/agents/stock-reviewer.yaml",
    "--prompt", "你是Fresh Context审计员，第一次看到这份模型..."
], creationflags=subprocess.CREATE_NEW_CONSOLE)
```

### 4.3 自动选择逻辑

```python
def select_launch_method(agent_type: str) -> str:
    if agent_type in ['fresh_context_auditor', 'red_team', 'calc_verifier']:
        return 'subprocess'  # 深度隔离
    return 'agent_tool'      # 轻量隔离
```

---

## 五、产物交换协议

### 5.1 产物路径规范

```
data/products/{DATE}/
  macro_{DATE}.json
  sector_{DATE}.json
  stock_{DATE}.json
  review_{DATE}.json
  feedback_{DATE}.json
  calc_verify_{DATE}.json       # 验算产物
  fresh_context_{DATE}_{N}.json # 反向审计产物（N=1,2,3,4）
  red_team_{DATE}.json          # 红队产物
```

### 5.2 状态文件

```json
// data/state/state_{DATE}.json
{
  "state": "review_done",
  "timestamp": "2026-05-22T14:00:00+08:00",
  "analysis_date": "2026-05-22",
  "active_agents": [
    {"type": "macro_analyst", "pid": 1234, "status": "done"},
    {"type": "sector_scout", "pid": 1235, "status": "done"},
    {"type": "stock_picker", "pid": 1236, "status": "done"},
    {"type": "stock_reviewer", "pid": 1237, "status": "done"}
  ],
  "pending_agents": [
    {"type": "fresh_context_auditor", "count": 4}
  ]
}
```

### 5.3 轮询机制

总指挥Agent每30秒检查：
1. `data/state/state_{DATE}.json` 状态是否推进
2. `data/products/` 下新产物是否生成
3. Agent进程是否存活（PID检查）

---

## 六、Fresh Context保证

| 场景 | 保证方式 | 技术实现 |
|------|---------|---------|
| 常规分析 | 轻量隔离 | Agent工具独立实例 |
| 反向审计 | **深度隔离** | subprocess独立进程 + 只读RALPH.md + 原始模型 |
| 红队质疑 | **深度隔离** | subprocess独立进程 + 反向证据搜索 |
| 计算验算 | **深度隔离** | subprocess独立进程 + Python脚本验算 |

**Fresh Context验证**：
- 反向审计Agent的产物中必须包含 `"fresh_context": true` 标记
- 总指挥Agent检查该标记，若无则重新启动（确保不是Shared Context）

---

## 七、具体实现：auto_multi_agent.py

创建 `tools/auto_multi_agent.py`，用户只需运行一次：

```bash
python tools/auto_multi_agent.py --date 2026-05-22
```

脚本自动完成：
1. 初始化状态机
2. 根据状态自动启动对应Agent
3. 轮询产物，推进状态
4. Q4 Stage3 PASS后自动启动4个fresh_context_auditor
5. 全部完成后自动运行extract_outputs.py
6. 生成最终日报

**关键设计**：
- `max_concurrent` 默认3（受config.toml限制），但Agent总数不限
- Agent按优先级排队，核心Agent优先，辅助Agent并行
- 超时自动重试（最多2次），仍失败则告警用户

---

## 八、在当前对话中的执行方式

由于当前是单Agent对话，**两种启动方式**：

**方式A（推荐）**: 你作为总指挥，我按以下流程自动执行：
1. 你说"分析今日行情"
2. 我自动启动macro_analyst Agent
3. 等待产物，自动启动sector_scout
4. ...以此类推，直到Q5完成

**方式B（后台运行）**: 你运行 `python tools/auto_multi_agent.py`，它在后台自动完成全部流程，完成后通知你。

---

## 九、待确认点

1. **Agent数量上限**: config.toml中 `max_running_tasks=3`，是否改为不限？
2. **启动方式偏好**: 方式A（当前对话中我自动调度）还是方式B（后台脚本自动运行）？
3. **反向审计Agent数量**: 默认4个独立视角，是否需要更多？
4. **验算Agent触发**: Q3后自动启动，是否每只股票独立Agent验算？
