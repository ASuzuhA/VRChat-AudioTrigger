"""为监听、录制和诊断选择同一个 WASAPI 音源。"""
from __future__ import annotations

import json
import os
import sys

import atlib
import numpy as np
from i18n import tr


def load_config(path=os.path.join(atlib.HERE, "config.json")):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def add_source_arguments(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--device", help=tr("按设备采集混音（auto 为默认输出设备）",
                                           "Capture a device mix (auto uses the default output)"))
    group.add_argument("--process", help=tr("仅采集指定进程及其子进程，例如 VRChat.exe",
                                            "Capture only this process and its children, e.g. VRChat.exe"))
    group.add_argument("--window", help=tr("按完整窗口标题选取所属进程及其子进程",
                                           "Select a process and its children by exact window title"))
    group.add_argument("--pid", type=int, help=tr("按进程 ID 选取进程及其子进程",
                                                  "Select a process and its children by process ID"))


def _resolve_pid(key, value):
    if key == "pid":
        if type(value) is not int or not 0 < value <= 0xFFFFFFFF:
            raise ValueError(tr("pid 必须是有效的正整数", "The process ID must be a positive 32-bit integer."))
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValueError(tr(f"{key} 需要非空名称", f"{key} requires a nonempty name."))
    if key == "window":
        pids = {pid for _, pid, title in atlib.list_windows()
                if title.casefold() == value.casefold()}
    else:
        pids = set(atlib.find_pids_by_name(value))
    if not pids:
        raise ValueError(tr(f"找不到 {value!r}，请先启动目标程序，用 --list-windows 确认窗口或 PID",
                            f"Cannot find {value!r}. Start the app and check the title or PID with --list-windows."))
    if len(pids) > 1:
        matches = sorted(pids)
        raise ValueError(tr(f"{value!r} 匹配了多个进程 {matches}，请用 --pid 指定一个",
                            f"{value!r} matches multiple processes {matches}. Select one with --pid."))
    return pids.pop()


def make_source(config, args=None):
    """命令行显式选择优先。配置中保留的 device 只在没有指定进程时使用。"""
    block_ms = int(config.get("block_ms", 20))
    keys = ("process", "window", "pid")
    selected = [(k, getattr(args, k)) for k in keys if getattr(args, k, None) is not None]
    device = getattr(args, "device", None)
    if not selected and device is None:
        selected = [(k, config[k]) for k in keys if k in config]
        device = config.get("device", "auto")
    if not selected:
        return atlib.LoopbackSource(device, block_ms)
    if len(selected) != 1:
        raise ValueError(tr("capture 中的 process、window、pid 只能指定一个",
                            "Set only one of process, window or pid in capture."))
    key, value = selected[0]
    pid = _resolve_pid(key, value)
    return ProcessLoopbackSource(pid, block_ms)


class ProcessLoopbackSource:
    """只绑定一个进程树。进程终止或采集失败时不切换到设备混音。"""
    rate = 48000
    channels = 1

    def __init__(self, pid, block_ms):
        self.pid = pid
        self.name = tr(f"进程 PID {pid} 及其子进程", f"PID {pid} and its child processes")
        self.block_ms = block_ms
        self.block = max(1, self.rate * block_ms // 1000)
        self.stream = None
        self._pending = bytearray()

    def open(self):
        if sys.getwindowsversion().build < 20348:
            raise RuntimeError(tr("进程回环需要 Windows 内部版本 20348 或更高",
                                  "Process loopback requires Windows build 20348 or later."))
        try:
            import capture_system_or_process_audio as cspa
        except ImportError as e:
            raise RuntimeError(tr("进程回环需要 64 位 Python 3.11+，请用新版 requirements.txt 安装依赖",
                                  "Process loopback requires 64-bit Python 3.11 or later. "
                                  "Install the dependencies from the latest requirements.txt.")) from e
        target = cspa.process(self.pid, scope="tree", on_root_exit="stop")
        fmt = cspa.OutputConverter(rate=self.rate, channels=self.channels, sample_format="f32")
        self.stream = cspa.capture(target, output_converter=fmt, silence_on_idle=True,
                                   on_input_failure="fail")
        return self

    def read(self):
        # Windows 可每次只返回 10 ms。立即复制出原生缓冲区，拼成配置的块长。
        size = self.block * 4
        while len(self._pending) < size:
            result = self.stream.read(frames=480, timeout_ms=250)
            if result.reason.value == "eof":
                raise EOFError(tr(f"目标进程 PID {self.pid} 已退出", f"Target process PID {self.pid} exited"))
            if result.failure or result.reason.value in ("failure", "cancelled"):
                reason = result.failure or result.reason.value
                raise RuntimeError(tr(f"进程回环中断: {reason}", f"Process loopback interrupted: {reason}"))
            for block in result.blocks:
                self._pending.extend(memoryview(block).cast("B"))
            if not result.frames:
                return np.empty(0, dtype=np.float32)
        audio = np.frombuffer(self._pending[:size], dtype="<f4")
        del self._pending[:size]
        return audio

    def close(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.wait_cleanup()
            self.stream = None
        self._pending.clear()
