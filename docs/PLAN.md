# DeepSeek Chat 开发计划（PLAN）

| 项目 | 内容 |
| --- | --- |
| 项目名称 | DeepSeek 聊天页面（deepseek-chat-exam） |
| 计划版本 | v1.0 |
| 编写日期 | 2026-12-23 |
| 关联文档 | `docs/SPEC.md` |

---

## 1. 开发方式与原则

1. **Spec 先行**：功能范围、接口、数据模型、验收标准先写入 `docs/SPEC.md`，再写代码。
2. **小步提交**：每个任务在独立 feature 分支上完成，提交信息遵循 Conventional Commits（`feat:` / `fix:` / `docs:` / `chore:` / `test:` / `refactor:`）。
3. **完成定义（DoD）**：代码可运行 + 自动化测试或明确的手工验证步骤通过 + 无未使用/调试代码 + 文档同步更新。
4. **凭据不入库**：`DEEPSEEK_API_KEY`、数据库密码、`JWT_SECRET_KEY` 只存在于本地 `.env` 或部署环境变量；仓库仅提交 `.env.example`。
5. **Agent 纪律**：Agent 不得在 `main` 或 `dev` 上直接开发或提交；所有改动只发生在 `feature/*` 分支，经合并后才进入 `dev`。

---

## 2. Gitflow 规范

### 2.1 分支模型

| 分支 | 用途 | 谁可以写入 | 生命周期 |
| --- | --- | --- | --- |
| `main` | 稳定发布分支，始终可部署 | 禁止直接推送/提交；仅通过从 `dev` 发起的 PR 合并 | 永久 |
| `dev` | 集成分支，汇总已完成的功能 | 仅通过 `feature/*` 合并（`--no-ff`）；Agent 不直接提交 | 永久 |
| `feature/<编号>-<名称>` | 单个任务的开发分支 | 对应任务的 Agent / 开发者 | 合并后删除 |

历史中仅存在一条例外：仓库初始化时在 `main` 上创建引导提交（README、`.gitignore`），随后切出 `dev`。此后不再直接改动 `main`。

### 2.2 工作流

```text
main ──●──────────────────────────────●─────────────── (PR: dev → main，合并提交)
         \                            /
          ●────────────────●─────────●  dev
           \              / \       /
            ●─ feature/01 ─●  ●─ feature/02 ─● ...  （--no-ff 合并后删除 feature 分支）
```

每个任务的标准步骤：

```bash
# 1. 基于 dev 创建 feature 分支
git checkout dev
git pull --ff-only origin dev            # 首次推送后可省略
git checkout -b feature/03-auth

# 2. 开发并小步提交
git add <files>
git commit -m "feat(auth): add register and login endpoints"

# 3. 合并回 dev（保留分支拓扑）
git checkout dev
git merge --no-ff feature/03-auth -m "merge: feature/03-auth into dev"
git branch -d feature/03-auth

# 4. 推送 dev（远程可达时）
git push -u origin dev
```

### 2.3 提交信息规范

`<type>(<scope>): <subject>`，例如：

- `docs: add spec and development plan`
- `feat(backend): add JWT authentication and user endpoints`
- `feat(chat): stream reasoning and content over SSE`
- `feat(web): render markdown incrementally during streaming`
- `chore(docker): add compose with frontend, backend and mysql`
- `fix(chat): persist partial answer when client aborts stream`

### 2.4 远程仓库与保护规则

- 远程仓库：`origin`（GitHub，`main` 与 `dev` 两个长期分支推送至远程）。
- `main` 分支保护：
  - 禁止直接推送（包括管理员），禁止强制推送，禁止删除；
  - 所有变更必须通过 Pull Request 合入；
  - 至少 1 个审批（个人仓库场景下由仓库所有者自审/PR 检查通过）；
  - 要求分支与最新 `main` 同步。
- 功能全部完成后：推送 `dev` → 创建 `dev → main` 的 PR（附功能清单与验证记录）→ 合并。
- 本机已配置 `core.hooksPath=.githooks`，`pre-commit` 钩子拒绝在 `main` 与 `dev` 上的直接提交，从本地层面强制执行上述规则。

---

## 3. 任务分解

| # | 分支 | 范围 | 主要交付物 | 依赖 | 验收 |
| --- | --- | --- | --- | --- | --- |
| 01 | `feature/01-project-init` | 规格与计划、仓库规范 | `docs/SPEC.md`、`docs/PLAN.md`、`.gitignore`、`.githooks/`、README | — | 文档评审通过；钩子生效 |
| 02 | `feature/02-backend-core` | 后端工程初始化、配置、数据库、模型 | `backend/`：`app/main.py`、`config.py`、`database.py`、`models.py`、`schemas.py`、`/api/health` | 01 | 服务启动、连接 MySQL 并建表、测试通过 |
| 03 | `feature/03-auth` | 登录注册 | `security.py`、`deps.py`、`api/auth.py`、`tests/test_auth.py` | 02 | 注册/登录/me/重复用户名/错误密码/未授权用例通过 |
| 04 | `feature/04-conversations` | 会话管理后端 | `api/conversations.py`、`services/conversations.py`、`tests/test_conversations.py` | 03 | 增删改查、归属校验、级联删除用例通过 |
| 05 | `feature/05-backend-sse` | SSE 流式对话代理 | `services/deepseek.py`、`api/chat.py`、`tests/test_chat.py`（Mock 上游） | 04 | 思考/正文/工具事件/落库/中断/错误映射用例通过 |
| 06 | `feature/06-frontend-shell` | 前端工程初始化、登录注册页、聊天壳 | `frontend/`：Vite 配置、`api/client.ts`、`AuthPage`、`ChatApp` 布局、`Sidebar`、`Composer`、`ChatHeader` | 03 | 登录/注册/退出/持久化可用；会话列表增删改可用 |
| 07 | `feature/07-streaming-ui` | SSE 客户端、Markdown 流式渲染、模型切换、深度思考与联网搜索前端展示 | `api/chat.ts`（SSE 解析）、`useChat` 流式状态机、`MessageList`、`MessageItem`、`MarkdownContent`、`ReasoningBlock` 与 `SearchPanel` 视图、流式合批刷新 | 05、06 | 流式回答逐字渲染、GFM/代码高亮/复制、停止生成、模型切换、思考折叠展开、搜索进度与来源展示正确 |
| 08 | `feature/08-polish-tests` | 体验打磨、文档同步与全量验证 | 响应式、空态、错误态、加载态、快捷键、后端测试补全、前端构建检查、README / PLAN / GITFLOW 同步 | 07 | 全部自动化测试通过；浏览器端到端验收清单全过 |
| 09 | `feature/09-docker` | 容器化 | `backend/Dockerfile`、`frontend/Dockerfile`、`frontend/nginx.conf`、`docker-compose.yml`、根 `.env.example`、`.dockerignore`、部署文档 | 08 | `docker compose up -d --build` 三容器健康，端到端可用 |
| 10 | `feature/10-release` | 发布与远程流程 | README 最终版、推送 `dev`、创建并合并 `dev → main` PR、配置 `main` 保护 | 09 | 远程分支、PR、保护规则符合第 2.4 节 |

> 计划调整说明：原计划中「深度思考」「联网搜索」拆分为 08、09 两个独立的前端分支。实际开发时，两者共用 `MessageItem` 的渲染结构与 `useChat` 的流式事件处理，拆分会造成同一文件的反复改写，因此合并进 `feature/07-streaming-ui` 一次交付；后端对应能力已在 `feature/05-backend-sse` 中完成并通过测试。后续任务编号顺延为 08–10。

### 3.1 任务 02 明细（后端核心）

- `app/config.py`：`pydantic-settings` 读取 `DATABASE_URL`、`JWT_SECRET_KEY`、`JWT_ALGORITHM`、`JWT_EXPIRE_MINUTES`、`DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_TIMEOUT_SECONDS`、`CORS_ORIGINS`。
- `app/database.py`：`create_async_engine`、`async_sessionmaker`、`get_db` 依赖、`init_db()`（等待数据库就绪重试 + `create_all`）。
- `app/models.py`：`User`、`Conversation`、`Message`（字段见 SPEC 第 4 节）。
- `app/schemas.py`：鉴权、会话、消息、聊天请求的 Pydantic 模型。
- `app/main.py`：FastAPI 应用、lifespan 调 `init_db()`、CORS、路由注册、`/api/health`。
- 测试使用独立测试库（`deepseek_chat_test`），每个用例前重建表。

### 3.2 任务 05 明细（SSE 代理）

- 构造上游请求：模型、`thinking`、`reasoning_effort`、`tools`、messages。
- 逐行读取上游流：拼接多行 `data:`，处理 `[DONE]`，解析 JSON。
- 提取：`delta.reasoning_content`、`delta.content`、`choice.server_tool_event`、`delta.server_tool_calls`、`delta.annotations`、`finish_reason`、`usage`。
- 转换为应用 SSE 事件；来源去重合并；异常统一映射。
- 落库助手消息；`anyio.CancelScope(shield=True)` 保证中断时也能保存 `stopped` 状态。
- 测试用 `httpx.MockTransport` 模拟 DeepSeek 上游，覆盖：普通流、思考流、工具事件与来源、上游 401/429/500、连接失败、客户端取消。

### 3.3 任务 06–07 明细（前端）

- `lib/sse.ts`：fetch POST + ReadableStream 的 SSE 解析器（处理跨 chunk 边界、`\r\n`、多行 data）。
- `hooks/useChat.ts`：会话与消息状态、发送流程、rAF 合批更新、AbortController。
- `components/MarkdownContent.tsx`：react-markdown + remark-gfm + rehype-highlight，代码块组件（语言标签 + 复制）。
- `components/ReasoningBlock.tsx`：思考中自动展开并显示「思考中…」，正文开始后自动折叠为「已深度思考（用时 X 秒）」。
- `components/SearchPanel.tsx`：展示当前工具调用（搜索查询/读取链接）与已完成来源列表。
- 样式：原生 CSS（`index.css` + 组件级 `className`），设计变量集中定义。

---

## 4. 测试策略

| 层次 | 工具 | 覆盖点 |
| --- | --- | --- |
| 后端单元/接口测试 | pytest、pytest-asyncio、httpx `ASGITransport` | 健康检查、注册/登录/鉴权、会话 CRUD 与越权、SSE 全事件、上游异常、中断保存 |
| 后端集成验证 | 真实 MySQL 8 + 真实 DeepSeek API | 启动、建表、注册、对话、思考、搜索、落库核查 |
| 前端构建 | `tsc -b && vite build` | 类型与打包无错误 |
| 端到端手工/脚本验证 | 浏览器或脚本请求经 Nginx 代理 | 登录注册、流式渲染、思考、搜索、会话管理、模型切换 |
| 容器验证 | `docker compose up -d --build`、`docker compose ps`、`curl` | 三容器 healthy、经 `http://localhost:3000` 完成上述流程 |

Mock 上游流测试样例（思考 + 搜索 + 正文）：

```text
data: {"choices":[{"delta":{"reasoning_content":"先思考"}}]}
data: {"choices":[{"delta":{},"server_tool_event":{"type":"step_reasoning_done","step":0}}]}
data: {"choices":[{"delta":{},"server_tool_event":{"type":"call_started","step":0,"call":{"index":0,"id":"c1","type":"deepseek_web_search","kind":"search","action":{"type":"search","queries":["DeepSeek V4"]},"status":"running"}}}]}
data: {"choices":[{"delta":{},"server_tool_event":{"type":"call_completed","step":0,"call":{"index":0,"id":"c1","type":"deepseek_web_search","status":"completed","sources":[{"type":"url","url":"https://example.com","title":"Example"}]}}}]}
data: {"choices":[{"delta":{"content":"# 标题\n"}}]}
data: {"choices":[{"delta":{"content":"正文"},"finish_reason":"stop","server_tool_calls":[...],"annotations":[...]}],"usage":{"prompt_tokens":10,"completion_tokens":20,"total_tokens":30}}
data: [DONE]
```

---

## 5. 里程碑与时间安排

| 阶段 | 任务 | 预计 |
| --- | --- | --- |
| M1 规范与设计 | 01 | 第 1 天上午 |
| M2 后端 | 02 → 05 | 第 1 天下午 – 第 2 天 |
| M3 前端 | 06 → 07 | 第 2 天 – 第 3 天 |
| M4 打磨与验证 | 08 | 第 4 天 |
| M5 容器化与发布 | 09 → 10 | 第 4 天 – 第 5 天 |

---

## 6. 风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 本机无 Docker 守护进程 / 镜像拉取慢 | 无法实测 compose | 启动 Docker Desktop；镜像使用国内可访问源或代理；先单测各 Dockerfile 再整体 compose |
| 本机无法直连 github.com | 推送与 PR 受阻 | 先完成全部本地分支与合并；网络恢复或配置代理后执行推送与 PR；保护规则用 API/网页完成 |
| 未提供 `DEEPSEEK_API_KEY` | 无法真实联调 | 先用 Mock 上游跑通全链路；用户写入 `backend/.env` 后做真实联调 |
| 上游接口字段与预期有差异 | 流解析失败 | 严格按官方文档实现；解析保持容错（未知字段忽略、事件缺失不报错）；保留原始错误日志 |
| 流式 Markdown 渲染卡顿 | 体验差 | rAF 合批更新；消息组件 memo；代码高亮仅作用于已闭合或整段文本 |
| 客户端中断导致孤儿 `streaming` 消息 | 历史显示异常 | 生成器 `finally` 中 shield 写入 `stopped`；加载历史时把残留 `streaming` 视为 `stopped` 展示 |

---

## 7. 验收与发布清单

- [x] 所有 feature 分支由 `dev` 切出，使用 `--no-ff` 合回 `dev`，合并后删除
- [x] `main` 在引导提交之后没有任何直接提交
- [x] `pytest` 全量通过（29 passed）；`npm run build` 通过
- [x] 手工/浏览器验收 SPEC 第 10 节全部功能项（记录见 `docs/VERIFICATION.md`）
- [ ] `docker compose up -d --build` 三容器 healthy，经前端入口全功能验证（`docker compose config` 已通过；已重装 Docker Desktop、启用 WSL2 并安装 WSL 3.0.5，Windows 要求重启后虚拟化生效，待重启后实测，详见 `docs/VERIFICATION.md` 第 5 节）
- [x] 推送 `dev` 到远程（https://github.com/zhangwansen5/deepseek-chat-exam）
- [x] 创建 `dev → main` PR 并合并（PR #1：https://github.com/zhangwansen5/deepseek-chat-exam/pull/1）
- [x] 远程 `main` 已开启分支保护（禁止直接推送含管理员、禁止强推、禁止删除、合并必须经 PR）
- [x] 仓库内无 `.env`、无真实密钥（`git log --all -p` 扫描 0 命中）
