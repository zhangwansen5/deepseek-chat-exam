# DeepSeek Chat

一个使用 vibe coding 方式开发的 DeepSeek 聊天页面：**React 前端 + FastAPI 后端 + MySQL 数据库**，支持登录注册、SSE 流式对话、会话管理、深度思考、联网搜索、Markdown 流式渲染与模型切换，并通过 Docker Compose 一键部署。

## 功能特性

- **用户登录 / 注册**：用户名 + 密码，bcrypt 哈希存储，JWT 鉴权，登录态本地持久化
- **SSE 流式对话**：后端代理 DeepSeek Chat Completions 流式接口，前端逐 token 渲染
- **会话管理**：会话列表、新建会话、切换会话、重命名、删除，历史消息完整回放
- **深度思考**：开关控制 `thinking`，流式展示思考过程，结束后自动折叠并可展开
- **联网搜索**：开关控制 `deepseek_web_search` / `deepseek_read_url`，展示搜索进度与参考来源
- **Markdown 流式渲染**：GFM（表格、任务列表、删除线）、代码高亮、代码复制
- **模型切换**：手动切换 `DeepSeek Flash`（`deepseek-flash`）与 `DeepSeek V4 Pro`（`deepseek-v4-pro`）
- **容器化部署**：前端、后端、数据库三容器由 Docker Compose 编排

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | React 19、TypeScript、Vite、react-markdown、remark-gfm、rehype-highlight、lucide-react |
| 后端 | FastAPI、SQLAlchemy 2（async）、aiomysql、httpx、PyJWT、bcrypt、pydantic-settings |
| 数据库 | MySQL 8.0（utf8mb4） |
| 部署 | Docker 多阶段构建、Nginx、Docker Compose |

## 目录结构

```text
deepseek-chat-exam/
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── main.py          # 应用入口、lifespan、CORS、路由注册
│   │   ├── config.py        # 环境变量配置
│   │   ├── database.py      # 异步引擎、会话、建表
│   │   ├── models.py        # User / Conversation / Message
│   │   ├── schemas.py       # Pydantic 请求/响应模型
│   │   ├── security.py      # 密码哈希与 JWT
│   │   ├── deps.py          # 鉴权依赖
│   │   ├── api/             # auth / conversations / chat 路由
│   │   └── services/        # DeepSeek 流式代理、会话服务
│   ├── tests/               # pytest 测试
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── frontend/                # React 前端
│   ├── src/
│   │   ├── api/             # HTTP 客户端与 SSE 解析
│   │   ├── components/      # AuthPage / Sidebar / Composer / MarkdownContent ...
│   │   ├── hooks/           # useChat 等
│   │   └── lib/             # 类型与工具
│   ├── nginx.conf
│   ├── Dockerfile
│   └── package.json
├── docs/
│   ├── SPEC.md              # 规格设计文档
│   ├── PLAN.md              # 开发计划
│   └── GITFLOW.md           # 分支规范
├── .githooks/pre-commit     # 禁止在 main/dev 直接提交
├── docker-compose.yml
├── .env.example             # compose 环境变量模板
└── README.md
```

## 快速开始（Docker Compose）

前置条件：Docker Desktop / Docker Engine（含 Compose v2）、可访问 `api.deepseek.com` 的网络。

```bash
# 1. 准备环境变量
cp .env.example .env
# 编辑 .env，至少填写 DEEPSEEK_API_KEY，并建议修改 JWT_SECRET_KEY 与数据库密码

# 2. 构建并启动三个容器
docker compose up -d --build

# 3. 查看状态（三个服务均为 healthy / running）
docker compose ps
```

访问 <http://localhost:3000>，注册账号后即可开始对话。

| 服务 | 容器 | 端口 |
| --- | --- | --- |
| frontend（Nginx） | `deepseek-frontend` | `3000 → 80` |
| backend（Uvicorn） | `deepseek-backend` | `8000 → 8000`（`/docs` 可查看 OpenAPI） |
| db（MySQL 8） | `deepseek-db` | `3307 → 3306`（避免与本机 3306 冲突） |

停止：`docker compose down`；连同数据卷清理：`docker compose down -v`。

## 本地开发

### 1. 数据库

```bash
docker compose up -d db
```

或使用本机 MySQL 8：

```sql
CREATE DATABASE deepseek_chat CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'deepseek'@'%' IDENTIFIED BY 'deepseek';
GRANT ALL PRIVILEGES ON deepseek_chat.* TO 'deepseek'@'%';
FLUSH PRIVILEGES;
```

### 2. 后端

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # 填写 DEEPSEEK_API_KEY
uvicorn app.main:app --reload --port 8000
```

启动时自动建表。接口文档：<http://localhost:8000/docs>。

### 3. 前端

```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173，/api 代理到 127.0.0.1:8000
```

## 环境变量

### 后端 `backend/.env`

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 空（必填） | DeepSeek API Key，未配置时聊天接口返回 503 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | DeepSeek API 地址 |
| `DEEPSEEK_TIMEOUT_SECONDS` | `180` | 上游流式读取超时（秒） |
| `DATABASE_URL` | `mysql+aiomysql://deepseek:deepseek@127.0.0.1:3306/deepseek_chat?charset=utf8mb4` | MySQL 连接串 |
| `JWT_SECRET_KEY` | `dev-secret-change-me` | JWT 签名密钥，生产必须修改 |
| `JWT_EXPIRE_MINUTES` | `10080` | 令牌有效期（分钟），默认 7 天 |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | 允许的跨域来源，逗号分隔 |

### Compose 根目录 `.env`

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | — | 必填 |
| `MYSQL_ROOT_PASSWORD` | `rootpass` | MySQL root 密码 |
| `MYSQL_DATABASE` | `deepseek_chat` | 数据库名 |
| `MYSQL_USER` / `MYSQL_PASSWORD` | `deepseek` / `deepseek` | 应用数据库账号 |
| `JWT_SECRET_KEY` | `dev-secret-change-me` | JWT 密钥 |
| `FRONTEND_PORT` / `BACKEND_PORT` / `DB_PORT` | `3000` / `8000` / `3307` | 宿主机端口 |

> `.env` 已被 `.gitignore` 忽略，请勿提交任何真实密钥。

## 核心接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/register` | 注册并返回 JWT |
| POST | `/api/auth/login` | 登录并返回 JWT |
| GET | `/api/auth/me` | 当前用户信息 |
| GET / POST | `/api/conversations` | 会话列表 / 新建会话 |
| GET / PATCH / DELETE | `/api/conversations/{id}` | 会话详情（含消息）/ 重命名 / 删除 |
| POST | `/api/chat/stream` | SSE 流式对话（`meta` / `reasoning` / `content` / `tool` / `sources` / `done` / `error`） |
| GET | `/api/health` | 健康检查 |

完整协议见 [docs/SPEC.md](docs/SPEC.md)。

## 测试

```bash
# 后端（需要可用的 MySQL，测试库默认 deepseek_chat_test，可通过 TEST_DATABASE_URL 覆盖）
cd backend
pytest -q

# 前端类型检查与构建
cd frontend
npm run build
```

## 文档

- [docs/SPEC.md](docs/SPEC.md)：规格设计（架构、数据模型、API、DeepSeek 集成、前端设计、安全、部署、验收标准）
- [docs/PLAN.md](docs/PLAN.md)：开发计划（gitflow、任务分解、测试策略、里程碑、风险）
- [docs/GITFLOW.md](docs/GITFLOW.md)：分支规范与分支记录
- [docs/VERIFICATION.md](docs/VERIFICATION.md)：自动化测试、真实 API 联调、浏览器端到端与容器校验记录

## 已知说明

- 深度思考与联网搜索依赖 DeepSeek 官方接口参数：`thinking: {"type": "enabled"}`、`reasoning_effort: "high"`、`tools: [{"type": "deepseek_web_search"}, {"type": "deepseek_read_url"}]`；模型 ID 为 `deepseek-flash` 与 `deepseek-v4-pro`。
- 前端经 Nginx 同源代理访问 `/api`，SSE 已关闭代理缓冲；若自行改造反向代理，请保留 `proxy_buffering off` 与较长的 `proxy_read_timeout`。
- 密钥只应写入被 `.gitignore` 忽略的 `.env`（`backend/.env`、根目录 `.env`），`.env.example` 仅保留空占位符；`pre-commit` 钩子会拦截疑似密钥。

## Gitflow 约定

- `main`：稳定分支，**禁止直接修改、提交、推送**，只接受 `dev → main` 的 PR
- `dev`：集成分支，只接受 `feature/*` 的 `--no-ff` 合并
- `feature/<编号>-<名称>`：所有任务均基于 `dev` 创建，完成后合并回 `dev`

```bash
git config core.hooksPath .githooks   # 启用 pre-commit 钩子，拒绝在 main/dev 直接提交
```
