# 🎣 VRChat 自动钓鱼 · 声音触发器

**简体中文** · [English](README.en.md)

**给「ぽこぽこファーム ｜ PokoPoko Farm」做的钓鱼小助手**

听到"上钩"的音效 → 自动点一下收竿 → 自动抛竿 → 等下一轮

---

## ✨ 这是什么

一个跑在 Windows 后台的小工具，专门给 VRChat 世界 **ぽこぽこファーム（PokoPoko Farm）** 的钓鱼玩法用。

它做三件事：

| | |
|---|---|
| 👂 **听** | 用 Windows 的 WASAPI 回环采集声音，默认监听输出设备，也可以只听 VRChat 所在的进程及其子进程。无需麦克风 |
| 🧠 **认** | 把声音切成频谱，和你提供的目标音效做相似度比对，认出"鱼上钩了" |
| 🖱️ **操作** | 收竿后稍等片刻再抛竿。默认使用系统鼠标，也可试用本机 OSC 输入 |

不注入 DLL、不读游戏内存、不改游戏文件。OSC 模式只向本机发送右手使用指令。

---

## 🎯 为什么需要它

PokoPoko Farm 的钓鱼流程是：

```
对准池塘点击抛竿  →  等几秒到几十秒  →  浮漂一沉一沉的瞬间  →  点击收竿
```

问题在于：

- 上钩的时间是**随机的**，你得一直盯着浮漂
- 音效响了之后**手慢一点鱼就跑了**
- 想钓一晚上？光是重复点击就够累了

这个工具替你把"听"和"点"这两件事接过去，你只需要把鼠标放在游戏里，剩下的它来。

---

## 📦 下载

到 [Releases](../../releases) 下载最新版：

**`VRChat-AudioTrigger-v1.0.0.zip`** —— 18.6 MB，免安装，不用装 Python

解压到任意文件夹就行，exe、配置、模板音效都在里面。

---

## 🚀 使用

### 语言和启动脚本

程序在启动时读取当前用户的 **Windows 显示语言**。简体和繁体中文系统都显示简体中文，其他语言或无法识别时显示英文。更改显示语言后，重新启动程序即可。

每行的两个文件功能相同，文件名不影响提示语言。命令行参数和 `config.json` 的写法也不变。

| 中文入口 | 英文入口 | 用途 |
|---|---|---|
| `启动监听.bat` | `Start.bat` | 按配置开始监听和操作 |
| `测试模式.bat` | `Test.bat` | 只显示识别结果，不发送输入 |
| `诊断.bat` | `Diagnose.bat` | 检查音源、匹配和点击。加 `--test` 可跳过实际点击 |
| `以管理员运行.bat` | `RunAsAdmin.bat` | 以管理员身份启动同目录的 `AudioTrigger.exe` |

旧版发布包可能没有英文提示和这些入口。可以直接运行最新版源码，或按下方步骤重新打包。

### 三步开始

| 顺序 | 做什么 |
|---|---|
| 1️⃣ | 双击解压目录里的 **`以管理员运行.bat`**（弹 UAC 点"是"） |
| 2️⃣ | 进游戏，走到池塘边，**点击水面把鱼竿抛进水里** |
| 3️⃣ | 把鼠标停在游戏画面里，什么都不用管了 |

**从鱼咬钩那一刻起，全程不用动手**——收竿、以及下一次抛竿，都由程序自动完成，一轮接一轮。

> 💡 为什么建议抛竿之后再启动？
> 程序认的是"上钩音效"，提前开也没关系，只是那会儿它还没东西可听。
> 先抛竿、再打开，状态最干净。

### ⚠️ 鼠标模式的权限

这一条很容易踩坑，单独说明：

如果 **VRChat 是以管理员权限启动的**（Steam 用管理员运行时，游戏会继承这个权限），
那么普通权限的程序发出去的鼠标点击，会被 Windows **静默丢弃**——
日志显示"SendInput 成功"，但游戏里毫无反应。

所以：

- ✅ 用 **`以管理员运行.bat`** 启动（会弹 UAC）
- ✅ 或者右键 `AudioTrigger.exe` → **以管理员身份运行**
- ❌ 直接双击 exe 可能点了没反应

程序启动时会自动检测，发现权限不够会直接打印警告。
### 🎚️ 降低干扰：只开「音效」

**世界里的音频设置可以单独开关，建议只保留「音效」，把背景音乐、环境音等其他项全部关掉。**

这样程序听到的就只剩鱼上钩那一声，误触发的概率会明显下降，识别也更稳。

> 不方便全关的话，至少把 BGM 调小，效果也差不多。

### 🎧 只听 VRChat 或指定窗口

默认会听到同一输出设备上的所有应用。想一边放歌一边玩，可以开启**进程回环**，把独立播放器、浏览器等其他进程的声音排除在外。

需要 [Windows 内部版本 20348 或更高](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/)。请用本版源码（64 位 Python 3.11 或更高）或重新打包的程序，旧版 exe 不支持这些参数。

先打开游戏，在项目目录运行下面的命令。首次从源码运行可用 `.\测试模式.bat --process VRChat.exe` 自动安装依赖。测试模式只显示命中，不点击鼠标。

```powershell
python audiotrigger.py --test --process VRChat.exe
```

可以在游戏里触发一次目标音效，再只用其他播放器放同一段声音，检查是否只有游戏触发了命中。确认后去掉 `--test` 即可正式监听，也可用 `.\启动监听.bat --process VRChat.exe`。直接双击批处理会读取配置文件，不会记住上一次的命令行参数。

想指定其他窗口，先列出窗口标题和进程 ID（PID），再任选一种方式启动。

```powershell
python audiotrigger.py --list-windows
python audiotrigger.py --test --window "完整窗口标题"
python audiotrigger.py --test --pid 1234
```

窗口标题按完整名称匹配，忽略大小写。程序启动时绑定窗口所属进程及其子进程。同一进程树内的多个窗口、浏览器标签页，或游戏内的音乐、语音和音效仍会混在一起。

找不到目标、匹配到多个进程或目标进程退出时，程序会停止监听，不会自动切到设备采集。多个同名进程可用 `--pid` 指定，游戏重启后需重新启动监听并核对 PID。

要让双击启动也只听 VRChat，按下方 `capture` 配置保存进程名。临时切回默认输出设备可用 `--device auto`。

### 后台操作鱼竿（实验性 OSC 模式）

默认的鼠标模式要求 VRChat 保持前台，否则可能点到别的程序。`--process VRChat.exe` 只选择音源，单独使用时仍会点鼠标。

可加 `--osc` 改用 [VRChat 的 OSC 输入接口](https://docs.vrchat.com/docs/osc-as-input-controller)。它直接发送右手使用动作 `/input/UseRight`，不会移动鼠标、抢焦点或在失败后改用系统点击。官方文档仍标注该动作仅限 VR，桌面模式的实际支持取决于客户端和世界，请先做下面的对照测试。

1. 在 VRChat 动作菜单里[打开 OSC](https://docs.vrchat.com/docs/osc-overview)（OSC → Enabled）。拿好鱼竿、对准水面，关闭快捷菜单、主菜单和聊天输入框。[这些界面会影响世界接收输入](https://creators.vrchat.com/worlds/udon/input-events/#input-detection-in-vrchat-menus)。
2. 运行 `python audiotrigger.py --osc-once`，在 3 秒内切回游戏，观察能否抛竿。该命令只发一次按下和松开，随后退出，不采集音频或补抛。
3. 恢复相同的持竿状态，再运行一次相同命令。这次让终端保持前台，游戏保持可见，观察是否仍能抛竿。若只有前台有效，这台客户端当前无法用该方法后台操作。日志中的“已发送”仅表示数据已发出。
4. 两次都成功后，在游戏里手动抛竿，再运行以下命令，只监听 VRChat 并用 OSC 收竿、补抛。按 Ctrl+C 停止。

```powershell
python audiotrigger.py --process VRChat.exe --osc
```

想让双击启动也使用此组合，可给 `capture` 加上 `"process": "VRChat.exe"`，把 `action.mode` 改成 `"osc"`。OSC 模式无需为鼠标操作提升权限。只用 `--test` 做识别测试时不会发送任何输入。OSC 模式下诊断会跳过鼠标测试。

**超时补发**仅在 OSC 实时监听且开启自动抛竿时生效。每次自动抛竿指令发送完毕后开始计时。60 秒内匹配到上钩音效就取消本轮计时，否则只补发一次按下和松开，不会循环重试。首次手动抛竿、鼠标模式、`--test` 和 `--osc-once` 都不会启动计时。

程序收不到鱼竿状态回执，鱼咬钩慢时，补发可能把已经抛出的鱼竿收回。遇到这种情况，可在 `config.json` 的 `action.recast` 中把 `retry_timeout_ms` 调大到 `90000`（90 秒），或将 `retry_on_timeout` 改为 `false` 关闭补发。保存后重启程序生效。

### 确认它在工作

启动后会出现一个黑窗口，每秒刷新一行状态：

```
[监听中] 15:23:35  相似度 0.00/0.68  音量 -29 dB
```

| 看什么 | 正常表现 |
|---|---|
| **相似度** | 平时 0.0 ~ 0.3 之间晃，咬钩瞬间冲到 0.6 ~ 0.8 |
| **音量** | 平时 -20 ~ -40 dB；一直显示 **-120 dB** 说明没收到声音 |

鱼咬钩的那一下会变成：

```
[15:23:37] 命中 #1  diaoyu  相似度 0.803  音量 -29.6 dB
            -> 已点击（收杆）
            -> 2.0s 后补点抛竿
[15:23:38] 补点 1 次（抛竿）
```

看到这两行，说明"收竿 + 抛竿"整套动作已经完成。

### 节奏不合适？

如果收竿后补点太早（竿没抛出去），或者太慢（等半天才下一杆），改 `config.json`：

```json
"recast": {
  "enabled": true,
  "delay_ms": 2000,   ← 改这里，单位毫秒。抛不出去就加到 2500，太拖沓就减到 1500
  "count": 1
}
```

改完**重启程序**生效。也可以不改文件，命令行临时指定：

```bash
AudioTrigger.exe --recast-delay 1600
```

想先确认两下点击都发得出去、不用等鱼咬钩：

```bash
AudioTrigger.exe --simulate-hit
```

### 🤖 拟人化（默认开启）

机器有个很明显的特点：**每次都在同一时刻、用同样的力度点下去**。为了不那么"假"，
程序默认会做几件像人的事：

| 行为 | 默认 | 说明 |
|---|---|---|
| **反应时间** | 80 ~ 200 ms（对数正态） | 听到上钩声到点击的延迟，多数落在 100~150ms，少数拖到 200+ |
| **慢一拍** | 3% 概率 +300~600 ms | 偶尔愣一下 |
| **节奏随机游走** | ±60 ms/杆 | 抛竿间隔在 1.85~2.8 秒之间缓慢漂移 |
| **偶尔走神** | 3% 概率 +400~900 ms | 抛竿前多停一会儿，日志打印「这杆慢了」 |
| **长走神** | 0.5% 概率 +2~4 秒 | 真的分神了，只作用在抛竿上 |
| **按压时长** | `0`（关闭） | 开启后是 30~90 ms 的三角分布 |
| **额外抖动** | +0 ~ 350 ms | 在节奏基础上再往后加，只延后不提前 |

**实际从音效响起到点击**（含识别本身的约 250ms）：

| 分位 | 延迟 |
|---|---|
| 中位 | ~370 ms |
| P95 | ~460 ms |
| 极少数 | 900ms ~ 4s（走神） |

这个分布和"听到 → 确认 → 点击"的真人是吻合的。

`config.json` 里对应这一段：

```json
"humanize": {
  "enabled": true,
  "reaction_ms_min": 80,
  "reaction_ms_max": 200,
  "reaction_rare_chance": 0.03,
  "reaction_rare_ms_min": 300,
  "reaction_rare_ms_max": 600,
  "hold_ms_min": 0,
  "hold_ms_max": 0,
  "recast_jitter_ms": 350,
  "rhythm_drift_ms": 60,
  "rare_pause_chance": 0.03,
  "rare_pause_ms_min": 400,
  "rare_pause_ms_max": 900,
  "deep_pause_chance": 0.005,
  "deep_pause_ms_min": 2000,
  "deep_pause_ms_max": 4000
}
```

- `enabled: false` → 回到"立即点击、固定间隔"
- `reaction_ms_min/max: 0` → 收杆零延迟（早期版本的做法）
- `rhythm_drift_ms` 越大，连续几杆的节奏起伏越明显
- 所有 `*_chance` 设成 0 就关掉对应的随机

启动时会打印：

```
[拟人] 反应 80~200 ms（对数正态），慢一拍 3% +300~600 ms
[拟人] 补点额外 +0~350 ms，走神 3% / 长走神 0.5%
```

触发时：

```
[15:23:37] 已点击（收杆，反应 128 ms，SendInput 成功）
[人类行为] 这杆慢了 2.71s
```

> 关于"能不能再慢一点"：实测这个游戏容错窗口挺宽（900ms 也能收），
> 但常驻高延迟会让每一杆都显得迟钝，反而不自然。真人应该是**大部分快、偶尔慢**，
> 所以用对数正态 + 小概率停顿来还原，而不是把平均值拉高。

> 说明：这些改动消除的是"毫秒级精确重复"这个最明显的机器特征。
> 任何基于时间统计的检测，样本够多还是能看出规律——它降低的是违和感，不提供隐身。
### 没反应？

双击 **`诊断.bat`**，它会检查以下三项。源码版会把结果保存为 `诊断日志.txt`（中文）或 `diagnostics.txt`（英文）。打包版和主程序的 `--doctor` 只在窗口中显示结果。

1. 目标进程是否有声（设备模式下逐个检查回环设备）
2. 能不能匹配上模板（打印实时相似度）
3. 鼠标点击通道通不通

只想检查游戏音频时，运行 `python audiotrigger.py --doctor --test --process VRChat.exe`，会跳过鼠标点击。

---

## 🛠 从源码运行（进阶）

想改代码、或者不想用 exe：

| 步骤 | 做什么 |
|---|---|
| 1️⃣ | 建议安装 **64 位 Python 3.11 或更高**，仅使用设备回环也可用 Python 3.9、3.10。安装时勾选 `Add python.exe to PATH` |
| 2️⃣ | 下载本仓库（`Code` → `Download ZIP`）并解压 |
| 3️⃣ | 双击 **`启动监听.bat`** |

第一次运行会**自动安装依赖**（`numpy`、`pyaudiowpatch`，Python 3.11 及以上还会安装 `capture-system-or-process-audio`，需要联网），
装到本地的 `lib/` 文件夹，不会污染系统 Python。之后每次启动都是秒开。

也可以纯命令行：

```bash
pip install -r requirements.txt

python audiotrigger.py --list-devices     # 看看有哪些回环设备
python audiotrigger.py --test             # 校准：只显示命中，不点击
python audiotrigger.py                    # 正式运行
```

> 💡 为什么不把依赖直接塞进仓库？
> `pyaudiowpatch` 的二进制是**按 Python 版本编译**的（cp311 / cp312 ...），
> 塞一个固定版本进仓库，装在别的 Python 版本上会直接加载失败。
> 自动安装才会为你的 Python 装对应版本的 wheel。

---

## 📦 自己打包发布版（Releases 里的 zip 怎么来的）

Releases 里那个 `VRChat-AudioTrigger-vX.Y.Z.zip` 就是照下面这套流程做出来的，
你可以照着重打一份（比如改了代码想发自己的版本）。

### 1. 准备环境

```bash
pip install -r requirements.txt
pip install pyinstaller
```

> 建议用 **Python 3.11 64 位** —— 和官方包一致，兼容性最好。

### 2. 打成文件夹版（推荐 onedir）

一行搞定（cmd 和 PowerShell 都适用，别手抄折行）：

```
pyinstaller --noconfirm --clean --onedir --console --name AudioTrigger --paths . --paths lib --hidden-import pyaudiowpatch --hidden-import capture_system_or_process_audio --hidden-import numpy --hidden-import doctor --hidden-import atlib audiotrigger.py
```

> 如果你是从仓库根目录跑的，`--paths .` 和 `--paths lib` 里的 `lib` 是自动安装依赖时生成的目录；
> 没有的话删掉这个参数（依赖已经装在 Python 环境里了）。

产物在 `dist\AudioTrigger\`：

```
AudioTrigger\
├─ AudioTrigger.exe      ← 只有几 MB
└─ _internal\            ← 依赖全在里面（几十 MB）
```

> ⚠️ **不要用 `--onefile`**。它会把所有东西塞进一个 exe，双击后要先解压到临时目录，
> 首次启动可能要 10~30 秒，用户会以为"点了没反应"。onedir 是秒开的。

### 3. 组装发布包

在 `dist\AudioTrigger\` 里补上这几个文件：

| 从仓库复制 | 说明 |
|---|---|
| `config.json` | 参数配置 |
| `templates\diaoyu.wav` | 模板音效 |
| `LICENSE` | 许可证 |
| `_launch.bat` | 所有中英文启动脚本共用，附带任一入口时都要复制到 exe 同目录 |
| `启动监听.bat` / `测试模式.bat` / `诊断.bat` / `以管理员运行.bat` | 中文入口，可选 |
| `Start.bat` / `Test.bat` / `Diagnose.bat` / `RunAsAdmin.bat` | 英文入口，可选 |

语言模块 `i18n.py` 会随主程序一起打包，`_deps.bat` 仅从源码启动时需要。

然后整个文件夹压缩成 zip（**要带顶层文件夹**，别把文件散着压）：

```powershell
Compress-Archive -Path "dist\AudioTrigger" -DestinationPath "VRChat-AudioTrigger-vX.Y.Z.zip"
```

得到的大约 **19 MB**。

### 4. 发到 GitHub Releases

网页操作就行：

1. 仓库页右侧 → **Releases** → **Draft a new release**
2. Tag 填 `vX.Y.Z`（比如 `v1.2.0`）→ 创建 tag
3. 标题、说明随便写
4. 把刚才的 zip 拖进 **Attach binaries** 区域
5. **Publish release**

命令行也可以，但需要 token，网页更省事。

### 5. 常见坑

| 现象 | 原因 |
|---|---|
| 双击 exe 闪一下就没了 | 用了 `--onefile`，等十几秒就好；或者缺少 VC++ 运行库 |
| 报 `ModuleNotFoundError: atlib` | 忘了加 `--hidden-import atlib` |
| 报 `ModuleNotFoundError: doctor` | 忘了加 `--hidden-import doctor` |
| 点 `诊断.bat` 没反应 | `doctor.py` 没被打进去，同上 |
| 用户点了没反应 | 鼠标模式检查权限和前台窗口，OSC 模式先做单次对照测试 |
| 杀软报毒 | PyInstaller 打包的通病，属于误报，可以用源码运行 |

---
## ⚙️ 配置详解

配置文件是根目录的 **`config.json`**，用记事本就能改，改完**要重启程序**才生效。

### `capture` — 采集部分

要固定监听 VRChat，在 `config.json` 的 `capture` 对象里加一行 `"process": "VRChat.exe",`，放在 `"block_ms"` 前面。下面只展示这一部分，请保留其他配置。

```json
{
  "capture": {
    "device": "auto",
    "process": "VRChat.exe",
    "block_ms": 20
  }
}
```

进程模式下 `process`、`window`、`pid` 只填一项，`device` 会被忽略。删除进程选择项即可恢复设备模式。命令行可用 `--process`、`--window`、`--pid` 或 `--device` 之一临时覆盖配置。录制模板时，`record_template.py` 也支持这四个参数。

| 参数 | 默认 | 说明 |
|---|---|---|
| `process` | 未设置 | 程序名，例如 `"VRChat.exe"`。适合长期使用 |
| `window` | 未设置 | 完整窗口标题，忽略大小写。用 `--list-windows` 查看 |
| `pid` | 未设置 | 进程 ID，例如 `1234`。应用重启后可能变化 |
| `device` | `"auto"` | 采集哪个输出设备的回环。`auto` = 系统默认设备。如果你的游戏走的是耳机/独立声卡，填设备名的一部分即可（用 `--list-devices` 查） |
| `block_ms` | `20` | 每次读取的音频块长度（毫秒）。越小延迟越低、CPU 越高，一般不用动 |

### `detect` — 识别部分

| 参数 | 默认 | 说明 |
|---|---|---|
| `threshold` | `0.68` | **最常调的参数**。相似度阈值：命中需要超过这个值。误报多就调高（0.72~0.75），漏报就调低（0.60~0.65） |
| `min_rms_db` | `-60` | 音量门限。低于这个分贝直接忽略，防止底噪误触发 |
| `refractory_ms` | `2500` | 两次命中的最小间隔（毫秒）。防止同一个音效被连点 |
| `min_streak` | `2` | 需要连续几帧超过阈值才算命中。调成 3 更稳、但会慢 5~10ms |

### `action` — 点击部分

| 参数 | 默认 | 说明 |
|---|---|---|
| `button` | `"left"` | 点哪个键：`left` / `right` / `middle` |
| `count` | `1` | 命中后点几下（收竿那一下） |
| `interval_ms` | `60` | 多次点击之间的间隔 |
| `mode` | `"current"` | `current` 在当前光标处点击，`osc` 通过本机 OSC 发送右手使用动作 |
| `osc_port` | `9000` | VRChat 的 OSC 接收端口，默认发往 `127.0.0.1:9000` |
| `x` / `y` | `0` | 仅当 `mode` 为 `fixed` 时生效，点固定屏幕坐标 |
| `focus_window` | `""` | 可选，点击前先把标题包含这个字符串的窗口切到前台 |

> OSC 模式忽略鼠标键、坐标和 `focus_window`，每次按下约 150 ms 后松开。鼠标模式建议使用 `current`。
> VRChat 会锁定鼠标，光标一移动就等于转动视角。`fixed` 模式会先把光标移过去，
> 镜头直接被甩飞，鱼就跑了。

#### `recast` — 收竿后自动抛竿

| 参数 | 默认 | 说明 |
|---|---|---|
| `enabled` | `true` | 是否启用自动补点 |
| `delay_ms` | `2000` | **收竿后隔多少毫秒补点抛竿**。抛不出去就加 300，太拖沓就减 300 |
| `count` | `1` | 补点几次 |
| `retry_on_timeout` | `true` | 是否在 OSC 自动抛竿超时后补发一次。旧配置缺少此项时保持关闭 |
| `retry_timeout_ms` | `60000` | 自动抛竿指令发送完毕后等待上钩音效的时间（毫秒） |

### `humanize` — 拟人化

| 参数 | 默认 | 说明 |
|---|---|---|
| `enabled` | `true` | 总开关 |
| `reaction_ms_min` / `reaction_ms_max` | `80` / `200` | 收杆反应时间区间，对数正态采样；设 0/0 即零延迟 |
| `reaction_rare_chance` | `0.03` | "慢一拍"概率 |
| `reaction_rare_ms_min` / `max` | `300` / `600` | 慢一拍额外加的毫秒数 |
| `hold_ms_min` / `hold_ms_max` | `0` / `0` | 按下到抬起的时长，0 = 不模拟；开启后走三角分布 |
| `recast_jitter_ms` | `350` | 在节奏基础上再往后加 0~350ms |
| `rhythm_drift_ms` | `60` | 节奏随机游走的每杆浮动量 |
| `rare_pause_chance` | `0.03` | 抛竿时"走神"概率 |
| `rare_pause_ms_min` / `max` | `400` / `900` | 走神额外停顿 |
| `deep_pause_chance` | `0.005` | "长走神"概率（默认 0.5%） |
| `deep_pause_ms_min` / `max` | `2000` / `4000` | 长走神额外停顿 |
### `templates` — 模板列表

```json
"templates": [
  { "path": "templates/diaoyu.wav", "threshold": null }
]
```

> 内置的就是 `templates/diaoyu.wav`，默认配置直接指向它。
> 想加第二个音效（比如"鱼跑了"），再追加一项即可，程序会同时监听。

| 参数 | 说明 |
|---|---|
| `path` | 模板 wav 的路径，相对本文件夹 |
| `threshold` | 给这个模板单独设阈值；`null` = 用全局的 `detect.threshold` |

可以配多个模板（比如"上钩"和"鱼跑了"两种音效），程序会同时监听。

---

## 🔬 它是怎么工作的

```
┌──────────────────────────────────────────────────────────┐
│  游戏 / 播放器  正在播放的声音                              │
└────────────────────────┬─────────────────────────────────┘
                         │
                 WASAPI 回环（设备或进程）
                         │  ← 不需要麦克风
                         ▼
┌──────────────────────────────────────────────────────────┐
│  每 20ms 读一块 → 每 5ms 切一帧                            │
│  汉宁窗 → FFT → 96 个梅尔频带 → 取对数                     │
└────────────────────────┬─────────────────────────────────┘
                         │
                与模板的频谱块做余弦相似度
                         │  （对音量大小不敏感）
                         ▼
┌──────────────────────────────────────────────────────────┐
│  连续 2 帧 > 0.68  →  判定"就是它"                         │
└────────────────────────┬─────────────────────────────────┘
                         │
              SendInput 或 OSC 收竿
                         │
                等待 delay_ms（默认 2.0s）
                         │
              SendInput 或 OSC 抛竿  →  回到开头
```

几个设计上的取舍：

- **对数梅尔 + 余弦相似度**：对整体音量不敏感。哪怕游戏声音被距离衰减、被人声盖住一部分，频谱形状还在，照样能认出来
- **不用波形直接比对**：波形会受采样率、重采样、相位影响，频谱稳得多
- **1.2 秒模板 + 0.35 秒延迟**：音效本身 0.3 秒，必须等它放完大半才能确认；想更快只能缩短模板，但误报会上升

---

## 🎧 关于那段"上钩"音效

这是用于识别的那段样本（`diaoyu.mp3`，**0.306 秒**）的波形与频谱：

![波形与频谱](assets/diaoyu_waveform.png)

从图里能读出几个关键特征，正好解释了为什么它很好认：

| 特征 | 说明 |
|---|---|
| **两段爆发** | 0.00~0.18s 一段、0.22~0.31s 一段，中间夹着约 **70ms 的数字静音** |
| **带下滑音** | 基频在 800~1800 Hz 区间，音高有明显下坠，频谱上是一道向下弯的亮线 |
| **低频更强** | 频谱图底部（<2 kHz）最亮，高频能量快速衰减 |
| **干净** | 中间那段是纯静音（-120 dB），不是环境噪声 |

这三个特点（结构固定、有静音间隔、频谱干净）让它成为**教科书级的模板匹配对象**：
0.306 秒的长度、0.35 秒的响应时间，在钓鱼玩法里完全够用。

> 这段样本已经内置在仓库和 Release 包里（`templates/diaoyu.wav`，48kHz 单声道），
> 开箱即用。音效版权归 PokoPoko Farm 世界作者，这里仅作学习交流用途。

---

## ❓ 常见问题
<details>
<summary><b>日志说点击成功了，游戏里却没反应</b></summary>

99% 是**权限问题**：VRChat 以管理员身份运行，而程序是普通权限。
Windows 会丢弃这种跨权限的模拟点击，但 `SendInput` 仍然返回成功。

解决：用 `以管理员运行.bat` 启动，或右键 exe → 以管理员身份运行。
</details>
<details>
<summary><b>为什么点不动 / 没反应？</b></summary>

先跑 `诊断.bat` 查看以下三项结果。源码版还会保存 `诊断日志.txt` 或 `diagnostics.txt`。

1. 目标进程是否有声（设备模式下逐个检查回环设备）
2. 能不能匹配上模板（打印实时相似度）
3. 鼠标点击通道通不通
</details>

<details>
<summary><b>状态行里音量一直是 -120 dB</b></summary>

- **进程模式**先确认游戏正在出声，用 `--list-windows` 核对 PID。启动器和实际播放声音的游戏可能属于不同进程。
- **设备模式**检查游戏是否输出到了其他设备（比如耳机）。用 `--list-devices` 查一下，把 `capture.device` 改成对应设备名的一部分。
</details>

<details>
<summary><b>总是误报，没钓鱼也点</b></summary>

1. 把 `detect.threshold` 调到 0.72~0.75
2. 把 `min_streak` 调到 3
3. 把 `refractory_ms` 加大

如果还不行，说明模板太"大众"了（比如是一段很普通的"叮"声），换一段更有辨识度的。
</details>

<details>
<summary><b>每次都要重新装依赖吗？</b></summary>

不用。依赖装在 `lib/` 文件夹里，只在第一次运行时安装。
</details>

<details>
<summary><b>会不会被反作弊判定成外挂？</b></summary>

无法保证账号安全。即使使用官方 OSC 输入接口，自动化操作也可能违反 [VRChat 服务条款](https://hello.vrchat.com/legal)或世界规则，请先确认允许的使用方式。
</details>

<details>
<summary><b>杀毒软件报毒</b></summary>

如果你用的是 Releases 里的打包版 exe，它由 PyInstaller 生成，会自解压 + 调用模拟输入 API，
容易被误报。**这是误报**。用源码跑（方式一/二）就不会有这个问题，也可以自己打包。
</details>

---

## 🙏 致谢

这个项目站在这些肩膀上：

- **[capture-system-or-process-audio](https://pypi.org/project/capture-system-or-process-audio/)** — 通过 WASAPI 监听指定进程及其子进程
- **[PortAudio](https://www.portaudio.com/)** 和 **[PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch)** — 提供设备回环采集
- **[NumPy](https://numpy.org/)** — 频谱计算和模板匹配全靠它
- **[PyInstaller](https://pyinstaller.org/)** — 免安装 exe 的打包
- **[Librosa](https://librosa.org/)** — 梅尔滤波器组的实现参考了它的思路（虽然这里是手写的）
- **[ぽこぽこファーム ｜ PokoPoko Farm](https://vrchat.com/home/world/wrld_ebe64485-d8f5-48fd-a21e-6f1df3c064bf/info)** — 这个钓鱼玩法的舞台，感谢世界作者做出这么治愈的地方

---

## 📄 开源协议
[MIT](LICENSE) © 2026

仅供学习与个人娱乐使用，请遵守 VRChat 服务条款。
