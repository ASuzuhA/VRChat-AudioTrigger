"""Shared Windows display language and console settings for AudioTrigger."""
import argparse
import ctypes
import os
import sys


def _chinese_ui():
    # The low 10 bits of a Windows LANGID identify the primary language.
    # All Chinese regions share LANG_CHINESE. Region and keyboard settings
    # may differ from the signed-in user's display language.
    try:
        return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x03FF) == 0x04
    except (AttributeError, OSError):
        return False


IS_CHINESE = _chinese_ui()


def tr(zh: str, en: str) -> str:
    return zh if IS_CHINESE else en


def configure_console():
    """Keep non-ASCII file and window names intact when output is redirected."""
    if not os.environ.get("PYTHONIOENCODING"):
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure") and not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def _chinese_error(message):
    """Translate argparse's common errors while preserving the actual argument values."""
    if message.startswith("unrecognized arguments: "):
        return "无法识别的参数：" + message.removeprefix("unrecognized arguments: ")
    if message.startswith("ambiguous option: "):
        option, _, choices = message.removeprefix("ambiguous option: ").partition(" could match ")
        return f"参数 {option} 不明确，可能是 {choices}"
    if message.startswith("argument "):
        option, _, detail = message.removeprefix("argument ").partition(": ")
        if detail == "expected one argument":
            return f"参数 {option} 需要一个值"
        if detail.startswith("not allowed with argument "):
            other = detail.removeprefix("not allowed with argument ")
            return f"参数 {option} 和 {other} 不能同时使用"
        for prefix, translation in (
            ("invalid int value: ", "需要整数，收到的是 "),
            ("invalid float value: ", "需要数字，收到的是 "),
        ):
            if detail.startswith(prefix):
                return f"参数 {option} {translation}{detail[len(prefix):]}"
    return message


class ArgumentParser(argparse.ArgumentParser):
    """Localize the common CLI labels without modifying argparse globally."""

    def __init__(self, **kwargs):
        super().__init__(add_help=False, **kwargs)
        self._optionals.title = tr("选项", "options")
        self.add_argument("-h", "--help", action="help",
                          help=tr("显示帮助并退出", "Show this help and exit"))

    def format_usage(self):
        return super().format_usage().replace("usage:", tr("用法：", "usage:"), 1)

    def format_help(self):
        return super().format_help().replace("usage:", tr("用法：", "usage:"), 1)

    def error(self, message):
        if IS_CHINESE:
            self.print_usage(sys.stderr)
            self.exit(2, f"{self.prog}: 错误：{_chinese_error(message)}\n")
        super().error(message)
