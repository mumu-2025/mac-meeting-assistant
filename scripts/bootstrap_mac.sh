#!/bin/bash
set -euo pipefail

# macOS 启动与首次环境引导脚本（路线 A：macOS 13+ ScreenCaptureKit 免装虚拟声卡）

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$APP_DIR"

VENV_DIR="$APP_DIR/.venv"
REQ_FILE="$APP_DIR/requirements-mac.txt"
SWIFT_SRC="$APP_DIR/macos/sc_audio_capture.swift"
SC_BIN="$APP_DIR/macos/bin/sc_audio_capture"

echo "================================================================"
echo "  阿明 · 多人会议语音助手 v2.7.1（macOS 免驱版 · 路线 A）"
echo "================================================================"

# 1. 检查 macOS 版本 (>= 13.0)
OS_NAME="$(uname -s)"
if [ "$OS_NAME" != "Darwin" ]; then
  echo "【提示】当前系统不是 macOS（检测到: $OS_NAME），此脚本仅用于 macOS。"
  exit 1
fi

MACOS_VER="$(sw_vers -productVersion 2>/dev/null || echo "0.0")"
MACOS_MAJOR="$(echo "$MACOS_VER" | cut -d. -f1)"
echo "当前系统：macOS $MACOS_VER（$(uname -m)）"
if [ "${MACOS_MAJOR:-0}" -lt 13 ]; then
  echo "【提示】ScreenCaptureKit 免驱系统内录需要 macOS 13.0 (Ventura) 或更高版本。"
  echo "        当前版本仍可使用麦克风模式，或自行安装 BlackHole 虚拟声卡作为回退。"
fi

# 2. 查找 Python 3.10+
find_python() {
  local candidates=(
    "$VENV_DIR/bin/python3"
    "/opt/homebrew/bin/python3"
    "/usr/local/bin/python3"
    "/Library/Frameworks/Python.framework/Versions/Current/bin/python3"
    "$(command -v python3 2>/dev/null || true)"
  )
  for py in "${candidates[@]}"; do
    [ -z "$py" ] && continue
    [ ! -x "$py" ] && continue
    if "$py" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      echo "$py"
      return 0
    fi
  done
  return 1
}

BASE_PY="$(find_python || true)"
if [ -z "$BASE_PY" ]; then
  echo ""
  echo "【缺少 Python 3.10+】请先安装 Python 3.10 或更高版本（推荐包含 Tk 界面支持）："
  echo "  方式 1：到官网下载安装 https://www.python.org/downloads/macos/"
  echo "  方式 2：Homebrew 安装：brew install python@3.12 python-tk@3.12"
  exit 1
fi
echo "检测到 Python：$BASE_PY ($("$BASE_PY" -c 'import sys; print(sys.version.split()[0])'))"

# 3. 检查 tkinter
if ! "$BASE_PY" -c 'import tkinter' >/dev/null 2>&1; then
  echo ""
  echo "【缺少 tkinter 图形界面支持】"
  echo "  如使用 Homebrew Python，请执行：brew install python-tk"
  echo "  或直接安装 python.org 官方 macOS 安装包（自带 Tk）。"
  exit 1
fi

# 4. 首次安装或依赖缺失时展示清单并征得确认
NEED_INSTALL=0
if [ ! -x "$VENV_DIR/bin/python3" ]; then
  NEED_INSTALL=1
else
  if ! "$VENV_DIR/bin/python3" -c 'import google.genai, websockets, fastapi, uvicorn, numpy, yaml, dotenv, httpx, soundfile, docx, sherpa_onnx, openpyxl, pptx, fitz, PIL, sounddevice' >/dev/null 2>&1; then
    NEED_INSTALL=1
  fi
fi

if [ "$NEED_INSTALL" -eq 1 ]; then
  echo ""
  echo "首次运行（或检测到新依赖），需要准备以下组件（安装到本文件夹 .venv 内，不影响系统）："
  echo "----------------------------------------------------------------"
  echo "  1. google-genai / websockets / httpx   实时语音与联网搜索"
  echo "  2. fastapi / uvicorn                   本机状态与控制接口"
  echo "  3. numpy / soundfile / sounddevice     CoreAudio 音频采集与播音"
  echo "  4. PyYAML / python-dotenv              配置与环境变量"
  echo "  5. python-docx / sherpa-onnx           Word 纪要与离线声纹分离"
  echo "  6. openpyxl / python-pptx / pymupdf / Pillow  多格式资料与图片解析"
  echo "  7. pyobjc-framework-Cocoa（可选）      共享屏幕/录屏隐身"
  echo "  8. sc_audio_capture（本地编译）        ScreenCaptureKit 免驱系统内录"
  echo "----------------------------------------------------------------"
  read -r -p "是否现在自动安装并继续启动？[Y/n] " ANS
  ANS="${ANS:-Y}"
  case "$ANS" in
    [Yy]*)
      ;;
    *)
      echo "已取消安装。"
      exit 0
      ;;
  esac

  if [ ! -x "$VENV_DIR/bin/python3" ]; then
    echo "正在创建虚拟环境 .venv ..."
    "$BASE_PY" -m venv "$VENV_DIR"
  fi
  VENV_PY="$VENV_DIR/bin/python3"
  echo "正在升级 pip 并安装依赖（requirements-mac.txt）..."
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install -r "$REQ_FILE"

  echo "尝试安装可选组件 pyobjc-framework-Cocoa（用于共享屏幕隐身，失败可忽略）..."
  "$VENV_PY" -m pip install "pyobjc-framework-Cocoa>=10.0" || echo "【提示】可选组件未安装成功，不影响语音与会议纪要功能。"
fi

VENV_PY="$VENV_DIR/bin/python3"

# 5. 编译原生 ScreenCaptureKit 系统音频采集工具
if [ ! -x "$SC_BIN" ]; then
  echo ""
  if command -v swiftc >/dev/null 2>&1; then
    echo "正在编译 macOS 原生系统音频采集工具（ScreenCaptureKit）..."
    mkdir -p "$(dirname "$SC_BIN")"
    if swiftc -O "$SWIFT_SRC" -o "$SC_BIN"; then
      chmod 755 "$SC_BIN"
      echo "编译完成：$SC_BIN"
    else
      echo "【警告】swiftc 编译失败；若无 Virtual Audio 设备，将暂时仅录麦克风。"
    fi
  else
    echo "【提示】未检测到 swiftc（Xcode 命令行工具）。"
    echo "  如需免装虚拟声卡采集线上会议对方声音，请在终端运行："
    echo "    xcode-select --install"
    echo "  完成后重新双击 start.command 即可自动编译。"
  fi
fi

# 6. 检查「录屏与系统录音」权限
if [ -x "$SC_BIN" ] && [ "${MACOS_MAJOR:-0}" -ge 13 ]; then
  if "$SC_BIN" --check-permission >/dev/null 2>&1; then
    echo "权限检查：✅ 录屏与系统录音权限已就绪。"
  else
    echo ""
    echo "【需要授权一次】尚未获得「录屏与系统录音」权限。"
    echo "  请打开：系统设置 → 隐私与安全性 → 录屏与系统录音"
    echo "  勾选你用于运行本程序的「终端（Terminal）」或 Python，完成后退出并重新打开。"
    echo "  （若现在继续启动，麦克风仍可用，但线上会议对方声音可能无法内录。）"
    echo ""
  fi
fi

echo "正在启动阿明会议语音助手 ..."
exec "$VENV_PY" "$APP_DIR/main.py" "$@"
