#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audiotrigger.py —— 听到固定音频就点一下鼠标

用法：
  python audiotrigger.py                      # 按 config.json 正常工作
  python audiotrigger.py --test               # 只打印命中，不点击（校准阈值用）
  python audiotrigger.py --list-devices       # 列出所有音频设备
  python audiotrigger.py --device 远程音频    # 临时指定设备（名字包含即可）
  python audiotrigger.py --threshold 0.7      # 临时改阈值
  python audiotrigger.py --once               # 命中一次就退出（测试用）

离线自测（不需要声卡）：python selftest.py
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time

if getattr(sys, "frozen", False):          # 打包成 exe 后
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import atlib
from atlib import (Clicker, LoopbackSource, MelFrontend, StreamMatcher,
                   StreamingMel, Template)


def load_config(path: str) -> dict:
    if not os.path.isfile(path):
        print(f"[错误] 找不到配置文件: {path}")
        print("       请把 config.json 和本程序放在同一个文件夹里。")
        sys.exit(2)
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def build_matchers(src, tpl_cfgs, threshold, gate_db, refractory, min_streak):
    fe = MelFrontend(sr=src.rate,
                     win=int(round(4096 * src.rate / 48000)),
                     hop=int(round(240 * src.rate / 48000)),
                     n_mels=96)
    matchers = []
    for t in tpl_cfgs:
        if isinstance(t, str):
            t = {"path": t}
        p = t["path"]
        p = p if os.path.isabs(p) else os.path.join(HERE, p)
        if not os.path.isfile(p):
            print(f"[跳过] 模板不存在: {p}")
            continue
        name = t.get("name") or os.path.splitext(os.path.basename(p))[0]
        th = float(t["threshold"]) if t.get("threshold") is not None else threshold
        tpl = Template(name, p, fe)
        matchers.append(StreamMatcher(tpl, th, gate_db, refractory, min_streak))
        print(f"[模板] {name}: {tpl.dur:.2f}s / {tpl.frames} 帧, 阈值 {th:.2f}")
    return fe, matchers


def open_process_source(proc, block_ms):
    import processloop
    pid = processloop.find_pid(proc)
    if pid is None:
        raise RuntimeError(f"没找到进程 {proc}")
    return processloop.ProcessLoopbackSource(pid, block_ms).open()


def open_source(cap_cfg, args):
    """打开采集源：优先进程级（只听目标进程），失败自动回退设备级。"""
    mode = (args.mode or cap_cfg.get("mode") or "process").lower()
    proc = args.process or cap_cfg.get("process") or "VRChat.exe"
    device = args.device if args.device is not None else cap_cfg.get("device", "auto")
    block_ms = int(cap_cfg.get("block_ms", 20))

    if mode == "process":
        try:
            pid = None
            import processloop
            pid = processloop.find_pid(proc)
            if pid is None:
                print(f"[进程] 没找到 {proc}，先按设备级采集，等它启动后再自动切过去")
            else:
                src = processloop.ProcessLoopbackSource(pid, block_ms).open()
                print(f"[采集] 进程级 · {proc} (PID {pid})")
                print("[采集] 只监听这个进程，别的程序放歌/放视频都不会干扰")
                return src, "process", proc
        except Exception as e:  # noqa: BLE001
            print(f"[进程] 进程级采集不可用：{e}")
            print("[进程] 已回退到设备级（会听到整台电脑的声音）")

    src = LoopbackSource(device=device, block_ms=block_ms).open()
    print(f"[采集] 设备级 · {src.name} | {src.rate} Hz | {src.channels} ch | 块 {block_ms} ms")
    return src, "device", proc


def try_upgrade_to_process(kind, proc):
    """设备级模式下，目标进程出现后自动切到进程级"""
    if kind == "process":
        return None, kind
    try:
        import processloop
        pid = processloop.find_pid(proc)
        if pid is None:
            return None, kind
        src = processloop.ProcessLoopbackSource(pid, 20).open()
        print(f"\n[切换] 检测到 {proc} (PID {pid})，已切到进程级采集", flush=True)
        return src, "process"
    except Exception:  # noqa: BLE001
        return None, kind


def main(argv=None):
    ap = argparse.ArgumentParser(description="固定音频 -> 自动点击")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--device", default=None)
    ap.add_argument("--threshold", type=float, default=None)
    ap.add_argument("--test", action="store_true", help="只显示命中，不点击")
    ap.add_argument("--once", action="store_true", help="命中一次后退出")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--list-templates", action="store_true")
    ap.add_argument("--doctor", action="store_true", help="一键诊断（设备/匹配/点击）")
    ap.add_argument("--simulate-hit", action="store_true",
                    help="立即模拟一次命中（验证点击和补点，不用真的钓鱼）")
    ap.add_argument("--recast-delay", type=float, default=None,
                    help="收杆后多少毫秒补点抛竿（覆盖 config.json）")
    ap.add_argument("--recast-count", type=int, default=None,
                    help="补点抛竿几次（覆盖 config.json）")
    ap.add_argument("--mode", choices=["process", "device"], default=None,
                    help="采集模式：process=只监听目标进程（默认），device=整个设备")
    ap.add_argument("--process", default=None,
                    help="要监听的进程名，默认 VRChat.exe")
    args = ap.parse_args(argv)

    if args.doctor:
        import doctor
        return doctor.main()

    if args.list_devices:
        print(f"{'idx':>4}  {'loop':<5}{'in':>3}{'out':>4}{'rate':>7}  名字")
        for d in atlib.list_devices():
            print(f"{d['index']:>4}  {('YES' if d['loopback'] else '-'):<5}"
                  f"{d['in']:>3}{d['out']:>4}{d['rate']:>7}  {d['name']}")
        return 0

    cfg = load_config(args.config)
    cap_cfg = cfg.get("capture", {})
    det_cfg = cfg.get("detect", {})
    act_cfg = cfg.get("action", {})
    tpl_cfgs = cfg.get("templates", [])

    if args.list_templates:
        for t in tpl_cfgs:
            p = t["path"] if isinstance(t, dict) else str(t)
            p = p if os.path.isabs(p) else os.path.join(HERE, p)
            print(("OK   " if os.path.isfile(p) else "缺失 ") + p)
        return 0

    device = args.device if args.device is not None else cap_cfg.get("device", "auto")
    block_ms = int(cap_cfg.get("block_ms", 20))
    threshold = args.threshold if args.threshold is not None else float(det_cfg.get("threshold", 0.72))
    gate_db = float(det_cfg.get("min_rms_db", -55.0))
    refractory = float(det_cfg.get("refractory_ms", 1500)) / 1000.0
    min_streak = int(det_cfg.get("min_streak", 2))
    cooldown_hit = float(det_cfg.get("after_hit_ms", 0)) / 1000.0

    src, kind, proc_name = open_source(cap_cfg, args)
    block_ms = int(cap_cfg.get("block_ms", 20))

    fe, matchers = build_matchers(src, tpl_cfgs, threshold, gate_db, refractory, min_streak)
    if not matchers:
        print("没有可用的模板，程序无法工作。三步解决：")
        print("  1) 录一段目标音效:  python record_template.py --seconds 12 --out templates/target.wav")
        print("     （运行时去触发一次那个声音，程序会自动裁掉静音）")
        print("  2) 打开 config.json，把 templates[0].path 改成 templates/target.wav")
        print("  3) 重新运行本程序")
        src.close()
        return 2

    stream = StreamingMel(fe)
    clicker = None if args.test else Clicker(act_cfg)

    # 命中后补点（收杆 -> 再抛竿），独立线程定时，不依赖音频流
    recast_cfg = act_cfg.get("recast") or {}
    recast_on = bool(recast_cfg.get("enabled", False)) and clicker is not None
    recast_delay = max(0.0, float(recast_cfg.get("delay_ms", 2000)) / 1000.0)
    recast_count = max(1, int(recast_cfg.get("count", 1)))
    if args.recast_delay is not None:          # 命令行优先，方便不改 json 直接调
        recast_delay = max(0.0, float(args.recast_delay) / 1000.0)
        recast_on = clicker is not None
    if args.recast_count is not None:
        recast_count = max(1, int(args.recast_count))
        recast_on = clicker is not None

    def schedule_recast():
        def fire():
            try:
                clicker.do(count=recast_count)
                print(f"\r[{time.strftime('%H:%M:%S')}] 补点 {recast_count} 次（抛竿）" + " " * 20,
                      flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"\r[错误] 补点失败: {e}" + " " * 20, flush=True)
        t = threading.Timer(recast_delay, fire)
        t.daemon = True
        t.start()

    print(f"[模式] {'仅测试（不点击）' if args.test else '命中即点击'} | Ctrl+C 退出")
    if recast_on:
        print(f"[动作] 命中后 {recast_delay:.2f}s 自动补点 {recast_count} 次（抛竿）")
    if args.test:
        print(">>> 注意：测试模式只显示「命中」，不会点鼠标。要自动点击请用 启动监听.bat")
    elif str(act_cfg.get("mode", "current")).lower() != "current":
        print(">>> 提醒：当前是 fixed 模式，会先移动光标再点。")
        print("    VRChat 是锁定鼠标视角的游戏，移动光标会把镜头转走，建议改回 current。")
    print("-" * 62, flush=True)

    hits = 0
    last_status = 0.0
    win_best = 0.0
    last_db = -99.0
    last_proc_check = 0.0
    upgrade_tries = 0

    if args.simulate_hit and clicker is not None:
        print("[模拟] 手动触发一次命中 ...", flush=True)
        clicker.do()
        print("            -> 已点击（收杆）", flush=True)
        if recast_on:
            schedule_recast()
            print(f"            -> {recast_delay:.1f}s 后补点抛竿", flush=True)

    try:
        while True:
            t0 = time.monotonic()
            try:
                x = src.read()
            except Exception as e:  # noqa: BLE001
                print(f"\n[错误] 读取音频失败: {e}", flush=True)
                x = np.zeros(0, np.float32)
                time.sleep(0.3)
            elapsed = time.monotonic() - t0
            now = time.monotonic()

            # 进程级：目标进程退出/重启 -> 重连；重连失败 -> 回退设备级
            if kind == "process" and not src.alive():
                print("\n[进程] 目标进程已退出，尝试重连 ...", flush=True)
                try:
                    src.close()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    src = open_process_source(proc_name, block_ms)
                    fe, matchers = build_matchers(src, tpl_cfgs, threshold, gate_db, refractory, min_streak)
                    stream = StreamingMel(fe)
                    print(f"[进程] 已重新连接 {proc_name}", flush=True)
                except Exception as e:  # noqa: BLE001
                    print(f"[进程] 重连失败：{e}", flush=True)
                    print("[进程] 回退到设备级采集", flush=True)
                    src = LoopbackSource(device=cap_cfg.get("device", "auto"), block_ms=block_ms).open()
                    kind = "device"
                    fe, matchers = build_matchers(src, tpl_cfgs, threshold, gate_db, refractory, min_streak)
                    stream = StreamingMel(fe)
                    print(f"[采集] 设备级 · {src.name} | {src.rate} Hz", flush=True)
                continue

            # 设备级：目标进程启动后自动升级到进程级（最多试 3 次，失败就放弃，避免拖慢主循环）
            if kind == "device" and upgrade_tries < 3 and now - last_proc_check > 10.0:
                last_proc_check = now
                new_src, new_kind = try_upgrade_to_process(kind, proc_name)
                if new_src is not None:
                    try:
                        src.close()
                    except Exception:  # noqa: BLE001
                        pass
                    src, kind = new_src, new_kind
                    fe, matchers = build_matchers(src, tpl_cfgs, threshold, gate_db, refractory, min_streak)
                    stream = StreamingMel(fe)
                    continue
                upgrade_tries += 1
                if upgrade_tries == 3:
                    print("\n[进程] 进程级采集不可用，继续用设备级", flush=True)

            if elapsed > 2.0:
                # 设备休眠/切换（比如锁屏、远程桌面断线）会导致采集停住
                print(f"\n[警告] 采集停顿了 {elapsed:.1f}s，正在重开设备 ...", flush=True)
                try:
                    src.reopen()
                    stream = StreamingMel(fe)
                    print(f"[恢复] {src.name} | {src.rate} Hz", flush=True)
                except Exception as e:  # noqa: BLE001
                    print(f"[错误] 重开失败: {e}", flush=True)
                continue

            now = time.monotonic()
            for mel, rms in stream.push(x):
                last_db = 20.0 * math.log10(rms + 1e-12)
                for m in matchers:
                    hit = m.push(mel, rms, now)
                    win_best = max(win_best, getattr(m, "last_score", 0.0))
                    if not hit:
                        continue
                    hits += 1
                    print("\r" + " " * 78 + "\r", end="")   # 清掉心跳行
                    print(f"[{time.strftime('%H:%M:%S')}] 命中 #{hits}  {hit['template']}  "
                          f"相似度 {hit['score']:.3f}  音量 {hit['db']:.1f} dB", flush=True)
                    if clicker is not None:
                        clicker.do()
                        print("            -> 已点击（收杆）", flush=True)
                        if recast_on:
                            schedule_recast()
                            print(f"            -> {recast_delay:.1f}s 后补点抛竿", flush=True)
                    if args.once and not recast_on:
                        return 0
                    if cooldown_hit > 0:
                        time.sleep(cooldown_hit)
                    break

            # 每秒刷一次状态，让人一眼看出程序还活着
            if now - last_status >= 1.0:
                last_status = now
                print(f"\r[监听中] {time.strftime('%H:%M:%S')}  "
                      f"相似度 {win_best:.2f}/{threshold:.2f}  音量 {last_db:5.0f} dB   ",
                      end="", flush=True)
                win_best = 0.0
    except KeyboardInterrupt:
        print("\n[退出] 手动停止")
    finally:
        src.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
