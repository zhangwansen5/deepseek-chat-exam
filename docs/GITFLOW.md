# Gitflow 规范

本项目采用简化的 Gitflow，`main`、`dev`、`feature/*` 三类分支，规则如下。

## 1. 分支定义

| 分支 | 说明 |
| --- | --- |
| `main` | 稳定分支，只接受来自 `dev` 的 PR 合并；**禁止直接修改、提交、推送、强推、删除** |
| `dev` | 集成分支，汇总所有已完成的 feature；**禁止直接提交**，只能由 `feature/*` 通过 `--no-ff` 合并进入 |
| `feature/<编号>-<名称>` | 单个任务分支，始终基于最新的 `dev` 创建，完成后合并回 `dev` 并删除 |

## 2. 强制规则

1. 开始任何任务前先确认当前分支：`git branch --show-current`，必须是 `feature/*`。
2. 不得在 `main` 或 `dev` 上编辑文件后提交；仓库提供 `.githooks/pre-commit` 钩子直接拒绝这两个分支上的提交：

   ```bash
   git config core.hooksPath .githooks
   ```

3. 一个 feature 分支只做一件事；合并回 `dev` 使用 `--no-ff` 保留合并记录，随后删除该 feature 分支。
4. `main` 的更新只能通过远程 PR（`dev → main`）完成；禁止本地 `git push origin main`。
5. 禁止对 `main`、`dev` 使用 `git push --force`。
6. 提交信息遵循 Conventional Commits：`feat(scope): ...`、`fix(scope): ...`、`docs: ...`、`test: ...`、`chore: ...`、`refactor: ...`。

## 3. 标准命令

```bash
# 新建任务分支（从 dev）
git checkout dev
git checkout -b feature/03-auth

# 开发过程中小步提交
git add -A
git commit -m "feat(auth): add register and login endpoints"

# 合并回 dev
git checkout dev
git merge --no-ff feature/03-auth -m "merge: feature/03-auth into dev"
git branch -d feature/03-auth

# 推送集成分支（远程可达时）
git push -u origin dev
```

## 4. 发布流程

1. 所有任务合并入 `dev`，完成测试与容器验证。
2. `git push -u origin dev`。
3. 在远程仓库创建 Pull Request：`dev → main`，标题 `release: DeepSeek Chat v1.0`，正文包含功能清单、测试记录与部署说明。
4. 检查通过后使用 **Create a merge commit** 合并，保留完整历史。
5. 合并后 `main` 与 `dev` 保持一致（若选择保留 `dev`）。

## 5. 远程 `main` 分支保护

在 GitHub 仓库 `Settings → Branches` 为 `main` 添加保护规则（或使用 `gh api` 配置）：

- Restrict pushes that create matching branches / 禁止直接 push（含管理员）
- Require a pull request before merging（合并必须经 PR）
- Require approvals（至少 1 个审批）
- Require branches to be up to date before merging
- Do not allow force pushes（禁止强推）
- Do not allow deletions（禁止删除分支）

## 6. 本次开发的分支记录

| 顺序 | 分支 | 内容 | 合并方式 |
| --- | --- | --- | --- |
| 0 | `main` | 仓库引导提交（README、.gitignore） | — |
| 1 | `feature/01-project-init` | 规格、计划、gitflow 文档、钩子 | `--no-ff` → `dev` |
| 2 | `feature/02-backend-core` | 后端工程与数据库层 | `--no-ff` → `dev` |
| 3 | `feature/03-auth` | 登录注册 | `--no-ff` → `dev` |
| 4 | `feature/04-conversations` | 会话管理 API | `--no-ff` → `dev` |
| 5 | `feature/05-backend-sse` | SSE 流式代理与 DeepSeek 集成 | `--no-ff` → `dev` |
| 6 | `feature/06-frontend-shell` | 前端工程、登录注册页、会话侧栏 | `--no-ff` → `dev` |
| 7 | `feature/07-streaming-ui` | SSE 客户端、Markdown 流式渲染、模型切换、深度思考与联网搜索前端展示 | `--no-ff` → `dev` |
| 8 | `feature/08-polish-tests` | 体验打磨、测试与文档同步 | `--no-ff` → `dev` |
| 9 | `feature/09-docker` | Dockerfile 与 compose | `--no-ff` → `dev` |
| 10 | `feature/10-release` | 文档收尾、PR 与保护规则 | `--no-ff` → `dev`，`dev → main` PR |

> 注：原计划的 `feature/08-thinking`、`feature/09-web-search` 已合并进 `feature/07-streaming-ui` 一并交付（详见 `docs/PLAN.md` 第 3 节说明）。
