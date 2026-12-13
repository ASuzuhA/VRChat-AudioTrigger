"""使用随机的本地 UDP 端口测试 OSC，不向游戏或桌面发送输入。"""
import contextlib
import io
import os
import socket
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import atlib
import audiotrigger
import doctor
import numpy as np


class OscTests(unittest.TestCase):
    def setUp(self):
        self.receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(self.receiver.close)
        self.receiver.bind(("127.0.0.1", 0))
        self.receiver.settimeout(0.4)
        self.cfg = {
            "action": {"mode": "osc", "focus_window": "VRChat",
                       "osc_port": self.receiver.getsockname()[1],
                       "recast": {"enabled": True, "delay_ms": 5}},
            "humanize": {"enabled": False},
            "templates": ["templates/diaoyu.wav"],
        }
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.output = io.StringIO()
        self.desktop_actions = []
        for name in ("send_mouse", "send_click_at", "foreground_window", "set_cursor"):
            stack.enter_context(patch.object(atlib, name, lambda *a: self.desktop_actions.append(a)))
        stack.enter_context(patch.object(atlib, "find_pids_by_name", return_value=[123]))
        stack.enter_context(patch.object(audiotrigger, "load_config", return_value=self.cfg))
        stack.enter_context(contextlib.redirect_stdout(self.output))

    def tearDown(self):
        self.assertEqual(self.desktop_actions, [])

    def receive_use(self):
        self.assertEqual(self.receiver.recv(128), b"/input/UseRight\0,i\0\0\0\0\0\1")
        self.assertEqual(self.receiver.recv(128), b"/input/UseRight\0,i\0\0\0\0\0\0")

    def test_single_probe_does_not_start_audio_or_recast(self):
        self.cfg["action"].update(mode="fixed", count=3)
        with patch.object(audiotrigger, "make_source", side_effect=AssertionError("不应监听")), \
             patch.object(audiotrigger.time, "sleep"):
            self.assertEqual(audiotrigger.main(["--osc-once"]), 0)
        self.receive_use()
        self.receiver.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.receiver.recv(128)

    def test_automatic_reel_and_recast_use_only_osc(self):
        src = audiotrigger.ProcessLoopbackSource(123, 20)

        def read():
            self.receive_use()
            self.receive_use()
            raise EOFError()

        with patch.object(audiotrigger, "make_source", return_value=src), \
             patch.object(src, "open"), patch.object(src, "read", read):
            self.assertEqual(audiotrigger.main(["--simulate-hit", "--reaction", "0"]), 0)
        self.assertNotIn("SendInput", self.output.getvalue())

    def test_test_mode_remains_passive_with_osc_flag(self):
        self.cfg["action"]["mode"] = "current"
        src = audiotrigger.ProcessLoopbackSource(123, 20)
        with patch.object(audiotrigger, "make_source", return_value=src), \
             patch.object(src, "open"), patch.object(src, "read", side_effect=EOFError()):
            self.assertEqual(audiotrigger.main(["--osc", "--test", "--simulate-hit"]), 0)
        self.receiver.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.receiver.recv(128)

    def test_configured_osc_skips_diagnostic_desktop_click(self):
        with patch.object(doctor.capture, "load_config", return_value=self.cfg), \
             patch.object(audiotrigger.ProcessLoopbackSource, "open"), \
             patch.object(doctor, "peak_db", return_value=-90), \
             patch.object(doctor, "check_template"):
            self.assertEqual(doctor.main(["--pid", "123"]), 0)

    def test_invalid_osc_port_does_not_start_capture(self):
        self.cfg["action"]["osc_port"] = 0
        with patch.object(audiotrigger, "make_source", side_effect=AssertionError("端口非法")):
            self.assertNotEqual(audiotrigger.main([]), 0)

    def test_closing_during_press_releases_and_cancels_remaining_presses(self):
        osc = atlib.OscUseRight(self.cfg["action"])
        worker = threading.Thread(target=osc.do, args=(2,))
        worker.start()
        try:
            self.assertEqual(self.receiver.recv(128)[-4:], b"\0\0\0\1")
        finally:
            osc.close()
            worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.receiver.recv(128)[-4:], b"\0\0\0\0")
        self.receiver.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.receiver.recv(128)

    def test_misspelled_mode_never_defaults_to_mouse(self):
        self.cfg["action"]["mode"] = "ocs"
        with patch.object(audiotrigger, "make_source", side_effect=AssertionError("模式非法")):
            self.assertNotEqual(audiotrigger.main([]), 0)


class RecastRetryTests(unittest.TestCase):
    """Run the listener with a manual clock and a queue of delayed actions."""

    def setUp(self):
        self.clock = 100.0
        self.timers = []
        self.sent = []
        self.recast = {"enabled": True, "count": 2, "retry_on_timeout": True,
                       "retry_timeout_ms": 60000}
        self.cfg = {"action": {"mode": "osc", "recast": self.recast},
                    "detect": {"refractory_ms": 2500},
                    "humanize": {"enabled": False},
                    "templates": ["templates/diaoyu.wav"]}
        self.src = audiotrigger.ProcessLoopbackSource(321, 20)
        self.output = io.StringIO()
        self.silence = np.zeros(4800, dtype=np.float32)

    def press(self, count=None, **kwargs):
        self.sent.append((self.clock, count))
        return True

    def run_listener(self, steps, *flags, status=0):
        def schedule(delay, callback):
            return SimpleNamespace(start=lambda: self.timers.append(callback))

        def read():
            try:
                self.clock, event = next(steps)
            except StopIteration:
                raise EOFError() from None
            if event == "cast":
                self.timers.pop(0)()
            elif event == "bite":
                return atlib.read_wav(os.path.join(atlib.HERE, "templates", "diaoyu.wav"))[0]
            return self.silence

        steps = iter(steps)
        with patch.object(audiotrigger, "load_config", return_value=self.cfg), \
             patch.object(audiotrigger, "make_source", return_value=self.src), \
             patch.object(self.src, "open"), patch.object(self.src, "read", read), \
             patch.object(audiotrigger.time, "monotonic", lambda: self.clock), \
             patch.object(audiotrigger.threading, "Timer", schedule), \
             patch.object(atlib.OscUseRight, "do", self.press), \
             patch.object(atlib.Clicker, "do", self.press), \
             patch.object(atlib, "find_pids_by_name", return_value=[]), \
             contextlib.redirect_stdout(self.output):
            self.assertEqual(audiotrigger.main(list(flags)), status, self.output.getvalue())

    def test_timeout_starts_after_cast_and_retries_exactly_once(self):
        del self.recast["retry_timeout_ms"]  # 使用默认的 60 秒
        self.run_listener([(104, "cast"), (163.99, None), (164, None), (300, None)], "--simulate-hit")
        self.assertEqual(self.sent, [(100, None), (104, 2), (164, 1)])

    def test_bite_at_deadline_cancels_retry_and_next_cast_arms_new_timeout(self):
        self.recast["retry_timeout_ms"] = 15000
        self.run_listener([(102, "cast"), (117, "bite"), (119, "cast"), (133, None),
                           (134, None), (160, None)], "--simulate-hit")
        self.assertEqual(self.sent, [(100, None), (102, 2), (117, None), (119, 2), (134, 1)])

    def test_no_retry_before_first_automatic_cast(self):
        self.run_listener([(180, None), (300, None)])
        self.assertEqual(self.sent, [])

    def test_late_cast_from_previous_bite_cannot_arm_retry(self):
        self.run_listener([(101, None), (102, "bite"), (103, "cast"), (104, "cast"),
                           (163, None), (164, None)], "--simulate-hit")
        self.assertEqual(self.sent, [(100, None), (102, None), (104, 2), (164, 1)])

    def test_exit_before_cast_prevents_delayed_input(self):
        self.run_listener([], "--simulate-hit")
        self.clock = 200
        self.timers.pop(0)()
        self.assertEqual(self.sent, [(100, None)])
        self.assertEqual(self.timers, [])

    def test_exit_while_waiting_leaves_no_background_retry(self):
        self.run_listener([(102, "cast"), (108, None)], "--simulate-hit")
        self.assertEqual(self.sent, [(100, None), (102, 2)])
        self.assertEqual(self.timers, [])

    def test_old_config_and_disabled_rule_never_retry(self):
        for value in (False, None):
            with self.subTest(enabled=value):
                self.sent.clear()
                if value is None:
                    del self.recast["retry_on_timeout"]
                else:
                    self.recast["retry_on_timeout"] = value
                self.clock = 100
                self.run_listener([(102, "cast"), (200, None)], "--simulate-hit")
                self.assertEqual(self.sent, [(100, None), (102, 2)])

    def test_mouse_mode_never_retries(self):
        self.cfg["action"]["mode"] = "current"
        self.run_listener([(102, "cast"), (200, None)], "--simulate-hit")
        self.assertEqual(self.sent, [(100, None), (102, 2)])

    def test_test_mode_never_retries(self):
        self.run_listener([(110, "bite"), (200, None)], "--test", "--osc")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.timers, [])

    def test_no_retry_when_automatic_cast_is_off(self):
        self.recast["enabled"] = False
        self.run_listener([(200, None)], "--simulate-hit")
        self.assertEqual(self.sent, [(100, None)])

    def test_invalid_settings_do_not_trigger_actions(self):
        for key, value in (("retry_timeout_ms", 0), ("retry_timeout_ms", -10),
                           ("retry_timeout_ms", float("nan")), ("retry_on_timeout", "false")):
            with self.subTest(key=key, value=value), patch.dict(self.recast, {key: value}):
                self.run_listener([], "--simulate-hit", status=2)
                self.assertIn(key, self.output.getvalue())
                self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
