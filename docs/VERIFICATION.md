# 验证记录（VERIFICATION）

| 项目 | 内容 |
| --- | --- |
| 验证日期 | 2026-12-23 |
| 代码版本 | `dev` 分支（`feature/10-release` 合入前） |
| 本机环境 | Windows 11、Node.js 24.13、Python 3.14.4、MySQL 8.0.12（本地实例）、Docker CLI 29.7.2 / Compose v5.3.1 |

---

## 1. 后端自动化测试

命令：`cd backend && pytest`

结果：**29 passed**（测试库 `deepseek_chat_test`，上游 DeepSeek 使用 `httpx.MockTransport` 模拟，不消耗真实额度）。

| 测试文件 | 用例数 | 覆盖点 |
| --- | --- | --- |
| `tests/test_health.py` | 1 | `/api/health` 返回 `{"status":"ok","database":"ok"}` |
| `tests/test_auth.py` | 6 | 注册返回 JWT 与用户信息、重复用户名 409、参数校验 422、登录成功/密码错误/用户不存在、密码在库中为 bcrypt 哈希、`/me` 鉴权（无令牌/伪造令牌/非 Bearer） |
| `tests/test_conversations.py` | 5 | 未登录 401、创建/列表排序/详情/重命名/删除完整流程、重命名校验（空/超长/不存在）、跨用户越权 404、删除会话级联删除消息 |
| `tests/test_chat.py` | 17 | 未登录 401、未配置 Key 返回 503、请求校验、越权会话 404、基础流式（content 事件、落库、模型参数、SSE 响应头）、深度思考流（`reasoning_content` 与 `reasoning_effort`）、联网搜索（`tools`、`tool`/`sources` 事件、来源去重、`server_tool_calls`/`annotations` 落库、多轮上下文回传规则）、上游 400/401/402/429/500 错误映射、连接失败映射、自动标题规则、客户端断开时部分内容以 `stopped` 落库、历史消息构造、来源累加器 |

## 2. 前端类型检查与构建

命令：`cd frontend && npm run build`（`tsc -b && vite build`）

结果：通过，无 TypeScript 错误。产物：`dist/index.html`、`dist/assets/index-*.css`（约 24.5 kB）、`dist/assets/index-*.js`（约 591 kB，gzip 约 181 kB）。

## 3. 真实 DeepSeek API 联调

使用真实 `DEEPSEEK_API_KEY`（仅存放于本地 `.env`，不入库）验证：

| 场景 | 结果 |
| --- | --- |
| `deepseek-flash` 普通流式 | 正常返回 `content` 增量与 `usage`，`finish_reason=stop` |
| `deepseek-flash` + 深度思考 | 返回 `reasoning_content` 与 `content` 两类增量，`thinking={"type":"enabled"}`、`reasoning_effort=high` |
| `deepseek-flash` + 联网搜索（含深度思考） | 返回 `server_tool_event`（`step_reasoning_done` / `call_started` / `call_completed`）、`sources`、`annotations`、`server_tool_calls` |
| `deepseek-v4-pro` 普通/深度思考 | 正常返回，模型切换生效 |
| 多轮联网搜索追问 | 第 2 轮携带上一轮 `reasoning_content` 与 `server_tool_calls` 原样回传，上游正常响应，无报错 |
| 同一会话内切换模型与开关 | 第 1/2 轮 `deepseek-flash` + 思考 + 搜索，第 3 轮 `deepseek-v4-pro` 无思考无搜索，落库消息的 `model`、`thinking_enabled`、`web_search_enabled` 均正确 |

## 4. 浏览器端到端验证

工具：Playwright（`playwright-core` 驱动本机 Microsoft Edge，无头模式），分别针对 **Vite 开发服务器** 与 **生产构建（静态服务器 + `/api` 反向代理）** 执行，两次全部通过。

| 步骤 | 验证结果 |
| --- | --- |
| 注册校验 | 两次密码不一致时表单提示「两次输入的密码不一致」 |
| 注册并进入聊天页 | 成功进入空状态页（欢迎语 + 示例卡片） |
| 发送 Markdown 提问 | 回答流式增长；结束后 DOM 中存在标题、列表、表格、引用与代码块；代码块内含 highlight.js 高亮 `span`；「复制代码」可用 |
| 深度思考（V4 Pro） | 思考阶段出现「思考中…」面板，正文开始后自动折叠为「已深度思考（用时 N 秒）」；点击可重新展开；消息元信息显示 `DeepSeek V4 Pro`；顶部模型徽标显示 `V4 Pro` |
| 联网搜索（Flash） | 展示搜索步骤（搜索词）与来源卡片列表（含站点图标、标题、摘要、外链）；结束后标题为「已完成联网搜索，共找到 N 个来源」 |
| 刷新持久化 | 刷新后会话、历史消息（含思考内容与来源）完整回放 |
| 重命名 | 侧栏行内编辑并回车保存，顶部标题同步更新 |
| 新建会话 | 新建「新对话」并置顶选中，展示空状态 |
| 切换会话 | 点击历史会话后消息完整加载 |
| 删除会话 | 弹出确认框，确认后会话从列表移除，其余会话保留 |
| 停止生成 | 生成中点停止后立即显示「已停止生成」并保留已生成内容；刷新后仍为停止状态（后端落库 `stopped`，含部分正文） |
| 退出与登录 | 退出后回到登录页；错误密码提示「用户名或密码错误」；正确密码重新登录后会话列表与消息恢复 |
| 响应式 | 390×780 视口下布局正常，侧栏以抽屉形式打开/关闭 |
| 控制台 | 除「错误密码登录」预期产生的 401 网络日志外，无其他控制台错误 |

## 5. Docker 配置校验

- `docker compose config --quiet`：通过（exit 0），解析出 `db`、`backend`、`frontend` 三个服务。
- 已提供：`backend/Dockerfile`、`frontend/Dockerfile`（多阶段构建 + Nginx）、`frontend/nginx.conf`（SSE 关闭缓冲、`proxy_read_timeout 600s`）、`docker-compose.yml`（MySQL 健康检查、`depends_on: condition: service_healthy`、命名卷、三服务健康检查）、根目录 `.env.example`。
- **修复进展（2026-12-23 下午）**：
  1. 原安装缺少 `resources\wsl\docker-wsl-cli.iso` 与 `resources\docker-desktop.iso`，已用官方完整安装包（620 MB，`--backend=wsl-2`）覆盖重装修复；
  2. 已通过管理员权限启用 Windows 可选功能 `Microsoft-Windows-Subsystem-Linux`、`VirtualMachinePlatform`，并安装 WSL 3.0.5（内核 6.18.58.1）；
  3. Windows 提示虚拟化需重启后生效（`RebootPending=True`，Docker 引擎报 `Virtual Machine Platform not enabled`），经确认本次暂不重启，因此**尚未执行 `docker compose up` 实测**；
  4. 本机无法直连 Docker Hub（`registry-1.docker.io` 超时），已在 `~/.docker/daemon.json` 配置镜像源 `https://docker.m.daocloud.io`，并验证 `mysql:8.0`、`python:3.12-slim`、`node:24-alpine`、`nginx:1.27-alpine` 均可从该镜像源获取。

重启电脑后，在具备 Docker（WSL2）的环境中的验证步骤：

```bash
cp .env.example .env        # 填写 DEEPSEEK_API_KEY，建议同时修改 JWT_SECRET_KEY 与数据库密码
docker compose up -d --build
docker compose ps           # 三个服务应为 running / healthy
curl http://localhost:3000/api/health
# 浏览器访问 http://localhost:3000，按第 4 节流程回归
```

## 6. 远程仓库与 PR 记录

| 项目 | 结果 |
| --- | --- |
| 远程仓库 | https://github.com/zhangwansen5/deepseek-chat-exam （Public） |
| 推送分支 | `main`（初始引导提交 `b6a7b0c`）、`dev`（`72e7e49`，含 10 个 feature 合并记录） |
| PR | #1 `release: DeepSeek Chat v1.0（dev → main）`，https://github.com/zhangwansen5/deepseek-chat-exam/pull/1 ，使用 merge commit 合并，合并后 `main` 为 `13d629c` |
| `main` 分支保护 | `enforce_admins=true`、要求 PR 合并（`required_approving_review_count=0`，个人仓库无需他人审批）、`allow_force_pushes=false`、`allow_deletions=false` |
| 保护验证 | 向 `main` 直接推送测试提交被拒绝：`GH006: Protected branch update failed ... Changes must be made through a pull request.` |

## 7. 安全自查

- `git log --all -p` 扫描 `sk-` 形式密钥：0 处命中；`.env` 从未进入版本历史。
- 所有 `.env.example` 仅包含空占位符。
- `.githooks/pre-commit` 已启用：拒绝在 `main` / `dev` 直接提交，并拒绝暂存区中出现疑似 `sk-` 密钥（开发过程中实际拦截过一次误填密钥的 `.env.example`）。
