from __future__ import annotations

"""macOS 路线 A（ScreenCaptureKit 免装虚拟声卡）专项单元测试（可在 Windows 下 mock 运行）。"""

import io
import json
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _FakeSDStream:
    def __init__(self, *, samplerate=16000, channels=1, dtype="int16", device=None, blocksize=1600, callback=None):
        self.samplerate = samplerate
        self.channels = channels
        self.dtype = dtype
        self.device = device
        self.blocksize = blocksize
        self.callback = callback
        self.started = False
        self.stopped = False
        self.closed = False
        self.written: list[np.ndarray] = []

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True

    def write(self, data) -> None:
        self.written.append(np.array(data, copy=True))


class _FakeSoundDevice:
    def __init__(self):
        self.devices = [
            {
                "index": 0,
                "name": "MacBook Pro Microphone",
                "max_input_channels": 1,
                "max_output_channels": 0,
                "default_samplerate": 16000.0,
            },
            {
                "index": 1,
                "name": "MacBook Pro Speakers",
                "max_input_channels": 0,
                "max_output_channels": 2,
                "default_samplerate": 24000.0,
            },
        ]
        self.default = types.SimpleNamespace(device=(0, 1))
        self.last_in: _FakeSDStream | None = None
        self.last_out: _FakeSDStream | None = None

    def query_devices(self, idx=None, kind=None):
        if idx is not None:
            return self.devices[int(idx)]
        if kind == "input":
            return self.devices[0]
        if kind == "output":
            return self.devices[1]
        return self.devices

    def InputStream(self, **kwargs):
        self.last_in = _FakeSDStream(**kwargs)
        return self.last_in

    def OutputStream(self, **kwargs):
        self.last_out = _FakeSDStream(**kwargs)
        return self.last_out


class _FakePopen:
    def __init__(self, pcm_bytes: bytes, *, returncode_after: int | None = None, stderr_bytes: bytes = b""):
        self.stdout = io.BytesIO(pcm_bytes)
        self.stderr = io.BytesIO(stderr_bytes)
        self._rc = returncode_after
        self.terminated = False

    def poll(self):
        return self._rc

    def terminate(self):
        self.terminated = True
        self._rc = 0

    def wait(self, timeout=None):
        return self._rc if self._rc is not None else 0

    def kill(self):
        self.terminated = True
        self._rc = -9


class MacRouteATests(unittest.TestCase):
    def test_auto_resolve_scene_audio_on_darwin(self) -> None:
        from app.audio import engine as eng

        with mock.patch.object(sys, "platform", "darwin"):
            plan = eng.auto_resolve_scene_audio("online", output_devices=["MacBook Pro Speakers"])
            self.assertEqual(plan.scene, "online")
            self.assertIn("ScreenCaptureKit", plan.route_note)
            self.assertTrue(plan.speakerphone_echo_guard)

            off_plan = eng.auto_resolve_scene_audio("offline", output_devices=["MacBook Pro Speakers"])
            self.assertEqual(off_plan.capture_mode, "mic_only")

    def test_create_audio_engine_returns_mac_engine_on_darwin(self) -> None:
        from app.audio import engine as eng
        from app.audio.mac_engine import MacAudioEngine

        with mock.patch.object(sys, "platform", "darwin"):
            inst = eng.create_audio_engine({"capture_mode": "wasapi_mix"})
            self.assertIsInstance(inst, MacAudioEngine)
            mock_inst = eng.create_audio_engine({"capture_mode": "mock"})
            self.assertIsInstance(mock_inst, eng.MockAudioEngine)

    def test_mac_engine_capture_playback_and_stop(self) -> None:
        from app.audio.mac_engine import MacAudioEngine

        fake_sd = _FakeSoundDevice()
        # 1600 samples of 16 kHz mono int16 (100ms chunk)
        mic_arr = (np.ones((1600, 1), dtype=np.int16) * 800)
        loop_arr = (np.ones(1600, dtype=np.int16) * 600).tobytes()
        fake_proc = _FakePopen(loop_arr * 2)

        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "sc_audio_capture"
            fake_bin.write_bytes(b"stub")
            with (
                mock.patch.dict(sys.modules, {"sounddevice": fake_sd}),
                mock.patch("app.audio.mac_engine.subprocess.Popen", return_value=fake_proc),
            ):
                eng = MacAudioEngine(sc_binary_path=fake_bin, auto_compile_sc=False)
                eng.start()
                try:
                    self.assertIsNotNone(fake_sd.last_in)
                    assert fake_sd.last_in is not None and fake_sd.last_in.callback is not None
                    fake_sd.last_in.callback(mic_arr, 1600, None, None)
                    chunk = eng.read_chunk(timeout_sec=1.0)
                    self.assertIsNotNone(chunk)
                    assert chunk is not None
                    self.assertGreater(len(chunk.mic_pcm16), 0)
                    self.assertGreater(len(chunk.mixed_pcm16), 0)

                    # Playback & generation-based stop_playback
                    tone = (np.ones(2400, dtype=np.int16) * 1000).tobytes()
                    eng.play_pcm24k(tone)
                    self.assertTrue(eng.is_playing)
                    eng.stop_playback()
                    # Gate clears immediately on stop_playback
                    self.assertFalse(eng.is_playing)
                finally:
                    eng.close()
                self.assertTrue(fake_proc.terminated)
                assert fake_sd.last_in is not None and fake_sd.last_out is not None
                self.assertTrue(fake_sd.last_in.closed)
                self.assertTrue(fake_sd.last_out.closed)

    def test_mac_engine_permission_denied_message(self) -> None:
        from app.audio.mac_engine import MacAudioEngine

        fake_sd = _FakeSoundDevice()
        denied_proc = _FakePopen(
            b"",
            returncode_after=1,
            stderr_bytes="PERMISSION_DENIED: 未获得「录屏与系统录音」权限。\n".encode("utf-8"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "sc_audio_capture"
            fake_bin.write_bytes(b"stub")
            with (
                mock.patch.dict(sys.modules, {"sounddevice": fake_sd}),
                mock.patch("app.audio.mac_engine.subprocess.Popen", return_value=denied_proc),
            ):
                eng = MacAudioEngine(sc_binary_path=fake_bin, auto_compile_sc=False)
                with self.assertRaises(RuntimeError) as ctx:
                    eng.start()
                self.assertIn("录屏与系统录音", str(ctx.exception))
                eng.close()

    def test_stealth_font_and_appkit_sharing_type(self) -> None:
        from app.ui import stealth

        class _FakeWin:
            def __init__(self):
                self.sharing = None

            def setSharingType_(self, val: int):
                self.sharing = val

        win = _FakeWin()
        fake_app = mock.Mock()
        fake_app.windows.return_value = [win]
        fake_appkit = types.SimpleNamespace(NSApp=lambda: fake_app)
        fake_root = mock.Mock()

        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.dict(sys.modules, {"AppKit": fake_appkit}),
        ):
            self.assertEqual(stealth.get_windows_ui_font(), "PingFang SC")
            self.assertTrue(stealth.set_window_capture_excluded(fake_root, True))
            self.assertEqual(win.sharing, 0)
            self.assertTrue(stealth.set_window_capture_excluded(fake_root, False))
            self.assertEqual(win.sharing, 1)

    def test_mousewheel_units_on_darwin_and_windows(self) -> None:
        from app.ui.window import _mousewheel_units

        with mock.patch.object(sys, "platform", "darwin"):
            self.assertEqual(_mousewheel_units(types.SimpleNamespace(delta=1)), -1)
            self.assertEqual(_mousewheel_units(types.SimpleNamespace(delta=-1)), 1)
            self.assertEqual(_mousewheel_units(types.SimpleNamespace(delta=0)), 0)

        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(_mousewheel_units(types.SimpleNamespace(delta=120)), -1)
            self.assertEqual(_mousewheel_units(types.SimpleNamespace(delta=-120)), 1)

    def test_virtual_keywords_include_mac_drivers(self) -> None:
        from app.audio.engine import _is_virtual_audio_device

        self.assertTrue(_is_virtual_audio_device("BlackHole 2ch"))
        self.assertTrue(_is_virtual_audio_device("Soundflower (2ch)"))
        self.assertTrue(_is_virtual_audio_device("Loopback Audio"))
        self.assertTrue(_is_virtual_audio_device("Existential Audio Virtual"))

    def test_mac_files_exist_and_strict_lf(self) -> None:
        lf_files = [
            ROOT / "macos" / "sc_audio_capture.swift",
            ROOT / "start.command",
            ROOT / "scripts" / "bootstrap_mac.sh",
        ]
        for path in lf_files:
            self.assertTrue(path.exists(), f"Missing {path}")
            raw = path.read_bytes()
            self.assertNotIn(b"\r", raw, f"CRLF found in {path}")

        swift_text = (ROOT / "macos" / "sc_audio_capture.swift").read_text(encoding="utf-8")
        self.assertIn("excludesCurrentProcessAudio = true", swift_text)
        self.assertIn("--check-permission", swift_text)
        self.assertIn("ScreenCaptureKit", swift_text)

        req_mac = (ROOT / "requirements-mac.txt").read_text(encoding="utf-8")
        self.assertIn("sounddevice>=0.4.6", req_mac)
        self.assertIn("google-genai>=1.0.0", req_mac)

        pkg_json = json.loads((ROOT / "installer" / "packages_mac.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg_json.get("platform"), "macos")
        specs = [p["spec"] for p in pkg_json["packages"]]
        self.assertTrue(any("sounddevice" in s for s in specs))

        readme = (ROOT / "README-Mac.md").read_text(encoding="utf-8")
        self.assertIn("ScreenCaptureKit", readme)
        self.assertIn("录屏与系统录音", readme)


if __name__ == "__main__":
    unittest.main()
