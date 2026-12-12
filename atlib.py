#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
atlib.py —— 声音触发器的核心库

功能：
  1. WASAPI 设备回环和窗口枚举（进程回环见 capture.py）
  2. 对数梅尔频谱 + 余弦相似度的音频模板匹配（对音量大小不敏感）
  3. SendInput 虚拟鼠标点击 / VRChat 本机 OSC 输入

"""
from __future__ import annotations

import ctypes
import math
import os
import socket
import struct
import sys
import threading
import time
import wave
from ctypes import wintypes

if getattr(sys, "frozen", False):          # 打包成 exe 后
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
_LIB = os.path.join(HERE, "lib")
if os.path.isdir(_LIB) and _LIB not in sys.path:
    sys.path.insert(0, _LIB)

import numpy as np
from i18n import tr


# ----------------------------------------------------------------------------
# WAV 读写（不依赖 soundfile）
# ----------------------------------------------------------------------------
def read_wav(path: str):
    """读 wav -> (float32 mono,-1..1, samplerate)"""
    with wave.open(path, "rb") as w:
        nch = w.getnchannels()
        sw = w.getsampwidth()
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())

    if sw == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sw == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / float(1 << 23)
    elif sw == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(tr(f"不支持的 WAV 位深: {sw * 8} bit",
                            f"Unsupported WAV bit depth: {sw * 8} bits"))

    if nch > 1:
        x = x.reshape(-1, nch).mean(axis=1)
    return np.ascontiguousarray(x, dtype=np.float32), sr


def write_wav(path: str, x: np.ndarray, sr: int):
    """float32 mono -> 16bit wav"""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    y = np.clip(x, -1.0, 1.0)
    pcm = (y * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())


def resample_linear(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to or len(x) == 0:
        return x.astype(np.float32, copy=False)
    n = int(round(len(x) * float(sr_to) / float(sr_from)))
    t = np.linspace(0.0, len(x) - 1.0, n, dtype=np.float64)
    y = np.interp(t, np.arange(len(x), dtype=np.float64), x)
    return y.astype(np.float32)


def trim_silence(x: np.ndarray, sr: int, rel_db: float = -28.0, pad_ms: float = 60.0) -> np.ndarray:
    """按能量自动裁掉首尾静音，保留 pad_ms 余量。"""
    if len(x) == 0:
        return x
    hop = max(1, int(sr * 0.01))
    n = len(x) // hop
    if n < 3:
        return x
    e = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20.0 * np.log10(e + 1e-12)
    thr = db.max() + rel_db
    idx = np.where(db >= thr)[0]
    if len(idx) == 0:
        return x
    pad = max(1, int(pad_ms / 10.0))
    a = max(0, idx[0] - pad) * hop
    b = min(len(x), (idx[-1] + 1 + pad) * hop)
    return x[a:b]


# ----------------------------------------------------------------------------
# 对数梅尔前端
# ----------------------------------------------------------------------------
def _hz2mel(f):
    return 2595.0 * np.log10(1.0 + f / 700.0)


def _mel2hz(m):
    return 700.0 * (10.0 ** (m / 2595.0) - 1.0)


def mel_filterbank(n_mels: int, freqs: np.ndarray, fmin: float, fmax: float) -> np.ndarray:
    mels = np.linspace(_hz2mel(fmin), _hz2mel(fmax), n_mels + 2)
    hz = _mel2hz(mels)
    fb = np.zeros((n_mels, len(freqs)), dtype=np.float32)
    for i in range(n_mels):
        lo, ce, hi = hz[i], hz[i + 1], hz[i + 2]
        up = (freqs - lo) / max(ce - lo, 1e-9)
        down = (hi - freqs) / max(hi - ce, 1e-9)
        w = np.clip(np.minimum(up, down), 0.0, None)
        s = w.sum()
        if s > 0:
            w = w / s
        fb[i] = w
    return fb


class MelFrontend:
    """把波形切成帧 -> log-mel 向量"""

    def __init__(self, sr: int = 48000, win: int = 4096, hop: int = 240,
                 n_mels: int = 96, fmin: float = 60.0, fmax: float = 16000.0):
        self.sr = sr
        self.win = win
        self.hop = hop
        self.n_mels = n_mels
        self.window = np.hanning(win).astype(np.float32)
        freqs = np.fft.rfftfreq(win, 1.0 / sr)
        self.fb = mel_filterbank(n_mels, freqs, fmin, min(fmax, sr / 2.0 - 100.0))
        self._fbT = self.fb.T.copy()

    def mel_of_frame(self, frame: np.ndarray) -> np.ndarray:
        spec = np.abs(np.fft.rfft(frame * self.window)) ** 2
        mel = spec @ self._fbT
        return np.log(np.maximum(mel, 1e-10)).astype(np.float32)

    def mel_patch(self, x: np.ndarray) -> np.ndarray:
        """整段音频 -> (T, n_mels)"""
        if len(x) < self.win:
            x = np.pad(x, (0, self.win - len(x)))
        T = 1 + (len(x) - self.win) // self.hop
        out = np.empty((T, self.n_mels), dtype=np.float32)
        for t in range(T):
            out[t] = self.mel_of_frame(x[t * self.hop: t * self.hop + self.win])
        return out


class StreamingMel:
    """流式前端：喂入音频块，吐出按 hop 对齐的 (mel向量, rms)"""

    def __init__(self, fe: MelFrontend):
        self.fe = fe
        self.buf = np.zeros(0, dtype=np.float32)
        self.pos = 0      # buf[0] 的绝对样本号
        self.next = 0     # 下一帧起点（绝对样本号）

    def push(self, x: np.ndarray):
        x = np.asarray(x, dtype=np.float32)
        self.buf = np.concatenate([self.buf, x]) if self.buf.size else x.copy()
        out = []
        while self.next + self.fe.win <= self.pos + self.buf.size:
            s = self.next - self.pos
            frame = self.buf[s: s + self.fe.win]
            rms = float(np.sqrt(np.mean(frame * frame) + 1e-12))
            out.append((self.fe.mel_of_frame(frame), rms))
            self.next += self.fe.hop
        keep = self.next - self.pos
        if keep > 0:
            self.buf = self.buf[keep:]
            self.pos = self.next
        return out


# ----------------------------------------------------------------------------
# 模板匹配
# ----------------------------------------------------------------------------
class Template:
    def __init__(self, name: str, path: str, fe: MelFrontend, max_frames: int = 400):
        x, sr = read_wav(path)
        x = resample_linear(x, sr, fe.sr)
        x = trim_silence(x, fe.sr)
        self.name = name
        self.path = path
        self.sr = fe.sr
        self.wave = x
        mel = fe.mel_patch(x)
        if len(mel) > max_frames:
            mel = mel[:max_frames]
        mel = mel - mel.mean()
        n = np.linalg.norm(mel)
        self.vec = (mel / (n + 1e-9)).astype(np.float32)
        self.frames = mel.shape[0]
        self.dur = len(x) / float(fe.sr)


class StreamMatcher:
    """滚动窗口 + 余弦相似度"""

    def __init__(self, template: Template, threshold: float, gate_db: float,
                 refractory: float, min_streak: int = 2):
        self.tpl = template
        self.T = template.frames
        self.flat = template.vec.reshape(-1)
        self.win = np.zeros((self.T, self.tpl.vec.shape[1]), dtype=np.float32)
        self.filled = 0
        self.threshold = threshold
        self.gate_db = gate_db
        self.refractory = refractory
        self.min_streak = max(1, min_streak)
        self.streak = 0
        self.last_hit = -1e9
        self.last_score = 0.0
        self.name = template.name

    def push(self, mel: np.ndarray, rms: float, now: float):
        """返回命中信息 dict 或 None"""
        self.win = np.roll(self.win, -1, axis=0)
        self.win[-1] = mel
        if self.filled < self.T:
            self.filled += 1
            return None

        w = self.win
        wc = w - w.mean()
        nrm = float(np.linalg.norm(wc))
        if nrm < 1e-8:
            return None
        score = float(np.dot(wc.reshape(-1), self.flat) / nrm)
        self.last_score = score

        db = 20.0 * math.log10(rms + 1e-12)
        if score >= self.threshold and db >= self.gate_db and (now - self.last_hit) >= self.refractory:
            self.streak += 1
            if self.streak >= self.min_streak:
                self.streak = 0
                self.last_hit = now
                return {"template": self.name, "score": score, "db": db, "time": now,
                        "wav": self.tpl.wave}
        else:
            self.streak = 0
        return None


# ----------------------------------------------------------------------------
# WASAPI 回环采集
# ----------------------------------------------------------------------------
def list_devices():
    import pyaudiowpatch as pa
    p = pa.PyAudio()
    rows = []
    try:
        for i in range(p.get_device_count()):
            d = p.get_device_info_by_index(i)
            rows.append({
                "index": i,
                "name": d["name"],
                "in": int(d["maxInputChannels"]),
                "out": int(d["maxOutputChannels"]),
                "loopback": bool(d.get("isLoopbackDevice")),
                "rate": int(d["defaultSampleRate"]),
            })
    finally:
        p.terminate()
    return rows


class LoopbackSource:
    def __init__(self, device="auto", block_ms: int = 20):
        self.device = device
        self.block_ms = block_ms
        self.pa = None
        self.stream = None
        self.rate = 48000
        self.channels = 2
        self.name = ""

    def _resolve(self):
        import pyaudiowpatch as pa
        p = self.pa
        if self.device in (None, "", "auto"):
            d = p.get_default_wasapi_loopback()
            if d is None:
                raise RuntimeError(tr("找不到默认回环设备，请用 --list-devices 查看设备",
                                      "No default loopback device found. Run --list-devices to see available devices."))
            return d
        s = str(self.device)
        if s.isdigit():
            return p.get_device_info_by_index(int(s))
        low = s.lower()
        cands = []
        for i in range(p.get_device_count()):
            d = p.get_device_info_by_index(i)
            if low in str(d["name"]).lower():
                cands.append(d)
        if not cands:
            raise RuntimeError(tr(f"没有名字包含 {self.device!r} 的音频设备",
                                  f"No audio device name contains {self.device!r}."))
        # 优先回环设备、能输入的
        cands.sort(key=lambda d: (not d.get("isLoopbackDevice"), -d["maxInputChannels"]))
        return cands[0]

    def open(self):
        import pyaudiowpatch as pa
        self.pa = pa.PyAudio()
        d = self._resolve()
        self.name = d["name"]
        self.rate = int(d["defaultSampleRate"])
        ch = int(d["maxInputChannels"])
        if ch <= 0:
            raise RuntimeError(tr(f"设备 {d['name']} 没有输入通道，请选择回环设备",
                                  f"{d['name']} has no input channels. Choose a loopback device."))
        self.channels = min(ch, 2)
        self.block = max(256, int(self.rate * self.block_ms / 1000.0))
        self.stream = self.pa.open(
            format=pa.paFloat32,
            channels=self.channels,
            rate=self.rate,
            input=True,
            input_device_index=d["index"],
            frames_per_buffer=self.block,
        )
        return self

    def read(self) -> np.ndarray:
        # 非阻塞：设备没在出声时 read() 会无限阻塞，导致心跳停住、看起来"挂了"
        deadline = time.monotonic() + 0.5
        while True:
            try:
                avail = self.stream.get_read_available()
            except Exception:  # noqa: BLE001
                avail = self.block
            if avail >= self.block:
                break
            if time.monotonic() > deadline:
                return np.zeros(0, np.float32)   # 这段时间没数据
            time.sleep(0.005)

        raw = self.stream.read(self.block, exception_on_overflow=False)
        x = np.frombuffer(raw, dtype=np.float32)
        if self.channels > 1:
            x = x.reshape(-1, self.channels).mean(axis=1)
        return x.astype(np.float32)

    def close(self):
        try:
            if self.stream:
                self.stream.stop_stream()
                self.stream.close()
        finally:
            if self.pa:
                self.pa.terminate()
            self.stream = None
            self.pa = None

    def reopen(self):
        self.close()
        time.sleep(0.25)
        self.open()
        return self


# ----------------------------------------------------------------------------
# 鼠标点击（SendInput）
# ----------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
INPUT_MOUSE = 0

_WPARAM = ctypes.wintypes.WPARAM if hasattr(ctypes, "wintypes") else ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT


def send_mouse(flags: int, dx: int = 0, dy: int = 0):
    inp = INPUT(type=INPUT_MOUSE,
                mi=MOUSEINPUT(dx=dx, dy=dy, mouseData=0, dwFlags=flags,
                              time=0, dwExtraInfo=None))
    n = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    return n == 1


def get_cursor():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def set_cursor(x: int, y: int):
    user32.SetCursorPos(int(x), int(y))


user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD


def list_windows():
    """列出有标题的可见顶层窗口，返回 (hwnd, pid, title) 列表。"""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        if buf.value and user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) and pid.value:
            found.append((hwnd, pid.value, buf.value))
        return True

    user32.EnumWindows(_cb, 0)
    return found


def find_window(title_substr: str):
    """点击前按标题子串找到第一个可见窗口。"""
    for hwnd, _, title in list_windows():
        if title_substr.lower() in title.lower():
            return hwnd, title
    return None, None


def foreground_window(title_substr: str) -> bool:
    hwnd, _ = find_window(title_substr)
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)          # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.12)
    return True


MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000

try:                                   # 让坐标是真实像素，避免缩放屏对不上
    user32.SetProcessDPIAware()
except Exception:                      # noqa: BLE001
    pass


def virtual_screen():
    vx = user32.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
    vy = user32.GetSystemMetrics(77)   # SM_YVIRTUALSCREEN
    vw = user32.GetSystemMetrics(78)   # SM_CXVIRTUALSCREEN
    vh = user32.GetSystemMetrics(79)   # SM_CYVIRTUALSCREEN
    return vx, vy, vw, vh


def send_click_at(x: int, y: int, down_flag: int, up_flag: int) -> bool:
    """一次 SendInput 完成：绝对移动 + 按下 + 抬起（比先 SetCursorPos 更稳）"""
    vx, vy, vw, vh = virtual_screen()
    ax = int(round((x - vx) * 65535.0 / max(vw - 1, 1)))
    ay = int(round((y - vy) * 65535.0 / max(vh - 1, 1)))
    arr = (INPUT * 3)()
    for i in range(3):
        arr[i].type = INPUT_MOUSE
    arr[0].mi = MOUSEINPUT(dx=ax, dy=ay, mouseData=0,
                           dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                           time=0, dwExtraInfo=None)
    arr[1].mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=down_flag, time=0, dwExtraInfo=None)
    arr[2].mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=up_flag, time=0, dwExtraInfo=None)
    return user32.SendInput(3, arr, ctypes.sizeof(INPUT)) == 3


def action_mode(cfg):
    mode = str(cfg.get("mode", "current")).strip().lower()
    if mode not in ("current", "fixed", "pos", "point", "osc"):
        raise ValueError(tr(f"未知的 action.mode {mode!r}，可选 current、fixed 或 osc",
                            f"Unknown action.mode {mode!r}. Choose current, fixed or osc."))
    return mode


class OscUseRight:
    """VRChat 右手使用动作。仅发往本机，没有鼠标或切换焦点的后备路径。"""

    # OSC 地址和类型标签都是以 NUL 结尾的 4 字节对齐字符串，参数是大端 int32。
    DOWN = struct.pack(">16s4si", b"/input/UseRight", b",i", 1)
    UP = struct.pack(">16s4si", b"/input/UseRight", b",i", 0)

    def __init__(self, cfg):
        port = cfg.get("osc_port", 9000)
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError(tr("action.osc_port 应为 1 到 65535 之间的整数",
                                "action.osc_port must be an integer from 1 to 65535."))
        self.address = ("127.0.0.1", port)
        self.count = max(1, int(cfg.get("count", 1)))
        self.gap = max(0.0, float(cfg.get("interval_ms", 60)) / 1000.0)
        self._lock = threading.Lock()
        self._closed = threading.Event()

    def do(self, count=None):
        n = self.count if count is None else max(1, int(count))
        with self._lock, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            for i in range(n):
                if self._closed.is_set():
                    return False
                try:
                    sock.sendto(self.DOWN, self.address)
                    # 跨过多个渲染帧，避免同一帧内按下和松开被合并。
                    self._closed.wait(0.15)
                finally:
                    sock.sendto(self.UP, self.address)
                if i + 1 < n:
                    self._closed.wait(self.gap)
        return not self._closed.is_set()

    def close(self):
        self._closed.set()
        with self._lock:  # 退出前让正在执行的定时器完成松开
            pass


class Clicker:
    """按键/位置点击"""

    LEFT = (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP)
    RIGHT = (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)
    MIDDLE = (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP)

    def __init__(self, cfg: dict):
        self.cfg = cfg or {}
        self.button = str(self.cfg.get("button", "left")).lower()
        self.count = max(1, int(self.cfg.get("count", 1)))
        self.gap = float(self.cfg.get("interval_ms", 60)) / 1000.0
        self.mode = action_mode(self.cfg)
        if self.mode == "osc":
            raise ValueError(tr("OSC 模式不能使用鼠标点击", "Mouse clicks are disabled in OSC mode."))
        self.x = int(self.cfg.get("x", 0))
        self.y = int(self.cfg.get("y", 0))
        self.focus = str(self.cfg.get("focus_window", "") or "")

    def _flags(self):
        return {"left": self.LEFT, "right": self.RIGHT, "middle": self.MIDDLE}.get(self.button, self.LEFT)

    def do(self, count=None, hold_ms=None):
        down, up = self._flags()
        if self.focus:
            foreground_window(self.focus)
        fixed = self.mode in ("fixed", "pos", "point")
        n = self.count if count is None else max(1, int(count))
        hold = max(0.0, float(hold_ms or 0)) / 1000.0
        ok_all = True
        for i in range(n):
            if fixed:
                ok_all = send_click_at(self.x, self.y, down, up) and ok_all
            elif hold > 0:
                # 按住一小会儿再松开，像真人按键那样
                ok_all = send_mouse(down) and ok_all
                time.sleep(hold)
                ok_all = send_mouse(up) and ok_all
            else:
                ok_all = send_mouse(down) and ok_all
                ok_all = send_mouse(up) and ok_all
            if i + 1 < n:
                time.sleep(self.gap)
        return ok_all

# ----------------------------------------------------------------------------
# 进程权限检查：VRChat 若以管理员运行，普通权限的点击会被系统丢弃
# ----------------------------------------------------------------------------
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_a32 = ctypes.WinDLL("advapi32", use_last_error=True)
_k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
_k32.Process32FirstW.restype = wintypes.BOOL
_k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
_k32.Process32NextW.restype = wintypes.BOOL
_k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_k32.OpenProcess.restype = wintypes.HANDLE


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def find_pids_by_name(name: str):
    want = name.lower()
    if not want.endswith(".exe"):
        want += ".exe"
    snap = _k32.CreateToolhelp32Snapshot(0x00000002, 0)
    out = []
    if not snap or snap == ctypes.c_void_p(-1).value:
        return out
    try:
        e = _PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == want:
                out.append(int(e.th32ProcessID))
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return out


def process_integrity_rid(pid: int):
    """返回完整性级别 RID：0x1000=Low 0x2000=Medium 0x3000=High 0x4000=System"""
    h = _k32.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        tok = ctypes.c_void_p()
        if not _a32.OpenProcessToken(h, 0x0008, ctypes.byref(tok)):   # TOKEN_QUERY
            return None
        size = wintypes.DWORD(0)
        _a32.GetTokenInformation(tok, 25, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not _a32.GetTokenInformation(tok, 25, buf, size, ctypes.byref(size)):
            return None
        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        cnt = ctypes.cast(sid, ctypes.POINTER(ctypes.c_ubyte))[1]
        sub = ctypes.cast(sid + 8, ctypes.POINTER(ctypes.c_ulong))
        return int(sub[cnt - 1])
    finally:
        _k32.CloseHandle(h)


def is_self_elevated() -> bool:
    return (process_integrity_rid(os.getpid()) or 0) >= 0x3000
