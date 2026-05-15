# 维护型 Agent 统一入口

## 用途

本文件承接维护体系的架构说明、阅读手册与工作流程定义，作为除 MAINTENANCE_AGENTS.md 之外的唯一统一入口面。

新会话默认按下面顺序读取：

1. **MAINTENANCE_AGENTS.md**：确认维护体系事实、入口优先级、Agent 边界与禁止引用项
2. **当前触发的 `.github/agents/maintenance-*.agent.md`**：确认当前角色的任务与输出契约
3. **`.github/MAINTENANCE_CONTEXT.md`**：确认阅读顺序、真实入口、四阶段流程与对应运行目录
4. **`.github/process/maintenance/current.md`**：确认当前维护任务状态、最近决策与应优先回看的索引
5. **对应 `agent_runtime/maintenance/<role>/` 目录下的 `README.md` 与主脚本**
6. **仅当 current 或 summary 指向某段历史时**，再回读 `.github/process/maintenance/log/`

---

## 真实入口与可选入口

### 真实入口

- VS Code 聊天主入口：`.github/agents/maintenance-router.agent.md`
- 子 Agent 入口：`.github/agents/maintenance-*.agent.md`
- 动态领域 Agent 入口：由 maintenance-architect 复制 `.github/agents/_template-domain-expert.agent.md` 创建

### 可选本地 CLI 入口

- `run_maintenance.py`：维护体系 CLI 薄封装
- `python -m agent_runtime.maintenance.<role>.entry --smoke`：各模块可用性检查

---

## 四阶段工作流

### Phase 1: 架构设计

固定顺序：

1. **需求分析**：maintenance-architect 接收并分析变更需求
2. **领域识别**：architect 识别涉及的领域，创建 ≥2 个动态 domain-expert Agent
3. **设计讨论**：architect 主持讨论，domain experts 提供深度知识并辩论
4. **正反审核**：maintenance-code-reviewer 进行正面审核（完整性/最佳实践）和反面审核（风险/边界/冲突）
5. **方案定稿**：输出《架构方案》+《任务分解列表》（每项含任务ID、描述、依赖、验收标准）

### Phase 2: 测试方案（按模块/阶段）

1. **读取上下文**：maintenance-test-engineer 读取架构文档和现有代码
2. **生成初稿**：输出初始测试方案
3. **三轮讨论**：
   - 轮1：测试工程师提出方案，软件工程师从实现角度质疑
   - 轮2：软件工程师提出修改建议，测试工程师评估覆盖率
   - 轮3：达成共识，确定最终测试方案
4. **生成测试代码**：maintenance-software-engineer 生成集成测试代码

### Phase 3: 分任务实现

1. **任务交付**：maintenance-architect 每次交付 1 个小任务 + 相关架构上下文
2. **代码实现**：maintenance-software-engineer 生成代码
3. **测试验证**：运行测试（smoke check 或实际测试执行）
4. **结果判定**：
   - 通过 → 标记任务完成，进入下一任务
   - 失败 → architect 重新评估架构，可能需要调整方案或重新分解任务
5. **循环**：直到任务列表全部完成

### Phase 4: 集成与终审

1. **代码组装**：maintenance-software-engineer 将所有小任务代码组装为完整方案
2. **最终审核**：maintenance-code-reviewer 做最终正反审核
3. **架构更新**：maintenance-architect 更新架构文档，归档过程文件

---

## 目录与阅读面

### .github

- `.github/agents/maintenance-*.agent.md`：维护 Agent 提示词与路由定义
- `.github/MAINTENANCE_AGENTS.md`：维护体系事实文档
- `.github/MAINTENANCE_CONTEXT.md`：阅读顺序与工作流定义
- `.github/process/maintenance/`：维护专用过程文件空间

### 运行层

- `agent_runtime/maintenance/architect/`：架构师运行目录
- `agent_runtime/maintenance/test_engineer/`：测试工程师运行目录
- `agent_runtime/maintenance/software_engineer/`：软件工程师运行目录
- `agent_runtime/maintenance/code_reviewer/`：代码审核员运行目录

---

## 四个核心 Agent 的最小阅读路径

### 维护总指挥（Router）

1. `.github/agents/maintenance-router.agent.md`
2. `agent_runtime/maintenance/architect/README.md`（了解整体调度逻辑）

### 架构师

1. `.github/agents/maintenance-architect.agent.md`
2. `agent_runtime/maintenance/architect/README.md`
3. `agent_runtime/maintenance/architect/service.py`
4. `agent_runtime/maintenance/architect/entry.py`

### 测试工程师

1. `.github/agents/maintenance-test-engineer.agent.md`
2. `agent_runtime/maintenance/test_engineer/README.md`
3. `agent_runtime/maintenance/test_engineer/service.py`
4. `agent_runtime/maintenance/test_engineer/entry.py`

### 软件工程师

1. `.github/agents/maintenance-software-engineer.agent.md`
2. `agent_runtime/maintenance/software_engineer/README.md`
3. `agent_runtime/maintenance/software_engineer/service.py`
4. `agent_runtime/maintenance/software_engineer/entry.py`

### 代码审核员

1. `.github/agents/maintenance-code-reviewer.agent.md`
2. `agent_runtime/maintenance/code_reviewer/README.md`
3. `agent_runtime/maintenance/code_reviewer/service.py`
4. `agent_runtime/maintenance/code_reviewer/entry.py`

---

## 轻量过程文件机制

默认首读：

1. `.github/process/maintenance/current.md`
2. `.github/process/maintenance/summary/` 下与当前主题直接相关的卡片

按需回读：

1. `.github/process/maintenance/log/` 下被 current 或 summary 明确指向的日志
2. `.github/process/maintenance/tmp/` 下仍在进行中的临时文件

规则：

- tmp 只放当前假设、当前阻塞、下一步动作
- summary 只放短事实、短结论、短索引
- log 只记时间、动作、结果、影响，不堆原始长输出
- 清理规则见 `.github/process/RULES.md`
