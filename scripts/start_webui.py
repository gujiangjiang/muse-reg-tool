#!/usr/bin/env python3
"""WebUI 一键启动脚本：装依赖 → 跑 uvicorn。

用法：
    python scripts/start_webui.py             # 默认 127.0.0.1:8766
    python scripts/start_webui.py --port 9000 # 自定义端口
    python scripts/start_webui.py --host 0.0.0.0 --port 8766  # 内网监听
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

# Windows 控制台 GBK 编码兼容：强制 UTF-8 输出
if sys.platform.startswith("win"):
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("NO_PROXY", "localhost,127.0.0.1,::1")
    os.environ.setdefault("no_proxy", "localhost,127.0.0.1,::1")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[1]


def check_listen_address(host: str, port: int) -> None:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        if sys.platform != "win32":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((host, port))


def open_browser_when_ready(url: str, stopped: threading.Event) -> None:
    # 本机就绪探测不应经过系统代理；启动失败或超时后不再打开页面。
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 30
    while not stopped.is_set() and time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=1) as response:
                ready = response.status == 200
        except OSError:
            ready = False
        if ready and not stopped.is_set():
            try:
                webbrowser.open(url)
            except Exception:
                pass
            return
        stopped.wait(0.2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1", help="监听地址 (默认 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8766, help="监听端口 (默认 8766)")
    ap.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    ap.add_argument("--reload", action="store_true", help="开发模式 (代码改动自动重启)")
    args = ap.parse_args()
    if sys.version_info < (3, 10):
        ap.error("请使用 Python 3.10 或更高版本")
    if not 1 <= args.port <= 65535:
        ap.error("--port 必须在 1 到 65535 之间")
    try:
        check_listen_address(args.host, args.port)
    except OSError as exc:
        ap.error(
            f"无法监听 {args.host}:{args.port}：{exc}。"
            "若端口已被占用，请先停止原服务，或用 --port 9000 选择其他端口；"
            "移动或删除旧项目目录不会自动停止其后台进程。"
        )

    # 确保依赖装了
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
        import curl_cffi  # noqa: F401
        import requests  # noqa: F401
        import pydantic  # noqa: F401
    except ImportError:
        print("[!] 缺少运行依赖，正在按 requirements/runtime.txt 安装 ...")
        import subprocess
        subprocess.check_call([
            sys.executable, "-m", "pip", "install",
            "-r", str(ROOT / "requirements" / "runtime.txt"),
        ])

    sys.path.insert(0, str(ROOT))
    import uvicorn

    browser_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    if browser_host == "::":
        browser_host = "::1"
    if ":" in browser_host and not browser_host.startswith("["):
        browser_host = f"[{browser_host}]"
    url = f"http://{browser_host}:{args.port}/"
    print(f"\n🔔 Muse 批量注册 WebUI 启动中...")
    print(f"   访问: {url}\n")

    stopped = threading.Event()
    if not args.no_browser:
        threading.Thread(
            target=open_browser_when_ready,
            args=(url, stopped),
            daemon=True,
        ).start()

    try:
        uvicorn.run(
            "backend.webui.app:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
            log_level="info",
        )
    finally:
        stopped.set()


if __name__ == "__main__":
    main()
