# Muse Reg Tool

[![版本](https://img.shields.io/badge/version-2.4.0-blue)](docs/changelog.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](requirements/runtime.txt)
[![许可证](https://img.shields.io/badge/license-AGPL--3.0-green)](LICENSE)

面向 `muse.ai` 的 HTTP 注册流程与账号管理工具，提供 FastAPI 服务和 Vue 3 + Element Plus 控制台，支持邮箱管理、任务日志、邀请码管理及账号结果导出。

## 功能

- **协议与业务流**：HTTP 协议客户端、引导解析、验证码筛选及批量执行，连接邮箱与注册流程。
- **邮箱来源**：支持 iCloud 邮件中继、标准 OTP JSON 源、Cloudflare Temp Mail，以及 Outlook IMAP / Graph。
- **任务与状态**：单次任务、批量启停、代理配置、实时日志、地区候补及服务端拒绝保护。注册后优先保存核心凭据，保留受限或待处理账号。
- **账号与邀请码**：按状态查询、检测、补兑及文本 / JSON 导出；邀请码余量以本地设置和服务端返回为准。

上游快照按日语和日本地区场景实现。服务端协议及地区策略可能变化，实际可用性以站点规则和返回结果为准。

## 文档

- [安装与启动](docs/guide.md#安装与启动)：macOS 一键启动、Windows 与 Linux 启动方式。
- [使用流程](docs/guide.md#使用流程)：邮箱配置、导入、注册与结果管理。
- [数据目录与配置](docs/guide.md#数据目录与配置)：数据库、日志、环境变量及本地 iCloud 同步。
- [开发与验收](docs/guide.md#开发与验收)：离线测试、前端构建及 CI。
- [项目结构](docs/guide.md#项目结构)：源码、脚本和运行数据的目录划分。
- [变更记录](docs/changelog.md) · [维护约定](AGENTS.md)

## 致谢

- [kakawaa/muse-JP-Reg](https://github.com/kakawaa/muse-JP-Reg)：原始代码作者与项目来源。
- [duwqijlk/muse-protocol](https://github.com/duwqijlk/muse-protocol)：上游注明的纯 HTTP 协议实现与研究来源。

本项目延续原始代码的 [AGPL-3.0 许可证](LICENSE)。请遵守目标站点服务条款及适用法律，仅对自己有权使用的邮箱和账号进行操作。
