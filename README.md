# VRChat 钓鱼 · 声音触发器

监听电脑正在播放的声音，听到 `diaoyu.mp3` 那个"上钩"音效，就自动点一下鼠标左键。

不用麦克风、不录人声，只抓系统播放的声音；不改游戏文件、不注入 DLL。

---

## 一、它怎么工作

```
VRChat 播放声音
   ↓
WASAPI Loopback（系统回环，抓"正在放的声音"）
   ↓  每 5ms 一帧
对数梅尔频谱（96 个频带）
   ↓
和模板 diaoyu.wav 算余弦相似度（对音量大小不敏感）
   ↓  连续 2 帧 > 阈值 0.68
SendInput 点一下鼠标
```

- **音效本身 0.306 秒**（两下"叮"，中间有 70ms 静音）——这就是模板
- 端到端延迟约 **0.3~0.4 秒**（要等音效放完大半才能确认是它）
- 对音量不敏感：声音被距离衰减、被别人的语音盖住一部分，仍然能认出来

---

## 二、直接用（三步）

1. 双击 **`测试模式.bat`**
2. 去 VRChat 钓鱼，鱼上钩时看黑窗口有没有打印：

   ```
   [14:32:07] 命中 #1  diaoyu  相似度 0.812  音量 -19.8 dB
   ```

3. 确认每次上钩都有命中、平时不乱报，就双击 **`启动监听.bat`**，
   把鼠标停在 VRChat 里"要点的位置"，别动它。

> 点的是**鼠标当前所在位置**。所以别把鼠标悬在黑窗口上，也别让别的窗口挡在游戏前面。

---

## 三、怎么调

全部在 `config.json`：

| 字段 | 默认 | 说明 |
|---|---|---|
| `detect.threshold` | 0.68 | 相似度阈值。误报就调高（0.72），漏报就调低（0.62） |
| `detect.refractory_ms` | 2000 | 两次命中最小间隔，防止一下音效连点 |
| `detect.min_rms_db` | -60 | 低于这个音量直接忽略（防底噪） |
| `action.mode` | `current` | `current`=点鼠标当前位置；`fixed`=点固定坐标 |
| `action.count` | 1 | 命中后点几下 |
| `action.interval_ms` | 60 | 连点间隔 |
| `capture.device` | `auto` | 采集哪个输出设备的回环 |

### 点固定坐标

先跑 `setpos.py`（3 秒后打印当前鼠标坐标），然后把坐标填进去：

```json
"action": { "mode": "fixed", "x": 960, "y": 540, "button": "left", "count": 1 }
```

### VRChat 用了别的输出设备（比如耳机、虚拟声卡）

```
python audiotrigger.py --list-devices
```

找到你实际在用的那个设备，复制它对应的 `[Loopback]` 那条的**名字**：

```json
"capture": { "device": "耳机名字的一部分" }
```

### 觉得模板不够准（VRChat 里混响/音量跟样本差太多）

在 VRChat 里现场录一段：

```
python record_template.py --seconds 12 --out templates/live.wav
```

开始录音后去触发一次上钩音效，程序会自动裁掉静音。然后把 `config.json` 里
`templates[0].path` 改成 `templates/live.wav`。

---

## 四、VRChat 特别注意：鼠标是被锁定的

VRChat 桌面模式下鼠标被游戏捕获，**光标位置不重要，鼠标的"移动"会直接转镜头**。所以：

- ✅ 必须用 `action.mode = "current"`（默认值）：只按一下，不移动光标 → 镜头不动
- ❌ 不要用 `"fixed"`：它要先 `SetCursorPos` 移过去，镜头会被甩走，鱼就跑了
- 触发前把准星（屏幕中心）对准水面，程序点击就相当于"在水面点一下"
- 实测：这套 SendInput 点击在 VRChat 里能正常生效（点了会弹出"还没上钩/收竿"之类的反馈），
  EAC 没有拦

---

## 五、关于 EAC 反作弊（重要）

VRChat 带 Easy Anti-Cheat。这套方案发的是 **Windows 系统级 SendInput**，不是注入、
不是改内存，很多人的 AHK 宏在 VRChat 里都能用，所以**大概率能用**。但 EAC 有可能拦截：

- 软件层被拦就没有干净的办法，只能上**硬件**：Arduino Leonardo / Pro Micro 模拟真实
  USB 鼠标（HID），或 KMBox 之类的盒子。系统完全分辨不出来。
- 先按上面"测试模式"确认识别没问题，再开自动点击，看游戏里是否真的点下去了。

另外提醒：自动化操作可能违反 VRChat 的服务条款（尤其公共房间），自己房间玩风险自负。

---

## 六、文件说明

| 文件 | 作用 |
|---|---|
| `audiotrigger.py` | 主程序：采集 → 匹配 → 点击 |
| `record_template.py` | 录制/裁剪模板音效 |
| `setpos.py` | 取当前鼠标坐标 |
| `selftest.py` | 离线算法自测（不需要声卡，验证匹配是否正常） |
| `config.json` | 全部配置 |
| `templates/diaoyu.wav` | 从你桌面 diaoyu.mp3 转好的模板 |
| `lib/` | 依赖（pyaudiowpatch），已经装好 |
| `启动监听.bat` / `测试模式.bat` | 双击即用 |

---

## 七、常见问题

**Q: 控制台出现 "采集停顿了 x 秒，正在重开设备"**
设备休眠或远程桌面断线会这样，程序会自动重开，不影响使用；正常台式机/笔记本很少出现。

**Q: 测试模式完全没反应**
1. `python audiotrigger.py --list-devices` 看有没有 `[Loopback]` 设备
2. 确认 VRChat 的声音确实从这台电脑的默认输出设备出来
3. 用 `python record_template.py --seconds 10` 录一段，看峰值是不是接近 0（是的话设备选错了）

**Q: 老是误报**
提高 `threshold` 到 0.72~0.75；或把 `refractory_ms` 加大；`min_streak` 改成 3。

**Q: 命中太晚**
这个音效只有 0.3 秒，已经是"听清就点"的极限了。如果钓鱼机制要求更快，可以只取音效
前半段（0~0.15s）做模板：`record_template.py --trim` 配合裁剪，但误报率会上升。
