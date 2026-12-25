# 阿明 · 多人会议语音助手 v2.7.1（macOS 免驱版 · 路线 A）

本版本基于 **macOS 13+ Apple ScreenCaptureKit** 实现免装虚拟声卡系统内录，保留全部核心功能：

- 仅保留 3 个实时语音大模型接口：**Google Gemini Live（默认）**、**阿里云百炼 Qwen（国内）**、**字节跳动 豆包 Realtime（火山引擎）**
- 线上会议免装 BlackHole 等虚拟声卡：原生 `ScreenCaptureKit` 直接采集系统声音，并通过 `excludesCurrentProcessAudio = true` 排除阿明自身播音，杜绝自回声
- 会前背景资料多格式解析（`.pptx` / `.xlsx` 含公式 / `.csv` / `.docx` 含图片扫描 / `.pdf` 含图片扫描 / `.txt` / `.md` / 图片）与按文件单独删除
- 实时联网搜索与材料综合回答、人类发言优先让路、静默记录零回复、语音口令「阿明暂停回答」
- 会议中与结束前双场景「说话人改名」弹窗（`取消`/`确认` 与默认 `跳过，直接生成`/`确定并生成`）、同名自动编号 `A1`/`A2`、Word 智能主题命名与固定列宽对照表
- 支持 **Apple Silicon（M1 / M2 / M3 / M4）** 与 **Intel** Mac

---

## 一、系统要求

- **macOS 13.0（Ventura）或更高版本**（推荐 macOS 14/15）
- **Python 3.10+**（含 `tkinter`；推荐从 [python.org](https://www.python.org/downloads/macos/) 下载官方安装包，或 `brew install python@3.12 python-tk@3.12`）
- **Xcode 命令行工具**（用于首次自动编译 `macos/sc_audio_capture.swift`；如未安装，运行 `xcode-select --install`）

---

## 二、首次启动（免 Gatekeeper 拦截）

1. 将压缩包解压到普通目录（如「文稿」或「桌面」）。
2. 在 Finder 中找到 **`start.command`**：
   - **首次打开请按住 `Control` 键点击（或右键点击）`start.command` → 选择「打开」→ 再点「打开」**，即可绕过 macOS 对未签名脚本的拦截提示。
   - 若提示权限不足，可在终端执行：
     ```bash
     chmod +x start.command scripts/bootstrap_mac.sh
     ```
3. 终端会列出首次需要安装的依赖（安装在当前文件夹的 `.venv` 内，不会污染系统 Python），输入 `Y` 回车即可自动安装并编译 `macos/bin/sc_audio_capture`。

---

## 三、首次系统授权（仅需一次）

在 macOS 上正常开会需要两项系统隐私授权：

1. **麦克风权限**：首次运行时系统会弹窗询问，点击「允许」（路径：`系统设置 → 隐私与安全性 → 麦克风`）。
2. **录屏与系统录音权限（采集线上会议对方声音必需）**：
   - 打开 `系统设置 → 隐私与安全性 → 录屏与系统录音`
   - 勾选你用于运行本程序的 **终端（Terminal）**（或 Python）
   - 授权后 **完全退出终端并重新运行 `start.command`**

> 提示：可选的「共享屏幕隐身」依赖 `pyobjc-framework-Cocoa`（`bootstrap_mac.sh` 会尝试自动安装），通过 `NSWindow.setSharingType_` 控制窗口是否被共享/录屏捕获。Mac 版主界面禁言快捷键为 **`⌘M`**（Windows 版为 `F9`）。

---

## 四、可选回退：BlackHole 虚拟声卡

若你在 macOS < 13 或未编译 `sc_audio_capture` 的环境中运行，程序会自动检测你已自行安装的 **BlackHole / Soundflower / Loopback** 虚拟声卡并作为内录回退；本程序不会擅自安装任何驱动程序。

---

## 五、离线测试与真机验证边界

- 本版已在 Windows 环境中完成 Python 语法检查、macOS 路线 A 专项单元测试（含 `MacAudioEngine`、`create_audio_engine`、`auto_resolve_scene_audio`、`AppKit` 隐身调用、`_mousewheel_units`、脚本 LF 换行校验）及全部历史回归测试。
- **以下环节需在真实 macOS 13+ 机器上首次运行验证**：
  - `swiftc -O macos/sc_audio_capture.swift -o macos/bin/sc_audio_capture` 实际编译
  - macOS「录屏与系统录音」与「麦克风」权限弹窗与授权后连续内录
  - CoreAudio（`sounddevice`）实时麦克风/扬声器收放音与延时
  - macOS Tkinter 窗口缩放、滚轮手感与 `pyobjc-framework-Cocoa` 共享屏幕隐身实际效果
