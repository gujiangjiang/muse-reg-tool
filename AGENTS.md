# 仓库维护约定

## 任务跟踪

按任务复杂度拆分工作，使用本地 Todo 跟踪并逐项更新。任务拆解、执行步骤、临时 Todo 和 `task-*` 文件仅供本地使用，由 `.gitignore` 保护，不提交 GitHub。面向使用者和维护者的正式文档及 `docs/changelog.md` 应保留在仓库中。

## 提交

使用 Conventional Commits，标题格式为 `<type>: <中文简述>`。允许的类型为 `feat`、`fix`、`docs`、`style`、`refactor`、`perf`、`chore`。

每笔提交必须有详细正文：标题后空一行，逐条说明改动、涉及模块或文件，以及 `docs/changelog.md` 已同步、将在哪个版本统一记录，或本次无需更新的原因。通过两个 `-m` 参数分别提供标题和正文。

按功能与依赖组织小提交。导入上游代码时保留来源、原有署名和许可证，明确区分代码导入与本仓库维护改动。

## 验收与发布

默认使用离线测试和临时数据库进行验收。测试不得修改实际邮箱服务数据库或发起真实注册请求。

主要任务完成后，递增 `frontend/package.json` 与 `frontend/package-lock.json` 中的版本，同步 README 版本徽章及 `docs/changelog.md` 新版本小节。大重构或较大改动适当提升次版本号。验收通过后单独提交版本变动，再执行 `git push origin <当前分支>`。改写已发布历史必须有使用者明确授权。
