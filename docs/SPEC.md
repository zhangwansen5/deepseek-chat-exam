# DeepSeek Chat 规格设计文档（SPEC）

| 项目 | 内容 |
| --- | --- |
| 项目名称 | DeepSeek 聊天页面（deepseek-chat-exam） |
| 文档版本 | v1.0 |
| 编写日期 | 2026-12-23 |
| 技术栈 | React 19 + Vite + TypeScript / FastAPI + SQLAlchemy 2 + MySQL 8 / Docker Compose |
| 模型服务 | DeepSeek API（`deepseek-flash`、`deepseek-v4-pro`） |

---

## 1. 项目概述

### 1.1 背景与目标

使用 vibe coding 方式开发一套可用的 DeepSeek 聊天页面，覆盖从账号体系到流式对话、会话管理、深度思考、联网搜索、Markdown 流式渲染、模型切换，以及容器化部署的完整闭环。项目同时作为工程规范示例：先有规格与计划，再按 gitflow 在 feature 分支交付，最终通过 PR 合入受保护的 `main` 分支。

### 1.2 功能范围

| 编号 | 功能 | 说明 |
| --- | --- | --- |
| F1 | 用户登录 / 注册 | 用户名 + 密码注册，JWT 登录态，密码 bcrypt 加密存储，支持退出登录 |
| F2 | SSE 流式对话 | 后端代理 DeepSeek Chat Completions 流式接口，通过 SSE 向前端逐 token 推送 |
| F3 | 会话管理 | 会话列表、新建会话、删除会话、重命名会话、切换会话并加载历史消息 |
| F4 | 深度思考 | 开关控制 `thinking` 参数；前端流式展示思考过程（可折叠），与正文分离 |
| F5 | 联网搜索 | 开关控制 `deepseek_web_search` / `deepseek_read_url` 服务端工具；展示搜索进度与参考来源 |
| F6 | Markdown 流式渲染 | 回答边生成边渲染 Markdown（GFM 表格/任务列表/删除线、代码高亮、复制代码） |
| F7 | 模型切换 | 手动切换 `DeepSeek Flash`（`deepseek-flash`）与 `DeepSeek V4 Pro`（`deepseek-v4-pro`），历史消息按原模型回放 |
| F8 | 容器化部署 | 前端、后端各自 Dockerfile；docker compose 编排 frontend / backend / db 三个容器 |

### 1.3 非目标（本期不做）

- 邮箱验证、找回密码、第三方 OAuth 登录
- 多轮图片/文件上传（多模态）
- 对话分享、导出、消息编辑与重新生成
- 管理后台、计费与配额
- 多实例水平扩展（SSE 为单实例内直连上游，无共享队列）

---

## 2. 技术选型

| 层次 | 技术 | 选型理由 |
| --- | --- | --- |
| 前端 | React 19 + TypeScript + Vite | 生态成熟、构建快；类型约束降低联调成本 |
| Markdown | react-markdown + remark-gfm + rehype-highlight | 纯 React 渲染、默认不解析危险 HTML；支持 GFM 与 highlight.js 代码高亮 |
| 图标 | lucide-react | 轻量、风格统一 |
| 后端 | FastAPI + Uvicorn | 原生 async、SSE 友好、自动生成 OpenAPI 文档 |
| ORM / 驱动 | SQLAlchemy 2.x（async）+ aiomysql + cryptography | 异步访问 MySQL 8，兼容 `caching_sha2_password` |
| 鉴权 | PyJWT（HS256）+ bcrypt | 无状态 JWT，bcrypt 慢哈希存密码 |
| 上游调用 | httpx（AsyncClient 流式） | 直接消费 DeepSeek 的 SSE，完整保留 `reasoning_content`、`server_tool_event` 等扩展字段 |
| 配置 | pydantic-settings | 环境变量 / `.env` 统一管理，类型校验 |
| 数据库 | MySQL 8.0（utf8mb4） | 题目要求；JSON 字段存搜索来源与工具调用 |
| 测试 | pytest + pytest-asyncio + httpx ASGITransport | 后端接口与 SSE 流程自动化测试 |
| 部署 | Docker 多阶段构建 + Nginx + Docker Compose | 前端静态资源由 Nginx 托管并反向代理 `/api`；compose 编排三容器 |
| CI 辅助 | GitHub Actions（可选） | 运行后端测试与前端构建 |

---

## 3. 系统架构

```mermaid
flowchart LR
    subgraph Browser["浏览器"]
        UI["React SPA<br/>登录/注册 · 会话侧栏 · 聊天区 · 输入区"]
    end

    subgraph FrontendC["frontend 容器 (Nginx :80)"]
        NGX["静态资源托管<br/>/api/* 反向代理<br/>proxy_buffering off"]
    end

    subgraph BackendC["backend 容器 (Uvicorn :8000)"]
        API["FastAPI<br/>/api/auth · /api/conversations · /api/chat/stream"]
        SVC["DeepSeek 流式代理<br/>httpx AsyncClient"]
    end

    subgraph DBC["db 容器 (MySQL 8 :3306)"]
        DB[("users<br/>conversations<br/>messages")]
    end

    DS["DeepSeek API<br/>api.deepseek.com/chat/completions"]

    UI -- "HTTPS/HTTP: fetch + POST SSE" --> NGX
    NGX -- "HTTP/1.1" --> API
    API -- "SQLAlchemy async (aiomysql)" --> DB
    API -- "stream=true SSE" --> SVC
    SVC -- "Bearer DEEPSEEK_API_KEY" --> DS
```

**关键数据流（一次流式对话）**

1. 前端 `POST /api/chat/stream`（`fetch` + `ReadableStream`，携带 `Authorization: Bearer <JWT>`）。
2. 后端校验 JWT、会话归属与请求参数；写入 user 消息，并创建 `streaming` 状态的 assistant 占位消息；组装历史消息。
3. 后端向 DeepSeek 发起 `stream: true` 请求，逐行解析上游 SSE，将 `reasoning_content`、`content`、`server_tool_event` 转换为应用层 SSE 事件实时下发。
4. 上游结束后，后端把 `reasoning_content`、`content`、`sources`、`annotations`、`server_tool_calls`、`usage`、`status` 落库，并发送 `done` 事件。
5. 前端按事件类型增量更新消息状态：思考区流式折叠面板、搜索进度与来源、Markdown 正文按帧批量刷新。
6. 客户端中断（点击停止/关闭页面）时，后端在 `finally` 中把已生成的部分内容以 `stopped` 状态落库。

---

## 4. 数据模型

### 4.1 ER 图

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains

    USERS {
        bigint id PK
        varchar username UK
        varchar password_hash
        datetime created_at
    }
    CONVERSATIONS {
        bigint id PK
        bigint user_id FK
        varchar title
        datetime created_at
        datetime updated_at
    }
    MESSAGES {
        bigint id PK
        bigint conversation_id FK
        varchar role
        longtext content
        longtext reasoning_content
        varchar model
        boolean thinking_enabled
        boolean web_search_enabled
        json sources
        json annotations
        json server_tool_calls
        varchar status
        varchar error_message
        datetime created_at
    }
```

### 4.2 表结构

**users**

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | PK, AUTO_INCREMENT | 用户 ID |
| username | VARCHAR(32) | UNIQUE, NOT NULL | 登录名，2–32 位字母/数字/下划线/中文 |
| password_hash | VARCHAR(255) | NOT NULL | bcrypt 哈希 |
| created_at | DATETIME | NOT NULL | 创建时间（UTC） |

**conversations**

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | PK, AUTO_INCREMENT | 会话 ID |
| user_id | BIGINT | FK → users.id, ON DELETE CASCADE, INDEX | 归属用户 |
| title | VARCHAR(64) | NOT NULL, DEFAULT '新对话' | 会话标题，1–60 字符 |
| created_at | DATETIME | NOT NULL | 创建时间 |
| updated_at | DATETIME | NOT NULL, INDEX | 最近消息时间，用于列表排序 |

**messages**

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | PK, AUTO_INCREMENT | 消息 ID |
| conversation_id | BIGINT | FK → conversations.id, ON DELETE CASCADE, INDEX | 所属会话 |
| role | VARCHAR(16) | NOT NULL | `user` / `assistant` |
| content | LONGTEXT | NOT NULL | 正文（user 为提问，assistant 为回答 Markdown） |
| reasoning_content | LONGTEXT | NULL | 深度思考内容（仅 assistant） |
| model | VARCHAR(32) | NULL | 生成该消息使用的模型 ID |
| thinking_enabled | BOOL | NOT NULL DEFAULT FALSE | 该轮是否开启深度思考 |
| web_search_enabled | BOOL | NOT NULL DEFAULT FALSE | 该轮是否开启联网搜索 |
| sources | JSON | NULL | 联网搜索来源列表 `[{url,title,site_name,snippet,published_at,site_icon}]` |
| annotations | JSON | NULL | DeepSeek `url_citation` 引用标注（原样保存） |
| server_tool_calls | JSON | NULL | DeepSeek 服务端工具调用步骤（多轮联网对话需原样回传） |
| status | VARCHAR(16) | NOT NULL DEFAULT 'completed' | `streaming` / `completed` / `stopped` / `error` |
| error_message | VARCHAR(500) | NULL | 失败原因（脱敏后） |
| created_at | DATETIME | NOT NULL | 创建时间 |

> 建表方式：应用启动时通过 SQLAlchemy `Base.metadata.create_all` 幂等建表（`checkfirst=True`），并带数据库就绪重试。表结构演进后续可引入 Alembic。

### 4.3 数据约束

- 所有会话/消息查询必须带 `user_id = current_user.id` 条件，越权访问统一返回 404。
- 删除会话依赖数据库外键 `ON DELETE CASCADE` 级联删除消息（ORM 层同时配置 `cascade="all, delete-orphan"`）。
- 会话标题自动生成规则：取首条用户消息压缩空白后的前 30 个字符，超出追加 `…`。

---

## 5. 后端 API 规格

- 统一前缀：`/api`；请求/响应均为 JSON（SSE 除外），时间字段为 ISO-8601 UTC 字符串。
- 鉴权：除 `/api/health`、`/api/auth/register`、`/api/auth/login` 外均需 `Authorization: Bearer <access_token>`。
- 错误响应格式：`{"detail": "错误说明"}`（422 为 FastAPI 校验错误数组）。

### 5.1 健康检查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 返回 `{"status":"ok","database":"ok"}`；数据库不可用时 `503` |

### 5.2 认证 `/api/auth`

| 方法 | 路径 | 请求体 | 成功响应 | 错误 |
| --- | --- | --- | --- | --- |
| POST | `/register` | `{username, password}` | `201 {access_token, token_type:"bearer", user:{id, username, created_at}}` | 409 用户名已存在；422 参数不合法 |
| POST | `/login` | `{username, password}` | `200` 同上 | 401 用户名或密码错误 |
| GET | `/me` | — | `200 {id, username, created_at}` | 401 未登录/令牌失效 |

校验规则：`username` 去首尾空白后 2–32 位，仅允许字母、数字、下划线与中文；`password` 6–64 位。注册成功即返回令牌（自动登录）。

JWT：HS256，`sub` 为用户 ID 字符串，有效期默认 7 天（`JWT_EXPIRE_MINUTES`）。

### 5.3 会话 `/api/conversations`

| 方法 | 路径 | 请求体 | 成功响应 | 错误 |
| --- | --- | --- | --- | --- |
| GET | `` | — | `200 {items: ConversationSummary[]}`，按 `updated_at` 倒序 | 401 |
| POST | `` | `{title?}` | `201 ConversationSummary`，默认标题 `新对话` | 422 |
| GET | `/{id}` | — | `200 ConversationDetail`（含 `messages` 升序） | 404 |
| PATCH | `/{id}` | `{title}`（1–60 字符） | `200 ConversationSummary` | 404 / 422 |
| DELETE | `/{id}` | — | `204` 无响应体 | 404 |

```ts
type ConversationSummary = {
  id: number; title: string; created_at: string; updated_at: string; message_count: number;
};

type Message = {
  id: number; role: "user" | "assistant"; content: string;
  reasoning_content: string | null; model: string | null;
  thinking_enabled: boolean; web_search_enabled: boolean;
  sources: Source[] | null; annotations: unknown[] | null;
  status: "streaming" | "completed" | "stopped" | "error";
  error_message: string | null; created_at: string;
};

type Source = {
  url: string; title: string | null; site_name: string | null;
  snippet: string | null; published_at: string | null; site_icon: string | null;
};

type ConversationDetail = {
  id: number; title: string; created_at: string; updated_at: string; messages: Message[];
};
```

### 5.4 流式对话 `/api/chat/stream`

**请求**

```json
POST /api/chat/stream
Authorization: Bearer <JWT>
Content-Type: application/json

{
  "conversation_id": 12,
  "content": "用 Markdown 表格对比 TCP 与 UDP",
  "model": "deepseek-flash",
  "thinking": true,
  "web_search": false
}
```

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| conversation_id | int \| null | 为空时自动创建新会话；非空时必须属于当前用户，否则 404 |
| content | string | 去空白后 1–8000 字符 |
| model | enum | `deepseek-flash` \| `deepseek-v4-pro` |
| thinking | bool | 默认 `false`，是否开启深度思考 |
| web_search | bool | 默认 `false`，是否开启联网搜索 |

**响应**：`200 text/event-stream; charset=utf-8`，响应头附加 `Cache-Control: no-cache`、`X-Accel-Buffering: no`。若未配置 `DEEPSEEK_API_KEY`，在建立流之前返回 `503 {"detail": "服务端未配置 DEEPSEEK_API_KEY"}`。

**SSE 事件协议**（每条消息格式 `event: <name>\ndata: <JSON>\n\n`）

| 事件名 | 触发时机 | data 结构 |
| --- | --- | --- |
| `meta` | 流开始（已落库 user 消息与 assistant 占位） | `{conversation_id, title, user_message_id, assistant_message_id, model, thinking, web_search}` |
| `reasoning` | 收到 `delta.reasoning_content` | `{delta: string}` |
| `content` | 收到 `delta.content` | `{delta: string}` |
| `tool` | 收到 `choice.server_tool_event`（`step_reasoning_done` / `call_started` / `call_completed`） | 上游事件原样透传：`{type, step, call?}` |
| `sources` | 工具调用完成并携带来源时，下发累计去重后的来源列表 | `{sources: Source[]}` |
| `done` | 上游正常结束并落库完成 | `{message_id, status:"completed", finish_reason, usage}` |
| `error` | 上游返回错误/网络异常 | `{code, message}`；发送后流结束 |

**时序示例**

```text
event: meta
data: {"conversation_id":12,"title":"用 Markdown 表格对比 TCP 与 UDP","user_message_id":31,"assistant_message_id":32,"model":"deepseek-flash","thinking":true,"web_search":true}

event: reasoning
data: {"delta":"用户想要一个对比表格"}

event: tool
data: {"type":"call_started","step":0,"call":{"index":0,"id":"srvtoolu_...","type":"deepseek_web_search","kind":"search","action":{"type":"search","queries":["TCP UDP 区别"]},"status":"running"}}

event: tool
data: {"type":"call_completed","step":0,"call":{"index":0,"id":"srvtoolu_...","type":"deepseek_web_search","status":"completed","sources":[...]}}

event: sources
data: {"sources":[{"url":"https://...","title":"...","site_name":"...","snippet":"...","published_at":null,"site_icon":null}]}

event: content
data: {"delta":"| 特性 | TCP |"}

event: done
data: {"message_id":32,"status":"completed","finish_reason":"stop","usage":{"prompt_tokens":100,"completion_tokens":200,"total_tokens":300}}
```

**异常与边界**

| 场景 | 行为 |
| --- | --- |
| 上游非 200 | 读取错误体并映射为友好提示，发送 `error` 事件；assistant 消息标记 `error` 并保存 `error_message` |
| 上游连接失败 / 超时 | 发送 `error` 事件（`code: "upstream_unreachable"`），落库 `error` 状态 |
| 上游流中途断开 | 保留已累积内容，发送 `error` 事件并落库 `error` 状态 |
| 客户端主动停止 / 断开 | 生成器被取消，在 `finally`（`anyio.CancelScope(shield=True)`）中把已累积内容以 `stopped` 状态落库 |
| 上游返回 `[DONE]` | 落库并发送 `done` 事件 |

---

## 6. DeepSeek API 集成规格

依据官方文档（https://api-docs.deepseek.com/ ，2026-12 版）：

### 6.1 基础参数

- 端点：`POST {DEEPSEEK_BASE_URL}/chat/completions`，默认 `https://api.deepseek.com`。
- 鉴权：`Authorization: Bearer ${DEEPSEEK_API_KEY}`。
- 模型：`deepseek-flash`、`deepseek-v4-pro`。
- 始终 `stream: true`。

### 6.2 深度思考

| 用户开关 | 请求参数 |
| --- | --- |
| 开启 | `"thinking": {"type": "enabled"}`，`"reasoning_effort": "high"` |
| 关闭 | `"thinking": {"type": "disabled"}`（`thinking` 显式指定时优先于 `reasoning_effort`） |

- 思考内容从 `choices[0].delta.reasoning_content` 读取，通过 `reasoning` 事件下发。
- 前端把思考内容与正文分区展示，思考结束后自动折叠为「已深度思考（用时 X 秒）」，可手动展开。

### 6.3 联网搜索

- 开启时追加：

```json
"tools": [
  {"type": "deepseek_web_search"},
  {"type": "deepseek_read_url"}
]
```

- 不启用 `web_search_options`（与上述工具同时声明会返回 400），不指定 `tool_choice`。
- 流式扩展字段 `choices[0].server_tool_event`（`step_reasoning_done` / `call_started` / `call_completed`）透传为 `tool` 事件，前端展示「正在搜索：…」「正在阅读：…」进度。
- 末帧 `delta.server_tool_calls` 与 `delta.annotations` 原样保存；来源由 `call.sources`（搜索）与 `call.page`（读链）汇总去重。
- 深度思考与联网搜索可同时开启（多步搜索-思考循环，所有步骤的思考按顺序进入 `reasoning_content`）。

### 6.4 多轮上下文

- `user` 消息：`{role:"user", content}`。
- `assistant` 消息：`{role:"assistant", content}`；
  - 当本轮请求携带 `tools`（联网搜索开启）时，额外回传该消息保存的 `reasoning_content`（非空时）与 `server_tool_calls`（原样、不修改），以保留已读页面与工具上下文；
  - 未携带 `tools` 时只回传 `content`。
- 跳过正文为空且状态非 `completed` 的 assistant 消息。
- 只取当前会话历史，按消息 ID 升序。

### 6.5 错误映射

| 上游状态/异常 | 前端提示 |
| --- | --- |
| 400 | 请求参数有误，请调整后重试（附上游 message 摘要） |
| 401 | DeepSeek API Key 无效，请检查服务端配置 |
| 402 | DeepSeek 账户余额不足，请充值后重试 |
| 429 | 请求过于频繁，请稍后重试 |
| 5xx | DeepSeek 服务暂时不可用，请稍后重试 |
| 连接失败/超时 | 无法连接 DeepSeek 服务，请检查网络后重试 |

---

## 7. 前端设计

### 7.1 页面与路由

单页应用，无路由库：

- 未登录 → 渲染 `AuthPage`（登录 / 注册切换）。
- 已登录 → 渲染 `ChatApp`（侧栏 + 聊天区）。
- 登录态持久化在 `localStorage`（`ds_token`、`ds_user`）；任何接口返回 401 时清空并回到登录页。

### 7.2 组件树

```text
App
├── AuthPage                     登录/注册卡片（Tab 切换、校验、错误提示、加载态）
└── ChatApp
    ├── Sidebar                  品牌 Logo、新建会话、会话列表（重命名/删除）、用户信息与退出
    │   ├── ConversationItem     标题、时间、悬浮操作按钮；重命名行内输入 / 删除确认
    │   └── ConfirmDialog
    ├── ChatHeader               当前标题、模型徽标、移动端侧栏开关
    ├── MessageList
    │   ├── EmptyState           欢迎语 + 示例问题卡片（点击填入输入框）
    │   └── MessageItem
    │       ├── ReasoningBlock   深度思考折叠面板（流式状态、耗时、Markdown 渲染）
    │       ├── SearchPanel      搜索/读链进度 + 来源列表（favicon、站点、标题、摘要，外链新窗口）
    │       ├── MarkdownContent  react-markdown + remark-gfm + rehype-highlight；代码块复制
    │       └── MessageActions   复制回答、模型标签、停止/错误状态提示
    └── Composer
        ├── 自适应高度 textarea（Enter 发送，Shift+Enter 换行）
        ├── ThinkingToggle       「深度思考」开关
        ├── WebSearchToggle      「联网搜索」开关
        ├── ModelSelector        「DeepSeek Flash」/「DeepSeek V4 Pro」下拉切换
        └── SendButton / StopButton
```

### 7.3 状态设计

- `ChatApp`：`conversations`、`activeId`、`messages`、`loadingMessages`、`streaming`、`streamError`。
- `settings`（持久化到 `localStorage` 的 `ds_settings`）：`model`（默认 `deepseek-flash`）、`thinking`（默认 `false`）、`webSearch`（默认 `false`）。
- 流式期间，对当前 assistant 消息的增量更新通过 `requestAnimationFrame` 合批刷新（约每帧最多一次 `setState`），避免逐 token 触发 Markdown 重解析导致卡顿；`tool` / `sources` / `done` / `error` 等控制事件立即刷新。
- 生成过程中禁止再次发送；可点击停止按钮（`AbortController`）中止请求，保留已生成的部分内容并标记为「已停止」。

### 7.4 SSE 客户端解析

- 使用 `fetch` + `POST` + `ReadableStream`（`EventSource` 不支持 POST 与自定义 Header）。
- `TextDecoder` 流式解码，按 `\n\n` 切分事件块；兼容 `\r\n` 与多行 `data:`；忽略以 `:` 开头的注释行。
- 根据 `event:` 分发到 `meta / reasoning / content / tool / sources / done / error` 处理器。
- 非 2xx 响应：解析 `detail` 抛出错误，在界面上以 Toast/消息错误态展示。

### 7.5 关键交互

| 场景 | 行为 |
| --- | --- |
| 注册 / 登录 | 表单校验（用户名 2–32 位、密码 6–64 位、注册需两次密码一致）；成功后写入 token 并进入聊天页 |
| 新建会话 | 调用 `POST /api/conversations` 创建「新对话」，置顶并选中，展示空状态；若当前会话已是空会话则直接复用 |
| 切换会话 | 拉取会话详情，渲染历史消息（含思考内容、来源、模型标签）；流式生成中禁止切换（或先停止） |
| 重命名 | 侧栏行内编辑或顶部标题点击编辑，Enter/失焦提交，Esc 取消，空标题不提交，最长 60 字符 |
| 删除 | 确认弹窗；删除当前会话后回到空状态（自动选中列表第一条或显示空状态） |
| 自动标题 | 首条消息发送后，后端把「新对话」替换为消息摘要，`meta` 事件携带新标题，侧栏与顶部即时更新 |
| 停止生成 | 中止请求，消息标记为已停止，保留已输出内容；后端同样落库 `stopped` |
| 错误提示 | 登录/注册错误在表单内展示；流式错误在 assistant 消息气泡内以红色提示条展示 |

### 7.6 视觉规范

- 品牌主色 `#4D6BFE`，页面背景 `#FFFFFF`，侧栏 `#F9FAFB`，用户气泡 `#EFF6FF`，正文 `#1F2937`。
- 字体：系统字体栈（`-apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif`）。
- 响应式：宽度 < 860px 时侧栏变为抽屉（带遮罩），输入区与消息区自适应。
- 代码块：深色背景 + highlight.js 语法高亮 + 语言标签 + 复制按钮；表格支持横向滚动；链接新窗口打开并带 `rel="noopener noreferrer"`。

---

## 8. 安全设计

| 风险 | 措施 |
| --- | --- |
| 密码泄露 | bcrypt 加盐哈希；接口与日志永不回显密码 |
| 令牌伪造 / 过期 | HS256 + 强随机 `JWT_SECRET_KEY`（生产必须通过环境变量覆盖默认值）；`exp` 校验 |
| 越权访问会话 | 所有会话/消息操作强制 `user_id` 过滤，越权返回 404 |
| XSS | react-markdown 默认不渲染原始 HTML；链接 `target="_blank" rel="noopener noreferrer"`；不使用 `dangerouslySetInnerHTML` |
| SQL 注入 | SQLAlchemy 参数化查询 |
| API Key 泄露 | 仅存于后端环境变量 / `.env`，`.env` 被 `.gitignore` 忽略；错误信息不回显 Key |
| CSRF | 使用 `Authorization` 头而非 Cookie，天然规避 |
| 输入滥用 | 内容长度、标题长度、用户名/密码规则由 Pydantic 校验 |
| 错误信息泄露 | 上游错误详情只写日志，前端仅收到映射后的友好提示 |
| CORS | 通过 `CORS_ORIGINS` 白名单配置（生产同源经 Nginx 代理，可留空） |

---

## 9. 部署设计

### 9.1 容器

| 服务 | 镜像/构建 | 端口 | 说明 |
| --- | --- | --- | --- |
| db | `mysql:8.0` | 3306（可映射 3307:3306） | utf8mb4；命名卷 `mysql_data` 持久化；healthcheck `mysqladmin ping` |
| backend | `./backend/Dockerfile`（python:3.12-slim） | 8000 | 依赖 `db` 健康后启动；healthcheck 访问 `/api/health` |
| frontend | `./frontend/Dockerfile`（node:22-alpine 构建 → nginx:1.27-alpine） | 80 → 宿主 3000 | 托管静态资源；`/api/` 反代至 `backend:8000`，关闭缓冲以支持 SSE |

### 9.2 Compose 环境变量（根目录 `.env`，参考 `.env.example`）

| 变量 | 说明 |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek API Key（必填） |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com` |
| `MYSQL_ROOT_PASSWORD` / `MYSQL_DATABASE` / `MYSQL_USER` / `MYSQL_PASSWORD` | 数据库初始化参数 |
| `JWT_SECRET_KEY` | JWT 签名密钥（生产必须修改） |
| `FRONTEND_PORT` / `BACKEND_PORT` / `DB_PORT` | 宿主机映射端口，默认 `3000` / `8000` / `3307` |

启动：`docker compose up -d --build`，访问 `http://localhost:3000`。

### 9.3 本地开发

- 数据库：`docker compose up -d db`（或本机 MySQL 8，创建库 `deepseek_chat` 与账号）。
- 后端：`cd backend && python -m venv .venv && pip install -r requirements.txt`，复制 `.env.example` 为 `.env` 并填写 `DEEPSEEK_API_KEY`，`uvicorn app.main:app --reload --port 8000`。
- 前端：`cd frontend && npm install && npm run dev`（Vite 将 `/api` 代理到 `http://127.0.0.1:8000`）。

---

## 10. 验收标准

| 评分项 | 验收方式 |
| --- | --- |
| 前后端初始化与配置 | 前端 React+Vite+TS 可构建；后端 FastAPI 可启动；MySQL 8 建表成功 |
| 规格设计文件 / 计划文档 | `docs/SPEC.md`、`docs/PLAN.md` 存在且与实现一致 |
| gitflow | `main` 仅有引导提交；所有开发在 `feature/*`（基于 `dev`）完成并 `--no-ff` 合入 `dev`；`git log --graph` 可追溯 |
| 推送 dev + PR 合入 main | 远程存在 `dev` 与由 `dev → main` 的 PR，合并后 `main` 包含全部功能 |
| main 分支保护 | 远程 `main` 禁止直接推送、禁止删除、禁止强制推送，合并必须经 PR |
| 登录注册 | 注册→自动登录→退出→登录；重复用户名 409；错误密码 401；刷新页面保持登录；受保护接口未登录 401 |
| SSE 流式 + Markdown 渲染 | 回答逐字出现，标题/列表/表格/代码块/引用等随流正确渲染，代码高亮与复制可用 |
| 深度思考 | 开启后先流式展示思考内容，结束后折叠并可展开；关闭后无思考区 |
| 联网搜索 | 开启后展示搜索/读链进度与来源列表，回答引用来源；关闭后不触发搜索工具 |
| 会话管理 | 新建、列表、切换（历史消息完整回放）、重命名、删除均正常且持久化 |
| 模型切换 | 输入区可切换 Flash / V4 Pro，请求体 `model` 与界面标签一致，历史消息显示所用模型 |
| 容器化 | `docker compose up -d --build` 后三容器健康，`http://localhost:3000` 全功能可用 |
| 自动化测试 | `pytest` 全部通过；`npm run build` 无 TypeScript 错误 |
