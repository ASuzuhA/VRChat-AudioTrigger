"""使用随机的本地 UDP 端口测试 OSC，不向游戏或桌面发送输入。"""
import contextlib
import io
import socket
import threading
import unittest
from unittest.mock import patch

import atlib
import audiotrigger
import doctor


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


if __name__ == "__main__":
    unittest.main()
