# B 模块：稿件版本、人工编辑与文件导出

版本查询与手动编辑使用正式任务路径 `/api/news/tasks`。正式任务和 `/demo` 临时任务都有独立的下载入口，导出格式和审核规则一致。

## 1. 本地运行

在仓库根目录打开 PowerShell：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

在 `http://127.0.0.1:8000/docs` 查看并调用接口。默认数据库为当前 backend 目录下的 `newsroom.db`，启动时自动创建新表。

模拟模型测试无需密钥。真实执行工作流时，需要按 backend README 配置 `backend/.env` 中的 LLM 与搜索服务；密钥不提交 Git。开发依赖策略为 `requirements-dev.txt`，本次测试的精确版本快照为 `requirements-lock.txt`。

## 2. 版本规则

稿件使用同一个 `article_id`，每次采写、编辑成功都追加一个完整快照：

| 操作 | 示例版本 | 修改者类型 |
| --- | --- | --- |
| 首次记者初稿 | v1 | reporter |
| 首次 Agent 编辑 | v2 | editor |
| 退回编辑再次修改 | v3 | editor |
| 从 v2 退回记者重新采写 | v3 | reporter |
| 对该重写稿再次编辑 | v4 | editor |
| 用户从当前 v2 手动编辑 | v3 | human |

版本号与 `revision_round` 不同：后者统计退回轮次；一次退回记者可能新增两个稿件版本。

快照包含 `task_id`、`article_id`、`version_number`、标题、正文、`editor_name`、`change_summary`、`created_at`。`article_versions` 对 `(article_id, version_number)` 设置数据库唯一约束。同版本只能重复保存相同正文，不能覆盖，也不能把任务版本倒退。查询历史不会改变任务的当前版本。

旧数据库启动时仅归档当前仍存在的稿件，操作者缺失时记为 `unknown`；不虚构 v1 等已丢失的历史。新版本与任务状态、执行事件在一次数据库事务中保存。事务失败时不启动重新核查。

## 3. 查询与手动编辑

| 方法 | 相对 `/api/news/tasks/{task_id}` 的路径 | 结果 |
| --- | --- | --- |
| GET | `/article` | 当前完整版本，版本号字段为 `version_number` |
| GET | `/article/versions` | `data.items` 按版本号升序，摘要不含正文 |
| GET | `/article/versions/2` | v2 全文及修改说明 |
| PUT | `/article` | 保存人工编辑，返回 202 与任务详情 |

前端先读取当前稿件，将其 `version_number` 作为 `base_version`：

```json
{
  "base_version": 2,
  "title": "修订后的标题",
  "content": "修订后的正文。\n\n第二段。",
  "change_summary": "修正措辞并调整段落"
}
```

四个字段均必填。`base_version` 必须是正整数；标题最长 500 字符，正文最长 100000 字符，修改说明最长 2000 字符，三者不能只有空白。正文中的段落、换行及空格原样保存。客户端不能传 `version` 或替换报告。

仅待人工处理 `HUMAN_REVIEW`、待复核 `PENDING_REVIEW` 可编辑。服务取得任务执行锁后重新读取当前版本：过期的 `base_version` 返回 HTTP 409 / `2002`，应刷新稿件并让用户重新核对。锁被占用返回 409 / `2003`，稍后重试。已交付、终止、失败、创建中和运行中不可编辑。

保存成功后，服务端将版本号加一，清空旧报告、审核结论与交付材料，复用 C 的 `submit_manual_edit → stream_recheck`：

```text
人工新版本 → 事实核查 → 专项检查 → 主编审核
                                  → 必要时人工处理
                                  → 交付准备 → 待复核
```

PUT 返回 202 表示已经接受并开始重新核查，不代表新稿已经审核通过。轮询 `GET /api/news/tasks/{task_id}`；只有重新到达 `PENDING_REVIEW`，且 `delivery.article_version` 与新版本一致，才有可下载的审核稿。

## 4. 文件导出

### 在页面上下载

- 联调台用户打开 [采编工作台](http://127.0.0.1:8000/demo) 并登录。任务进入“待复核与导出”后，选择格式并点击“下载稿件”，或点击“下载交付包 ZIP”。确认交付后，“交付完成”区域仍可下载。后端重启会清除临时任务，请先保存需要的文件。
- 正式任务用户在 Vue 的“我的任务”列表中，找到“待复核”或“已交付”的任务，选择格式后点击“下载”。联调台的临时任务不会出现在这个列表中。
- 浏览器会保存到下载目录或提示选择位置。Windows 下可按 `Ctrl+J` 查找文件。确认交付不会自动下载，下载也不会改变任务状态、触发模型调用或对外发布。

### 文件内容

| 格式 | 内容 |
| --- | --- |
| `docx` | 可编辑的 Word 稿件，含标题、正文和参考来源。换行转为 Word 段落，网页来源可点击 |
| `txt` | UTF-8 纯文本。标题、正文和参考来源之间各隔一个空行 |
| `md` | UTF-8 Markdown。标题前加 `# `，参考来源标题为 `## 参考来源` |
| `zip` | 上述三种稿件和 `交付材料.md`。交付材料包含任务、稿件、版本、材料包编号、来源清单、两份报告的编号与核查摘要 |

文件名为 `newsroom_{article_id}_v{version}.{format}`。来源按交付包绑定的顺序列出，保留来源编号、标题、网页地址或内部资料定位信息，以及可用的发布机构和时间。导出不会改写审核稿的措辞。

### 接口与校验

所有下载都使用当前用户的 `Authorization: Bearer <access_token>`。在 Swagger 中测试时先登录并点 Authorize 填入令牌。仅开发环境提供临时任务接口。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/news/tasks/{task_id}/article/export?format=docx` | 正式任务 |
| GET | `/api/news/demo/tasks/{task_id}/article/export?format=docx` | 联调台临时任务 |
| GET | `/api/news/tasks/{task_id}/delivery/export` | 原有 Markdown 交付材料接口，与 ZIP 中的交付材料一致 |

前两个接口的 `format` 可选上表四种值，省略时仍默认 `txt`。成功返回附件，响应头含 `Content-Disposition`、`X-Article-Version`、`Cache-Control: no-store` 和 `X-Export-Not-Published: true`。错误返回 JSON，前端显示提示。

仅 `PENDING_REVIEW` 和 `DELIVERED` 可导出。必须有主编或人工批准，事实核查不能为 `FAILED`，专项检查不能为 `BLOCKED`。正式任务从历史版本读取，临时任务在生成交付包时保留只读稿件快照。下载时核对任务、稿件版本、标题、正文、报告及来源。人工修改会使旧包失效，重新审核通过后才能下载新稿。

不支持的格式返回 400，登录失效返回 401，普通用户访问他人的任务返回 404。尚未审核、版本不一致、来源缺失或重复、执行锁占用时返回 409。

## 5. 与 C、D 模块的接入边界

- C 工作流：记者节点分配稿件 ID、递增版本并补充修改元信息；编辑节点补充元信息，版本仍由原 EditorAgent 递增。新增接入仅传递来源上下文及编辑资料不足反馈，复用主编原有 `REQUEST_RESEARCH` 路由与轮次上限，未增加工作流节点。
- C 存储：复用原 `TaskStore` / SQLAlchemy 会话，在保存任务时同事务追加版本，内存实现遵守相同规则。
- C 执行服务：保留原 `version=` 服务调用方式，但要求连续递增；新增 HTTP 使用的 `base_version=`。继续复用原重新核查路径，并保证失败后释放锁。
- 人工审核、交付确认、终止和导出使用原任务锁，防止并发编辑时覆盖状态。执行锁被占用时终止返回 `2003`；可先暂停并等待当前节点结束后终止。
- D 模块：仅消费现有交付包、事实核查与专项检查报告，不修改报告或专项检查实现。专项检查仍是仓库原有占位实现。
- 历史版本持久化与工作流检查点不同；`MemorySaver` 仍不跨进程保留。正式任务历史和审核稿下载已覆盖 SQLite 重启测试，MySQL 尚未实测。

## 6. 编辑资料不足反馈（B-02）

正式工作流将 `research_sources` 传给 `EditorInput.sources`。来源为空、所有来源均无摘要、正文显式引用未知 `[SRC_编号]`，或模型判断关键事实缺少材料时，编辑返回 `source_issues`，保留输入稿件，不编造资料、不自行检索。保留稿仍按现有版本契约追加编辑版本，修改说明记录资料问题。

该反馈在任务详情 `GET /api/news/tasks/{task_id}` 的 `data.editor_source_issues` 中可见，并写入任务快照；人工处理的中断信息也包含此字段。主编必须退回记者补采或交人工处理，不能自动通过或仅退回文字编辑；到达原修改轮次上限时转人工。核查节点与原执行顺序保持一致。

记者新稿及新一次人工编辑会清空上一稿的编辑反馈；新稿继续经过既有核查、审核流程。老调用方未传 `EditorInput.sources` 时兼容为 `None`，不把“未提供来源上下文”误判为“来源为空”。
