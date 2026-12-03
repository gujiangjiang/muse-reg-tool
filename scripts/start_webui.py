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
import sys
import webbrowser
from pathlib import Path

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
SOURCE_DIR = ROOT / "src"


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

    sys.path.insert(0, str(SOURCE_DIR))
    import uvicorn

    browser_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    if browser_host == "::":
        browser_host = "::1"
    if ":" in browser_host and not browser_host.startswith("["):
        browser_host = f"[{browser_host}]"
    url = f"http://{browser_host}:{args.port}/"
    print(f"\n🔔 Muse 批量注册 WebUI 启动中...")
    print(f"   访问: {url}\n")

    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    uvicorn.run(
        "muse_reg.webui.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
