# Newsroom — AI 多智能体新闻采编系统

**AI Newsroom 智能新闻编辑部**：基于大语言模型与 LangGraph 多智能体编排构建的半自动化新闻采编系统，覆盖选题规划、混合检索采写、稿件编辑、事实核查、专项合规检查、主编综合审核、人工复核修订与多格式交付导出全流程。

> 当前状态：**核心功能与前后端联调已完成**。系统已实现用户认证与任务权限隔离、内部资料库与混合检索、LangGraph 多智能体工作流、人工审核与失败任务重新执行、稿件版本历史与人工编辑重查、多格式交付导出以及 Vue 3 正式前端，后端配套 352 项自动化测试。

---

## 核心功能一览

- **用户认证与权限隔离**：支持注册、登录、修改密码与退出登录（JWT + HttpOnly Cookie），普通用户仅访问本人任务，管理员可查看全局任务。
- **多智能体协同工作流（LangGraph）**：
  - **主编规划（`chief_planning`）**：输出选题分析、报道角度、资料需求、文章大纲与核查要点；
  - **记者采写（`reporter`）**：融合内部资料库与 Tavily 外部搜索，来源去重编号并生成初稿，支持按意见补采重写；
  - **编辑润色（`editor`）**：优化标题、结构与表达，反馈资料缺口，由代码层严格递增版本号；
  - **事实核查（`fact_checker`）**：抽取关键断言、交叉检索佐证、生成绑定稿件版本的核查报告；
  - **专项检查（`special_check`）**：基于可配置规则引擎检查敏感信息（阻断项）、规范表述与稿件要素；
  - **主编综合审核（`chief_review`）**：综合两类报告与稿件质量作出 `APPROVE / REQUEST_EDIT / REQUEST_RESEARCH / HUMAN_REVIEW` 决策，代码层强制防止绕过核查失败、专项阻断、资料不足或轮次上限；
  - **人工审核与预发布准备（`human_approval` / `prepare_delivery`）**：以 `interrupt()` 暂停等待人工批准、退回或终止；审核通过后生成绑定版本的交付材料包并进入待复核（**系统不对外发布**）。
- **任务生命周期与容错恢复**：支持后台异步执行、暂停 / 恢复、取消、服务重启孤儿任务自动收口（`WORKER_RESTARTED`），以及**失败任务重新执行**（清空中间产物从选题规划重跑，保留历史版本与日志并写入系统重跑事件）。
- **稿件工作台与多格式导出**：完整保留只读历史版本；人工编辑生成新版本后立即作废旧审核并从事实核查重跑；审核通过后支持导出 Markdown（`.md`）、纯文本（`.txt`）、Word（`.docx`）、ZIP 打包及独立交付材料包。
- **内部资料库**：支持上传 TXT / PDF / DOCX 文档、解析切片、文档详情查看、关键词检索与删除，并与外部检索共同接入记者和事实核查环节。
- **正式 Web 前端与联调台**：提供欢迎页、登录注册、任务列表、发起任务、任务详情（含选题规划、实时阶段、核查/专项报告与失败重跑弹窗）、稿件工作台和资料库页面；开发环境同时保留 `/demo` 工作流联调页。

---

## 核心工作流

```mermaid
flowchart TD
    START([发起任务]) --> CP["主编：选题规划 (chief_planning)"]
    CP --> R["记者：混合检索与初稿 (reporter)"]
    R --> E["编辑：结构与表达优化 (editor)"]
    E --> F["事实核查：断言验证 (fact_checker)"]
    F --> S["专项检查：敏感信息与规范 (special_check)"]
    S --> CR["主编：综合审核 (chief_review)"]
    CR --> D{"审核决策（含代码层安全约束）"}

    D -->|REQUEST_RESEARCH| R
    D -->|REQUEST_EDIT| E
    D -->|HUMAN_REVIEW| H["人工审核中断 (human_approval)"]
    D -->|APPROVE| P["预发布准备 (prepare_delivery)"]

    H -->|通过（无硬阻断）| P
    H -->|退回编辑| E
    H -->|退回补采| R
    H -->|终止| END([终止])

    P --> PR["待复核 (PENDING_REVIEW)"]
    PR -->|人工编辑新版本| F
    PR -->|导出并确认交付| DL["已交付 (DELIVERED)"]
```

---

## 技术栈

| 层次 | 选型 | 说明 |
| --- | --- | --- |
| 后端框架 | Python 3.13 + FastAPI + Uvicorn | 异步 RESTful API、统一响应封装、OpenAPI 文档 |
| Agent 编排 | LangGraph + Pydantic v2 | 显式状态机、条件路由、人工中断与强类型契约校验 |
| 模型与检索 | OpenAI 兼容 LLM API + Tavily Search + 本地资料库 | 支持 DeepSeek / OpenAI 等兼容接口及可选系统/显式代理 |
| 数据持久化 | SQLAlchemy (Async) + SQLite（默认）/ MySQL（可选） | 持久化用户、任务、执行事件、稿件版本、核查报告与资料库 |
| 认证与导出 | PyJWT + Argon2 + python-docx + pypdf | JWT/Cookie 会话鉴权，支持 TXT/MD/DOCX/ZIP 导出与文档解析 |
| 前端应用 | Vue 3 + TypeScript + Vite + Vue Router | 原生 `fetch` 封装，Vite 代理 `/api` 联调 |
| 自动化测试 | pytest + FastAPI TestClient + httpx MockTransport | 352 项单元、集成、工作流与接口测试 |

---

## 目录结构

```text
Newsroom/
├── backend/
│   ├── app/
│   │   ├── agents/          # 主编、记者、编辑、事实核查、专项检查、交付准备等 Agent
│   │   ├── api/             # 路由（auth / health / tasks / articles / knowledge / demo）与鉴权依赖
│   │   ├── core/            # 配置、代理、错误码、LLM 客户端、重试预算、专项规则引擎
│   │   ├── db/              # SQLAlchemy 会话、任务存储与执行锁
│   │   ├── graph/           # NewsTaskState、节点装配、条件路由与 LangGraph 工作流封装
│   │   ├── models/          # ORM 模型（用户、任务、执行事件、稿件版本、报告、资料文档）
│   │   ├── prompts/         # YAML + Jinja2 提示词模板与专项检查规则配置
│   │   ├── schemas/         # 枚举、领域模型、稿件/认证/API 响应模型
│   │   ├── services/        # 认证、任务、后台执行器、稿件导出、报告与知识库服务
│   │   ├── tools/           # Tavily 外部搜索与内部/混合检索工具
│   │   └── web/             # 开发环境临时工作流联调页（/demo）
│   ├── tests/               # 352 项自动化测试
│   ├── .env.example         # 环境变量示例
│   └── requirements*.txt    # 依赖清单与锁定文件
├── frontend/
│   ├── src/
│   │   ├── api/             # fetch 客户端、认证会话与业务接口封装
│   │   ├── components/      # 通用弹窗、提示框、状态徽章、用户菜单
│   │   └── views/           # 欢迎页、认证、任务列表/创建/详情、稿件工作台、资料库
│   ├── vite.config.ts       # 本地开发服务（5173）与 /api 代理配置
│   └── package.json
├── docs/
│   ├── 01-requirements/     # 产品需求规格说明书（PRD）
│   ├── 02-architecture/     # 系统总体架构设计（HLD）
│   ├── 03-agent-design/     # Agent 统一规范与各 Agent 详细设计
│   ├── 04-workflow/         # LangGraph 工作流设计
│   ├── 05-data-design/      # 数据库与 NewsTaskState 设计
│   ├── 06-api/              # API 规范、认证与稿件管理接口文档
│   ├── 07-prompts/          # Prompt 与工具设计
│   ├── 08-testing/          # 测试计划与模块测试报告
│   └── 09-development-plan/ # 六周开发实施计划
└── README.md
```

---

## 快速开始

### 1. 配置并启动后端（端口 `8000`）

```powershell
# Windows PowerShell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# 编辑 backend/.env，填入 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL / SEARCH_API_KEY
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```bash
# macOS / Linux
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload
```

- 接口文档（Swagger UI）：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/api/news/health`（返回服务状态、当前配置模型 `llm_model` 与 `max_revision_rounds`）
- 开发联调页：`http://127.0.0.1:8000/demo`（仅 `ENVIRONMENT=development` 开放）

> 后端默认使用 SQLite（`backend/newsroom.db`），可通过 `DATABASE_URL` 切换为 MySQL；如需代理访问模型或搜索接口，可在 `.env` 中配置 `OUTBOUND_PROXY` 或留空以沿用系统代理。生产环境需配置不少于 32 字节的 `JWT_SECRET`。详见 [backend/README.md](backend/README.md)。

### 2. 启动前端（端口 `5173`）

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

启动后访问 `http://localhost:5173`（Vite 会自动将 `/api` 代理至 `http://127.0.0.1:8000`）。详见 [frontend/README.md](frontend/README.md)。

### 3. 运行自动化测试

```powershell
# 后端全量测试（不依赖真实外部密钥）
cd backend
.\.venv\Scripts\python.exe -m pytest -q

# 前端类型检查与构建验证
cd frontend
npm.cmd run build
```

---

## 核心 API 概览（前缀 `/api/news`）

| 模块 | 主要接口 | 说明 |
| --- | --- | --- |
| 系统与认证 | `GET /health`、`POST /auth/register`、`POST /auth/login`、`GET /auth/me`、`POST /auth/change-password`、`POST /auth/logout` | 健康与配置查询、注册登录、改密与会话退出 |
| 任务与流程控制 | `POST /tasks`、`GET /tasks`、`GET /tasks/{id}`、`POST /tasks/{id}/execute`、`POST /tasks/{id}/retry`、`POST /tasks/{id}/pause`、`POST /tasks/{id}/resume`、`POST /tasks/{id}/cancel`、`POST /tasks/{id}/human-review`、`GET /tasks/{id}/events` | 任务全生命周期控制、失败重跑、人工审稿与事件追踪 |
| 稿件与交付 | `GET /tasks/{id}/article`、`PUT /tasks/{id}/article`、`GET /tasks/{id}/article/versions`、`GET /tasks/{id}/article/versions/{v}`、`GET /tasks/{id}/article/export`、`GET /tasks/{id}/delivery`、`GET /tasks/{id}/delivery/export`、`POST /tasks/{id}/delivery/confirm` | 当前稿件与只读历史、人工编辑重查、多格式稿件导出与交付确认 |
| 核查与资料库 | `GET /tasks/{id}/reports/fact-check`、`GET /tasks/{id}/reports/special-check`、`POST /knowledge/documents`、`GET /knowledge/documents`、`GET /knowledge/documents/{id}`、`DELETE /knowledge/documents/{id}`、`GET /knowledge/search` | 按版本查询核查/专项报告，资料库上传、详情查看、检索与删除 |

---

## 关键设计约束与已知边界

1. **审核与交付分离**：系统仅准备交付材料并支持多格式导出，不向外部媒体自动发布，所有导出响应携带 `X-Export-Not-Published: true`。
2. **代码层防绕过**：事实核查未通过或专项检查阻断时，系统自动降级转人工且禁止人工强行放行；任何修改均生成新版本并作废旧审核结论。
3. **当前实现边界**：LangGraph Checkpointer 目前采用单进程内存实现（`MemorySaver`），服务重启后进行中任务自动标记失败并支持通过「重新执行」从头重跑；资料库检索以词法与字面匹配为主，尚未接入向量检索与多实例压测。

---

## 文档索引

| 序号 | 文档 | 路径 |
| --- | --- | --- |
| 01 | 产品需求规格说明书（PRD） | [docs/01-requirements/PRD.md](docs/01-requirements/PRD.md) |
| 02 | 系统总体架构设计（HLD） | [docs/02-architecture/system-architecture.md](docs/02-architecture/system-architecture.md) |
| 03 | Agent 统一规范与详细设计 | [docs/03-agent-design/agent-specification.md](docs/03-agent-design/agent-specification.md)（另含主编、记者、编辑、事实核查、审核发布 5 份细化文档） |
| 04 | LangGraph 工作流设计文档 | [docs/04-workflow/workflow-design.md](docs/04-workflow/workflow-design.md) |
| 05 | 数据库与状态设计文档 | [docs/05-data-design/database-design.md](docs/05-data-design/database-design.md) / [docs/05-data-design/state-schema.md](docs/05-data-design/state-schema.md) |
| 06 | API 接口规范、认证与稿件管理文档 | [docs/06-api/api-specification.md](docs/06-api/api-specification.md) / [authentication.md](docs/06-api/authentication.md) / [article-management.md](docs/06-api/article-management.md) |
| 07 | Prompt 与工具设计文档 | [docs/07-prompts/prompt-design.md](docs/07-prompts/prompt-design.md) |
| 08 | 测试计划与测试报告 | [docs/08-testing/test-plan.md](docs/08-testing/test-plan.md) / [b-article-version-export.md](docs/08-testing/reports/b-article-version-export.md) |
| 09 | 开发实施计划（六周迭代） | [docs/09-development-plan/development-plan.md](docs/09-development-plan/development-plan.md) |
| — | 后端 / 前端运行说明 | [backend/README.md](backend/README.md) / [frontend/README.md](frontend/README.md) |
