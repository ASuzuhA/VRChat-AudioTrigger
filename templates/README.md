# 模板音频

**简体中文** · [English](README.en.md) · [返回主说明](../README.md)

这里已经内置了目标音效：**`diaoyu.wav`**（48 kHz 单声道，0.306 秒），
`config.json` 默认就指向它，开箱即用。

它的波形和频谱分析见主 README 的 [「关于那段上钩音效」](../README.md#-关于那段上钩音效) 一节。

---

## 想换一个音效

比如换了世界、换了玩法，或者想识别别的声音：

```bash
python record_template.py --seconds 12 --out templates/target.wav
```

运行后回到游戏里触发一次那个音效，程序会自动裁掉首尾静音。

然后把 `config.json` 里的路径改过去：

```json
"templates": [ { "path": "templates/target.wav", "threshold": null } ]
```

### 录制小技巧

- 让音效尽量**单独响**，中间不要混进人声或背景音乐
- **0.2 ~ 2 秒**最合适，太长的模板会让触发变慢
- 录完可以 `python selftest.py` 跑离线自检，确认匹配算法正常

---

## 版权说明

`diaoyu.wav` 是从 PokoPoko Farm 世界里提取的音效，版权归原世界作者，
这里放进来只为让工具开箱即用、方便学习交流。如果你要二次分发，请自行确认授权。
