#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
record_template.py —— 录制“目标声音”模板

流程：运行后去目标软件里把那个声音放一遍，程序从系统回环里录下来并自动裁剪。

  python record_template.py --seconds 12 --out templates/target.wav
  python record_template.py --trim templates/target.wav --out templates/target_trim.wav
  python record_template.py --play templates/target.wav
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import atlib


def main(argv=None):
    ap = argparse.ArgumentParser(description="录制/裁剪音频模板")
    ap.add_argument("--seconds", type=float, default=12.0, help="录音时长")
    ap.add_argument("--out", default=os.path.join(HERE, "templates", "target.wav"))
    ap.add_argument("--device", default="auto")
    ap.add_argument("--trim", default=None, help="不录音，直接裁剪一个已有 wav")
    ap.add_argument("--no-trim", action="store_true", help="保存原始录音，不裁剪")
    ap.add_argument("--play", default=None, help="播放一个 wav（验证用）")
    args = ap.parse_args(argv)

    if args.play:
        import winsound
        print(f"播放 {args.play} ...")
        winsound.PlaySound(os.path.abspath(args.play), winsound.SND_FILENAME)
        return 0

    if args.trim:
        x, sr = atlib.read_wav(args.trim)
        print(f"读入 {args.trim}: {len(x)/sr:.2f}s @ {sr}Hz")
        y = atlib.trim_silence(x, sr)
        print(f"裁剪后: {len(y)/sr:.2f}s")
        atlib.write_wav(args.out, y, sr)
        print(f"已保存 -> {args.out}")
        return 0

    src = atlib.LoopbackSource(device=args.device).open()
    print(f"[采集] {src.name} | {src.rate} Hz")
    print(f"现在去目标软件里把目标声音放一遍，录制 {args.seconds:.0f} 秒...")
    for i in range(3, 0, -1):
        print(f"  {i}...", end="\r", flush=True)
        time.sleep(1)
    print("  开始录音！", " " * 10)

    chunks = []
    t0 = time.time()
    peak = 0.0
    bar = " .:-=+*#%@"
    while time.time() - t0 < args.seconds:
        x = src.read()
        chunks.append(x)
        peak = max(peak, float(np.abs(x).max()))
        lvl = int(min(1.0, peak) * 9)
        left = args.seconds - (time.time() - t0)
        print(f"  剩余 {left:4.1f}s  电平 [{bar[lvl]}]", end="\r", flush=True)
    src.close()

    audio = np.concatenate(chunks) if chunks else np.zeros(0, np.float32)
    sr = src.rate
    print(" " * 40, end="\r")
    print(f"录制完成: {len(audio)/sr:.2f}s, 峰值 {peak:.3f}")

    if peak < 0.002:
        print("!! 几乎没录到声音：确认声音确实在播放、设备选对了（--device 指定播放设备对应的回环）")

    if not args.no_trim:
        audio = atlib.trim_silence(audio, sr)
        print(f"自动裁剪后: {len(audio)/sr:.2f}s")

    atlib.write_wav(args.out, audio, sr)
    print(f"已保存 -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
