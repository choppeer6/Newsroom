# Newsroom 注册、登录与修改密码

## 本地启动

以下命令从仓库根目录执行。使用联调台只需启动 Python 3.13 后端。注册、登录、修改密码和查看任务列表都不需要模型或搜索密钥。

首次升级已有库前，请停止原服务并备份数据库。下方命令使用单独的 SQLite 文件试用，避免改动原来的 newsroom.db。要使用原库，可在备份后打开新终端并省略 DATABASE_URL 这一行。

~~~powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:DATABASE_URL = "sqlite+aiosqlite:///./newsroom-auth-preview.db"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

### 直接使用采编联调台

开发环境下打开 [采编联调台](http://127.0.0.1:8000/demo)。已经启动后端时直接打开链接即可，无需运行 Vue。

1. 首次使用可点“注册账号”，填写用户名、显示名称和密码，再用新账号登录。已有账号可直接登录。请确认后端连接的是注册时使用的数据库。
2. 登录后进入采编工作台，右上角显示当前用户和服务配置。发起采编需要配置模型和搜索服务。刷新时会恢复有效会话及当前用户最近一次联调任务，后端重启会清除临时任务。
3. 点击右上角“退出登录”返回登录页。点击“修改密码”并保存后，所有会话都会失效，需要用新密码重新登录。

### 使用 Vue 账号页和正式任务列表

如需使用 Vue 页面，请准备 Node.js 24 和 pnpm，在第二个终端执行以下命令。

~~~powershell
Set-Location frontend
pnpm install --frozen-lockfile
pnpm dev --host 127.0.0.1 --port 5173
~~~

打开 http://127.0.0.1:5173/login 。点击“注册账号”，填写用户名、显示名称和密码。登录后右上角可修改密码或退出。开发环境的工作流联调台使用临时任务，正式任务列表从数据库读取。前端当前只展示正式任务列表，正式采编工作台由前端组继续接入。

## 接口

沿用 /api/news 前缀与 code、message、data、request_id 响应结构。业务请求携带 Authorization: Bearer <access_token>。Swagger 在 /docs，执行登录后将 data.access_token 单独填入 Authorize。

| 方法 | 路径 | 请求与返回 |
| --- | --- | --- |
| POST | /auth/register | username、display_name、password。成功返回 201 与普通用户信息，重复用户名返回 409 |
| POST | /auth/login | username、password。返回 access_token、token_type、expires_in、user，设置恢复 Cookie |
| GET | /auth/me | 返回当前用户信息 |
| POST | /auth/restore | 同站恢复 Cookie 与 X-Newsroom-Request: restore 请求头。沿用原到期时间 |
| POST | /auth/change-password | old_password、new_password。校验原密码，修改成功后所有会话失效 |
| POST | /auth/logout | 撤销当前会话并清除恢复 Cookie |

用户名由 3 至 64 个英文字母、数字、点、下划线或短横线组成，不区分大小写。显示名称为 1 至 64 个字符。密码为 8 至 128 字符，不能全为空白。注册和修改密码时由前端核对两次输入。按客户端地址对注册、登录、改密合计限流，每进程每分钟最多 20 次，超出返回 429。

登录有效期 8 小时。Vue 页面和联调台都只在内存中保存访问令牌，刷新通过 HttpOnly、SameSite=Strict Cookie 恢复。开发环境缺省使用进程随机签名密钥。生产环境须使用 HTTPS、独立的 JWT_SECRET 随机密钥（至少 32 字节）和正确的同源反向代理，静态站点需将 Vue 路由回退至 index.html。禁止把真实密钥写入示例或 Git。

## 数据与权限

启动时自动创建 users 和 auth_sessions 表，为 tasks 补充可空 user_id 和索引。不会根据注册顺序把旧稿归给第一个用户。旧任务归属为空，管理员可查看。管理员需由数据库维护人员核实账号后设置 users.role 为 admin，不提供公开提权接口。

普通用户只能查询和操作自己的任务，包括事件、报告、版本、编辑、审核和两种导出入口。其他用户请求返回 404。管理员可查询所有任务，修改他人任务返回 403。知识库沿用团队共享模式，登录账号仍能上传、搜索和删除共享资料。开放注册的课程演示环境请限于可信团队使用。

前端调用业务接口复用 src/api/auth.ts 的 api 实例。401 引导重新登录，不自动重发编辑和审核操作。开发环境通过 /demo 访问联调台，非开发环境禁用。健康检查保持公开。

## 验证

- 后端在 backend 运行 .\.venv\Scripts\python.exe -m pytest -q 。认证用例见 tests/test_auth.py。
- 前端在 frontend 运行 pnpm build 进行类型检查和生产构建。
- 浏览器验证注册、错误密码、刷新、修改密码、旧密码失效、新密码登录、退出，以及两个账号间的任务隔离。
