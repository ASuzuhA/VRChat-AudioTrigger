#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audiotrigger.py —— 听到固定音频就点一下鼠标

用法：
  python audiotrigger.py                      # 按 config.json 正常工作
  python audiotrigger.py --test               # 只打印命中，不点击（校准阈值用）
  python audiotrigger.py --test --process VRChat.exe  # 只听游戏进程
  python audiotrigger.py --osc-once           # 等 3 秒，仅发送一次 OSC 右手使用
  python audiotrigger.py --process VRChat.exe --osc   # 只听游戏，用 OSC 操作鱼竿
  python audiotrigger.py --list-windows       # 查看窗口标题和 PID
  python audiotrigger.py --list-devices       # 列出所有音频设备
  python audiotrigger.py --device 远程音频    # 临时指定设备（名字包含即可）
  python audiotrigger.py --threshold 0.7      # 临时改阈值
  python audiotrigger.py --once               # 命中一次就退出（测试用）

离线自测（不需要声卡）：python selftest.py
"""
from __future__ import annotations

import math
import os
import queue
import random
import sys
import threading
import time

if getattr(sys, "frozen", False):          # 打包成 exe 后
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import atlib
from atlib import Clicker, MelFrontend, StreamMatcher, StreamingMel, Template
from capture import ProcessLoopbackSource, add_source_arguments, load_config, make_source
from i18n import ArgumentParser, configure_console, tr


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
            print(tr(f"[跳过] 模板不存在: {p}", f"[Skipped] Template not found: {p}"))
            continue
        name = t.get("name") or os.path.splitext(os.path.basename(p))[0]
        th = float(t["threshold"]) if t.get("threshold") is not None else threshold
        tpl = Template(name, p, fe)
        matchers.append(StreamMatcher(tpl, th, gate_db, refractory, min_streak))
        print(tr(f"[模板] {name}: {tpl.dur:.2f}s / {tpl.frames} 帧, 阈值 {th:.2f}",
                 f"[Template] {name}: {tpl.dur:.2f}s / {tpl.frames} frames, threshold {th:.2f}"))
    return fe, matchers


def main(argv=None):
    ap = ArgumentParser(description=tr("识别指定音效，触发鼠标点击或 OSC 动作",
                                       "Detect a sound cue and trigger a mouse click or OSC action."))
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"),
                    help=tr("配置文件路径", "Path to the configuration file"))
    add_source_arguments(ap)
    ap.add_argument("--threshold", type=float, help=tr("覆盖全局相似度阈值", "Override the global match threshold"))
    ap.add_argument("--test", action="store_true", help=tr("只显示命中，不发送输入", "Report hits without sending input"))
    ap.add_argument("--osc", action="store_true",
                    help=tr("用本机 VRChat OSC 操作鱼竿，不操作鼠标", "Control the rod via local VRChat OSC"))
    ap.add_argument("--osc-once", action="store_true",
                    help=tr("3 秒后发一次 OSC 使用动作并退出，不监听或补抛",
                            "Send one OSC Use action after 3 seconds and exit without listening or recasting"))
    ap.add_argument("--once", action="store_true", help=tr("命中一次后退出（需关闭补抛）",
                                                           "Exit after one hit when recasting is off"))
    ap.add_argument("--list-devices", action="store_true", help=tr("列出音频设备", "List audio devices"))
    ap.add_argument("--list-windows", action="store_true",
                    help=tr("列出可见窗口的标题和 PID", "List visible window titles and process IDs"))
    ap.add_argument("--list-templates", action="store_true", help=tr("检查模板文件", "Check template files"))
    ap.add_argument("--doctor", action="store_true",
                    help=tr("一键诊断（设备/匹配/点击）", "Check audio, matching and clicks"))
    ap.add_argument("--simulate-hit", action="store_true",
                    help=tr("立即模拟一次命中，验证收竿和补抛", "Simulate a hit to check reeling and recasting"))
    ap.add_argument("--recast-delay", type=float, default=None,
                    help=tr("收竿后等待多少毫秒再抛竿", "Delay in milliseconds before recasting"))
    ap.add_argument("--reaction", type=float, default=None,
                    help=tr("收竿前等待毫秒数（0 表示立即执行）", "Reaction time in milliseconds (0 for immediate)"))
    ap.add_argument("--recast-count", type=int, default=None,
                    help=tr("补抛次数", "Number of recast actions"))
    args = ap.parse_args(argv)
    if args.osc_once and (args.test or args.doctor or args.simulate_hit):
        ap.error(tr("--osc-once 是独立动作，不能与 --test、--doctor 或 --simulate-hit 合用",
                    "Use --osc-once separately from --test, --doctor and --simulate-hit."))

    if args.list_windows:
        print(tr("     PID  窗口标题", "     PID  Window title"))
        for _, pid, title in atlib.list_windows():
            print(f"{pid:8}  {title}")
        return 0

    if args.list_devices:
        print(f"{'idx':>4}  {'loop':<5}{'in':>3}{'out':>4}{'rate':>7}  {tr('名字', 'Name')}")
        for d in atlib.list_devices():
            print(f"{d['index']:>4}  {('YES' if d['loopback'] else '-'):<5}"
                  f"{d['in']:>3}{d['out']:>4}{d['rate']:>7}  {d['name']}")
        return 0

    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as e:
        print(tr(f"[错误] 无法读取配置文件 {args.config}: {e}", f"[Error] Cannot read {args.config}: {e}"))
        return 2

    if args.list_templates:
        for t in cfg.get("templates", []):
            p = t["path"] if isinstance(t, dict) else str(t)
            p = p if os.path.isabs(p) else os.path.join(HERE, p)
            print(("OK   " if os.path.isfile(p) else tr("缺失 ", "Missing  ")) + p)
        return 0

    act_cfg = cfg.get("action", {})
    try:
        use_osc = args.osc or args.osc_once or atlib.action_mode(act_cfg) == "osc"
        osc = atlib.OscUseRight(act_cfg) if use_osc else None
        if args.osc_once:
            if not atlib.find_pids_by_name("VRChat.exe"):
                print(tr("[错误] 未找到 VRChat.exe，请先启动游戏并启用 OSC。",
                         "[Error] VRChat.exe was not found. Start the game and enable OSC first."))
                return 2
            print(tr("[OSC] 3 秒后使用一次右手物品。请关闭游戏菜单，可按 Alt+Tab 切换窗口。",
                     "[OSC] Using the right-hand item in 3 seconds. Close game menus. "
                     "You can switch windows with Alt+Tab."), flush=True)
            time.sleep(3)
            osc.do(count=1)
            print(tr(f"[OSC] 已向 127.0.0.1:{osc.address[1]} 发送按下和松开。请在游戏中确认鱼竿动作。",
                     f"[OSC] Sent press and release to 127.0.0.1:{osc.address[1]}. Check the rod in VRChat."))
            return 0
    except (OSError, ValueError) as e:
        print(tr(f"[错误] 无法执行动作: {e}", f"[Error] Cannot perform action: {e}"))
        return 2

    try:
        src = make_source(cfg.get("capture", {}), args)
        if args.doctor:
            import doctor
            return doctor.diagnose(src, test=args.test or use_osc)
        src.open()
    except (OSError, ValueError, RuntimeError, ImportError) as e:
        print(tr(f"[错误] 无法采集音频: {e}", f"[Error] Cannot capture audio: {e}"))
        return 2
    try:
        print(f"[{tr('采集', 'Capture')}] {src.name} | {src.rate} Hz | {src.channels} ch | "
              f"{tr('块', 'Block')} {src.block_ms} ms")
        return listen(src, cfg, args, osc)
    finally:
        if osc is not None:
            osc.close()
        src.close()


def _osc_retry_timeout(recast):
    enabled = recast.get("retry_on_timeout", False)
    if not isinstance(enabled, bool):
        raise ValueError(tr("action.recast.retry_on_timeout 应为 true 或 false",
                            "action.recast.retry_on_timeout must be true or false."))
    if not enabled:
        return None
    ms = recast.get("retry_timeout_ms", 60000)
    if type(ms) not in (int, float) or not 0 < ms <= sys.float_info.max:
        raise ValueError(tr("action.recast.retry_timeout_ms 应为正数（毫秒）",
                            "action.recast.retry_timeout_ms must be a positive number of milliseconds."))
    return ms / 1000.0


def listen(src, cfg, args, osc=None):
    process_mode = isinstance(src, ProcessLoopbackSource)
    det_cfg = cfg.get("detect", {})
    act_cfg = cfg.get("action", {})
    tpl_cfgs = cfg.get("templates", [])
    threshold = args.threshold if args.threshold is not None else float(det_cfg.get("threshold", 0.72))
    gate_db = float(det_cfg.get("min_rms_db", -55.0))
    refractory = float(det_cfg.get("refractory_ms", 1500)) / 1000.0
    min_streak = int(det_cfg.get("min_streak", 2))
    cooldown_hit = float(det_cfg.get("after_hit_ms", 0)) / 1000.0

    fe, matchers = build_matchers(src, tpl_cfgs, threshold, gate_db, refractory, min_streak)
    if not matchers:
        print(tr("没有可用的模板，程序无法工作。", "No usable templates found."))
        print(tr("  1) 运行以下命令，录制时触发一次目标音效。", "  1) Run this command and play the cue once."))
        print("     python record_template.py --seconds 12 --out templates/target.wav")
        print(tr("  2) 打开 config.json，把 templates[0].path 改成 templates/target.wav",
                 "  2) In config.json, set templates[0].path to templates/target.wav."))
        print(tr("  3) 重新运行本程序", "  3) Restart AudioTrigger."))
        return 2

    stream = StreamingMel(fe)
    clicker = None if args.test else (osc or Clicker(act_cfg))
    stopped = threading.Event()

    # A timer can log a short message while the longer live status is on screen.
    interactive = sys.stdout.isatty()

    def report(message):
        clear_status = "\r" + " " * 78 + "\r" if interactive else ""
        print(clear_status + message, flush=True)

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

    try:
        retry_wait = _osc_retry_timeout(recast_cfg) if osc is not None and recast_on else None
    except ValueError as e:
        print(tr(f"[错误] {e}", f"[Error] {e}"))
        return 2
    # 定时器只报告抛竿完成的轮次和时间，只有监听线程能决定是否补发。
    completed_casts = queue.SimpleQueue()
    retry_at = None
    hits = 0

    # 拟人化：随机反应时间、随机按压时长、补点延迟抖动
    hum_cfg = cfg.get("humanize") or {}
    hum_on = bool(hum_cfg.get("enabled", True)) and clicker is not None
    rx_min = max(0.0, float(hum_cfg.get("reaction_ms_min", 0)) / 1000.0)
    rx_max = max(rx_min, float(hum_cfg.get("reaction_ms_max", 0)) / 1000.0)
    hold_min = max(1.0, float(hum_cfg.get("hold_ms_min", 30)))
    hold_max = max(hold_min, float(hum_cfg.get("hold_ms_max", 90)))
    recast_jitter = max(0.0, float(hum_cfg.get("recast_jitter_ms", 350)) / 1000.0)
    rhythm_drift = max(0.0, float(hum_cfg.get("rhythm_drift_ms", 60)) / 1000.0)
    rare_chance = min(1.0, max(0.0, float(hum_cfg.get("rare_pause_chance", 0.03))))
    rare_min = max(0.0, float(hum_cfg.get("rare_pause_ms_min", 400)) / 1000.0)
    rare_max = max(rare_min, float(hum_cfg.get("rare_pause_ms_max", 900)) / 1000.0)
    # 收杆侧：小概率"慢一拍"、极小概率"长走神"
    react_rare_chance = min(1.0, max(0.0, float(hum_cfg.get("reaction_rare_chance", 0.03))))
    react_rare_min = max(0.0, float(hum_cfg.get("reaction_rare_ms_min", 300)) / 1000.0)
    react_rare_max = max(react_rare_min, float(hum_cfg.get("reaction_rare_ms_max", 600)) / 1000.0)
    # 抛竿侧：极小概率长走神
    deep_chance = min(1.0, max(0.0, float(hum_cfg.get("deep_pause_chance", 0.005))))
    deep_min = max(0.0, float(hum_cfg.get("deep_pause_ms_min", 2000)) / 1000.0)
    deep_max = max(deep_min, float(hum_cfg.get("deep_pause_ms_max", 4000)) / 1000.0)

    def sample_reaction():
        """人类反应时间：对数正态（多数偏快，少数拖长）+ 小概率慢一拍"""
        if rx_max <= 0:
            return 0.0
        lo = rx_min if rx_min > 0 else 0.05
        med = max(0.05, (lo + rx_max) * 0.5 * 0.85)
        v = random.lognormvariate(math.log(med), 0.32)
        v = min(max(v, lo), rx_max * 1.8)
        if react_rare_chance > 0 and random.random() < react_rare_chance:
            v += random.uniform(react_rare_min, react_rare_max)
        return v

    rhythm = [recast_delay]          # 当前节奏（随机游走）
    if args.reaction is not None:    # 命令行覆盖反应时间
        rx_min = rx_max = max(0.0, float(args.reaction) / 1000.0)

    def press(count=None):
        if osc is not None:
            return osc.do(count=count)
        if hum_on and hold_max > 0:
            # 三角分布：多数落在中间，偶尔偏长，比均匀分布更像手
            mid = hold_min + (hold_max - hold_min) * 0.4
            return clicker.do(count=count, hold_ms=random.triangular(hold_min, hold_max, mid))
        return clicker.do(count=count)

    def schedule_recast(round_id):
        delay = recast_delay
        if hum_on:
            # 节奏随机游走：连续几杆会整体偏快或偏慢，像人的状态起伏
            if rhythm_drift > 0:
                rhythm[0] = min(2.8, max(1.85, rhythm[0] + random.gauss(0.0, rhythm_drift)))
            delay = rhythm[0] + random.uniform(0.0, recast_jitter)
            # 偶发走神：小概率多停一会儿
            if rare_chance > 0 and random.random() < rare_chance:
                delay += random.uniform(rare_min, rare_max)
                report(tr(f"[人类行为] 这杆慢了 {delay:.2f}s",
                          f"[Timing] Delayed recast in {delay:.2f}s"))
            # 极小概率长走神
            elif deep_chance > 0 and random.random() < deep_chance:
                delay += random.uniform(deep_min, deep_max)
                report(tr(f"[人类行为] 走神了，这杆 {delay:.2f}s",
                          f"[Timing] Long pause before recast: {delay:.2f}s"))

        def fire():
            if stopped.is_set() or (retry_wait is not None and round_id != hits):
                return
            try:
                if not press(count=recast_count):
                    return
                if retry_wait is not None:
                    completed_casts.put((round_id, time.monotonic()))
                label = tr("已发送 OSC", "OSC sent") if osc else tr("补点", "Mouse click")
                action = tr(f"{label} {recast_count} 次（抛竿，{delay:.2f}s）",
                            f"Recast after {delay:.2f}s ({label} x{recast_count})")
                report(f"[{time.strftime('%H:%M:%S')}] {action}")
            except Exception as e:  # noqa: BLE001
                report(tr(f"[错误] 补点失败: {e}", f"[Error] Recast failed: {e}"))
        t = threading.Timer(delay, fire)
        t.daemon = True
        t.start()

    def click_after_reaction():
        """收到命中后点收杆；反应时间 >0 时延迟执行，默认 0 = 立刻点"""
        round_id = hits
        delay = sample_reaction()

        def fire():
            if stopped.is_set():
                return
            try:
                ok = press()
                if not ok:
                    report(tr("[停止] 动作未完成，跳过补抛。",
                              "[Stopped] Action incomplete. Skipping recast."))
                    return
                mark = (tr("已发送 OSC /input/UseRight", "Sent OSC /input/UseRight") if osc
                        else tr("已点击，SendInput 成功", "Click sent via SendInput"))
                extra = tr(f"，反应 {delay * 1000:.0f} ms", f", reaction {delay * 1000:.0f} ms") if delay > 0 else ""
                action = tr(f"{mark}（收杆{extra}）", f"Reel in ({mark}{extra})")
                report(f"[{time.strftime('%H:%M:%S')}] {action}")
                if recast_on:
                    schedule_recast(round_id)
                    report("            -> " + tr("稍后补点抛竿", "Recast scheduled"))
            except Exception as e:  # noqa: BLE001
                report(tr(f"[错误] 收竿失败: {e}", f"[Error] Reel-in failed: {e}"))

        if delay <= 0:
            fire()
        elif args.once and not recast_on:
            time.sleep(delay)
            fire()
        else:
            t = threading.Timer(delay, fire)
            t.daemon = True
            t.start()

    # 权限检查：目标进程若以管理员运行，普通权限的点击会被系统静默丢弃
    if clicker is not None and osc is None:
        try:
            targets = atlib.find_pids_by_name("VRChat")
            if targets:
                tgt = max((atlib.process_integrity_rid(p) or 0) for p in targets)
                me = atlib.process_integrity_rid(os.getpid()) or 0
                if tgt > me:
                    print("!" * 62)
                    print(tr("[警告] VRChat 以管理员权限运行，本程序是普通权限。",
                             "[Warning] VRChat has higher privileges than AudioTrigger."))
                    print(tr("       Windows 可能拦截这种跨权限的模拟点击。",
                             "          Windows may block these mouse clicks."))
                    print(tr("       右键 AudioTrigger.exe，选择以管理员身份运行，",
                             "          Right-click AudioTrigger.exe and choose Run as administrator,"))
                    print(tr("       或双击同目录的「以管理员运行.bat」。",
                             "          or double-click RunAsAdmin.bat in the same folder."))
                    print("!" * 62)
        except Exception:  # noqa: BLE001
            pass

    if args.test:
        mode = tr("仅测试（不点击）", "Test only (no input)")
    elif osc:
        mode = tr("OSC 后台操作", "Background control via OSC")
    else:
        mode = tr("命中即点击", "Click on match")
    print(tr(f"[模式] {mode} | Ctrl+C 退出", f"[Mode] {mode} | Press Ctrl+C to stop"))
    if recast_on:
        print(tr(f"[动作] 命中后 {recast_delay:.2f}s 自动补点 {recast_count} 次（抛竿）",
                 f"[Action] Recast after {recast_delay:.2f}s (x{recast_count})"))
    if retry_wait is not None:
        print(tr(f"[OSC] 自动抛竿后 {retry_wait:g} 秒未检测到上钩音效，补发一次抛竿动作。",
                 f"[OSC] Retry an automatic cast once if no bite is detected within {retry_wait:g}s."))
    if hum_on:
        reaction = f"{rx_min*1000:.0f}~{rx_max*1000:.0f} ms"
        slow = f"{react_rare_chance*100:.0f}% +{react_rare_min*1000:.0f}~{react_rare_max*1000:.0f} ms"
        jitter = f"+0~{recast_jitter*1000:.0f} ms"
        print(tr(f"[拟人] 反应 {reaction}（对数正态），慢一拍 {slow}",
                 f"[Timing] Reaction {reaction} (log-normal), extra delay {slow}"))
        print(tr(f"[拟人] 补点额外 {jitter}，走神 {rare_chance:.0%} / 长走神 {deep_chance:.1%}",
                 f"[Timing] Recast jitter {jitter}, pause {rare_chance:.0%} / long pause {deep_chance:.1%}"))
    if args.test:
        print(tr(">>> 仅测试，不会点击。正式监听时保留相同的音源参数，去掉 --test。",
                 ">>> Test mode sends no input. Remove --test to enable actions with the same audio source."))
    elif osc:
        print(f"[OSC] 127.0.0.1:{osc.address[1]} /input/UseRight" +
              tr("，不移动鼠标、不切换窗口。", " | No mouse movement or window switching."))
        print(tr(">>> 先在 VRChat 中开启 OSC。桌面模式需实测，发送成功不代表游戏已响应。",
                 ">>> Enable OSC in VRChat. On desktop, check the rod in-game to confirm the action."))
    elif clicker.mode != "current":
        print(tr(">>> 提醒：当前是 fixed 模式，会先移动光标再点。",
                 ">>> Fixed mode moves the cursor before clicking."))
        print(tr("    VRChat 会锁定鼠标视角，移动光标会把镜头转走，建议改回 current。",
                 "    This can turn the camera in VRChat. Use current mode to keep the cursor in place."))
    print("-" * 62, flush=True)

    last_status = 0.0
    win_best = 0.0
    last_db = -99.0
    last_sound = time.monotonic()
    warned_silent = False

    if args.simulate_hit and clicker is not None:
        print(tr("[模拟] 手动触发一次命中 ...", "[Simulation] Triggering one hit..."), flush=True)
        click_after_reaction()

    try:
        while True:
            t0 = time.monotonic()
            try:
                x = src.read()
            except EOFError as e:
                print(tr(f"\n[停止] {e}，已停止监听。", f"\n[Stopped] {e}. Monitoring ended."))
                return 0
            except Exception as e:  # noqa: BLE001
                print(tr(f"\n[错误] 读取音频失败: {e}", f"\n[Error] Cannot read audio: {e}"), flush=True)
                if process_mode:
                    return 2
                time.sleep(0.3)
                continue
            elapsed = time.monotonic() - t0
            now = time.monotonic()

            if elapsed > 2.0 and not process_mode:
                # 设备休眠/切换（比如锁屏、远程桌面断线）会导致采集停住
                print(tr(f"\n[警告] 采集停顿了 {elapsed:.1f}s，正在重开设备 ...",
                         f"\n[Warning] Capture stalled for {elapsed:.1f}s. Reopening the device..."), flush=True)
                try:
                    src.reopen()
                    stream = StreamingMel(fe)
                    print(f"[{tr('恢复', 'Resumed')}] {src.name} | {src.rate} Hz", flush=True)
                except Exception as e:  # noqa: BLE001
                    print(tr(f"[错误] 重开失败: {e}", f"[Error] Cannot reopen device: {e}"), flush=True)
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
                    retry_at = None
                    report(f"[{time.strftime('%H:%M:%S')}] {tr('命中', 'Hit')} #{hits}  {hit['template']}  "
                           f"{tr('相似度', 'Similarity')} {hit['score']:.3f}  "
                           f"{tr('音量', 'Level')} {hit['db']:.1f} dB")
                    if clicker is not None:
                        click_after_reaction()
                    if args.once and not recast_on:
                        return 0
                    if cooldown_hit > 0:
                        time.sleep(cooldown_hit)
                    break

            # 先处理整个音频块，超时边界上的新命中也能取消上一轮补发。
            if retry_wait is not None:
                while not completed_casts.empty():
                    round_id, finished = completed_casts.get_nowait()
                    if round_id == hits:
                        retry_at = finished + retry_wait
                if retry_at is not None and now >= retry_at:
                    retry_at = None
                    try:
                        if osc.do(count=1):
                            report(tr(f"[OSC] {retry_wait:g} 秒未检测到上钩音效，已补发一次抛竿动作。",
                                      f"[OSC] No bite for {retry_wait:g}s. Sent one extra cast."))
                    except OSError as e:
                        report(tr(f"[错误] OSC 补发失败：{e}", f"[Error] OSC cast retry failed: {e}"))

            # 长时间收不到任何声音 -> 提示设备可能选错
            if last_db > -70.0:
                last_sound = now
            elif (now - last_sound > 10.0) and not warned_silent:
                warned_silent = True
                print("\n" + "!" * 62)
                if process_mode:
                    print(tr(f"[提示] {src.name} 已静音 10 秒，请确认 PID 和程序是否在播放声音。",
                             f"[Tip] No sound from {src.name} for 10 seconds. Check the PID and audio playback."))
                else:
                    print(tr("[提示] 已经 10 秒没收到任何声音，可能是采集设备选错了。",
                             "[Tip] No sound for 10 seconds. Check the capture device."))
                    print(tr("       用 --list-devices 看设备列表，", "      Run with --list-devices, then set"))
                    print(tr("       再把设备名的一部分填进 config.json 的 capture.device",
                             "      capture.device in config.json to part of the device name."))
                print("!" * 62)

            # 每秒刷一次状态，让人一眼看出程序还活着
            if now - last_status >= 1.0:
                last_status = now
                print(f"[{tr('监听中', 'Listening')}] {time.strftime('%H:%M:%S')}  "
                      f"{tr('相似度', 'Similarity')} {win_best:.2f}/{threshold:.2f}  "
                      f"{tr('音量', 'Level')} {last_db:5.0f} dB   ",
                      end="\r" if interactive else "\n", flush=True)
                win_best = 0.0
    except KeyboardInterrupt:
        print(tr("\n[退出] 手动停止", "\n[Exit] Stopped by user."))
    finally:
        # 关闭进程回环可能需要等待，避免此时执行仍在排队的收杆或补点。
        stopped.set()
    return 0


if __name__ == "__main__":
    configure_console()
    sys.exit(main())
