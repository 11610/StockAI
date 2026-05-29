# 数据质量与报告质量保障体系 v1.0

> **部署日期**: 2026-05-30
> **适用范围**: 所有AI生成的金融分析报告
> **强制执行**: 是——无质量审核通过标记的报告不得交付

---

## 一、工具清单与位置

所有质量保障工具位于 `tools/` 目录下：

```
tools/
├── data_quality/                          # P0 数据质量基础设施
│   ├── indicator_dictionary.md            # 关键指标口径词典
│   ├── abnormal_signal_checklist.md       # 异常信号Top 10检查清单
│   ├── data_verification_declaration_template.md  # 数据验证声明模板
│   ├── footnotes_checklist_by_industry.md # 附注必查清单（按行业）
│   ├── search_counter.py                  # Gate 1: 搜索计数器
│   └── calc_verifier.py                   # Gate 2: 计算验证器
│
└── quality_analyzer/                      # 质量分析与保障模块
    ├── quality_config.yaml                # 质量检查配置（6维度38项）
    ├── report_quality_analyzer.py         # 报告质量分析引擎
    ├── multi_source_validator.py          # P1: 多源交叉验证
    ├── annual_report_rag.py               # P2: 年报PDF RAG知识库
    ├── knowledge_base/                    # 知识库存储目录
    └── README.md                          # 本文件
```

---

## 二、质量保障流程（强制执行）

### 阶段1: 数据获取阶段（P0 + P1 + P2）

```
[数据获取]
    │
    ├──→ 步骤1.1: 口径对齐
    │     读取: tools/data_quality/indicator_dictionary.md
    │     动作: 在工作文档开头插入"关键指标口径声明"
    │
    ├──→ 步骤1.2: 异常信号扫描
    │     读取: tools/data_quality/abnormal_signal_checklist.md
    │     动作: 逐项检查Top 10异常信号，触发则暂停分析
    │
    ├──→ 步骤1.3: 附注定向搜索
    │     读取: tools/data_quality/footnotes_checklist_by_industry.md
    │     动作: 按行业分类执行附注必查项定向搜索
    │
    ├──→ 步骤1.4: 搜索计数（Gate 1）
    │     运行: python tools/data_quality/search_counter.py --start
    │     动作: 每次SearchWeb后执行 --increment
    │     标准: 深度估值≥20次 / 标准报告≥15次 / 单个标的≥8次
    │
    ├──→ 步骤1.5: 多源交叉验证（P1）
    │     运行: python tools/quality_analyzer/multi_source_validator.py
    │     动作: 对关键指标（净利润/营收/BPS/PE/PB）执行多源验证
    │     标准: 差异率<5%通过 / 5-10%警告 / >10%错误（必须停止）
    │
    └──→ 步骤1.6: 年报RAG检索（P2）
          运行: python tools/quality_analyzer/annual_report_rag.py --query "..."
          动作: 从年报PDF原文检索关键数据，替代二手来源
          前提: 已使用 --import-pdf 导入年报
```

### 阶段2: 报告生成阶段

```
[估值计算]
    │
    ├──→ 步骤2.1: 计算验证（Gate 2）
    │     运行: python tools/data_quality/calc_verifier.py --file "报告.md"
    │     标准: 所有计算误差<5%
    │
    ├──→ 步骤2.2: 逻辑一致性检查
    │     检查: 悲观目标价 < 当前价 < 乐观目标价
    │     检查: 风险描述幅度 ≈ 估值折价幅度（误差<30%）
    │     检查: 定性结论在模型中有定量映射
    │
    └──→ 步骤2.3: 红队对抗
          动作: 至少列出3条最强反驳理由
          标准: 每条含具体逻辑+证据+最小证伪条件
```

### 阶段3: 报告输出阶段

```
[报告输出]
    │
    ├──→ 步骤3.1: 插入数据验证声明
    │     复制: tools/data_quality/data_verification_declaration_template.md
    │     动作: 填充所有字段，逐项勾选
    │
    ├──→ 步骤3.2: 质量分析引擎评分
    │     运行: python tools/quality_analyzer/report_quality_analyzer.py --file "报告.md"
    │     标准: S/A级可直接使用 / B级修正后使用 / C/D级不可交付
    │
    └──→ 步骤3.3: audit_complete闭合
          动作: 报告末尾插入 <audit_complete> 块
          内容: 搜索次数/计算验证/横向一致性/年报引用/红队质疑
```

---

## 三、Kimi执行规范（强制执行）

### 规范1: 每次分析任务必须执行的检查

| # | 检查项 | 执行时机 | 工具/文件 | 未执行后果 |
|:---|:---|:---|:---|:---|
| 1 | 口径对齐 | 工作开始前 | indicator_dictionary.md | 多Agent口径冲突 |
| 2 | 异常信号扫描 | 数据获取后 | abnormal_signal_checklist.md | 致命数据错误漏过 |
| 3 | 搜索计数 | 搜索过程中 | search_counter.py | 搜索不足导致数据缺失 |
| 4 | 多源验证 | 关键数据使用后 | multi_source_validator.py | 数据错误未被发现 |
| 5 | 计算验证 | 估值计算后 | calc_verifier.py | 计算错误导致目标价偏差 |
| 6 | 质量评分 | 报告输出前 | report_quality_analyzer.py | 低质量报告交付 |

### 规范2: 致命缺陷自动拦截规则

以下情况出现时，**必须立即停止当前分析**，优先修正：

1. **所得税为负未处理** → 运行 `multi_source_validator.py` 验证净利润
2. **悲观情景 > 当前价** → 重新定义悲观假设
3. **BPS使用推算值** → 从年报原文获取披露值
4. **周期股用当期PE** → 改用正常化盈利或PB-ROE法
5. **多源差异 > 10%** → 以年报/交易所公告为最高优先级
6. **质量评分 < C级** → 报告不可交付，必须修正后重新评分

### 规范3: 高质量报告参考标准

| 参考报告 | 质量特征 | 学习要点 |
|:---|:---|:---|
| 5/20 锂矿V4.6_FINAL | 9轮迭代、9Agent三轮审查、Python验算 | 多轮迭代+多Agent审计是质量保障核心 |
| 5/24 Q1-Q5流水线 | 双重审核闭环、20+项门控、假设破坏检测 | 体系化审核机制确保无遗漏 |
| 5/29 反向审核 | 发现38项问题（16项高危+25项中危） | 反面教材：缺少审核导致目标价虚高131% |

---

## 四、工具使用示例

### 示例1: 完整的深度估值分析流程

```bash
# 1. 启动搜索计数器
python tools/data_quality/search_counter.py --start --report "盐湖股份深度估值"

# 2. 对齐口径（在分析文档开头插入）
cat tools/data_quality/indicator_dictionary.md

# 3. 异常信号扫描（检查清单）
cat tools/data_quality/abnormal_signal_checklist.md

# 4. 搜索并计数（每次SearchWeb后）
python tools/data_quality/search_counter.py --increment --query "盐湖股份2025年年报 净利润"

# 5. 多源交叉验证（获取净利润后）
python tools/quality_analyzer/multi_source_validator.py \
  --indicator "净利润" \
  --source "年报" 84.76 \
  --source "Wind" 84.76 \
  --source "正常化" 65.0

# 6. 年报RAG检索（验证关键数据）
python tools/quality_analyzer/annual_report_rag.py \
  --query "所得税费用" --code "000792" --year 2025

# 7. 计算验证（估值完成后）
python tools/data_quality/calc_verifier.py --file "报告.md"

# 8. 质量评分（报告输出前）
python tools/quality_analyzer/report_quality_analyzer.py --file "报告.md"

# 9. 结束搜索计数
python tools/data_quality/search_counter.py --end
```

### 示例2: 批量分析历史报告质量

```bash
# 分析最近所有报告的质量
python tools/quality_analyzer/report_quality_analyzer.py \
  --dir "报告/2026-05-29/" \
  --pattern "*.md" \
  --output "tools/quality_analyzer/quality_reports/"
```

### 示例3: 导入年报到RAG知识库

```bash
# 导入年报PDF
python tools/quality_analyzer/annual_report_rag.py \
  --import-pdf "年报/盐湖股份_000792_2025年报.pdf" \
  --company "盐湖股份" --code "000792" --year 2025

# 查询关键数据
python tools/quality_analyzer/annual_report_rag.py \
  --query "套期保值 期货交易" --code "000792" --year 2025

# 提取财务摘要
python tools/quality_analyzer/annual_report_rag.py \
  --extract "000792" --year 2025
```

---

## 五、质量等级标准

| 等级 | 分数 | 说明 | 使用建议 |
|:---:|:---:|:---|:---|
| S | ≥95 | 卓越 | 可直接用于投资决策 |
| A | ≥85 | 优秀 | minor issues，微调后使用 |
| B | ≥70 | 合格 | 有明显缺陷，修正后使用 |
| C | ≥50 | 不合格 | 重大缺陷，不可直接用于投资决策 |
| D | <50 | 严重不合格 | 致命缺陷，完全不可采信 |

**5/29盐湖原报告评分**: C级（59分）——缺少audit_complete、红队对抗、利润重复计算检查
**5/29海螺原报告评分**: 预计C/D级——BPS错误、悲观PB>当前PB
**5/20锂矿V4.6评分**: S级（预计95+）——9轮迭代、9Agent审计、Python验算

---

## 六、故障排除

### 问题1: report_quality_analyzer.py 评分不准确
- **原因**: 报告类型识别错误（关键词匹配）
- **解决**: 在报告标题中明确标注报告类型（如"深度估值""Q1宏观"）

### 问题2: multi_source_validator.py 无法解析数值
- **原因**: 数值格式不标准（如"84.76亿元""-17.54亿"）
- **解决**: 使用标准数值格式（如84.76、-17.54）

### 问题3: annual_report_rag.py 无法导入PDF
- **原因**: PyMuPDF未安装
- **解决**: `pip install PyMuPDF`

### 问题4: YAML配置解析错误
- **原因**: 正则表达式中的特殊字符未正确转义
- **解决**: 所有pattern字段使用单引号包裹

---

## 七、版本历史

| 版本 | 日期 | 变更 |
|:---:|:---:|:---|
| v1.0 | 2026-05-30 | 初始部署：P0数据质量基础设施 + P1多源验证 + P2年报RAG + 质量分析引擎 |

---

*本体系基于2026-05-14至2026-05-29期间150+份报告的深度分析提炼而成*
*质量巅峰参考: 5/20锂矿V4.6_FINAL | 体系化巅峰参考: 5/24 Q1-Q5流水线*
