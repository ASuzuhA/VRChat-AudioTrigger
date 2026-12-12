"""离线检查音源选择。不会打开音频设备或发送点击。"""
import argparse
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import atlib
import audiotrigger
import capture
import numpy as np


class SourceSelection(unittest.TestCase):
    def source(self, config, *flags):
        parser = argparse.ArgumentParser()
        capture.add_source_arguments(parser)
        return capture.make_source(config, parser.parse_args(flags))

    def test_local_lib_is_visible_on_startup(self):
        result = subprocess.run(
            [sys.executable, "audiotrigger.py", "--list-templates"], cwd=atlib.HERE,
            capture_output=True, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_process_never_opens_system_audio(self):
        config = {"capture": {"device": "auto", "process": "Missing-AudioTrigger-Test.exe"}}
        with patch.object(audiotrigger, "load_config", return_value=config), \
             patch.object(atlib.LoopbackSource, "open", side_effect=AssertionError("整机音频被打开")), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertNotEqual(audiotrigger.main(["--test"]), 0)
        self.assertIn("Missing-AudioTrigger-Test.exe", output.getvalue())

    def test_device_default_and_explicit_override(self):
        self.assertEqual(self.source({"device": "headset"}).device, "headset")
        self.assertEqual(self.source({"process": "missing"}, "--device", "auto").device, "auto")

    def test_explicit_pid_overrides_config(self):
        src = self.source({"process": "missing", "block_ms": 10}, "--pid", "321")
        self.assertEqual(src.pid, 321)
        self.assertEqual(src.block, 480)

    def test_exact_title_selects_one_process_even_with_two_windows(self):
        windows = [(1, 50, "VRChat - Browser"), (2, 23, "VRChat"), (3, 23, "VRChat")]
        with patch.object(atlib, "list_windows", return_value=windows):
            self.assertEqual(self.source({}, "--window", "vrchat").pid, 23)
            with self.assertRaisesRegex(ValueError, "VRC"):
                self.source({"window": "VRC"})

    def test_ambiguous_names_and_titles_require_pid(self):
        with patch.object(atlib, "find_pids_by_name", return_value=[12, 33]), \
             patch.object(atlib, "list_windows", return_value=[(1, 12, "Game"), (2, 33, "Game")]):
            for key in ("window", "process"):
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, "--pid"):
                    self.source({key: "Game"})

    def test_invalid_target_never_means_device_mode(self):
        for config in ({"process": ""}, {"window": " "}, {"pid": 0}, {"pid": True},
                       {"pid": 1.5}, {"window": "A", "process": "B"}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.source(config)

    def test_record_and_diagnosis_honor_missing_target_in_config(self):
        import doctor
        import record_template
        config = {"capture": {"process": "Missing-AudioTrigger-Test.exe"}}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(capture, "load_config", return_value=config), \
             patch.object(atlib, "list_devices", side_effect=AssertionError("不应扫描设备")), \
             patch.object(atlib.LoopbackSource, "open", side_effect=AssertionError("不应打开设备")), \
             contextlib.redirect_stdout(io.StringIO()):
            path = os.path.join(directory, "test.wav")
            self.assertNotEqual(record_template.main(["--out", path]), 0)
            self.assertFalse(os.path.exists(path))
            self.assertNotEqual(doctor.main([]), 0)

    def test_standalone_doctor_respects_process_and_test_flags(self):
        import doctor
        with patch.object(atlib, "list_devices", side_effect=AssertionError("不应扫描设备")), \
             patch.object(atlib, "send_click_at", side_effect=AssertionError("不应点击")), \
             patch.object(capture.ProcessLoopbackSource, "open"), \
             patch.object(doctor, "peak_db", return_value=-80), \
             patch.object(doctor, "check_template"), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(doctor.main(["--pid", "123", "--test"]), 0)
            self.assertIn("PID 123", output.getvalue())


class ProcessAudio(unittest.TestCase):
    def test_pending_click_is_skipped_after_target_exits(self):
        src = capture.ProcessLoopbackSource(101, 20)
        timers = []
        clicks = []

        def schedule(delay, callback):
            return SimpleNamespace(start=lambda: timers.append(callback))

        with patch.object(audiotrigger, "make_source", return_value=src), \
             patch.object(src, "open"), patch.object(src, "read", side_effect=EOFError()), \
             patch.object(audiotrigger.threading, "Timer", schedule), \
             patch.object(atlib.Clicker, "do", lambda *a, **kw: clicks.append(1)), \
             contextlib.redirect_stdout(io.StringIO()):
            audiotrigger.main(["--simulate-hit", "--reaction", "100", "--pid", "101"])
            self.assertEqual(len(timers), 1)
            timers[0]()
            self.assertEqual(clicks, [])

    def test_split_packets_retained_between_reads(self):
        src = capture.ProcessLoopbackSource(101, 15)
        samples = np.arange(1440, dtype="<f4") / 1440
        packets = iter(np.split(samples, 3))

        def read(frames, timeout_ms):
            block = next(packets)
            return SimpleNamespace(frames=len(block), blocks=[block], failure=None,
                                   reason=SimpleNamespace(value="complete"))

        src.stream = SimpleNamespace(read=read)
        first = src.read()
        second = src.read()
        np.testing.assert_array_equal(first, samples[:720])
        np.testing.assert_array_equal(second, samples[720:])

    def test_exit_and_failure_stop_capture(self):
        for reason, expected in (("eof", EOFError), ("failure", RuntimeError)):
            with self.subTest(reason=reason):
                src = capture.ProcessLoopbackSource(101, 20)
                result = SimpleNamespace(reason=SimpleNamespace(value=reason), frames=0,
                                         failure=None, blocks=[])
                src.stream = SimpleNamespace(read=lambda **kw: result)
                with self.assertRaises(expected):
                    src.read()


if __name__ == "__main__":
    unittest.main()
