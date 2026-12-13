#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
selftest.py —— 不开声卡也能验证匹配算法

用合成音频验证：
  1) 同样的声音能命中（不同音量也能命中）
  2) 掺杂噪声/别的音乐时能命中
  3) 没有这个声音时不误报
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import atlib
import numpy as np
from i18n import configure_console, tr

SR = 48000


def make_target(seed=0):
    """造一段有辨识度的“叮咚”声：两个音 + 快速颤音 + 包络"""
    rng = np.random.default_rng(seed)
    dur = 1.1
    n = int(SR * dur)
    t = np.arange(n) / SR
    env = np.exp(-3.5 * t) * (1 - np.exp(-80 * t))
    f1 = 880 * (1 + 0.02 * np.sin(2 * np.pi * 7 * t))
    f2 = 1320 * (1 + 0.02 * np.sin(2 * np.pi * 7 * t))
    x = 0.6 * np.sin(2 * np.pi * f1 * t) + 0.4 * np.sin(2 * np.pi * f2 * t)
    x += 0.15 * np.sin(2 * np.pi * 1760 * t + 3 * t)
    x = (x * env).astype(np.float32)
    x += rng.normal(0, 0.003, n).astype(np.float32)
    return x


def make_other(seed=1):
    """无关的声音：低频扫频 + 噪声"""
    rng = np.random.default_rng(seed)
    n = int(SR * 1.4)
    t = np.arange(n) / SR
    f = 200 + 300 * t / t[-1]
    x = 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR)
    x += rng.normal(0, 0.05, n)
    return (x * np.exp(-1.2 * t)).astype(np.float32)


def run_case(tpl, stream, name, expect_hit=True, threshold=0.78):
    fe = atlib.MelFrontend(sr=SR, win=4096, hop=240, n_mels=96)
    template = atlib.Template("t", tpl, fe)
    m = atlib.StreamMatcher(template, threshold, -100, 0.0, 1)
    sm = atlib.StreamingMel(fe)
    hits = []
    for i in range(0, len(stream), 960):
        block = stream[i:i + 960]
        if len(block) < 960:
            break
        now = i / SR
        for mel, rms in sm.push(block):
            h = m.push(mel, rms, now)
            if h:
                hits.append(h)
    got = len(hits) > 0
    flag = "PASS" if got == expect_hit else "FAIL"
    best = max([h["score"] for h in hits], default=0.0)
    print(f"[{flag}] {name:<34}", tr(
        f"命中={got!s:<5} 次数={len(hits)} 最高分={best:.3f} 期望={expect_hit}",
        f"Matched={got!s:<5} Hits={len(hits)} Best score={best:.3f} Expected={expect_hit}"))
    return got == expect_hit


def main():
    tpl = make_target()
    other = make_other()
    rng = np.random.default_rng(7)

    tpl_path = os.path.join(HERE, "templates", "_selftest_target.wav")
    atlib.write_wav(tpl_path, tpl, SR)

    ok = True
    pad = lambda s: np.concatenate([np.zeros(int(SR * 1.2), np.float32), s,
                                    np.zeros(int(SR * 1.5), np.float32)])

    # 1. 干净的原声
    ok &= run_case(tpl_path, pad(tpl), tr("干净原声", "Original sound"))

    # 2. 音量降到 15%
    ok &= run_case(tpl_path, pad(tpl * 0.15), tr("原声 x0.15", "Original sound at 15% volume"))

    # 3. 混在别的音乐里 + 噪声
    mixed = pad(tpl) + 0.35 * np.resize(other, len(pad(tpl)))
    mixed += rng.normal(0, 0.01, len(mixed)).astype(np.float32)
    ok &= run_case(tpl_path, mixed, tr("混入别的音乐+噪声", "Mixed with music and noise"))

    # 4. 只有无关声音，不应误报
    ok &= run_case(tpl_path, pad(other) + 0.2 * rng.normal(0, 0.05, len(pad(other))).astype(np.float32),
                   tr("只有无关声音（不该报）", "Unrelated sounds only"), expect_hit=False)

    # 5. 只有噪声，不应误报
    ok &= run_case(tpl_path, rng.normal(0, 0.05, SR * 3).astype(np.float32),
                   tr("只有白噪声（不该报）", "White noise only"), expect_hit=False)

    os.remove(tpl_path)
    print(tr("\n结论:", "\nResult:"),
          tr("全部通过 ✅", "All tests passed.") if ok else tr("有失败 ❌", "Some tests failed."))
    return 0 if ok else 1


if __name__ == "__main__":
    configure_console()
    sys.exit(main())
