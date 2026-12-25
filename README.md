# 阿明 · 多人会议里的 AI 参会同事（macOS，v2.7.1） / A-Ming · An AI colleague for your multi-person meetings (macOS, v2.7.1)

**中文** · [English below](#english) · [中文详细说明](README.zh.md) · [English detailed description](README.en.md) · [Mac 安装说明](README-Mac.md)

> **不只是记录会议，而是参与讨论。**
> 阿明像一位真人同事一样，坐进你的线上或线下多人会议：听各方发言，在你允许时用口语**补全、纠偏、优化**大家的观点；全程自动记录；散会后生成 **Word 总结**。

这是 **macOS 版**（免驱版 · 路线 A）。Windows 版在另一个仓库：[win-meeting-assistant](https://github.com/mumu-2025/win-meeting-assistant)。

- 🗣️ **会中参与讨论**：实时语音对话，重点是补全遗漏、纠正偏差、完善观点，而不是复述流水账。问到会前材料之外的问题或实时信息时，也可以结合联网搜索直接回答。
- 🎛️ **你决定它什么时候开口**：默认只听不说；喊「阿明阿明」、点「让阿明发言 / 回答」、按 **⌘M** 都可以控制。回答完可自动回到静默；回答时喊「阿明暂停回答」会马上停下。
- 📝 **边开边记**：实时转写带时间标记，支持关键词查找高亮、★ 标重点、说话人一键改名、复制记录，以及不外放的文字「问会议记录」。
- 📎 **会前背景资料**：可导入 PPT、Excel、CSV、Word、PDF、TXT、Markdown 和图片，由大模型提炼后再给会中讨论和会后总结参考。
- 📄 **会后一份 Word**：文件名带日期、开始时间和会议主题。内容包括参会人识别、说话人改名对照、会中标记的重点、总结（含分歧共识与待办），以及按时间顺序和按说话人分开的发言记录。
- 🎧 **线上会议免装虚拟声卡**：基于 macOS 13+ 的 ScreenCaptureKit 直接采集系统声音，并排除阿明自己的播音，避免自回声。
- 💻 **Apple Silicon 与 Intel**：支持 M1 / M2 / M3 / M4 和 Intel Mac，需要 macOS 13.0（Ventura）或更高版本。
- 🔌 **3 个实时语音模型**：Google Gemini Live（默认）、阿里云百炼 Qwen、字节跳动 豆包 Realtime。

## 说明文档 / Documentation

- [中文详细说明（v2.7.1）](README.zh.md)
- [English detailed description (v2.7.1)](README.en.md)
- [Mac 安装与首次授权说明 / Mac setup notes](README-Mac.md)

### 3 大模型平台官方接入指南 / Official guide for the 3 model platforms

| 平台 / Platform | 默认模型 / Default model | 默认接口 / Default endpoint |
| --- | --- | --- |
| Google Gemini Live（默认 / default） | `gemini-live-1` | 官方 SDK 自动管理 / managed by the official SDK |
| 阿里云百炼 Qwen（国内） / Alibaba Cloud Qwen | `qwen3.8-omni-flash-realtime` | `wss://dashscope.aliyuncs.com/api-ws/v1/realtime` |
| 字节跳动 豆包 Realtime（火山引擎） / ByteDance Doubao Realtime | `1.3.0.0` | `wss://openspeech.bytedance.com/api/v3/realtime` |

更完整的接入说明见 [中文详细说明](README.zh.md) 和 [English detailed description](README.en.md)。 / Fuller connection notes are in the detailed descriptions.

## 快速开始 / Quick start

1. 解压到「文稿」或「桌面」等普通目录。在 Finder 中按住 Control 点击（或右键点击）`start.command`，选择「打开」，再点「打开」。 / Unzip into a normal folder such as Documents or Desktop. In Finder, Control-click (or right-click) `start.command`, choose Open, then click Open again.
2. 首次运行会列出要安装到本文件夹 `.venv` 的组件，输入 `Y` 回车后自动安装，并编译 `macos/bin/sc_audio_capture`。 / On first run it lists the packages to install into `.venv` inside this folder. Enter `Y` to install them and compile `macos/bin/sc_audio_capture`.
3. 首次使用线上会议时，在「系统设置 → 隐私与安全性」允许麦克风，并在「录屏与系统录音」勾选运行本程序的终端或 Python，然后完全退出终端再重新打开。 / The first time you use an online meeting, allow the microphone in System Settings → Privacy & Security, and enable the Terminal or Python that runs the program under Screen & System Audio Recording. Then quit Terminal completely and start again.
4. 在「1. 模型与密钥」选择平台、填写 API Key，点「联网测试并保存」。默认是 Google Gemini Live。 / In “模型与密钥”, choose a platform, paste the API key, and click “联网测试并保存”. The default is Google Gemini Live.
5. 选择线上会议或线下围坐和纪要模板，点「▶ 开始会议」。散会后点「■ 结束会议并总结」；若暂时不需要总结，可点「■ 仅结束会议」。 / Choose an online or in-room meeting and a summary template, then click “▶ 开始会议”. When it ends, click “■ 结束会议并总结”, or click “■ 仅结束会议” if you do not need a summary yet.

## 验证情况 / Verification

**Mac 版暂未真机测试。** 包内说明写明：本版已在 Windows 环境完成 Python 语法检查、macOS 路线 A 专项单元测试和历史回归测试。以下环节仍需在真实 macOS 13+ 机器上首次运行验证：`swiftc` 编译 `sc_audio_capture`、「录屏与系统录音」和麦克风权限及授权后的连续内录、CoreAudio 实时收放音与延时，以及 Tk 窗口缩放、滚轮手感和共享屏幕隐身的实际效果。

**The Mac edition has not yet been tested on a real Mac.** The package notes say this version passed Python syntax checks, the macOS route A unit tests, and the earlier regression tests on Windows. These steps still need a first run on a real Mac with macOS 13 or later: compiling `sc_audio_capture` with `swiftc`, the Screen & System Audio Recording and microphone permission prompts and continued capture afterwards, CoreAudio realtime input/output and latency, and the Tk window scaling, scroll-wheel feel, and hide-from-screen-sharing behavior.

Windows 版在真机上测试非常顺利。Windows 版仓库：[win-meeting-assistant](https://github.com/mumu-2025/win-meeting-assistant)。

The Windows edition tested very well on a real Windows machine. Windows edition: [win-meeting-assistant](https://github.com/mumu-2025/win-meeting-assistant).

Windows 版 / Windows edition: https://github.com/mumu-2025/win-meeting-assistant

---

<a id="english"></a>

## English

> **More than meeting notes: A-Ming takes part in the discussion.**
> A-Ming joins your online or in-room multi-person meeting like a real colleague. It listens to everyone and, when you allow it, **completes, corrects, and improves** the points being made, in spoken language. It records the whole meeting and writes a **Word summary** afterwards.

This repository is the **macOS edition** (driver-free route A). The Windows edition is in [win-meeting-assistant](https://github.com/mumu-2025/win-meeting-assistant).

- 🗣️ **Joins the discussion live**: realtime spoken conversation focused on filling gaps, correcting weak spots, and sharpening ideas, not reciting minutes. It can also use live web search to answer questions outside the prepared material.
- 🎛️ **You decide when it speaks**: it only listens by default. Wake it by saying “阿明阿明”, click “让阿明发言 / 回答”, or press **⌘M**. After it answers, it can return to listening on its own. While it is answering, say “阿明暂停回答” to stop it.
- 📝 **Records as you go**: live time-stamped transcript, keyword search with highlighting, ★ key-line marks, one-click speaker renaming, copying, and text questions about the meeting record that are answered silently.
- 📎 **Background before the meeting**: import PPT, Excel, CSV, Word, PDF, TXT, Markdown, and images. A model extracts the useful points for the live discussion and the later summary.
- 📄 **One Word file afterwards**: the file name includes the date, the start time, and the meeting topic. It covers participant identification, a speaker-rename table, key moments marked in the meeting, the summary (including disagreements, consensus, and action items), and the transcript in time order and by speaker.
- 🎧 **Online meetings without a virtual audio cable**: on macOS 13+, ScreenCaptureKit captures system audio directly and excludes A-Ming’s own playback, so it does not hear itself.
- 💻 **Apple Silicon and Intel**: supports M1 / M2 / M3 / M4 and Intel Macs, on macOS 13.0 (Ventura) or later.
- 🔌 **3 realtime voice models**: Google Gemini Live (default), Alibaba Cloud Qwen, and ByteDance Doubao Realtime.

**The Mac edition has not yet been tested on a real Mac.** The Windows edition tested very well on a real Windows machine: https://github.com/mumu-2025/win-meeting-assistant

macOS only. Setup notes: [README-Mac.md](README-Mac.md) · Full description: [README.en.md](README.en.md) · 中文说明：[README.zh.md](README.zh.md)
