#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
doctor.py —— 一键诊断：为什么没点？

独立运行时，结果同时打印到屏幕和 诊断日志.txt 或 diagnostics.txt：
  1. 指定进程是否有声音，或检查各个回环设备
  2. 采集到的声音能不能匹配上 diaoyu 模板（是不是根本没认出来）
  3. 鼠标点击通道通不通（是不是点了但被拦）
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from contextlib import closing

if getattr(sys, "frozen", False):          # 打包成 exe 后
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import atlib
import capture
import numpy as np
from i18n import ArgumentParser, configure_console, tr

LOG = []
LOG_FILENAME = tr("诊断日志.txt", "diagnostics.txt")


def say(msg=""):
    print(msg, flush=True)
    LOG.append(str(msg))


def peak_db(src, seconds):
    t0 = time.time()
    peak = 0.0
    while time.time() - t0 < seconds:
        x = src.read()
        if x.size:
            peak = max(peak, float(np.abs(x).max()))
    return 20.0 * np.log10(peak + 1e-12)


def choose_device():
    say(tr("\n[1/3] 检查每个回环设备有没有声音（各听 2 秒）",
           "\n[1/3] Checking each loopback device for audio (2 seconds per device)"))
    devs = [d for d in atlib.list_devices() if d["loopback"]]
    if not devs:
        say(tr("  !! 系统里没有任何 [Loopback] 设备，没法采集",
               "  !! No loopback devices found. Audio capture is unavailable."))
        return None

    alive = []
    for d in devs:
        try:
            with closing(atlib.LoopbackSource(device=str(d["index"]))) as src:
                src.open()
                db = peak_db(src, 2.0)
            marker = tr("<-- 有声音", "<-- Audio detected") if db > -55 else ""
            say(f"  [{d['index']}] {d['name']:<28} {tr('峰值', 'Peak')} {db:6.1f} dB  {marker}")
            if db > -55:
                alive.append((d, db))
        except Exception as e:  # noqa: BLE001
            say(f"  [{d['index']}] {d['name']:<28} {tr('打开失败', 'Could not open device')}: {e}")

    if not alive:
        say(tr("\n  !! 所有设备都没声音：说明声音没走这台电脑的默认输出，",
               "\n  !! No audio detected on any device. Check which output VRChat uses."))
        say(tr("     或者采集被别的程序占着。先在 VRChat 里放点声音再看。",
               "     Another app may be using the device. Play a sound in VRChat and try again."))
        return None

    best, best_db = max(alive, key=lambda t: t[1])
    say(f"\n  => {tr('用声音最大的设备', 'Using the loudest device')}: "
        f"[{best['index']}] {best['name']} ({best_db:.1f} dB)")
    return atlib.LoopbackSource(device=str(best["index"]))


def check_template(src):
    say(tr("\n[2/3] 匹配测试：20 秒内每次听到声音都算一遍相似度",
           "\n[2/3] Comparing incoming audio with the template for 20 seconds"))
    say(tr("       （现在让游戏继续钓鱼，看能不能达到 0.68）",
           "       Keep fishing and watch for a score of 0.68 or higher."))
    fe = atlib.MelFrontend(sr=src.rate, win=int(round(4096 * src.rate / 48000)),
                           hop=int(round(240 * src.rate / 48000)), n_mels=96)
    tpl = atlib.Template("diaoyu", os.path.join(HERE, "templates", "diaoyu.wav"), fe)
    say(f"       {tr('模板', 'Template')}: {tpl.dur:.3f}s / {tpl.frames} {tr('帧', 'frames')}")

    sm = atlib.StreamingMel(fe)
    T, M = tpl.vec.shape
    W = np.zeros((T, M), np.float32)
    filled = 0
    t0 = time.time()
    last = 0.0
    seg_best, seg_db, overall = 0.0, -99.0, 0.0
    while time.time() - t0 < 20:
        x = src.read()
        for mel, rms in sm.push(x):
            W[:-1] = W[1:]
            W[-1] = mel
            filled = min(filled + 1, T)
            seg_db = max(seg_db, 20 * np.log10(rms + 1e-12))
            if filled < T:
                continue
            wc = W - W.mean()
            n = np.linalg.norm(wc)
            if n > 1e-8:
                sc = float(np.dot(wc.reshape(-1), tpl.vec.reshape(-1)) / n)
                seg_best = max(seg_best, sc)
                overall = max(overall, sc)
        if time.time() - t0 - last >= 1.0:
            last = time.time() - t0
            bar = "#" * int(max(0.0, seg_best) * 20)
            say(f"  t={last:4.0f}s  {tr('音量', 'Level')} {seg_db:6.1f} dB  "
                f"{tr('最高相似度', 'Best score')} {seg_best:.3f} |{bar}")
            seg_best, seg_db = 0.0, -99.0

    say(tr(f"\n  20 秒内最高相似度: {overall:.3f}   (阈值 0.68)",
           f"\n  Best score in 20 seconds: {overall:.3f}   (threshold 0.68)"))
    if overall >= 0.68:
        say(tr("  => 能认出来，识别没问题。问题在‘点击’那一步。",
               "  => The sound matched. If the rod didn't move, check the input settings."))
    elif overall >= 0.5:
        say(tr("  => 有点像但不够。可能声音被空间化/混响改了，或者音量太小。",
               "  => Close match. Spatial audio, reverb, or low volume may have affected the score."))
        say(tr("     建议在 VRChat 里现场重录模板: ", "     Record a new template in VRChat with ")
            + "python record_template.py --seconds 12")
    else:
        say(tr(f"  => 没有匹配，请确认 {src.name} 在这 20 秒里播放过目标音效。",
               f"  => No match. Check that {src.name} played the target sound during the test."))


def main(argv=None):
    parser = ArgumentParser(description=tr(
        "音源、模板匹配和鼠标诊断", "Check audio capture, template matching, and mouse input."))
    capture.add_source_arguments(parser)
    parser.add_argument("--test", action="store_true", help=tr("跳过鼠标点击", "Skip the mouse click test"))
    args = parser.parse_args(argv)
    try:
        cfg = capture.load_config()
        use_osc = atlib.action_mode(cfg.get("action", {})) == "osc"
        src = capture.make_source(cfg.get("capture", {}), args)
    except (OSError, ValueError) as e:
        say(tr(f"[错误] 无法选择音源: {e}", f"[Error] Could not select an audio source: {e}"))
        return 1
    return diagnose(src, args.test or use_osc)


def diagnose(src, test=False):
    say("=" * 58)
    say(tr("  声音触发器 · 诊断", "  AudioTrigger Diagnostics"))
    say("=" * 58)
    try:
        scan_devices = isinstance(src, atlib.LoopbackSource) and src.device in (None, "", "auto")
        if scan_devices:
            src = choose_device()
            if src is None:
                return 1
        with closing(src):
            src.open()
            if not scan_devices:
                say(tr(f"\n[1/3] 仅检查 {src.name}（听 2 秒）",
                       f"\n[1/3] Checking only {src.name} for 2 seconds"))
                say(f"  {tr('峰值', 'Peak')} {peak_db(src, 2.0):.1f} dB")
            check_template(src)
    except (OSError, ValueError, EOFError, RuntimeError, ImportError) as e:
        say(tr(f"[错误] 音频诊断失败: {e}", f"[Error] Audio diagnostics failed: {e}"))
        return 1

    if test:
        say(tr("\n[3/3] 已跳过鼠标点击。", "\n[3/3] Mouse click test skipped."))
        return 0

    # ---------- 3. 点击通道 ----------
    say(tr("\n[3/3] 点击通道测试：把鼠标移 60 像素再点一下",
           "\n[3/3] Mouse test. Moving the pointer 60 pixels and clicking once."))
    before = atlib.get_cursor()
    tx = min(max(before[0] + 60, 0), 1900)
    ty = min(max(before[1] + 60, 0), 1060)
    ok = atlib.send_click_at(tx, ty, atlib.MOUSEEVENTF_LEFTDOWN, atlib.MOUSEEVENTF_LEFTUP)
    time.sleep(0.3)
    after = atlib.get_cursor()
    say(tr(f"  SendInput 返回: {ok}   光标 {before} -> {after}   目标 {(tx, ty)}",
           f"  SendInput returned {ok}   Pointer {before} -> {after}   Target {(tx, ty)}"))
    if after == (tx, ty):
        say(tr("  => 点击通道正常（光标动了）。", "  => The pointer reached the target position."))
    else:
        say(tr("  => 光标没动：点击被系统/反作弊/锁屏拦住了，或者不是同一个桌面会话。",
               "  => The pointer did not reach the target. Input may be blocked or the session may be locked."))
        say(tr("     如果是在断开的远程桌面里跑，先在本机屏幕上试。",
               "     If your Remote Desktop session is disconnected, try again on the local desktop."))
    atlib.set_cursor(*before)

    say("\n" + "=" * 58)
    say(tr("诊断结束。需要帮助时，请附上这段输出。",
           "Diagnostics complete. If you need help, share this output."))
    return 0


if __name__ == "__main__":
    configure_console()
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        say(traceback.format_exc())
        sys.exit(1)
    finally:
        if LOG:
            try:
                path = os.path.join(HERE, LOG_FILENAME)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("\n".join(LOG))
                print(tr(f"诊断日志已保存到 {path}", f"Diagnostic report saved to {path}"))
            except OSError as e:
                print(tr(f"[警告] 无法保存诊断日志：{e}", f"[Warning] Could not save the report: {e}"))
            if sys.stdin.isatty():
                input(tr("\n按回车关闭...", "\nPress Enter to close..."))
