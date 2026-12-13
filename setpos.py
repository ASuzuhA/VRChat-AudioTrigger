#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
setpos.py —— 3 秒后读取当前鼠标坐标，方便填进 config.json

用法：运行后把鼠标移到 VRChat 里要点的位置，别动，3 秒后打印坐标。
"""
import sys
import time

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import atlib
from i18n import configure_console, tr

configure_console()
for i in range(3, 0, -1):
    print(tr(f"{i} 秒后读取鼠标位置（别动）...",
             f"Keep the mouse still. Reading pointer position in {i}s..."), flush=True)
    time.sleep(1)
x, y = atlib.get_cursor()
print(f"\n{tr('当前鼠标坐标', 'Pointer position')}: x={x}, y={y}")
print(tr("填进 config.json 的 action:", "Use these values for action in config.json:"),
      '{"mode": "fixed", "x": %d, "y": %d}' % (x, y))
