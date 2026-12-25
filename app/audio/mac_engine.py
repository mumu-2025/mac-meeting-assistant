from __future__ import annotations

"""macOS 音频引擎（路线 A：macOS 13+ ScreenCaptureKit 免驱系统内录 + CoreAudio 麦克风/播放）。

设计要点：
- 麦克风输入与 AI 播音输出通过 `sounddevice` (CoreAudio) 访问，兼容 Apple Silicon 与 Intel。
- 系统音频（线上会议对方说话）默认通过 `macos/bin/sc_audio_capture`（Swift ScreenCaptureKit 子进程）
  输出 16 kHz / 16-bit LE 单声道 PCM，原生设置 `excludesCurrentProcessAudio = true` 排除本程序自身声音。
- 若用户未编译或未授予屏幕录音权限：
  - 权限被拒时会抛出清晰的中文引导错误（系统设置 → 隐私与安全性 → 录屏与系统录音）。
  - 缺少 helper 且系统已自装 BlackHole/Soundflower 等虚拟声卡时自动回退到 CoreAudio 虚拟输入。
  - 若都不可用，则退化为静音占位（麦克风仍正常工作）。
- 单线程串行 `_playback_loop()` + generation 令牌 `stop_playback()`，避免阻塞 WebSocket 回调并杜绝叠音。
"""

import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np

from app.audio.engine import (
    AudioChunk,
    AudioEngine,
    LOOPBACK_GATE_TAIL_SEC,
    TARGET_IN_RATE,
    TARGET_OUT_RATE,
    _coerce_rate,
    _is_virtual_audio_device,
    _should_gate_mic_echo,
    float_to_pcm16,
    pcm16_duration_sec,
    resample_mono,
    to_mono_float,
)

ROOT = Path(__file__).resolve().parents[2]
SC_CAPTURE_SWIFT = ROOT / "macos" / "sc_audio_capture.swift"
SC_CAPTURE_BIN = ROOT / "macos" / "bin" / "sc_audio_capture"

PERMISSION_HELP_CN = (
    "未获得 macOS「录屏与系统录音」权限。\n"
    "请打开「系统设置 → 隐私与安全性 → 录屏与系统录音」，"
    "勾选你用于启动本程序的终端（Terminal）或 Python，完成后退出并重新运行程序。"
)


def _safe_rate_candidates(rate: int) -> list[int]:
    out: list[int] = []
    for r in (rate, 48000, 44100, 16000, 24000):
        cr = _coerce_rate(r)
        if cr not in out:
            out.append(cr)
    return out


def _import_sounddevice():
    import sounddevice as sd  # type: ignore

    return sd


def _enumerate_sd_devices(*, is_input: bool) -> list[str]:
    try:
        sd = _import_sounddevice()
        devs = sd.query_devices()
    except Exception:
        return []
    key = "max_input_channels" if is_input else "max_output_channels"
    names: list[str] = []
    for info in devs:
        if int(info.get(key) or 0) <= 0:
            continue
        name = str(info.get("name") or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def _match_sd_device_index(sd, keyword: str, *, is_input: bool) -> int | None:
    kw = (keyword or "").strip().lower()
    if not kw:
        return None
    key = "max_input_channels" if is_input else "max_output_channels"
    try:
        devs = sd.query_devices()
    except Exception:
        return None
    candidates: list[tuple[int, str]] = []
    for i, info in enumerate(devs):
        if int(info.get(key) or 0) <= 0:
            continue
        name = str(info.get("name") or "").strip().lower()
        candidates.append((i, name))
    for i, low in candidates:
        if low == kw:
            return i
    for i, low in candidates:
        if kw in low:
            return i
    return None


def _default_sd_device_index(sd, *, is_input: bool) -> int | None:
    try:
        default = sd.default.device
        if isinstance(default, (tuple, list)) and len(default) >= 2:
            idx = int(default[0] if is_input else default[1])
            if idx >= 0:
                return idx
    except Exception:
        pass
    try:
        info = sd.query_devices(kind="input" if is_input else "output")
        idx = info.get("index")
        return int(idx) if idx is not None else None
    except Exception:
        return None


def list_mac_output_devices() -> list[str]:
    """列出 macOS CoreAudio 输出设备名称（需要安装 sounddevice）。"""
    return _enumerate_sd_devices(is_input=False)


def list_mac_input_devices() -> list[str]:
    """列出 macOS CoreAudio 输入设备名称（需要安装 sounddevice）。"""
    return _enumerate_sd_devices(is_input=True)


def ensure_sc_capture_binary(
    *,
    auto_compile: bool = True,
    swift_path: Path | None = None,
    bin_path: Path | None = None,
) -> tuple[bool, Path | None, str]:
    """确认 ScreenCaptureKit 采集工具存在；如缺失且本机有 swiftc 则自动编译。"""
    src = swift_path or SC_CAPTURE_SWIFT
    dst = bin_path or SC_CAPTURE_BIN
    if dst.exists() and dst.is_file():
        return True, dst, "已找到系统音频采集工具。"
    if not auto_compile:
        return False, None, f"未找到 {dst}（请先运行 start.command 或手动编译）。"
    if not src.exists():
        return False, None, f"缺少源码文件：{src}"
    swiftc = shutil.which("swiftc")
    if not swiftc:
        return False, None, "未检测到 swiftc（请运行 xcode-select --install 安装命令行工具）。"
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [swiftc, "-O", str(src), "-o", str(dst)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if proc.returncode != 0 or not dst.exists():
            detail = (proc.stderr or proc.stdout or "").strip()[:300]
            return False, None, f"编译 sc_audio_capture 失败：{detail}"
        try:
            dst.chmod(0o755)
        except OSError:
            pass
        return True, dst, "已自动编译 ScreenCaptureKit 系统音频采集工具。"
    except Exception as exc:
        return False, None, f"编译 sc_audio_capture 异常：{exc}"


def check_screen_audio_permission(bin_path: Path | None = None) -> tuple[bool, str]:
    """调用 helper --check-permission 检测 macOS 录屏与系统录音权限。"""
    ok, target, msg = ensure_sc_capture_binary(auto_compile=True, bin_path=bin_path)
    if not ok or target is None:
        return False, msg
    try:
        proc = subprocess.run(
            [str(target), "--check-permission"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
        )
        if proc.returncode == 0:
            return True, "录屏与系统录音权限已就绪。"
        detail = (proc.stderr or proc.stdout or "").strip()
        if "PERMISSION_DENIED" in detail:
            return False, detail.replace("PERMISSION_DENIED:", "").strip() or PERMISSION_HELP_CN
        return False, detail or PERMISSION_HELP_CN
    except Exception as exc:
        return False, f"权限检查失败：{exc}"


class MacAudioEngine(AudioEngine):
    """macOS 音频引擎：CoreAudio 麦克风/播放 + ScreenCaptureKit 系统内录。"""

    def __init__(
        self,
        capture_mode: str = "wasapi_mix",
        frame_ms: int = 100,
        mic_gain: float = 1.0,
        loopback_gain: float = 1.2,
        input_device_keyword: str = "",
        output_device_keyword: str = "",
        meeting_output_device_keyword: str = "",
        speakerphone_echo_guard: bool = False,
        ai_output_gain: float = 1.0,
        sc_binary_path: Path | None = None,
        auto_compile_sc: bool = True,
    ):
        self.capture_mode = (capture_mode or "wasapi_mix").lower()
        self.frame_ms = int(frame_ms)
        self.mic_gain = float(mic_gain)
        self.loopback_gain = float(loopback_gain)
        self.input_device_keyword = (input_device_keyword or "").strip()
        self.output_device_keyword = (output_device_keyword or "").strip()
        self.meeting_output_device_keyword = (meeting_output_device_keyword or "").strip()
        self.speakerphone_echo_guard = bool(speakerphone_echo_guard)
        self.ai_output_gain = max(0.5, min(2.0, float(ai_output_gain or 1.0)))
        self._sc_binary_path = Path(sc_binary_path) if sc_binary_path else SC_CAPTURE_BIN
        self._auto_compile_sc = bool(auto_compile_sc)

        self._sd = None
        self._mic_stream = None
        self._loop_stream = None
        self._out_stream = None
        self._meeting_out_stream = None
        self._sc_proc: subprocess.Popen | None = None

        self._mic_rate = TARGET_IN_RATE
        self._loop_rate = TARGET_IN_RATE
        self._loop_channels = 1
        self._out_rate = TARGET_OUT_RATE
        self._out_channels = 1
        self._meeting_out_rate = TARGET_IN_RATE
        self._meeting_out_channels = 1

        self._q: queue.Queue[AudioChunk] = queue.Queue(maxsize=40)
        self._mic_q: queue.Queue[bytes] = queue.Queue(maxsize=20)
        self._loop_q: queue.Queue[bytes] = queue.Queue(maxsize=20)
        self._play_q: queue.Queue[tuple[int, np.ndarray, float, float]] = queue.Queue(maxsize=240)
        self._bridge_ai_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=40)

        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._loop_gate_until = 0.0
        self._play_rms = 0.0
        self._play_gen = 0
        self._writing_audio = False
        self._play_lock = threading.Lock()
        self._closed = False
        self._sc_stderr_lines: list[str] = []

    def set_speakerphone_echo_guard(self, enabled: bool) -> None:
        self.speakerphone_echo_guard = bool(enabled)

    def _put_drop_old(self, q: queue.Queue, item) -> None:
        try:
            q.put_nowait(item)
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            try:
                q.put_nowait(item)
            except queue.Full:
                pass

    def _open_input_stream(self, sd, device_idx: int | None, preferred_rate: int, channels: int, callback):
        last_exc: Exception | None = None
        for r in _safe_rate_candidates(preferred_rate):
            try:
                blocksize = max(128, int(r * self.frame_ms / 1000))
                st = sd.InputStream(
                    samplerate=r,
                    channels=channels,
                    dtype="int16",
                    device=device_idx,
                    blocksize=blocksize,
                    callback=callback,
                )
                st.start()
                return st, r
            except Exception as exc:
                last_exc = exc
        raise RuntimeError(f"无法打开 macOS 输入音频流：{last_exc}")

    def _open_output_stream(self, sd, device_idx: int | None, preferred_rate: int, channels: int):
        last_exc: Exception | None = None
        for r in _safe_rate_candidates(preferred_rate):
            try:
                st = sd.OutputStream(
                    samplerate=r,
                    channels=channels,
                    dtype="int16",
                    device=device_idx,
                )
                st.start()
                return st, r
            except Exception as exc:
                last_exc = exc
        raise RuntimeError(f"无法打开 macOS 输出音频流：{last_exc}")

    def _resolve_output_index(self, sd) -> tuple[int | None, int]:
        if self.output_device_keyword:
            idx = _match_sd_device_index(sd, self.output_device_keyword, is_input=False)
            if idx is not None:
                info = sd.query_devices(idx)
                return idx, _coerce_rate(info.get("default_samplerate"), TARGET_OUT_RATE)
        idx = _default_sd_device_index(sd, is_input=False)
        if idx is not None:
            info = sd.query_devices(idx)
            name = str(info.get("name") or "")
            if self.meeting_output_device_keyword and _is_virtual_audio_device(name):
                for alt_name in _enumerate_sd_devices(is_input=False):
                    if not _is_virtual_audio_device(alt_name):
                        alt_idx = _match_sd_device_index(sd, alt_name, is_input=False)
                        if alt_idx is not None:
                            alt_info = sd.query_devices(alt_idx)
                            return alt_idx, _coerce_rate(alt_info.get("default_samplerate"), TARGET_OUT_RATE)
            return idx, _coerce_rate(info.get("default_samplerate"), TARGET_OUT_RATE)
        return None, TARGET_OUT_RATE

    def _start_sc_capture(self, bin_path: Path) -> None:
        self._sc_stderr_lines.clear()
        proc = subprocess.Popen(
            [str(bin_path), "--rate", str(TARGET_IN_RATE), "--channels", "1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._sc_proc = proc

        def _read_stderr() -> None:
            assert proc.stderr is not None
            try:
                for raw_line in iter(proc.stderr.readline, b""):
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if line:
                        self._sc_stderr_lines.append(line)
                        if len(self._sc_stderr_lines) > 20:
                            del self._sc_stderr_lines[0]
            except Exception:
                pass

        t_err = threading.Thread(target=_read_stderr, daemon=True, name="sc-stderr")
        t_err.start()
        self._threads.append(t_err)

        # Short startup probe to catch immediate PERMISSION_DENIED errors loudly.
        time.sleep(0.15)
        rc = proc.poll()
        if rc is not None:
            detail = " ".join(self._sc_stderr_lines).strip()
            self._sc_proc = None
            if "PERMISSION_DENIED" in detail:
                raise RuntimeError(detail.replace("PERMISSION_DENIED:", "").strip() or PERMISSION_HELP_CN)
            raise RuntimeError(f"ScreenCaptureKit 系统音频采集启动失败（退出码 {rc}）：{detail or '未知错误'}")

        t_sc = threading.Thread(target=self._sc_stdout_loop, daemon=True, name="sc-loopback")
        t_sc.start()
        self._threads.append(t_sc)

    def _sc_stdout_loop(self) -> None:
        proc = self._sc_proc
        if proc is None or proc.stdout is None:
            return
        chunk_bytes = max(320, int(TARGET_IN_RATE * self.frame_ms / 1000) * 2)
        buf = bytearray()
        while not self._stop.is_set():
            try:
                data = proc.stdout.read(chunk_bytes - len(buf))
                if not data:
                    break
                buf.extend(data)
                if len(buf) >= chunk_bytes:
                    self._put_drop_old(self._loop_q, bytes(buf[:chunk_bytes]))
                    del buf[:chunk_bytes]
            except Exception:
                time.sleep(0.02)
                break

    def _try_start_virtual_loopback_input(self, sd) -> bool:
        """若未启用 ScreenCaptureKit 且用户自装了 BlackHole/Soundflower 等虚拟声卡，自动回退采集。"""
        for name in _enumerate_sd_devices(is_input=True):
            if not _is_virtual_audio_device(name):
                continue
            idx = _match_sd_device_index(sd, name, is_input=True)
            if idx is None:
                continue
            try:
                info = sd.query_devices(idx)
                rate = _coerce_rate(info.get("default_samplerate"), TARGET_IN_RATE)
                ch = max(1, min(2, int(info.get("max_input_channels") or 1)))

                def _loop_cb(indata, _frames, _time_info, _status):
                    if not self._stop.is_set():
                        self._put_drop_old(self._loop_q, indata.tobytes())

                st, actual_rate = self._open_input_stream(sd, idx, rate, ch, _loop_cb)
                self._loop_stream = st
                self._loop_rate = actual_rate
                self._loop_channels = ch
                print(f"[音频] macOS 已回退使用虚拟声卡内录：{name}")
                return True
            except Exception as exc:
                print(f"[音频] 尝试虚拟声卡「{name}」失败：{exc}")
        return False

    def start(self) -> None:
        try:
            sd = _import_sounddevice()
        except Exception as exc:
            raise RuntimeError(
                "未安装 sounddevice。请运行 start.command 自动安装，或执行：pip install sounddevice"
            ) from exc
        self._sd = sd
        self._closed = False
        self._stop.clear()

        # 1. 打开本机麦克风
        mic_idx = (
            _match_sd_device_index(sd, self.input_device_keyword, is_input=True)
            if self.input_device_keyword
            else _default_sd_device_index(sd, is_input=True)
        )
        mic_pref_rate = TARGET_IN_RATE
        if mic_idx is not None:
            try:
                info = sd.query_devices(mic_idx)
                mic_pref_rate = _coerce_rate(info.get("default_samplerate"), TARGET_IN_RATE)
            except Exception:
                pass

        def _mic_cb(indata, _frames, _time_info, _status):
            if not self._stop.is_set():
                self._put_drop_old(self._mic_q, indata.tobytes())

        self._mic_stream, self._mic_rate = self._open_input_stream(sd, mic_idx, mic_pref_rate, 1, _mic_cb)

        # 2. 打开 AI 播音输出
        out_idx, out_pref_rate = self._resolve_output_index(sd)
        self._out_stream, self._out_rate = self._open_output_stream(sd, out_idx, out_pref_rate, 1)
        self._out_channels = 1

        # 3. 可选：打开虚拟声卡会议送音桥接
        if self.meeting_output_device_keyword:
            m_idx = _match_sd_device_index(sd, self.meeting_output_device_keyword, is_input=False)
            if m_idx is not None:
                try:
                    m_info = sd.query_devices(m_idx)
                    m_rate = _coerce_rate(m_info.get("default_samplerate"), TARGET_IN_RATE)
                    m_ch = max(1, min(2, int(m_info.get("max_output_channels") or 1)))
                    self._meeting_out_stream, self._meeting_out_rate = self._open_output_stream(sd, m_idx, m_rate, m_ch)
                    self._meeting_out_channels = m_ch
                    print(f"[音频] macOS 已启用会议送音桥接：{m_info.get('name')}")
                except Exception as exc:
                    print(f"[音频] 会议送音桥接打开失败，已忽略：{exc}")
                    self._meeting_out_stream = None

        # 4. 打开系统音频内录（仅 online / 非 mic_only 模式）
        if self.capture_mode != "mic_only":
            ok, bin_path, msg = ensure_sc_capture_binary(
                auto_compile=self._auto_compile_sc,
                bin_path=self._sc_binary_path,
            )
            if ok and bin_path is not None:
                self._loop_rate = TARGET_IN_RATE
                self._loop_channels = 1
                self._start_sc_capture(bin_path)
            else:
                if not self._try_start_virtual_loopback_input(sd):
                    print(f"[音频] ScreenCaptureKit 系统内录未启用（{msg}），暂仅采集麦克风。")

        t_mix = threading.Thread(target=self._mix_loop, daemon=True, name="mac-audio-mix")
        t_play = threading.Thread(target=self._playback_loop, daemon=True, name="mac-audio-playback")
        t_mix.start()
        t_play.start()
        self._threads.extend([t_mix, t_play])

    def list_output_devices(self) -> list[str]:
        return list_mac_output_devices()

    def list_input_devices(self) -> list[str]:
        return list_mac_input_devices()

    def _mix_loop(self) -> None:
        target_samples = max(1, int(TARGET_IN_RATE * self.frame_ms / 1000))
        silence16 = float_to_pcm16(np.zeros(target_samples, dtype=np.float32))
        has_loop = (self._sc_proc is not None) or (self._loop_stream is not None)
        while not self._stop.is_set():
            try:
                try:
                    mic_raw = self._mic_q.get(timeout=self.frame_ms / 1000.0)
                except queue.Empty:
                    continue
                mic = to_mono_float(mic_raw, 1) * self.mic_gain
                mic = resample_mono(mic, self._mic_rate, TARGET_IN_RATE)

                loop_raw = None
                if has_loop:
                    try:
                        loop_raw = self._loop_q.get_nowait()
                    except queue.Empty:
                        loop_raw = None

                if loop_raw is not None:
                    loop = to_mono_float(loop_raw, self._loop_channels) * self.loopback_gain
                    loop = resample_mono(loop, self._loop_rate, TARGET_IN_RATE)
                else:
                    loop = np.zeros(len(mic), dtype=np.float32)

                with self._play_lock:
                    gated = time.monotonic() < self._loop_gate_until
                    play_rms = self._play_rms
                if gated:
                    loop = np.zeros_like(loop)
                    if self.speakerphone_echo_guard and len(mic) > 0:
                        mic_rms = float(np.sqrt(np.mean(np.square(mic))))
                        if _should_gate_mic_echo(
                            echo_guard=self.speakerphone_echo_guard,
                            gated=gated,
                            mic_rms_norm=mic_rms,
                            play_rms_norm=play_rms,
                        ):
                            mic = np.zeros_like(mic)

                n = min(len(mic), len(loop)) if len(loop) else len(mic)
                if n == 0:
                    continue
                mic = mic[:n]
                loop = loop[:n] if len(loop) else np.zeros(n, dtype=np.float32)

                if self._meeting_out_stream is not None:
                    try:
                        ai_frame = self._bridge_ai_q.get_nowait()
                        if len(ai_frame) < n:
                            ai_frame = np.pad(ai_frame, (0, n - len(ai_frame)))
                        else:
                            ai_frame = ai_frame[:n]
                    except queue.Empty:
                        ai_frame = np.zeros(n, dtype=np.float32)
                    bridge_mix = np.clip(mic + ai_frame, -1.0, 1.0)
                    bridge_out = resample_mono(bridge_mix, TARGET_IN_RATE, self._meeting_out_rate)
                    arr = (np.clip(bridge_out, -1.0, 1.0) * 32767.0).astype(np.int16)
                    if self._meeting_out_channels == 2:
                        arr = np.column_stack([arr, arr])
                    else:
                        arr = arr.reshape(-1, 1)
                    try:
                        self._meeting_out_stream.write(arr)
                    except Exception:
                        pass

                mixed = np.clip(mic + loop, -1.0, 1.0)
                self._put_drop_old(
                    self._q,
                    AudioChunk(
                        mixed_pcm16=float_to_pcm16(mixed),
                        mic_pcm16=float_to_pcm16(mic),
                        loopback_pcm16=float_to_pcm16(loop),
                    ),
                )
            except Exception:
                time.sleep(0.05)
                self._put_drop_old(
                    self._q,
                    AudioChunk(mixed_pcm16=silence16, mic_pcm16=silence16, loopback_pcm16=silence16),
                )

    def read_chunk(self, timeout_sec: float = 0.2) -> Optional[AudioChunk]:
        try:
            return self._q.get(timeout=timeout_sec)
        except queue.Empty:
            return None

    @property
    def is_playing(self) -> bool:
        with self._play_lock:
            has_q = not self._play_q.empty()
            writing = self._writing_audio
            gated = time.monotonic() < self._loop_gate_until
            return has_q or writing or gated

    def _playback_loop(self) -> None:
        while not self._stop.is_set():
            try:
                item_gen, arr, _dur, rms = self._play_q.get(timeout=0.05)
            except queue.Empty:
                continue
            with self._play_lock:
                if item_gen != self._play_gen or self._out_stream is None or self._closed:
                    continue
                out_s = self._out_stream
                self._writing_audio = True
                self._play_rms = max(rms, self._play_rms * 0.5)
            try:
                out_s.write(arr)
            except Exception:
                pass
            finally:
                with self._play_lock:
                    self._writing_audio = False

    def play_pcm24k(self, pcm16: bytes) -> None:
        if not pcm16 or self._closed or self._out_stream is None:
            return
        audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
        if self.ai_output_gain != 1.0:
            audio = np.clip(audio * self.ai_output_gain, -0.95, 0.95)
        rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0
        if self._meeting_out_stream is not None and not self._closed:
            ai16 = resample_mono(audio, TARGET_OUT_RATE, TARGET_IN_RATE)
            step = max(1, int(TARGET_IN_RATE * self.frame_ms / 1000))
            for i in range(0, len(ai16), step):
                self._put_drop_old(self._bridge_ai_q, ai16[i:i + step])
        out_audio = resample_mono(audio, TARGET_OUT_RATE, self._out_rate)
        arr = (np.clip(out_audio, -1.0, 1.0) * 32767.0).astype(np.int16)
        if self._out_channels == 2:
            arr = np.column_stack([arr, arr])
        else:
            arr = arr.reshape(-1, 1)
        dur = pcm16_duration_sec(pcm16, TARGET_OUT_RATE)
        with self._play_lock:
            if self._out_stream is None or self._closed:
                return
            self._play_rms = max(rms, self._play_rms * 0.5)
            now = time.monotonic()
            base_t = max(self._loop_gate_until, now)
            self._loop_gate_until = base_t + dur + LOOPBACK_GATE_TAIL_SEC if base_t == now else base_t + dur
            gen = self._play_gen
            self._put_drop_old(self._play_q, (gen, arr, dur, rms))

    def stop_playback(self) -> None:
        with self._play_lock:
            self._play_gen += 1
            self._loop_gate_until = 0.0
            self._play_rms = 0.0
        while True:
            try:
                self._play_q.get_nowait()
            except queue.Empty:
                break
        while True:
            try:
                self._bridge_ai_q.get_nowait()
            except queue.Empty:
                break

    def close(self) -> None:
        self._closed = True
        self._stop.set()
        self.stop_playback()

        proc, self._sc_proc = self._sc_proc, None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

        for attr in ("_mic_stream", "_loop_stream", "_out_stream", "_meeting_out_stream"):
            st = getattr(self, attr, None)
            setattr(self, attr, None)
            if st is not None:
                try:
                    st.stop()
                    st.close()
                except Exception:
                    pass


def play_mac_test_tone(output_device_keyword: str = "") -> tuple[bool, str]:
    """在 macOS 上向所选输出设备播放简短双音提示音。"""
    from app.audio.engine import _make_test_tone_pcm16

    try:
        sd = _import_sounddevice()
    except Exception as exc:
        return False, f"缺少 sounddevice，无法试听：{exc}"
    try:
        kw = (output_device_keyword or "").strip()
        idx = _match_sd_device_index(sd, kw, is_input=False) if kw else _default_sd_device_index(sd, is_input=False)
        info = sd.query_devices(idx) if idx is not None else sd.query_devices(kind="output")
        rate = _coerce_rate(info.get("default_samplerate"), 48000)
        name = str(info.get("name") or "默认扬声器")
        mono_pcm = _make_test_tone_pcm16(rate)
        arr = np.frombuffer(mono_pcm, dtype=np.int16).astype(np.float32) / 32768.0
        sd.play(arr, samplerate=rate, device=idx, blocking=True)
        if kw and kw.lower() not in name.lower():
            return True, f"未找到匹配「{kw}」的设备，已改用默认设备试听：{name}"
        return True, f"已向「{name}」播放试听提示音。"
    except Exception as exc:
        return False, f"试听失败：{exc}"


def test_mac_microphone(
    input_device_keyword: str = "",
    output_device_keyword: str = "",
    duration_sec: float = 2.5,
    playback: bool = True,
) -> tuple[bool, int, str]:
    """在 macOS 上录制一小段麦克风声音，计算峰值音量并可选回放。"""
    from app.audio.engine import _prepare_playback_pcm16
    from app.audio.vad import rms_to_meter

    try:
        sd = _import_sounddevice()
    except Exception as exc:
        return False, 0, f"缺少 sounddevice，无法测试麦克风：{exc}"
    try:
        in_kw = (input_device_keyword or "").strip()
        in_idx = _match_sd_device_index(sd, in_kw, is_input=True) if in_kw else _default_sd_device_index(sd, is_input=True)
        in_info = sd.query_devices(in_idx) if in_idx is not None else sd.query_devices(kind="input")
        in_rate = _coerce_rate(in_info.get("default_samplerate"), 16000)
        in_name = str(in_info.get("name") or "默认麦克风")
        dur = max(0.5, float(duration_sec))
        frames = max(1600, int(in_rate * dur))
        rec = sd.rec(frames, samplerate=in_rate, channels=1, dtype="int16", device=in_idx, blocking=True)
        flat = np.asarray(rec, dtype=np.int16).reshape(-1)
        arr_f = flat.astype(np.float32)
        chunk_sz = max(160, int(in_rate * 0.1))
        peak_rms = 0.0
        for i in range(0, len(arr_f), chunk_sz):
            seg = arr_f[i:i + chunk_sz]
            if seg.size:
                rms = float(np.sqrt(np.mean(np.square(seg))))
                if rms > peak_rms:
                    peak_rms = rms
        level_pct = int(round(rms_to_meter(peak_rms) * 100.0))
        heard = peak_rms >= 120.0
        if playback and flat.size > 0 and heard:
            out_kw = (output_device_keyword or "").strip()
            out_idx = _match_sd_device_index(sd, out_kw, is_input=False) if out_kw else _default_sd_device_index(sd, is_input=False)
            out_info = sd.query_devices(out_idx) if out_idx is not None else sd.query_devices(kind="output")
            out_rate = _coerce_rate(out_info.get("default_samplerate"), 48000)
            out_name = str(out_info.get("name") or "默认扬声器")
            pcm_out = _prepare_playback_pcm16(arr_f / 32768.0, in_rate, out_rate, 1)
            out_arr = np.frombuffer(pcm_out, dtype=np.int16).astype(np.float32) / 32768.0
            sd.play(out_arr, samplerate=out_rate, device=out_idx, blocking=True)
            return True, level_pct, f"麦克风「{in_name}」收音正常（峰值音量 {level_pct}%），已回放到「{out_name}」。"
        if heard:
            return True, level_pct, f"麦克风「{in_name}」收音正常（峰值音量 {level_pct}%）。"
        return False, level_pct, f"麦克风「{in_name}」几乎没收到声音（峰值音量 {level_pct}%），请检查是否静音或权限是否已开启。"
    except Exception as exc:
        return False, 0, f"麦克风测试失败：{exc}"
