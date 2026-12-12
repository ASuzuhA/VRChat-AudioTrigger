#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
doctor.py —— 一键诊断：为什么没点？

依次检查三件事，结果同时打印到屏幕和 诊断日志.txt：
  1. 指定进程是否有声音，或检查各个回环设备
  2. 采集到的声音能不能匹配上 diaoyu 模板（是不是根本没认出来）
  3. 鼠标点击通道通不通（是不是点了但被拦）
"""
from __future__ import annotations

import argparse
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

LOG = []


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
    say("\n[1/3] 检查每个回环设备有没有声音（各听 2 秒）")
    devs = [d for d in atlib.list_devices() if d["loopback"]]
    if not devs:
        say("  !! 系统里没有任何 [Loopback] 设备，没法采集")
        return None

    alive = []
    for d in devs:
        try:
            with closing(atlib.LoopbackSource(device=str(d["index"]))) as src:
                src.open()
                db = peak_db(src, 2.0)
            say(f"  [{d['index']}] {d['name']:<28} 峰值 {db:6.1f} dB  {'<-- 有声音' if db > -55 else ''}")
            if db > -55:
                alive.append((d, db))
        except Exception as e:  # noqa: BLE001
            say(f"  [{d['index']}] {d['name']:<28} 打开失败: {e}")

    if not alive:
        say("\n  !! 所有设备都没声音：说明声音没走这台电脑的默认输出，")
        say("     或者采集被别的程序占着。先在 VRChat 里放点声音再看。")
        return None

    best, best_db = max(alive, key=lambda t: t[1])
    say(f"\n  => 用声音最大的设备: [{best['index']}] {best['name']} ({best_db:.1f} dB)")
    return atlib.LoopbackSource(device=str(best["index"]))


def check_template(src):
    say("\n[2/3] 匹配测试：20 秒内每次听到声音都算一遍相似度")
    say("       （现在让游戏继续钓鱼，看能不能达到 0.68）")
    fe = atlib.MelFrontend(sr=src.rate, win=int(round(4096 * src.rate / 48000)),
                           hop=int(round(240 * src.rate / 48000)), n_mels=96)
    tpl = atlib.Template("diaoyu", os.path.join(HERE, "templates", "diaoyu.wav"), fe)
    say(f"       模板: {tpl.dur:.3f}s / {tpl.frames} 帧")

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
            say(f"  t={last:4.0f}s  音量 {seg_db:6.1f} dB  最高相似度 {seg_best:.3f} |{bar}")
            seg_best, seg_db = 0.0, -99.0

    say(f"\n  20 秒内最高相似度: {overall:.3f}   (阈值 0.68)")
    if overall >= 0.68:
        say("  => 能认出来，识别没问题。问题在‘点击’那一步。")
    elif overall >= 0.5:
        say("  => 有点像但不够。可能声音被空间化/混响改了，或者音量太小。")
        say("     建议在 VRChat 里现场重录模板: python record_template.py --seconds 12")
    else:
        say(f"  => 没有匹配，请确认 {src.name} 在这 20 秒里播放过目标音效。")


def main(argv=None):
    parser = argparse.ArgumentParser(description="音源、模板匹配和鼠标诊断")
    capture.add_source_arguments(parser)
    parser.add_argument("--test", action="store_true", help="跳过鼠标点击")
    args = parser.parse_args(argv)
    try:
        cfg = capture.load_config()
        use_osc = atlib.action_mode(cfg.get("action", {})) == "osc"
        src = capture.make_source(cfg.get("capture", {}), args)
    except (OSError, ValueError) as e:
        say(f"[错误] 无法选择音源: {e}")
        return 1
    return diagnose(src, args.test or use_osc)


def diagnose(src, test=False):
    say("=" * 58)
    say("  声音触发器 · 诊断")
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
                say(f"\n[1/3] 仅检查 {src.name}（听 2 秒）")
                say(f"  峰值 {peak_db(src, 2.0):.1f} dB")
            check_template(src)
    except (OSError, ValueError, EOFError, RuntimeError, ImportError) as e:
        say(f"[错误] 音频诊断失败: {e}")
        return 1

    if test:
        say("\n[3/3] 已跳过鼠标点击。")
        return 0

    # ---------- 3. 点击通道 ----------
    say("\n[3/3] 点击通道测试：把鼠标移 60 像素再点一下")
    before = atlib.get_cursor()
    tx = min(max(before[0] + 60, 0), 1900)
    ty = min(max(before[1] + 60, 0), 1060)
    ok = atlib.send_click_at(tx, ty, atlib.MOUSEEVENTF_LEFTDOWN, atlib.MOUSEEVENTF_LEFTUP)
    time.sleep(0.3)
    after = atlib.get_cursor()
    say(f"  SendInput 返回: {ok}   光标 {before} -> {after}   目标 {(tx, ty)}")
    if after == (tx, ty):
        say("  => 点击通道正常（光标动了）。")
    else:
        say("  => 光标没动：点击被系统/反作弊/锁屏拦住了，或者不是同一个桌面会话。")
        say("     如果是在断开的远程桌面里跑，先在本机屏幕上试。")
    atlib.set_cursor(*before)

    say("\n" + "=" * 58)
    say("诊断结束。把这段输出（或 诊断日志.txt）发给我。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        say(traceback.format_exc())
        sys.exit(1)
    finally:
        try:
            with open(os.path.join(HERE, "诊断日志.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(LOG))
        except Exception:  # noqa: BLE001
            pass
        if sys.stdin.isatty():
            input("\n按回车关闭...")
