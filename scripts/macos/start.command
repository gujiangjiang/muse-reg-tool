#!/bin/bash
set -euo pipefail

on_exit() {
    local result=$?
    if [ "$result" -ne 0 ] && [ "$result" -ne 130 ]; then
        printf '\n[!] 启动失败，请查看上方提示或 docs/guide.md 的安装说明。\n'
        if [ -t 0 ]; then
            read -r -p '按回车键关闭窗口...' reply || true
        fi
    fi
}
trap on_exit EXIT

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
cd -- "$project_root"
export PATH="${PATH}:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin"

printf 'Muse Reg Tool — macOS 启动器\n\n'
python_exec="$project_root/.venv/bin/python"

if [ ! -x "$python_exec" ]; then
    if [ -e "$project_root/.venv" ] || [ -L "$project_root/.venv" ]; then
        printf '[!] 已有 .venv，但其中的 Python 不可用。请按使用指南重新创建虚拟环境。\n' >&2
        exit 1
    fi

    bootstrap_python=''
    for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10 \
        /opt/homebrew/bin/python3 /usr/local/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
        if command -v "$candidate" >/dev/null 2>&1 && \
            "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
            bootstrap_python="$candidate"
            break
        fi
    done

    if [ -z "$bootstrap_python" ]; then
        printf '[!] 未找到 Python 3.10 或更高版本，请先安装 Python 后重新双击启动。\n' >&2
        exit 1
    fi

    printf '[..] 正在创建项目虚拟环境 .venv ...\n'
    "$bootstrap_python" -m venv "$project_root/.venv"
fi

if ! "$python_exec" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    printf '[!] .venv 需要可用的 Python 3.10 或更高版本，请按使用指南重新创建虚拟环境。\n' >&2
    exit 1
fi

printf '[..] 正在启动服务，缺少运行依赖时会自动安装。\n'
printf '     在此窗口按 Ctrl+C 停止服务。\n\n'
export PYTHONUNBUFFERED=1
"$python_exec" "$project_root/scripts/start_webui.py" "$@"
