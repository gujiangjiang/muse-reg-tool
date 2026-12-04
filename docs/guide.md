# 使用与开发指南

[返回项目介绍](../README.md) · [变更记录](changelog.md)

- [安装与启动](#安装与启动)
- [安装为浏览器应用](#安装为浏览器应用)
- [使用流程](#使用流程)
- [数据目录与配置](#数据目录与配置)
- [开发与验收](#开发与验收)
- [项目结构](../README.md#项目结构)

下方终端命令默认在项目根目录执行。

## 安装与启动

需要 **Python 3.10 或更高版本**。仓库附带构建好的前端，直接使用控制台无需安装 Node.js。

### macOS 一键启动

1. 安装 Python 3.10 或更高版本，可使用 [Python 官网安装包](https://www.python.org/downloads/macos/) 或 Homebrew。
2. 在 Finder 中双击 [`scripts/macos/start.command`](../scripts/macos/start.command)。首次运行会自动创建项目的 `.venv`，缺少运行依赖时会自动安装；安装依赖需要联网。
3. 终端中出现服务启动日志后，使用自动打开的浏览器访问 **http://127.0.0.1:8766**。在终端按 `Ctrl+C` 停止服务。

启动器优先使用已有的 `.venv`，并会查找终端 PATH、Homebrew 及 Python 官网安装的解释器。已有虚拟环境若损坏或版本过低，请先将 `.venv` 改名备份，再重新启动。

若下载解压后提示文件没有执行权限，在项目根目录执行一次：

```bash
chmod +x scripts/macos/start.command
```

也可以从终端启动并传入参数：

```bash
./scripts/macos/start.command --port 9000 --no-browser
```

### macOS / Linux 手动启动

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements/runtime.txt
python scripts/start_webui.py
```

### Windows

在 PowerShell 中安装依赖并启动：

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\runtime.txt
.venv\Scripts\python.exe scripts\start_webui.py
```

完成依赖安装后，也可双击 [`scripts/windows/start.bat`](../scripts/windows/start.bat) 启动，用 [`scripts/windows/stop.bat`](../scripts/windows/stop.bat) 停止。Windows 启动器优先使用本项目的 `.venv`；如果相邻的 `../icloud` 服务存在，会一并尝试启动其 4173 端口服务。

### 地址与启动参数

默认访问 **http://127.0.0.1:8766**。可选启动参数：

```bash
python scripts/start_webui.py --port 9000 --no-browser
python scripts/start_webui.py --reload --no-browser
```

后端使用**单进程**运行：任务队列、日志订阅及邀请码的并发预留保存在进程内，请保持一个 Uvicorn worker。管理 API 包含账号凭据，当前没有登录验证；默认只监听本机，如需远程访问，应通过带访问控制的反向代理接入。

### 启动报错与旧进程

启动器会先检查监听地址，首页返回成功后才自动打开浏览器。若提示端口已被占用，请停止原服务，或用 `--port 9000` 换一个端口。

移动、重命名或删除项目目录不会停止已启动的 Python 后台进程。旧服务仍可能占用 8766 端口，而其静态资源或数据库路径已经失效，导致浏览器显示 `Internal Server Error`；这时需要停止旧进程，再从当前项目启动。

macOS / Linux 可用 `lsof -nP -iTCP:8766 -sTCP:LISTEN` 查询占用进程，并在 macOS 上用 `lsof -a -p <PID> -d cwd` 核对其工作目录。确认是旧项目后，在原终端按 `Ctrl+C`，或执行 `kill -TERM <PID>`，然后重新运行当前项目的启动器。

## 安装为浏览器应用

使用支持 PWA 的浏览器访问控制台，首次联网打开并完成加载后，可从地址栏安装图标或浏览器菜单选择「安装 Muse Reg Tool」。安装后的应用使用独立窗口，并缓存前端界面资源，网络暂时中断时仍可打开应用外壳。邮箱、账号、任务和其他动态内容由本地服务提供，使用这些功能时仍需服务可连接。

## 使用流程

控制台左下角提供「帮助」和「关于」。帮助内置快速开始、iCloud 批量导入、Hotmail / Outlook 四段导入、代理池格式与保存、手动验证、邀请码及结果导出说明，支持关键词搜索、分类和复制示例；导入邮箱、代理池及邮箱配置页也可直接打开对应指南。窄屏下点击左上角导航按钮访问这些入口。

「关于」显示当前构建版本、GitHub 项目、许可证与上游致谢。界面统一使用 Muse Reg Tool 名称；软件版本随前端构建更新。

1. 使用邮箱池或自动收码时，在「邮箱配置」选择来源并保存配置；密钥字段回显为 `***`，保留该占位符不会覆盖已存密钥。单独注册自定义邮箱可直接按下方说明操作。
2. 号池类型的邮箱先在「导入邮箱」添加，格式如下；Cloudflare 临时邮箱按配置创建。
3. 按需设置代理及邀请码，再从「单次注册」或「全自动批量」启动任务。
4. 在「注册结果」查看状态、检测、补兑或导出；在「运行记录」查看任务历史。

批量任务点击「停止」后停止领取新任务，并继续跟踪已启动任务直至收尾；界面仍显示运行中或已暂停时，表示尚有 worker 持有任务。达到成功目标数时自动停止，地区受限账号另行计数。配置变更用于后续领取的任务，已领取任务继续使用自己的邮箱来源与配置快照。

邮箱导入格式：

```text
# iCloud 中继，每行两段
user@icloud.com----https://otp.example/latest

# Hotmail / Outlook，每行四段，邮箱来源选择「Hotmail / Outlook 接码池」
user@outlook.com----password----client_id----refresh_token
```

上面均为格式示例。验证码中继需返回受支持的邮件内容或标准 OTP JSON，例如：

```json
[{"otp": "123456", "time": "2026-12-04T00:00:00Z"}]
```

重复导入会更新变更的邮箱凭据，同时保留正在使用和已经完成的邮箱状态；失败邮箱更新凭据后可重新使用。

### 自定义邮箱与手动验证

1. 打开「单次注册」，将「邮箱来源」切换为「自定义邮箱」，填写自己可以收信的邮箱地址，无需预先导入或配置邮箱服务。
2. 设置代理及邀请码策略，点击「发送验证码并开始」。任务发送邮件后，页面显示验证码输入区；打开自己的邮箱，获取最新邮件中的 6 位验证码并提交。
3. 如果账号要求二次认证，按页面提示选择验证器、短信或恢复码等服务端提供的方式，再输入对应认证码。短信方式会发送验证码，验证器方式需从账号绑定的应用获取动态码。
4. 验证完成后任务继续激活账号并按策略兑换邀请码，结果保存到「注册结果」。如果该邮箱关联的账号已经认证成功，直接保存会话并继续激活。

邮箱池也支持选择「手动输入」验证码；选择自动读取时，等待超时或读到无效验证码会提示手动输入最新码。Cloudflare 临时邮箱在「已配置邮箱 / 邮箱池」模式下使用自动收码。

邮箱码和二次认证码各允许连续输错后重试，连续 3 次失败会结束任务。邮箱及短信验证码的重发间隔为 60 秒，每个验证阶段最多重发 3 次。手动输入默认等待 300 秒，可在高级参数中调整为 60～900 秒；重试或重发不会重新计时。

等待时可点击「取消等待」。同一浏览器标签页刷新或切换页面后，可回到「单次注册」继续当前任务；服务重启后需要重新开始。验证码只用于本次验证，不写入数据库、日志或浏览器存储。自定义邮箱不会加入邮箱池；邮箱池任务取消或人工输入超时且尚未认证成功时，会释放所领取的地址。

目前支持原站提供的 TOTP、短信、恢复码和管理员码输入；仅提供硬件安全密钥、账号选择或恢复账号等额外流程时，页面会提示在原站完成处理。二次认证接口与字段按 Muse 当前公开客户端核对，离线验收使用模拟响应，实际可用性仍取决于服务端返回。

## 数据目录与配置

数据库默认位于**项目根目录的 `var/webui.db`**，首次启动时自动创建 `var/` 和数据库。后端源码位于 `backend/`，运行数据集中在根目录 `var/`，因此调整源码目录不会改变数据库位置。

| 环境变量 | 默认位置 | 用途 |
| --- | --- | --- |
| `MUSE_DB_PATH` | `var/webui.db` | 邮箱、账号结果、邀请码、配置及任务记录 |
| `MUSE_LOG_DIR` | `var/logs/` | 每个任务的日志文件 |
| `ICLOUD_DB_PATH` | `../icloud/data/workbench.db` | 可选的本地 iCloud 工作台数据库 |

默认路径相对于项目根目录解析。`MUSE_DB_PATH` 与 `MUSE_LOG_DIR` 指定的相对路径则相对于进程的工作目录；macOS 一键启动器会先进入项目根目录。需要固定位置时可指定绝对路径。变量需在启动进程前设置，例如：

```bash
MUSE_DB_PATH=./var/webui.db MUSE_LOG_DIR=./var/logs python scripts/start_webui.py
```

数据库与日志路径分别按以下顺序选择：环境变量显式指定的位置 → 已存在的 `var/` 默认位置 → 已存在的旧 `webui/` 位置 → 首次创建 `var/` 默认位置。例如，已有 `webui/webui.db` 且尚无 `var/webui.db` 时，仍继续使用旧数据库。

数据库、邮箱凭据、会话、代理列表、日志及 `task-*` 本地跟踪文件均受 `.gitignore` 保护。旧数据会保留原位；需要统一到 `var/` 时，请先停止服务并备份，再迁移数据库及其存在的 `-wal` / `-shm` 文件和日志。iCloud 密钥导出默认保存在 `var/exports/icloud_accounts.txt`。备份时请同时保存实际运行数据；不要将这些文件加入 Git。

### 本地 iCloud 同步（可选）

该功能要求本机存在兼容的 iCloud 工作台数据库，并能通过默认的 `http://127.0.0.1:4173` 中继取信：

```bash
python scripts/import_icloud.py --limit 10
python scripts/import_icloud.py --limit 10 --save-only
```

仅领取 `local_state='unused'` 且 `token_hash IS NULL` 的邮箱，不覆盖已分配的取件密钥；并发领取使用事务隔离。生成的明文取件链接追加到被忽略的 `var/exports/icloud_accounts.txt`（若检测到旧导出文件则继续追加到旧位置），`--save-only` 仅跳过写入本项目号池，仍会在 iCloud 工作台分配密钥。`--limit 0` 表示全部。

生成密钥前会先在导出文件旁的 `.pending.sqlite3` 交接库持久化可恢复的取件链接。导出或导入中断后，重新执行相同同步会优先恢复已分配但未交接完成的邮箱；不会为它们重新生成密钥。备份时一并保留交接库及其存在的 SQLite 附属文件，它与导出文本均含取件凭据。

## 开发与验收

测试统一存放在根目录 `tests/`：`frontend/` 为 Node.js 前端测试，`unit/` 与 `integration/` 为 Python 后端测试，`contracts/` 保存 API 和邮箱契约基线。前后端分别使用自己的测试执行器和依赖。

安装开发依赖后运行后端离线测试：

```bash
python -m pip install -r requirements/dev.txt
python -m pip check
python -m pytest -q
```

依赖更新应在新建虚拟环境中重新安装并验收。运行依赖暂将 `opentelemetry-api` 限制在 `>=1.44.0,<1.46.0`，避免 FastAPI telemetry 使用位置参数调用 1.46.0 的新日志接口时报错；这一限制也用于生产安装。

pytest 会使用临时数据库和日志目录，并阻止意外真实网络请求。测试包含原有的 18 个冒烟场景，以及数据库回收、凭据更新、iCloud 并发 / 回滚、日志隔离、API 边界、自定义邮箱及人工验证的完整交互回归。也可单独运行原有入口：

```bash
python tests/unit/test_onboarding_smoke.py
python tests/unit/test_runner_smoke.py
python tests/integration/test_webui_smoke.py
```

修改前端需要 **Node.js 22**：

```bash
cd frontend
npm ci
npm test
npm run build
```

`npm test` 会运行根目录 `tests/frontend/*.test.mjs`。测试使用 `.mjs` 显式声明 ES Module，所需前端依赖仍由 `frontend/package.json` 管理并从 `frontend/node_modules/` 解析。在仓库根目录也可执行 `npm --prefix frontend test`。

生产构建会更新 `frontend/dist/`，前端源码及对应构建资源应一起提交。开发模式可用 `npm run dev`，默认地址为 `http://127.0.0.1:5667/static/`，`/api` 转发到本地 8766 端口。

GitHub Actions 会全新安装 Python 3.10 / 3.12 / 3.13 依赖，检查依赖一致性并记录实际版本，再执行离线测试、前端测试和构建资源一致性检查。维护与提交规范见 [AGENTS.md](../AGENTS.md)，版本变化见 [changelog.md](changelog.md)。

模块边界与兼容入口见 [架构说明](architecture.md)，本轮离线验收证据、已知边界及本地联调步骤见 [验收与交接](verification.md)。
