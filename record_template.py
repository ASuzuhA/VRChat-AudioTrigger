#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
record_template.py —— 录制“目标声音”模板

流程：运行后去目标软件里把那个声音放一遍，程序从配置的音源录下来并自动裁剪。

  python record_template.py --seconds 12 --out templates/target.wav
  python record_template.py --trim templates/target.wav --out templates/target_trim.wav
  python record_template.py --play templates/target.wav
"""
from __future__ import annotations

import os
import sys
import time
from contextlib import closing

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import atlib
import capture
import numpy as np
from i18n import ArgumentParser, configure_console, tr


def main(argv=None):
    ap = ArgumentParser(description=tr("录制/裁剪音频模板", "Record or trim an audio template."))
    ap.add_argument("--seconds", type=float, default=12.0, help=tr("录音时长", "Recording duration in seconds"))
    ap.add_argument("--out", default=os.path.join(HERE, "templates", "target.wav"),
                    help=tr("输出 WAV 文件路径", "Output WAV file path"))
    capture.add_source_arguments(ap)
    ap.add_argument("--trim", default=None, help=tr("不录音，直接裁剪一个已有 wav", "Trim an existing WAV file"))
    ap.add_argument("--no-trim", action="store_true", help=tr("保存原始录音，不裁剪", "Keep the full recording"))
    ap.add_argument("--play", default=None, help=tr("播放一个 wav（验证用）", "Play a WAV file to check it"))
    args = ap.parse_args(argv)

    if args.play:
        import winsound
        print(f"{tr('播放', 'Playing')} {args.play} ...")
        winsound.PlaySound(os.path.abspath(args.play), winsound.SND_FILENAME)
        return 0

    if args.trim:
        x, sr = atlib.read_wav(args.trim)
        print(f"{tr('读入', 'Loaded')} {args.trim}: {len(x)/sr:.2f}s @ {sr}Hz")
        y = atlib.trim_silence(x, sr)
        print(f"{tr('裁剪后', 'Trimmed duration')}: {len(y)/sr:.2f}s")
        atlib.write_wav(args.out, y, sr)
        print(f"{tr('已保存', 'Saved')} -> {args.out}")
        return 0

    try:
        src = capture.make_source(capture.load_config().get("capture", {}), args)
        with closing(src):
            return record(src, args)
    except (OSError, ValueError, EOFError, RuntimeError, ImportError) as e:
        print(tr(f"[错误] 录制失败: {e}", f"[Error] Recording failed: {e}"))
        return 2


def record(src, args):
    print(tr(f"现在去目标软件里把目标声音放一遍，录制 {args.seconds:.0f} 秒...",
             f"Switch to the target app and play the sound once during the {args.seconds:.0f}-second recording."))
    for i in range(3, 0, -1):
        print(f"  {i}...", end="\r", flush=True)
        time.sleep(1)
    src.open()
    print(f"[{tr('采集', 'Capture')}] {src.name} | {src.rate} Hz")
    print(tr("  开始录音！", "  Recording started."), " " * 10)

    chunks = []
    t0 = time.time()
    peak = 0.0
    bar = " .:-=+*#%@"
    while time.time() - t0 < args.seconds:
        x = src.read()
        if not x.size:
            continue
        chunks.append(x)
        peak = max(peak, float(np.abs(x).max()))
        lvl = int(min(1.0, peak) * 9)
        left = args.seconds - (time.time() - t0)
        print(tr(f"  剩余 {left:4.1f}s  电平 [{bar[lvl]}]",
                 f"  {left:4.1f}s left  Level [{bar[lvl]}]"), end="\r", flush=True)

    audio = np.concatenate(chunks) if chunks else np.zeros(0, np.float32)
    sr = src.rate
    print(" " * 40, end="\r")
    print(tr(f"录制完成: {len(audio)/sr:.2f}s, 峰值 {peak:.3f}",
             f"Recorded {len(audio)/sr:.2f}s, peak {peak:.3f}"))

    if peak < 0.002:
        print(tr(f"!! 几乎没录到声音，请确认 {src.name} 正在播放目标音效",
                 f"!! Very little audio detected. Check that {src.name} is playing the target sound."))

    if not args.no_trim:
        audio = atlib.trim_silence(audio, sr)
        print(f"{tr('自动裁剪后', 'Duration after trimming')}: {len(audio)/sr:.2f}s")

    atlib.write_wav(args.out, audio, sr)
    print(f"{tr('已保存', 'Saved')} -> {args.out}")
    return 0


if __name__ == "__main__":
    configure_console()
    sys.exit(main())
