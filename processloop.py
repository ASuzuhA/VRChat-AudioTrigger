#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
processloop.py —— 只捕获指定进程的音频（Windows 10 2004+ 的 Process Loopback）

和普通 WASAPI 回环的区别：
    普通回环     = 整个声卡放什么就抓什么（背景音乐、视频、系统提示音全进来）
    Process Loopback = 只抓某个进程（及其子进程）的音频，其他声音完全听不到

设计要点：
  * 所有 COM 操作都放在一个独立线程里（MTA 公寓），避免 Python 主线程的公寓冲突
  * 主线程通过队列收数据，read() 不会碰 COM
  * 激活失败会自动重试几次（目标进程可能刚启动、暂时没有音频流）

注意：远程桌面（RDP）的"远程音频"是虚拟驱动，通常不支持进程级回环，
      激活会返回 0x8000000E。这种情况请回退到设备级采集。
"""
from __future__ import annotations

import ctypes
import queue
import threading
import time
from ctypes import POINTER, byref, c_void_p, wintypes

import numpy as np

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32")
combase = ctypes.WinDLL("combase")
mmdevapi = ctypes.WinDLL("mmdevapi")

HRESULT = ctypes.c_long
S_OK = 0
E_NOINTERFACE = -2147467262

kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CreateEventW.argtypes = (c_void_p, wintypes.BOOL, wintypes.BOOL, ctypes.c_wchar_p)
kernel32.CreateEventW.restype = wintypes.HANDLE


# --------------------------------------------------------------------------
class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, d1=0, d2=0, d3=0, d4=None):
        super().__init__(d1, d2, d3, (ctypes.c_ubyte * 8)(*(d4 or [0] * 8)))

    def __str__(self):
        return "{%08X-%04X-%04X-%02X%02X-%02X%02X%02X%02X%02X%02X}" % (
            self.Data1, self.Data2, self.Data3,
            self.Data4[0], self.Data4[1], self.Data4[2], self.Data4[3],
            self.Data4[4], self.Data4[5], self.Data4[6], self.Data4[7])


IID_IUnknown = GUID(0x00000000, 0x0000, 0x0000, [0xC0, 0, 0, 0, 0, 0, 0, 0x46])
IID_IAudioClient = GUID(0x1CB9AD4C, 0xDBFA, 0x4C32, [0xB1, 0x78, 0xC2, 0xF5, 0x68, 0xA7, 0x03, 0xB2])
IID_IAudioCaptureClient = GUID(0xC8ADBD64, 0xE71E, 0x48A0, [0xA4, 0xDE, 0x18, 0x5C, 0x39, 0x5C, 0xD3, 0x17])
IID_IActivateAudioInterfaceCompletionHandler = GUID(0x41D949AB, 0x9862, 0x444A,
                                                    [0x80, 0xF6, 0xC2, 0x61, 0x33, 0x4D, 0xA5, 0xEB])

VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK = "VAD\\Process_Loopback"


# --------------------------------------------------------------------------
class AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(ctypes.Structure):
    _fields_ = [("TargetProcessId", wintypes.DWORD), ("ProcessLoopbackMode", ctypes.c_int)]


class _ACU(ctypes.Union):
    _fields_ = [("ProcessLoopbackParams", AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS)]


class AUDIOCLIENT_ACTIVATION_PARAMS(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("ActivationType", ctypes.c_int), ("u", _ACU)]


class BLOB(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.ULONG), ("pBlobData", c_void_p)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort),
                ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("blob", BLOB)]


VT_BLOB = 65
AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK = 1
PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE = 0
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_STREAMFLAGS_EVENTCALLBACK = 0x00040000
AUDCLNT_BUFFERFLAGS_SILENT = 0x00000002


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", ctypes.c_ushort), ("nChannels", ctypes.c_ushort),
                ("nSamplesPerSec", ctypes.c_uint32), ("nAvgBytesPerSec", ctypes.c_uint32),
                ("nBlockAlign", ctypes.c_ushort), ("wBitsPerSample", ctypes.c_ushort),
                ("cbSize", ctypes.c_ushort)]


def _vt(ptr):
    """取 COM 对象 vtable；ptr 可以是 int 或 c_void_p"""
    p = ptr if not isinstance(ptr, int) else c_void_p(ptr)
    return ctypes.cast(p, POINTER(POINTER(c_void_p)))[0]


def _m(ptr, idx, restype, *argtypes):
    """按 vtable 下标取方法，签名 this + argtypes"""
    return ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(_vt(ptr)[idx])


# --------------------------------------------------------------------------
_QI_FN = ctypes.WINFUNCTYPE(HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p))
_ADDREF_FN = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)
_RELEASE_FN = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)
_COMPLETE_FN = ctypes.WINFUNCTYPE(HRESULT, c_void_p, c_void_p)


class _CompletionHandler:
    """最小可用的 IActivateAudioInterfaceCompletionHandler COM 对象"""

    __slots__ = ("ref", "hr", "iface", "done", "ptr", "_keep")

    def __init__(self):
        self.ref = 1
        self.hr = -1
        self.iface = c_void_p()
        self.done = threading.Event()

        qi_cb = _QI_FN(self._qi)
        addref_cb = _ADDREF_FN(self._addref)
        release_cb = _RELEASE_FN(self._release)
        complete_cb = _COMPLETE_FN(self._activate_completed)

        vtbl = (c_void_p * 4)(
            ctypes.cast(qi_cb, c_void_p),
            ctypes.cast(addref_cb, c_void_p),
            ctypes.cast(release_cb, c_void_p),
            ctypes.cast(complete_cb, c_void_p),
        )
        obj = (c_void_p * 1)(ctypes.cast(vtbl, c_void_p))
        self._keep = (qi_cb, addref_cb, release_cb, complete_cb, vtbl, obj)
        self.ptr = ctypes.cast(obj, c_void_p)

    def _qi(self, this, riid, ppv):
        try:
            guid = ctypes.cast(riid, POINTER(GUID))[0]
            if str(guid) in (str(IID_IActivateAudioInterfaceCompletionHandler), str(IID_IUnknown)):
                self.ref += 1
                ppv[0] = self.ptr
                return S_OK
        except Exception:  # noqa: BLE001
            pass
        ppv[0] = None
        return E_NOINTERFACE

    def _addref(self, this):
        self.ref += 1
        return self.ref

    def _release(self, this):
        self.ref -= 1
        return max(self.ref, 0)

    def _activate_completed(self, this, operation):
        try:
            get_result = _m(operation, 3, HRESULT, POINTER(HRESULT), POINTER(c_void_p))
            hr = HRESULT(0)
            iface = c_void_p()
            get_result(operation, byref(hr), byref(iface))
            self.hr = hr.value
            self.iface = iface
        except Exception as e:  # noqa: BLE001
            self.hr = -1
            self.err = repr(e)
        finally:
            self.done.set()
        return 0


# --------------------------------------------------------------------------
class ProcessLoopbackSource:
    """
    只抓某个进程的音频。接口和 LoopbackSource 一致：open() / read() / close()

    read() 返回 float32 单声道 numpy 数组（可能为空数组），永不阻塞太久。
    """

    def __init__(self, pid: int, buffer_ms: int = 20, extra_pids=()):
        self.pid = int(pid)
        self.pids = [int(pid)] + [int(p) for p in extra_pids]
        self.buffer_ms = max(5, int(buffer_ms))
        self.rate = 48000
        self.channels = 2
        self.bits = 32
        self.name = f"pid {pid}"

        self._q: queue.Queue = queue.Queue(maxsize=256)
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._error: Exception | None = None
        self._thread: threading.Thread | None = None

        # 线程内使用
        self._client = None
        self._capture = None
        self._event = None
        self._fmt = None

    # ---------------- 对外接口 ----------------
    def open(self):
        self._thread = threading.Thread(target=self._run, name="proc-loopback", daemon=True)
        self._thread.start()
        if not self._ready.wait(10.0):
            self._stop.set()
            raise RuntimeError("进程级采集启动超时")
        if self._error is not None:
            err = self._error
            self._stop.set()
            raise err
        return self

    def read(self, timeout: float = 0.25) -> np.ndarray:
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return np.zeros(0, np.float32)

    def close(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        self._thread = None

    def reopen(self):
        """目标进程重启后重新打开（PID 会变）"""
        self.close()
        time.sleep(0.2)
        self._q = queue.Queue(maxsize=256)
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._error = None
        return self.open()

    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and self._error is None

    # ---------------- 线程内部 ----------------
    def _run(self):
        # COINIT_MULTITHREADED = 0x0（注意：0x2 是 APARTMENTTHREADED，即 STA）
        # ActivateAudioInterfaceAsync 必须在 MTA 线程调用，否则返回 E_ILLEGAL_METHOD_CALL
        try:
            ole32.CoInitializeEx.argtypes = (c_void_p, wintypes.DWORD)
            ole32.CoInitializeEx.restype = HRESULT
            ole32.CoInitializeEx(None, 0)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._setup()
            self._ready.set()
            while not self._stop.is_set():
                data = self._read_once()
                if data is not None and data.size:
                    try:
                        self._q.put_nowait(data)
                    except queue.Full:
                        pass
        except Exception as e:  # noqa: BLE001
            self._error = e
        finally:
            self._ready.set()
            self._teardown()
            try:
                ole32.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass

    def _activate(self):
        params = AUDIOCLIENT_ACTIVATION_PARAMS()
        params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK
        params.ProcessLoopbackParams.TargetProcessId = self.pid
        params.ProcessLoopbackParams.ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE

        blob = BLOB(ctypes.sizeof(params), ctypes.cast(ctypes.byref(params), c_void_p))
        pv = PROPVARIANT()
        pv.vt = VT_BLOB
        pv.blob = blob

        handler = _CompletionHandler()
        op = c_void_p()
        fn = mmdevapi.ActivateAudioInterfaceAsync
        fn.argtypes = (ctypes.c_wchar_p, POINTER(GUID), POINTER(PROPVARIANT), c_void_p, POINTER(c_void_p))
        fn.restype = HRESULT

        hr = fn(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, byref(IID_IAudioClient),
                byref(pv), handler.ptr, byref(op))
        if hr != 0:
            raise ProcessLoopbackError(hr, "ActivateAudioInterfaceAsync")

        if not handler.done.wait(5.0):
            raise RuntimeError("等待音频接口激活超时（目标进程可能没有在播放声音）")
        if handler.hr != 0:
            raise ProcessLoopbackError(handler.hr, "激活")
        if not handler.iface:
            raise RuntimeError("激活成功但没拿到接口")
        return handler.iface

    def _setup(self):
        last_err = None
        for attempt in range(3):
            try:
                client = self._activate()
                self._init_stream(client)
                return
            except Exception as e:  # noqa: BLE001
                last_err = e
                if self._stop.is_set():
                    break
                time.sleep(0.4)
        raise last_err if last_err else RuntimeError("未知错误")

    def _init_stream(self, client):
        fmt_ptr = POINTER(WAVEFORMATEX)()
        get_mix = _m(client, 8, HRESULT, POINTER(POINTER(WAVEFORMATEX)))
        hr = get_mix(client, byref(fmt_ptr))
        if hr != 0:
            raise ProcessLoopbackError(hr, "GetMixFormat")
        fmt = fmt_ptr.contents
        self.rate = int(fmt.nSamplesPerSec)
        self.channels = int(fmt.nChannels)
        self.bits = int(fmt.wBitsPerSample)

        evt = kernel32.CreateEventW(None, False, False, None)
        if not evt:
            raise RuntimeError("CreateEvent 失败")

        flags = AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK
        init = _m(client, 3, HRESULT, ctypes.c_int, wintypes.DWORD,
                  ctypes.c_int64, ctypes.c_int64, POINTER(WAVEFORMATEX), c_void_p)
        hr = init(client, AUDCLNT_SHAREMODE_SHARED, flags,
                  self.buffer_ms * 10000, 0, fmt_ptr, None)
        if hr != 0:
            kernel32.CloseHandle(evt)
            raise ProcessLoopbackError(hr, "IAudioClient.Initialize")

        set_evt = _m(client, 13, HRESULT, wintypes.HANDLE)
        hr = set_evt(client, evt)
        if hr != 0:
            kernel32.CloseHandle(evt)
            raise ProcessLoopbackError(hr, "SetEventHandle")

        cap = c_void_p()
        get_svc = _m(client, 14, HRESULT, POINTER(GUID), POINTER(c_void_p))
        hr = get_svc(client, byref(IID_IAudioCaptureClient), byref(cap))
        if hr != 0:
            kernel32.CloseHandle(evt)
            raise ProcessLoopbackError(hr, "GetService")

        start = _m(client, 10, HRESULT)
        hr = start(client)
        if hr != 0:
            kernel32.CloseHandle(evt)
            raise ProcessLoopbackError(hr, "Start")

        self._client = client
        self._capture = cap
        self._event = evt
        self._fmt = fmt_ptr

    def _read_once(self):
        if self._capture is None:
            return None
        kernel32.WaitForSingleObject(self._event, 100)

        get_next = _m(self._capture, 5, HRESULT, POINTER(wintypes.UINT))
        get_buf = _m(self._capture, 3, HRESULT, POINTER(c_void_p), POINTER(wintypes.UINT),
                     POINTER(wintypes.DWORD), POINTER(ctypes.c_uint64), POINTER(ctypes.c_uint64))
        release = _m(self._capture, 4, HRESULT, wintypes.UINT)

        chunks = []
        for _ in range(64):
            n = wintypes.UINT(0)
            if get_next(self._capture, byref(n)) != 0 or n.value == 0:
                break
            data = c_void_p()
            frames = wintypes.UINT(0)
            flags = wintypes.DWORD(0)
            if get_buf(self._capture, byref(data), byref(frames), byref(flags), None, None) != 0:
                break
            cnt = int(frames.value)
            if cnt and data and not (flags.value & AUDCLNT_BUFFERFLAGS_SILENT):
                nbytes = cnt * self.channels * (self.bits // 8)
                raw = ctypes.string_at(data, nbytes)
                if self.bits == 16:
                    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                else:
                    arr = np.frombuffer(raw, dtype=np.float32)
                if self.channels > 1:
                    arr = arr.reshape(-1, self.channels).mean(axis=1)
                chunks.append(arr.astype(np.float32, copy=False))
            release(self._capture, frames)

        if not chunks:
            return None
        return np.concatenate(chunks)

    def _teardown(self):
        try:
            if self._client is not None:
                stop = _m(self._client, 11, HRESULT)
                stop(self._client)
        except Exception:  # noqa: BLE001
            pass
        if self._event:
            kernel32.CloseHandle(self._event)
        self._event = None
        self._capture = None
        self._client = None


class ProcessLoopbackError(RuntimeError):
    def __init__(self, hr: int, where: str):
        code = hr & 0xFFFFFFFF
        hint = ""
        if code == 0x8000000E:
            hint = "（E_ILLEGAL_METHOD_CALL：多半是当前音频端点不支持进程级回环，比如远程桌面/虚拟声卡）"
        elif code == 0x88890008:
            hint = "（音频格式不支持）"
        elif code == 0x80070005:
            hint = "（拒绝访问，试试用管理员运行）"
        super().__init__(f"{where} 失败: 0x{code:08X}{hint}")
        self.hr = code


# --------------------------------------------------------------------------
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, c_void_p)
kernel32.Process32FirstW.restype = wintypes.BOOL
kernel32.Process32NextW.argtypes = (wintypes.HANDLE, c_void_p)
kernel32.Process32NextW.restype = wintypes.BOOL


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def find_pids(name: str):
    """按进程名（不分大小写，可省略 .exe）返回 PID 列表"""
    want = name.lower()
    if not want.endswith(".exe"):
        want += ".exe"
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return []
    out = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == want:
                out.append(int(entry.th32ProcessID))
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return out


def find_pid(name: str):
    pids = find_pids(name)
    return pids[0] if pids else None
