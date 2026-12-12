"""Exercise the Windows language selection without changing the user's preferences."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import atlib
import audiotrigger
import capture
import i18n


def run_cli(language_id, program, *args, cwd=atlib.HERE):
    # Simulate a Windows display language before the application imports i18n.
    code = (
        "import ctypes, runpy, sys; "
        f"ctypes.windll.kernel32.GetUserDefaultUILanguage = lambda: {language_id}; "
        "sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name='__main__')"
    )
    env = dict(os.environ, PYTHONUTF8="0", PYTHONPATH=atlib.HERE)
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run([sys.executable, "-c", code, program, *args], cwd=cwd,
                          env=env, capture_output=True, encoding="utf-8", errors="replace",
                          input="", timeout=15)


class Languages(unittest.TestCase):
    def test_missing_language_api_defaults_to_english(self):
        import ctypes
        with patch.object(ctypes.windll.kernel32, "GetUserDefaultUILanguage", side_effect=OSError):
            self.assertFalse(i18n._chinese_ui())

    def test_chinese_variants_and_english_fallback(self):
        for lang, heading in ((0x0804, "窗口标题"), (0x0404, "窗口标题"),
                              (0x0C04, "窗口标题"), (0x0409, "window title"),
                              (0x0411, "window title"), (0, "window title")):
            with self.subTest(language=lang):
                result = run_cli(lang, "audiotrigger.py", "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(heading, result.stdout.lower())
                self.assertIn("--osc-once", result.stdout)
                if heading == "window title":
                    self.assertNotRegex(result.stdout, r"[\u3400-\u9fff]")

    def test_error_preserves_target_name_in_either_language(self):
        value = "Missing-🎧-测试.exe"
        for lang, prefix in ((0x0804, "[错误]"), (0x0809, "[Error]")):
            with self.subTest(language=lang):
                result = run_cli(lang, "audiotrigger.py", "--test", "--process", value)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(prefix, result.stdout)
                self.assertIn(value, result.stdout)
                if lang == 0x0809:
                    self.assertNotRegex(result.stdout.replace(value, ""), r"[\u3400-\u9fff]")

    def test_invalid_arguments(self):
        errors = [
            (["--pid", "abc"], "整数", "int"),
            (["--threshold", "abc"], "数字", "float"),
            (["--device"], "需要", "expected"),
            (["--process", "game", "--pid", "321"], "同时", "not allowed"),
            (["--unknown"], "无法识别", "unrecognized"),
        ]
        for args, zh, en in errors:
            for chinese in (True, False):
                with self.subTest(args=args, chinese=chinese), patch.object(i18n, "IS_CHINESE", chinese):
                    with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                        audiotrigger.main(args)
                    self.assertEqual(exc.exception.code, 2)
                    self.assertIn(zh if chinese else en, err.getvalue())
                    self.assertIn(args[0], err.getvalue().splitlines()[-1])
                    self.assertEqual(err.getvalue().count("用法：" if chinese else "usage:"), 1)

    def test_english_recorder_help(self):
        result = run_cli(0x0409, "record_template.py", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotRegex(result.stdout, r"[\u3400-\u9fff]")
        self.assertIn("--process", result.stdout)

    def test_diagnostics_log_and_help(self):
        for lang, filename in ((0x0804, "诊断日志.txt"), (0x0409, "diagnostics.txt")):
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as tmp:
                shutil.copy(Path(atlib.HERE) / "doctor.py", tmp)
                log = Path(tmp) / filename
                log.write_text("previous report", encoding="utf-8")
                result = run_cli(lang, "doctor.py", "--help", cwd=tmp)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("--process", result.stdout)
                self.assertEqual(log.read_text(encoding="utf-8"), "previous report")
                # Invalid PID stops before opening an audio device.
                result = run_cli(lang, "doctor.py", "--test", "--pid", "0", cwd=tmp)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(filename, result.stdout)
                self.assertIn("整数" if lang == 0x0804 else "integer", log.read_text(encoding="utf-8"))
                if lang == 0x0409:
                    self.assertNotRegex(result.stdout.replace(tmp, ""), r"[\u3400-\u9fff]")

    def test_listener_uses_one_language_without_translating_data(self):
        cfg = {"templates": ["templates/diaoyu.wav"], "detect": {"threshold": 0.68}}
        for chinese in (False, True):
            with self.subTest(chinese=chinese), patch.object(i18n, "IS_CHINESE", chinese):
                src = capture.ProcessLoopbackSource(321, 20)
                audio, _ = atlib.read_wav(os.path.join(atlib.HERE, "templates", "diaoyu.wav"))
                output = io.StringIO()
                with patch.object(audiotrigger, "load_config", return_value=cfg), \
                     patch.object(audiotrigger, "make_source", return_value=src), \
                     patch.object(src, "open"), \
                     patch.object(src, "read", side_effect=[audio * 0, audio, audio * 0, EOFError()]), \
                     contextlib.redirect_stdout(output):
                    self.assertEqual(audiotrigger.main(["--test", "--once"]), 0)
                self.assertIn("PID 321", output.getvalue())
                self.assertIn("diaoyu", output.getvalue())
                self.assertIn("命中 #1" if chinese else "Hit #1", output.getvalue())
                if not chinese:
                    self.assertNotRegex(output.getvalue(), r"[\u3400-\u9fff]")


if __name__ == "__main__":
    unittest.main()
