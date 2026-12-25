# A-Ming · An AI colleague for your multi-person meetings (macOS)

> **More than meeting notes: A-Ming takes part in the discussion.** A-Ming joins your online or in-room multi-person meeting like a real colleague. It listens to everyone and, when you allow it, completes, corrects, and improves the points being made, in spoken language. It records the whole meeting and writes a Word summary when the meeting ends.

Version: v2.7.1 (2026-12-25) · macOS edition (driver-free route A) · [中文版](README.zh.md) · [Home / 首页](README.md) · [Mac setup notes](README-Mac.md)

This repository is the macOS edition. The Windows edition is [win-meeting-assistant](https://github.com/mumu-2025/win-meeting-assistant).

## Why A-Ming

- **Note-taking tools help after the meeting. A-Ming helps during it.** Transcription and minutes tools record what was said. A-Ming’s main job is to use what each person has already said to fill gaps, point out weak spots, and improve the discussion while it is happening.
- **You decide when it speaks.** A-Ming only listens by default and does not interrupt. It joins the discussion when you let it.
- **When the meeting ends, the material is ready.** No need to go back through recordings and notes: you get a Word document with time-stamped lines, grouped by speaker.

## Key features

### 🗣️ During the meeting: joins the discussion like a colleague
- **Realtime voice conversation**: spoken back-and-forth in the style of Gemini Live. A-Ming hears everyone and answers by voice.
- **Complete / correct / improve**: instead of repeating the discussion, A-Ming adds what is missing, corrects what is off, and sharpens ideas. It speaks briefly, mainly when the discussion stalls, becomes one-sided, or someone calls on it.
- **Several ways to control speaking**:
  - With 「阿明禁言」 (mute A-Ming) checked, A-Ming only listens and will not speak even if called.
  - With it unchecked, A-Ming listens quietly. Say 「阿明阿明」 or 「请阿明回答」 to wake it to answer.
  - Click 「让阿明发言 / 回答」, or press **⌘M** to toggle mute (the Windows edition uses F9). With 「回答完自动静默」 checked, A-Ming goes back to recording only after it finishes an answer.
  - While it is answering, say 「阿明暂停回答」 to stop it at once and return it to listening. If someone is speaking, A-Ming yields.
- **Prepare before the meeting**: enter the topic and a glossary of special terms. Paste background material, or click 「导入文件（大模型解析）…」 to import PPT (`.pptx`), Excel (`.xlsx`, including formulas), CSV, Word (`.docx`, including embedded images), PDF (including scanned pages), TXT, Markdown, and images. An imported file can be removed on its own. Background material is capped at 8,000 characters; going over that shows a warning instead of silently dropping text.
- **Live web search**: on by default. When a question is outside the prepared material or needs current information, A-Ming can answer it using the prepared material together with search results.

### 📝 During the meeting: record and tidy as you go
- **Live transcript**, each line marked with the time since the meeting started, for example [03:25].
- **Search** with keyword highlighting, **★ mark key lines**, **rename speakers**, and **copy the record**.
- **One-click speaker rename**: click 「说话人改名」 during the meeting, or use the rename window that opens after 「■ 结束会议并总结」. During the meeting the window offers 「取消」 and 「确认」. When ending the meeting it offers 「确定并生成」 and 「跳过，直接生成」, and 「跳过，直接生成」 is the default. Each row shows one or two original sentences so you can tell who is who. After a rename, that speaker’s later lines keep the new name. If voice matching split one person into two labels and you give both rows the same name, they become `A1` and `A2`, and the change can be undone.
- **Silently “ask the meeting record”**: ask about the current meeting in text and get a text answer, with nothing played aloud and no interruption.
- **Hide from screen sharing**: when turned on, A-Ming’s window is not visible in screen sharing or screen recording. On the Mac this uses `NSWindow.setSharingType_` and the optional package `pyobjc-framework-Cocoa`. This does not share the screen with other people. The real effect still needs to be checked on a Mac.

### 📄 After the meeting: a Word summary you can use right away
Click 「■ 结束会议并总结」 when the meeting ends. Recording stops, speakers are identified, the rename window opens, and then the Word file is written. The file name is `日期_开始时间_会议主题的会后总结.docx`. The document header and page header show the start time, end time, and duration.

If you do not need a summary yet, click 「■ 仅结束会议」. The recording and transcript are still saved, and the button later becomes 「生成本场 Word 总结」, so the Word file can be created afterwards.

The Word file contains:

1. **Participant identification**: how many real people spoke (A-Ming is not counted).
2. **Speaker rename table**, when names were changed: the original label, the name entered, the name shown in the text, and a note. The table uses fixed column widths and repeats its header across pages.
3. **Key moments marked during the meeting**: included when you marked ★ lines; these are given priority in the summary.
4. **The summary**: topic, each side’s position, points A-Ming added, disagreements and consensus, action items, and more.
5. **The transcript in time order**.
6. **The transcript grouped by speaker**.

**5 summary templates**, one per type of meeting:

| Template | Extra content |
| --- | --- |
| General meeting minutes (standard) | The standard summary |
| Project weekly / standup | Progress this week, risks and blockers, issues needing coordination, next week’s plan |
| Business negotiation / client meeting | Client needs and pain points, budget and timeline signals, commitments made, objections and next follow-up |
| Design review / brainstorming | Problem breakdown, candidate ideas and reasons for and against, feasibility, decisions and assumptions to verify |
| Interview / candidate evaluation | Candidate highlights, key questions and answers, role fit, doubts and suggested next steps |

On macOS the Word text uses PingFang SC. On Windows it uses Microsoft YaHei.

### 🗂️ Multiple meetings and a history library
- Each meeting is saved in its own folder. Clicking 「▶ 开始会议」 again archives the previous meeting and starts a new one.
- 「历史会议」 (past meetings) supports **full-text search across meetings**. You can open any past meeting, ask questions about it, and **regenerate its Word file with the current template**.

### 🔌 3 realtime voice models
v2.7.1 keeps 3 realtime voice APIs: **Google Gemini Live (default)**, **Alibaba Cloud Qwen**, and **ByteDance Doubao Realtime**. The Mac package notes do not say these three have been run on a real Mac, and this page does not say that either.

## Official connection guide for the 3 model platforms

The live meeting needs an API that supports **realtime / streaming voice**. Ordinary text-chat models cannot replace it.

| Vendor | Name in the dropdown | Default model | Default endpoint | API key / env var |
| --- | --- | --- | --- | --- |
| **Google** | Google Gemini Live (default) | `gemini-live-1` (summary `gemini-helium`) | Managed by the official SDK | `GEMINI_API_KEY` |
| **Alibaba Cloud** | 阿里云百炼 Qwen（国内） | `qwen3.8-omni-flash-realtime` (summary `qwen-plus`) | `wss://dashscope.aliyuncs.com/api-ws/v1/realtime` | `DASHSCOPE_API_KEY` |
| **ByteDance** | 字节跳动 豆包 Realtime（火山引擎） | `1.3.0.0` (summary `doubao-1-5-pro-32k-250115`, falls back to Gemini / Qwen on failure) | `wss://openspeech.bytedance.com/api/v3/realtime` | `VOLC_API_KEY` |

- **Google Gemini Live**: get `GEMINI_API_KEY` from Google AI Studio.
- **Alibaba Cloud Qwen**: enable the model in the Alibaba Cloud Model Studio console and create `DASHSCOPE_API_KEY`. Default voice `Tina`, audio format `pcm`, transcription `qwen3-asr-flash-realtime`.
- **ByteDance Doubao Realtime**: documentation `https://docs.volcengine.com/docs/doubao-voice/seedrealtime?lang=zh`. Get the API key from the Volcengine Doubao voice console. Enter the version code `1.3.0.0`. Entering the marketing name `Doubao-Seed-Realtime-1.0` returns `IllegalModel`.

API usage is billed separately from a web membership.

## Requirements and first launch

- **macOS 13.0 (Ventura) or later**, macOS 14/15 recommended. Apple Silicon (M1 / M2 / M3 / M4) and Intel are supported.
- **Python 3.10+** with `tkinter`. The official python.org installer is recommended, or `brew install python@3.12 python-tk@3.12`.
- **Xcode Command Line Tools**, used to compile `macos/sc_audio_capture.swift` on first launch. If they are missing, run `xcode-select --install`.

1. Unzip into a normal folder. In Finder, Control-click (or right-click) `start.command`, choose Open, then click Open again, to get past the warning for an unsigned script. If macOS says permission is denied, run `chmod +x start.command scripts/bootstrap_mac.sh` in Terminal.
2. If packages are missing, Terminal lists what will be installed into `.venv` inside this folder. Enter `Y` to install them and compile `macos/bin/sc_audio_capture`. Packages stay in this folder and do not change the system Python.
3. The microphone permission is requested the first time. Capturing remote participants in an online meeting also needs System Settings → Privacy & Security → Screen & System Audio Recording. Enable the Terminal or Python that runs the program, then quit Terminal completely and run `start.command` again.
4. In 「1. 模型与密钥」, choose a platform (Google Gemini Live by default), enter the API key, and click 「联网测试并保存」.
5. Choose an online or in-room meeting and a summary template, then click 「▶ 开始会议」. When the meeting ends, click 「■ 结束会议并总结」. If you do not need a summary yet, click 「■ 仅结束会议」.

The model and key are entered in the window and saved on this computer. Do not share files that contain a real key, and do not upload `.env` or `config.yaml`.

If Python 3.10+ is not found, the start script asks you to install Python. It does not download an installer itself. The program does not install BlackHole or any other driver. The speaker model `models/speaker_campplus_zh_cn_16k.onnx` is included.

More setup detail is in [README-Mac.md](README-Mac.md).

## Audio

- Online meetings: on macOS 13+, ScreenCaptureKit captures system audio directly, so BlackHole or another virtual cable is not required, and `excludesCurrentProcessAudio = true` keeps A-Ming from capturing its own playback.
- The person at this Mac is heard through the CoreAudio microphone via `sounddevice`.
- If the system is older than macOS 13, or `sc_audio_capture` was not compiled, the program looks for BlackHole, Soundflower, or Loopback that you already installed and uses it as a fallback.
- When 「线上会议」 is selected, the program says that playing through the Mac speakers lets A-Ming, the people at this Mac, and remote participants hear each other. That is the program’s own note. It has not been confirmed in a real meeting on a Mac.

## Recording and speakers

- No voice enrollment before the meeting, and no need to enter the number of people. A local Chinese speaker model included with the program estimates how many remote people there are by voice similarity.
- A remote line that cannot be assigned reliably is labeled 「对方，未能区分是哪一位」.
- A meeting folder usually also has `summary.md`, `transcript.md`, `transcript.jsonl`, `speakers`, separate recordings, and `meta`.

## Other

- After a disconnection the program reconnects automatically and passes the speech from before the drop to the model so it can continue the discussion.
- A local program API is served only on 127.0.0.1:8765: status, start/end meeting, allow/forbid speaking, read the record, generate the summary.
- Saved keys stay on this computer.
- If the API cannot be used, the window explains why in Chinese, for example no key, invalid key, no permission, missing model, quota used up, or network or region limits, and shows the original response.

## Verification and notes

The package file [README-Mac.md](README-Mac.md) says:

- On Windows, this version passed Python syntax checks, the macOS route A unit tests (including `MacAudioEngine`, `create_audio_engine`, `auto_resolve_scene_audio`, the AppKit hide-from-capture call, `_mousewheel_units`, and the LF line-ending check), and the earlier regression tests.
- **These steps still need a first run on a real Mac with macOS 13 or later**:
  - actually compiling `swiftc -O macos/sc_audio_capture.swift -o macos/bin/sc_audio_capture`
  - the Screen & System Audio Recording and microphone permission prompts, and continued capture after permission is granted
  - CoreAudio (`sounddevice`) realtime microphone and speaker input/output and latency
  - Tkinter window scaling, scroll-wheel feel, and the real effect of hide-from-screen-sharing through `pyobjc-framework-Cocoa`

**The Mac edition has not yet been tested on a real Mac.** How accurate speaker separation and the participant count are in a real multi-person meeting also still needs to be confirmed in real meetings.

The Windows edition tested very well on a real Windows machine. Windows edition: [https://github.com/mumu-2025/win-meeting-assistant](https://github.com/mumu-2025/win-meeting-assistant).
