#!/bin/bash
# macOS 启动器：在 Finder 里双击即可运行。
# 第一次运行会在本目录创建独立运行环境（.venv）并安装依赖，之后直接启动图形界面。
# 运行期间请保留弹出的终端窗口；关闭它也会关闭程序。
cd "$(dirname "$0")" || exit 1

# 从 Finder 启动时 PATH 里可能没有 Homebrew 或 python.org 的目录，这里补上
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin"

fail() {
    echo
    echo "启动失败：$1"
    echo
    read -r -p "按回车键关闭此窗口…" _
    exit 1
}

command -v python3 >/dev/null 2>&1 || fail "没有找到 Python 3。请先安装：https://www.python.org/downloads/macos/ （安装时勾选“Add Python to PATH”），或执行 brew install python"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || fail "需要 Python 3.8 或更新版本，当前是 $(python3 -V 2>&1)。"

# 独立的运行环境：不改动系统 Python，也不受 Homebrew “externally-managed” 限制
# （旧环境若因 Python 升级而损坏，会在这里被重建）
if [ ! -x .venv/bin/python ]; then
    echo "第一次运行：正在创建运行环境，请稍候…"
    rm -rf .venv
    python3 -m venv .venv || fail "创建运行环境失败。"
fi
.venv/bin/python -c 'import tkinter' 2>/dev/null || fail "当前 Python 没有图形界面组件 tkinter。请改装 python.org 的安装包（自带 tkinter）；Homebrew 用户执行 brew install python-tk@3.13（版本号与 python3 一致）。"

if ! .venv/bin/python -c 'import yt_dlp, imageio_ffmpeg' 2>/dev/null; then
    echo "正在安装依赖（只需要这一次），请稍候…"
    .venv/bin/python -m pip install -r requirements.txt || fail "依赖安装失败。请检查网络后重新双击运行。"
fi

echo "正在启动…"
.venv/bin/python media_downloader.py || fail "程序异常退出，请把上面的错误信息反馈到 GitHub 的 Issues。"
