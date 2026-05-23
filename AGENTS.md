# Agent 工作规则

## 强制规则

- **每次完成任务后，如果工作目录中有任何文件变更（新建、修改、删除），必须立即执行 `git add -A && git commit` 将变更保存到本地 Git 仓库。**
- 提交信息格式：`存档: $(date +%Y-%m-%d) 简短描述`
- 如果提交因 git hooks 失败，使用 `git commit --no-verify` 跳过 hooks 完成保存。
