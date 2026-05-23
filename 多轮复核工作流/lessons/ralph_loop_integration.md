# Ralph Loop融合经验

> **文档目的**: 记录将Ralph Loop哲学融入多Agent并行审查框架的经验和教训。

---

## 一、Ralph Loop核心哲学回顾

Ralph Loop由Geoffrey Huntley提出，针对AI Agent的三大失败模式：

| 失败模式 | Ralph解药 | 我们的实现 |
|----------|----------|-----------|
| 上下文腐烂 | 文件系统作为记忆层 | RALPH.md状态中心 |
| 过早退出 | 完成承诺+客观验证门控 | `<audit_complete>`+Python验算 |
| 单次脆弱性 | "再试一次用新鲜眼睛" | max-iterations自纠正循环 |

---

## 二、融合方案设计

### 2.1 保留多Agent并行的理由

为什么不直接用Ralph Loop的"单Agent迭代"模式？

| 维度 | 单Agent Ralph Loop | 多Agent并行 |
|------|-------------------|------------|
| 视角多样性 | 单一视角 | **多视角交叉验证** |
| 专业分工 | 通用能力 | **专业Agent专注特定领域** |
| 发现速度 | 串行迭代 | **并行同时审查** |
| 确认偏见 | 自我审查 | **红队Agent专门质疑** |

**结论**: 多Agent并行在"审计"场景下优于单Agent迭代，但需要引入Ralph Loop的质量控制机制。

### 2.2 融合的关键设计

```
多Agent并行（多视角优势）
    +
Ralph Loop质量控制（防偏见+自纠正）
    =
多轮复核工作流 V3.0
```

### 2.3 具体融合点

| Ralph Loop概念 | 我们的工作流实现 | 效果 |
|---------------|----------------|------|
| `--max-iterations` | `max_iterations_per_agent: 5` | 防止无限循环 |
| `--completion-promise` | `<audit_complete>AUDIT_COMPLETE` | 客观完成信号 |
| `--reflect-every` | Iteration 2/4强制反思 | 自我质疑 |
| Fresh Context | Round 4强制新会话 | 消除确认偏见 |
| 文件系统记忆 | RALPH.md状态中心 | 持久化状态 |
| 客观验证门控 | Python calc_verifier + gate_checker | 不通过不前进 |

---

## 三、实施中的问题与解决

### 问题1：Agent不读取RALPH.md

**症状**: Agent依赖对话上下文，不主动读取文件。

**解决**: 在系统提示词中强制要求："每次启动时，首先读取RALPH.md获取当前状态"。

### 问题2：完成承诺格式不统一

**症状**: 不同Agent的输出格式不一致，Python脚本难以解析。

**解决**: 制定标准`<audit_complete>`格式，gate_checker.py自动解析验证。

### 问题3：横向一致性检查流于形式

**症状**: Agent在输出中写"已检查横向一致性"，但实际未深入。

**解决**: 
- Gate 3强制检查：是否有具体的跨公司对比分析
- 自动触发机制：发现问题后自动要求其他Agent同步检查

### 问题4：max-iterations意识不足

**症状**: Agent不知道自己是第几次迭代，不知道如何针对性修正。

**解决**: 
- RALPH.md中记录Iteration History
- 系统提示词中包含当前迭代次数
- 明确告知Agent"这是你的第N次迭代，前次失败原因是X"

---

## 四、Fresh Context的最佳实践

### 4.1 为什么Fresh Context是第四轮的核心？

**实验对比**（基于本次锂矿复核）：

```
假设第四轮用Shared Context（带前三轮对话）：
  → Agent看到"SQM估值有缺陷"被重复了3轮
  → 倾向于接受这个结论
  → 质疑变成"缺陷有多大"而非"是否有缺陷"
  → 不会发现"高估8倍"的计算错误

实际第四轮用Fresh Context（不带对话）：
  → Agent像第一次看到这个模型
  → 独立判断"PE=10对5年期资产是否合适"
  → 搜索"天齐年报SQM减值测试"
  → 发现"年报说260.6亿，为什么模型只估43.6亿？"
  → 发现三重扣减错误
```

### 4.2 Fresh Context的实现要点

1. **提示词中明确声明**: "你是第一次参与这个任务"
2. **限制可访问信息**: 只能读RALPH.md和报告文件，不能读对话历史
3. **强制独立搜索**: 不能依赖前任Agent的搜索结论
4. **质疑而非确认**: 任务描述用"质疑"而非"审核"

### 4.3 Fresh Context的代价

| 代价 | 说明 | 缓解措施 |
|------|------|---------|
| 重复搜索 | Agent会重复前任的搜索 | 搜索结果记录在RALPH.md中供参考 |
| 重复分析 | Agent会重复前任的分析 | 但可能发现不同角度 |
| 时间增加 | Fresh Context需要更多迭代 | 限制在第四轮使用 |

**结论**: 代价可控，收益巨大（发现颠覆性错误）。

---

## 五、对Ralph Loop生态的借鉴

### 5.1 从`ralph-starter`借鉴

`ralph-starter`提供Preset概念，如`review`、`pr-review`、`adversarial-review`。

**我们的对应实现**:
- `review` → Round 1-3 基础审核
- `adversarial-review` → Round 4 反向审计
- `pr-review` → Round 5 整合验证

### 5.2 从`pi-ralph-loop`借鉴

`pi-ralph-loop`提供RALPH.md格式和Pacing controls。

**我们的对应实现**:
- `items_per_iteration` → 每轮Agent任务拆分
- `reflect_every` → 每2次迭代强制反思
- `{{ ralph.iteration }}` → RALPH.md中的Iteration History

### 5.3 从`ralph-wiggum`插件借鉴

`ralph-wiggum`提供Stop Hook和完成承诺。

**我们的对应实现**:
- Stop Hook → Gate Checker（客观验证不通过则停止）
- 完成承诺 → `<audit_complete>AUDIT_COMPLETE`

---

## 六、未来改进方向

1. **自动化程度提升**: 将更多门控检查自动化，减少人工干预
2. **Skill进化**: 每次复核后自动更新提示词模板（类似Ralph Loop的self-improving机制）
3. **成本追踪**: 增加token使用量追踪，优化成本效率
4. **并行优化**: 探索真正并行的Agent调度（而非串行）
5. **可视化**: 增加RALPH.md的可视化界面，实时查看进度

---

**文档完成时间**: 2026-05-20  
**参考来源**: Ralph Loop文档、ralph-starter文档、pi-ralph-loop文档  
**融合版本**: V3.0
