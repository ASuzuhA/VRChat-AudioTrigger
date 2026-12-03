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

for i in range(3, 0, -1):
    print(f"{i} 秒后读取鼠标位置（别动）...", flush=True)
    time.sleep(1)
x, y = atlib.get_cursor()
print(f"\n当前鼠标坐标: x={x}, y={y}")
print('填进 config.json 的 action: {"mode": "fixed", "x": %d, "y": %d}' % (x, y))
