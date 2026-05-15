# 过程文件机制修复


# 过程文件机制修复

## 问题
1. ProcessContext 缺少 update_current() 和 promote_tmp_to_summary()
2. orchestrator.py 绕过 ProcessContext，使用独立函数写 current.md
3. tmp 完成后未升格为 summary

## 修复
1. analysis_logging.py: 新增 update_current()、promote_tmp_to_summary()
2. orchestrator.py: run_report_stage() 使用 ProcessContext.finalize()
3. update_current_md() 改为通过 ProcessContext 写入


---

- 来源 tmp: 2026-05-12_process_file_fix.md
- 升格时间: 2026-05-12T12:57:03.845812
