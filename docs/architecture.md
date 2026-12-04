# 架构与维护

应用继续采用单个 Python 进程、一个 Uvicorn worker 和 SQLite。HTTP 入口为 `backend.webui.app:app`，前端由 FastAPI 托管 `frontend/dist/`。本轮按职责拆分模块，保留公开 API、数据库字段、事件类型及既有交互。

## 后端调用方向

```mermaid
flowchart TD
  App[app 装配] --> Routes[routes 与 schemas]
  Routes --> Services[services 业务编排]
  Routes --> Streams[streams SSE 传输]
  Routes --> Tasks[registrar 与 auto_loop]
  Services --> Flow[registration 流程与维护]
  Services --> Storage[storage 持久化]
  Tasks --> Flow
  Tasks --> Storage
  Flow --> Protocol[musepy 协议客户端]
  Tasks --> Mail[mail Provider]
  Protocol --> Network[network 代理与 TLS 重试]
  Mail --> Parsers[relay 与 outlook 协作模块]
  Storage --> Connection[connection 与 migrations]
```

图中省略兼容门面。`webui/db.py` 继续显式重导出持久化函数并在导入时初始化数据库；包括 iCloud 集成在内的旧调用者可继续使用该入口。`storage` 不回调路由或任务执行器，协议层不依赖 WebUI，业务流需要的阶段策略与姓名数据位于 `core`。

| 模块 | 职责与维护入口 |
| --- | --- |
| `webui/app.py` | 初始化、路由注册、静态托管，保留旧请求模型与端点函数导出 |
| `webui/routes/`、`schemas/` | 八个领域的路径、参数、输入校验与 HTTP 错误形状 |
| `webui/services/` | 统计响应及注册结果测活、补兑、导出编排；保留串行处理 |
| `webui/registrar.py` | 每任务配置快照、日志安装、验证通道、线程启动补偿与最终资源回收 |
| `webui/task_logging.py`、`registration_outcomes.py` | 线程隔离日志、结果保存及成功/失败终态事件 |
| `webui/auto_loop.py`、`auto/` | 控制器生命周期和唯一共享状态；代理、快照/广播与 worker 协作实现 |
| `registration/flow.py`、`orchestrator.py` | Flow 配置与兼容入口；邮箱、会话、认证、早保存、激活和错误归类阶段 |
| `registration/verification.py`、`redemption.py`、`maintenance.py` | 人工验证/二次认证、三种兑码策略及测活/补兑 |
| `protocol/musepy/client.py` | 唯一协议 Session、请求头适配、首页初始化和兼容方法 |
| `protocol/musepy/authentication.py`、`session_bootstrap.py`、`hatch.py` | Native 认证、可信会话引导与动态披露、VM/权限/邀请码操作 |
| `mail/contracts.py`、`registry.py`、`importing.py`、`otp_text.py` | Provider 契约、注册表、导入解析与验证码文本处理 |
| `mail/relay/`、`mail/outlook/` | 纯解析、取件传输及 OAuth/Graph/IMAP 协议；轮询状态仍属于 Provider |
| `storage/` | 连接、迁移、邮箱、邀请码、注册结果、运行记录、设置与序列化 |
| `protocol/musepy/batch_proxy.py`、`batch_storage.py` | CLI 代理租用和结果文件；保留 CLI 与 WebUI 的调度策略差异 |

## 状态和资源所有权

- `storage/connection.py` 唯一持有连接池、锁、generation 和邀请码在途预留。兼容门面通过 getter 提供 `db.DB_PATH`，修改路径后仍作用于实际连接；任务线程结束只关闭自己的连接。
- `auto_loop.CONTROLLER` 是唯一批量控制器。协作模块接收该对象，复用其锁、停止/暂停 Event、成功名额预留、代理引用计数和订阅列表。停止请求不提前释放仍运行任务占用的资源。
- 每个 `MuseClient` 唯一持有 `.s`、CSRF、waterfall、Cookie 和认证状态。认证和 Hatch 协作方法在同一对象上执行；会话引导保留可信目标、跳数及重定向方法规则。
- 每个 Flow 的结果属于该 Flow；每次执行的 orchestrator 持有阶段和客户端。账号完成后、会话引导前早保存凭证，后续 waitlist 或网络错误仍能保留已注册账号。
- registrar 创建 Provider 并在 `finally` 调用可选关闭协议；Provider 关闭自己创建的会话，注入的共享会话保留外部所有权。协议客户端由流程/维护调用者关闭。
- 单次 SSE 使用每任务有界环形历史和每订阅者独立游标；慢订阅者仅丢失容量外旧记录。已完成任务保留有限重放窗口；批量订阅继续使用容量为 100 的独立队列。
- iCloud 同步先写可恢复交接库，再提交工作台的密钥哈希，最后导出/导入并确认交接。两库间通过恢复机制衔接，保持原 `save-only` 语义。

任务成功时，保存注册结果、更新邮箱状态、发送 `done`，随后写入 run 的成功终态。任务失败时，先处理账号/邮箱与 run 的失败终态，再发送 `error`。最后归还 Provider、日志、验证通道和线程连接，并发送流结束事件。这两个分支的既有顺序由回归测试固定。

## 前端组成

`api/runs.js`、`registered.js`、`auto.js` 分别管理任务、注册结果和批量请求，`api/register.js` 保留原名称重导出。HTTP 拦截器保留错误字段、路径编码及超时；存储、剪贴板、时间和下载工具位于 `utils/`。

`usePaginatedList` 只接受最新请求的响应；各页面保留自己的条数、筛选和选中状态。`useConfirm` 只将确认框取消/关闭解释为取消；业务异常由操作自己的错误分支处理。`useCredentials` 每次操作按需读取完整凭据，状态保存在页面实例内。`ProxySelect` 通过 model、options 和 placeholder 复用选择行为。

`views/Registered.vue` 负责组合与表格展示；`features/registered/` 分别持有列表及删除、测活、补兑、导出状态。三个弹窗位于 `components/registered/`，通过 props、model 和事件通信。导出删除目标来自服务端本次实际导出的邮箱列表，页面选中项变更不会扩大删除范围。

Pinia `stores/runtime.js` 保留对外门面、单次任务连接/恢复/轮询及事件版本检查；`runtime/logs.js` 管理最多 2500 条日志，`runtime/autoStream.js` 管理批量 SSE 与重连。断开时清理两类连接和计时器，保留可恢复单次任务的 sessionStorage 标识。

## 兼容约定

原 `flow.MuseClient`、`flow.resolve_exit_ip`、`registrar.LOG_DIR`、Provider 工厂和 `db.DB_PATH` 仍是有效注入入口。旧邮箱聚合入口、compat 模块、客户端异常类型、解析器和常量保留显式导出；新增模块保留上游来源说明。

变更时应保护 `tests/contracts/` 中的 OpenAPI 和邮箱元数据基线。现有边界为 41 个 API 操作、16 个请求模型、12 个前端页面和 7 种导出格式。不要为了整理代码更改 Graph→IMAP 次序、等待预算、验证码时间容差、兑换重试或 CLI/WebUI 代理回退策略。当前已知边界与验收范围见 [验收与交接](verification.md)。

测试统一位于根目录 `tests/`：`frontend/` 由 Node.js 执行，`unit/` 与 `integration/` 由 pytest 执行，`contracts/` 保存固定基线。前端依赖仍在 `frontend/` 安装；后端的临时数据库与网络隔离由 `tests/conftest.py` 管理。运行命令见[开发与验收](guide.md#开发与验收)。
