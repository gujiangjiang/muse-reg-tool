# Muse Reg Tool

[![版本](https://img.shields.io/badge/version-2.2.0-blue)](changelog.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](requirements.txt)
[![许可证](https://img.shields.io/badge/license-AGPL--3.0-green)](LICENSE)

面向 `muse.ai` 的 HTTP 注册流程与账号管理工具，提供 FastAPI 服务和 Vue 3 + Element Plus 控制台，支持邮箱管理、任务日志、邀请码管理及账号结果导出。

## 功能

- **协议与业务流**：`musepy/` 提供 HTTP 客户端、Next Flight 引导解析、验证码筛选及批量执行接口，`auth_flow.py` 连接邮箱与注册流程。
- **邮箱来源**：支持 iCloud 邮件中继、标准 OTP JSON 源、Cloudflare Temp Mail，以及 Outlook IMAP / Graph。
- **任务与状态**：单次任务、批量启停、代理配置、实时日志、地区候补及服务端拒绝保护。注册后优先保存核心凭据，保留受限或待处理账号。
- **账号与邀请码**：按状态查询、检测、补兑及文本 / JSON 导出；邀请码余量以本地设置和服务端返回为准。

上游快照按日语和日本地区场景实现。服务端协议及地区策略可能变化，实际可用性以站点规则和返回结果为准。

## 安装与启动

需要 **Python 3.10 或更高版本**；推荐在独立虚拟环境中安装。仓库附带构建好的前端，直接使用控制台无需安装 Node.js。

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python start_webui.py
```

Windows PowerShell：

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe start_webui.py
```

默认访问 **http://127.0.0.1:8766**。可选启动参数：

```bash
python start_webui.py --port 9000 --no-browser
python start_webui.py --reload --no-browser
```

Windows 也可使用 `启动服务.bat` / `停止服务.bat`。启动脚本优先使用本项目的 `.venv`；如果相邻的 `../icloud` 服务存在，会一并尝试启动其 4173 端口服务。

后端使用**单进程**运行：任务队列、日志订阅及邀请码的并发预留保存在进程内，请保持一个 Uvicorn worker。管理 API 包含账号凭据，当前没有登录验证；默认只监听本机，如需远程访问，应通过带访问控制的反向代理接入。

## 使用流程

1. 在「邮箱配置」选择来源并保存配置；密钥字段回显为 `***`，保留该占位符不会覆盖已存密钥。
2. 号池类型的邮箱先在「导入邮箱」添加，格式如下；Cloudflare 临时邮箱按配置创建。
3. 按需设置代理及邀请码，再从「单次注册」或「全自动批量」启动任务。
4. 在「注册结果」查看状态、检测、补兑或导出；在「运行记录」查看任务历史。

邮箱导入格式：

```text
# iCloud 中继，每行两段
user@icloud.com----https://otp.example/latest

# Outlook，每行四段
user@outlook.com----password----client_id----refresh_token
```

上面均为格式示例。验证码中继需返回受支持的邮件内容或标准 OTP JSON，例如：

```json
[{"otp": "123456", "time": "2026-12-04T00:00:00Z"}]
```

重复导入会更新变更的邮箱凭据，同时保留正在使用和已经完成的邮箱状态；失败邮箱更新凭据后可重新使用。

## 数据目录与配置

| 环境变量 | 默认位置 | 用途 |
| --- | --- | --- |
| `MUSE_DB_PATH` | `webui/webui.db` | 邮箱、账号结果、邀请码、配置及任务记录 |
| `MUSE_LOG_DIR` | `webui/logs/` | 每个任务的日志文件 |
| `ICLOUD_DB_PATH` | `../icloud/data/workbench.db` | 可选的本地 iCloud 工作台数据库 |

变量需在启动进程前设置。例如隔离一套运行数据：

```bash
MUSE_DB_PATH=./data/webui.db MUSE_LOG_DIR=./data/logs python start_webui.py
```

数据库、邮箱凭据、会话、代理列表、日志及 `task-*` 本地跟踪文件均受 `.gitignore` 保护。备份时请同时保存实际运行数据；不要将这些文件加入 Git。

### 本地 iCloud 同步（可选）

该功能要求本机存在兼容的 iCloud 工作台数据库，并能通过默认的 `http://127.0.0.1:4173` 中继取信：

```bash
python import_icloud.py --limit 10
python import_icloud.py --limit 10 --save-only
```

仅领取 `local_state='unused'` 且 `token_hash IS NULL` 的邮箱，不覆盖已分配的取件密钥；并发领取使用事务隔离。生成的明文取件链接追加到被忽略的 `icloud_accounts.txt`，`--save-only` 仅跳过写入本项目号池，仍会在 iCloud 工作台分配密钥。`--limit 0` 表示全部。

## 开发与验收

安装开发依赖后运行全部离线测试：

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

pytest 会使用临时数据库和日志目录，并阻止意外真实网络请求。测试包含原有的 18 个冒烟场景，以及数据库回收、凭据更新、iCloud 并发 / 回滚、日志隔离和 API 边界回归。也可单独运行原有入口：

```bash
python test_onboarding_smoke.py
python test_runner_smoke.py
python test_webui_smoke.py
```

修改前端需要 **Node.js 22**：

```bash
cd webui/frontend
npm ci
npm test
npm run build
```

生产构建会更新 `webui/static/`，前端源码及对应构建资源应一起提交。开发模式可用 `npm run dev`，默认地址为 `http://127.0.0.1:5667/static/`，`/api` 转发到本地 8766 端口。

GitHub Actions 会执行 Python 3.10 / 3.12 / 3.13 离线测试、前端测试和构建资源一致性检查。维护与提交规范见 [AGENTS.md](AGENTS.md)，版本变化见 [changelog.md](changelog.md)。

## 项目结构

| 路径 | 职责 |
| --- | --- |
| `musepy/` | HTTP 协议客户端、引导解析与批量执行 |
| `auth_flow.py` | 单账号业务流及账号维护接口 |
| `mail_providers/` | 邮箱适配、导入校验与 OTP 解析 |
| `webui/db.py` | SQLite 存储、迁移及状态管理 |
| `webui/registrar.py` / `auto_loop.py` | 单次与批量任务执行 |
| `webui/app.py` | 管理 API、SSE 与静态资源服务 |
| `webui/frontend/` / `webui/static/` | 前端源码与生产构建 |
| `test_*.py` | 离线验收与缺陷回归 |

## 致谢

- [kakawaa/muse-JP-Reg](https://github.com/kakawaa/muse-JP-Reg)：原始代码作者与项目来源。
- [duwqijlk/muse-protocol](https://github.com/duwqijlk/muse-protocol)：上游注明的纯 HTTP 协议实现与研究来源。

本项目延续原始代码的 [AGPL-3.0 许可证](LICENSE)。请遵守目标站点服务条款及适用法律，仅对自己有权使用的邮箱和账号进行操作。
