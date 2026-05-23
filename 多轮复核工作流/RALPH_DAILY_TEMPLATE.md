---
# 五维执行框架 V5.1 — 日报级RALPH.md模板
# 每份日报拥有独立的RALPH状态文件：data/ralph/{YYYY-MM-DD}_RALPH.md
# 生命周期：日报开始（创建）→ 日报完成（归档到 data/ralph/archive/）

project: "A股每日行情分析日报"
date: "YYYY-MM-DD"
status: "in_progress"  # in_progress / audit_pending / audit_complete / published / archived

# 全局配置
global:
  audit_type: "标准日报"  # 盘中快报 / 日常日报 / 标准日报 / 深度研究
  max_iterations_per_q: 5
  reflect_every: 2
  
# 生产层状态（每Agent完成后更新）
production:
  Q1_宏观分析师:
    status: "pending"  # pending / in_progress / complete / failed
    agent_id: ""
    output_path: "报告/YYYY-MM-DD/指数方向预测_YYYYMMDD_五维融合深度分析.md"
    key_assumptions: []
    search_count: 0
    audit_complete: false
    patch_file: ""
    
  Q2_板块侦察员:
    status: "pending"
    agent_id: ""
    output_path: "报告/YYYY-MM-DD/板块分析_YYYYMMDD_五维评分.md"
    focus_sectors: []
    cross_sector_consistency: "unchecked"  # unchecked / checked / failed
    audit_complete: false
    patch_file: ""
    
  Q3_个股筛选员:
    status: "pending"
    agent_id: ""
    output_path: "报告/YYYY-MM-DD/个股深度筛选与推荐_YYYYMMDD.md"
    a_track_count: 0
    b_track_count: 0
    calc_verified: false
    audit_complete: false
    patch_file: ""
    upgrade_triggered: false  # Q3条件触发升级标记
    
  Q4_风险审核员:
    status: "pending"
    agent_id: ""
    output_path: "报告/YYYY-MM-DD/个股风险审核报告_YYYYMMDD.md"
    stage1_passed: 0
    stage1_failed: 0
    stage2_passed: 0
    stage2_failed: 0
    audit_complete: false
    patch_file: ""
    
# 审计层状态（每Q阶段审计完成后更新）
audit:
  Q1:
    audit_type: "轻量"
    rounds_completed: 0
    gates_passed: []
    gates_failed: []
    findings: []
    patch_status: "none"  # none / pending / approved / rejected
    
  Q2:
    audit_type: "轻量"
    rounds_completed: 0
    gates_passed: []
    gates_failed: []
    findings: []
    patch_status: "none"
    
  Q3:
    audit_type: "中量"
    rounds_completed: 0
    gates_passed: []
    gates_failed: []
    findings: []
    patch_status: "none"
    upgrade_recommended: false
    
  Q4:
    audit_type: "完整"
    rounds_completed: 0
    gates_passed: []
    gates_failed: []
    findings: []
    patch_status: "none"
    fresh_context_audit:
      status: "pending"
      challenges: []
      disruptive_errors: []
      
# 跨Q阶段一致性检查（新增）
cross_q_consistency:
  status: "unchecked"  # unchecked / checked / issues_found
  checks:
    - name: "Q1假设与Q3个股逻辑一致性"
      status: "unchecked"
      finding: ""
    - name: "Q2推荐板块与Q3入选标的一致性"
      status: "unchecked"
      finding: ""
    - name: "Q3利润预测与Q4风险审核一致性"
      status: "unchecked"
      finding: ""
    - name: "Q4淘汰标的与Q3A/B轨一致性"
      status: "unchecked"
      finding: ""

# 增量补丁追踪（新增）
patches:
  Q1_patch: ""
  Q2_patch: ""
  Q3_patch: ""
  Q4_patch: ""
  merged_view_path: ""

# 已知问题与局限
known_limitations:
  - ""

# 全局完成承诺
global_audit_complete:
  search_total: 0
  calc_verified: false
  cross_consistency: false
  annual_report_cites: 0
  red_team_challenges: 0
  completion_promise: "PENDING"
---

## Goals（日报目标清单）

- [ ] Q1: 指数方向预测（宏观分析师）
- [ ] Q2: 板块五维评分（板块侦察员）
- [ ] Q3: 个股深度筛选（个股筛选员）
- [ ] Q4: 风险审核（风险审核员）
- [ ] 跨Q一致性检查（总指挥）
- [ ] 补丁审核与合并（总指挥）
- [ ] 日报发布

## 日报版本历史

| 版本 | 时间 | 变更 | 作者 |
|------|------|------|------|
| V1.0 | — | 初始生产输出 | 各Agent |
| V1.1 | — | Q1审计补丁应用 | 审计层 |
| V1.2 | — | Q2审计补丁应用 | 审计层 |
| V1.3 | — | Q3审计补丁应用 | 审计层 |
| V1.4 | — | Q4审计补丁应用 | 审计层 |
| V2.0 | — | 合并视图发布 | 总指挥 |

## 关键发现汇总（所有Q阶段）

| Q阶段 | 致命 | 重大 | 重要 | 一般 | 状态 |
|-------|------|------|------|------|------|
| Q1 | 0 | 0 | 0 | 0 | — |
| Q2 | 0 | 0 | 0 | 0 | — |
| Q3 | 0 | 0 | 0 | 0 | — |
| Q4 | 0 | 0 | 0 | 0 | — |

## 决策记录

| 时间 | 决策 | 决策者 | 理由 |
|------|------|--------|------|
| — | — | — | — |

## 与current.md的协作记录

日报完成后，以下信息同步到current.md：
- 宏观方向结论
- 推荐板块Top3
- 推荐个股清单（A轨）
- 关键风险警告
- 版本演进摘要
