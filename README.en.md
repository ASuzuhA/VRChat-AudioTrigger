# 🎣 VRChat AudioTrigger

[简体中文](README.md) · **English**

AudioTrigger is a Windows fishing assistant for [PokoPoko Farm](https://vrchat.com/home/world/wrld_ebe64485-d8f5-48fd-a21e-6f1df3c064bf/info) in VRChat. Cast once, and AudioTrigger listens for the bite sound, reels in the fish, then casts again after a short delay.

AudioTrigger checks your Windows display language at startup. All Chinese variants use Simplified Chinese prompts. Other languages and unknown settings default to English. Both sets of launcher filenames follow the same setting.

[Quick start](#quick-start) · [Capture VRChat only](#capture-vrchat-only) · [Background control](#background-control-with-osc) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [Build a release](#build-a-release)

## Quick start

AudioTrigger uses Windows WASAPI loopback to listen to playback audio. No microphone is required. It compares the sound with a short recording of a bite and sends a mouse click or a local OSC command when it finds a match.

> **The default settings capture all audio on the default output device and click at the current cursor position.** If you switch away from VRChat, those clicks can land in another app. Use test mode first. For background operation, see [OSC](#background-control-with-osc).

### Choose a version

- **Windows download.** Get a ZIP from [Releases](../../releases) and extract the entire folder. Keep `AudioTrigger.exe`, `_internal`, `config.json` and `templates` together. A packaged build does not require Python. Older releases may lack process capture, OSC or English messages.
- **Source checkout.** Follow [Run from source](#run-from-source) to install the dependencies. Use `python audiotrigger.py` in place of `.\AudioTrigger.exe` in the examples below.

If your download includes launchers, use the one that matches what you want to do.

| Launcher | Action |
|---|---|
| `Test.bat` | Listen and report matches without sending input. |
| `Start.bat` | Start live monitoring with the configured input method. |
| `Diagnose.bat` | Check capture and matching. In mouse mode, add `--test` to skip the real click. |
| `RunAsAdmin.bat` | Launch the packaged `AudioTrigger.exe` as administrator. |

The first three launchers use Python when the source files are present. In an executable-only build they run `AudioTrigger.exe` with the corresponding options.

### Try one cast

1. Open VRChat and enter PokoPoko Farm. Keep the world's sound effects on. Lower the music and ambient sounds so the bite is easy to hear.
2. Open PowerShell in the extracted folder. Run `.\AudioTrigger.exe --test`, switch back to VRChat, aim at the pond and cast. Test mode reports matches without sending mouse or OSC input.
3. When you see a match, stop the test with **Ctrl+C**. Start `.\AudioTrigger.exe` and return to the game. Make the first cast manually if needed. Keep the game in the foreground for mouse control.

If the game runs as administrator, Windows can block input from a program running with lower privileges. AudioTrigger checks for this at startup. If needed, use `RunAsAdmin.bat` or right-click `AudioTrigger.exe` and choose **Run as administrator**. OSC control does not require elevated mouse privileges.

### Read the status line

The console updates roughly once a second. For example, a score of `0.12/0.68` means the best match in the last interval was 0.12 and the global threshold is 0.68. A template can have its own threshold.

| Indicator | How to read it |
|---|---|
| Similarity | Background audio often scores 0.0–0.3. A bite may reach 0.6–0.8. Check your own readings in test mode. |
| Level | A typical signal may be around −40 to −20 dB. A steady −120 dB usually means silence. |
| Hit | The log gives a timestamp, match number, template name, similarity and level. A match such as `diaoyu` at `0.803` clears the default score threshold. |
| Action | In live mode, watch for the reel-in action followed by a recast. A successful send alone cannot confirm what happened in the game. |

## Capture VRChat only

Use process loopback to listen to VRChat while another app plays music or video. It requires [Windows build 20348 or later](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/) and a compatible build of AudioTrigger. For source installations, use 64-bit Python 3.11 or later.

Launch the game first, then run the test from the repository folder.

```powershell
python audiotrigger.py --test --process VRChat.exe
```

On a fresh checkout, `.\Test.bat --process VRChat.exe` can install the dependencies for you. Try the cue once in the game, then play the same recording in a separate media player. Only the game should trigger a match. To start live monitoring, remove `--test` or run `.\Start.bat --process VRChat.exe`.

For another application, list the visible windows first. Then choose either a complete window title or a process ID (PID).

```powershell
python audiotrigger.py --list-windows
python audiotrigger.py --test --window "Exact window title"
python audiotrigger.py --test --pid 1234
```

- Window titles must match in full, ignoring case. AudioTrigger follows the selected process and its children. Windows or browser tabs in the same process tree can share audio. In-game music, voices and sound effects can still mix together.
- If no process matches or several processes match, the program stops and tells you what to check. Use `--pid` to select a specific instance.
- If the target exits, monitoring stops without switching to desktop audio. Restart the listener after restarting the game and recheck any PID you saved.
- To make the choice persistent, edit [capture settings](#capture). Double-clicking a launcher uses the saved settings. Command-line options apply to the current run only.

## Background control with OSC

**Experimental on desktop.** Selecting `--process VRChat.exe` changes the audio source only. Add `--osc` to send [VRChat's right-hand Use action](https://docs.vrchat.com/docs/osc-as-input-controller) directly to the game. OSC mode leaves the cursor and window focus alone, even if sending fails.

VRChat documents `/input/UseRight` as VR-only. Desktop behavior can vary by client and world. Check both foreground and background behavior before relying on it.

1. In VRChat's Action Menu, [enable OSC](https://docs.vrchat.com/docs/osc-overview) under **OSC → Enabled**. Hold the rod and aim at the water. Close the Quick Menu, Main Menu and chat input box. [Open menus can block world input](https://creators.vrchat.com/worlds/udon/input-events/#input-detection-in-vrchat-menus).
2. Run `python audiotrigger.py --osc-once` and switch back to VRChat within three seconds. Check whether the rod casts. This command sends a single press and release, then exits without starting capture or scheduling a second cast.
3. Return the rod to the same starting position. Run the command again, this time leaving the terminal in front and the game visible behind it. If only the first test works, keep the game in the foreground on this setup.
4. If both tests work, cast manually and start the listener with the command below. Press **Ctrl+C** to stop.

```powershell
python audiotrigger.py --process VRChat.exe --osc
```

For the same behavior on double-click, set `capture.process` to `"VRChat.exe"` and `action.mode` to `"osc"` in `config.json`. OSC uses `127.0.0.1:9000` by default. Each press lasts about 150 ms. The program never falls back to a desktop click in OSC mode. Test mode sends no input, and OSC diagnostics skip the mouse check.

**Retry on timeout** applies only during live OSC monitoring with automatic recasting enabled. The timer starts when AudioTrigger finishes sending an automatic recast. A bite sound match within 60 seconds cancels the timer. Otherwise, AudioTrigger sends one extra press and release, then waits for a match without retrying again. The first manual cast, mouse mode, `--test` and `--osc-once` never start the timer.

AudioTrigger receives no confirmation of the rod's position. If a fish takes longer to bite, the extra press may reel in a line that was already cast. Under `action.recast` in `config.json`, increase `retry_timeout_ms` to `90000` (90 seconds) or set `retry_on_timeout` to `false` to disable retries. Save the file and restart AudioTrigger.

## Run from source

1. Install 64-bit Python 3.11 or later on Windows and select **Add python.exe to PATH**. Device loopback alone also works with Python 3.9 or 3.10.
2. Download the repository with **Code → Download ZIP** and extract it, or clone it with Git.
3. Open `Test.bat` to check detection. The source launchers install missing dependencies into the local `lib` directory on first use. This step requires internet access. Use `Start.bat` for live operation.

The project uses NumPy and PyAudioWPatch. Supported Windows installations also use `capture-system-or-process-audio` for process capture. Installing locally lets pip choose binaries that match your Python version.

For a manual installation, run these commands from the repository root in your preferred Python environment.

```powershell
python -m pip install -r requirements.txt
python audiotrigger.py --help
python audiotrigger.py --list-devices
python audiotrigger.py --list-templates
python audiotrigger.py --test
```

Run `python audiotrigger.py` for live operation. Use `--config path\to\config.json` to select a different configuration file. For a test that stops after the first match, run `python audiotrigger.py --test --once`.

### Check the installation

```powershell
python selftest.py
python -m unittest -v
```

The offline self-test checks clean and quiet signals, a target mixed with music and noise, unrelated sounds and white noise. The unit tests also cover source selection and OSC behavior. For a real audio check, use `--test` in the game.

## Configuration

Edit [config.json](config.json) in the program folder and restart the listener. The defaults below come from the supplied file. The JSON examples show individual sections. Keep the other sections when you edit the file.

### Capture

To remember the game process, add `process` to the existing `capture` object.

```json
{
  "capture": {
    "device": "auto",
    "process": "VRChat.exe",
    "block_ms": 20
  }
}
```

| Key | Default | Meaning |
|---|---|---|
| `device` | `"auto"` | Default output device. Use `--list-devices` to find a loopback device index or part of the output device name. |
| `process` | Unset | Executable name such as `"VRChat.exe"`. Convenient across restarts. |
| `window` | Unset | Complete title of a visible window. Use `--list-windows` to find it. |
| `pid` | Unset | Numeric process ID, for example `1234`. It can change after a restart. |
| `block_ms` | `20` | Audio block duration in milliseconds. Smaller blocks can reduce latency at the cost of more processing. |

Set at most one of `process`, `window` or `pid`. Any of these takes priority over `device`. Remove the process selector to restore device capture. For a one-time override, choose one of `--process`, `--window`, `--pid` or `--device`. For example, `--device auto` selects the default output for this run. The [template recorder](templates/README.en.md) accepts the same four options.

### Detection

| `detect` key | Default | Meaning |
|---|---|---|
| `threshold` | `0.68` | Minimum similarity. Try 0.72–0.75 for fewer false matches or 0.60–0.65 for missed bites. |
| `min_rms_db` | `-60` | Ignore frames below this level to filter out quiet background noise. |
| `refractory_ms` | `2500` | Minimum time between matches of the same template in milliseconds. |
| `min_streak` | `2` | Number of consecutive qualifying frames. Try 3 for stricter matching. |
| `after_hit_ms` | `0` | Optional pause in audio processing after a match, in milliseconds. |

To try a different threshold without editing the file, run `python audiotrigger.py --test --threshold 0.72`.

### Actions

| `action` key | Default | Meaning |
|---|---|---|
| `mode` | `"current"` | Click at the current cursor position. Choose `"osc"` for local OSC control or `"fixed"` for specific screen coordinates. |
| `button` | `"left"` | Mouse button. Also accepts `"right"` or `"middle"`. |
| `count` | `1` | Number of actions when the sound matches. |
| `interval_ms` | `60` | Gap between repeated actions, in milliseconds. |
| `osc_port` | `9000` | Local VRChat OSC receive port. |
| `x`, `y` | `0`, `0` | Screen coordinates for `fixed` mode. Run `python setpos.py` and position the cursor within three seconds to read them. |
| `focus_window` | `""` | In mouse mode, try to bring a window with this text in its title to the foreground before clicking. |

For VRChat mouse control, leave `mode` at `"current"`. Moving the cursor in `fixed` mode can rotate the camera. OSC ignores the mouse button, coordinates and `focus_window`.

### Recasting

| `action.recast` key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Automatically cast again after reeling in. |
| `delay_ms` | `2000` | Base delay before recasting, in milliseconds. |
| `count` | `1` | Number of recast actions. |
| `retry_on_timeout` | `true` | Retry an automatic OSC cast once if no bite sound matches. Older configurations without this key keep retries disabled. |
| `retry_timeout_ms` | `60000` | How long to wait for a bite sound after sending an automatic recast, in milliseconds. |

If the cast starts too early, try raising `delay_ms` from 2000 to 2500. For a shorter wait, lower the delay. To test an exact fixed delay, also disable timing variation.

```powershell
.\AudioTrigger.exe --recast-delay 1600
.\AudioTrigger.exe --simulate-hit
```

The first command changes the delay for one run. The second simulates a match at startup and **sends real input** unless `--test` is active. Use it only when the intended window is ready. It continues listening afterward. You can also override the reaction time with `--reaction` in milliseconds or the number of recasts with `--recast-count`.

### Timing variation

The `humanize` section varies the timing of reel-in and recast actions. Disable `enabled` for immediate reactions and a fixed recast delay. Delay values are in milliseconds. A chance of `0.03` means 3%. Set any chance to `0` to disable that extra pause.

| `humanize` key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Enable timing variation. |
| `reaction_ms_min`, `reaction_ms_max` | `80`, `200` | Shape the log-normal reaction delay. Set both to 0 for an immediate response after detection. |
| `reaction_rare_chance` | `0.03` | Chance of a slower reaction. |
| `reaction_rare_ms_min`, `reaction_rare_ms_max` | `300`, `600` | Extra time on a slow reaction. |
| `hold_ms_min`, `hold_ms_max` | `0`, `0` | Mouse hold range. Higher values vary how long the button stays down. OSC uses its own press duration. |
| `recast_jitter_ms` | `350` | Add up to this much delay before recasting. |
| `rhythm_drift_ms` | `60` | Vary the base recast delay across casts. With drift active, the base stays between 1.85 and 2.8 seconds. |
| `rare_pause_chance` | `0.03` | Chance of a short pause before recasting. |
| `rare_pause_ms_min`, `rare_pause_ms_max` | `400`, `900` | Extra time for a short pause. |
| `deep_pause_chance` | `0.005` | Chance of a longer pause when no short pause was selected. |
| `deep_pause_ms_min`, `deep_pause_ms_max` | `2000`, `4000` | Extra time for a long pause. |

The total delay includes time to recognize the sound. Timing varies with the template, audio source and settings.

### Templates

```json
{
  "templates": [
    { "path": "templates/diaoyu.wav", "threshold": null }
  ]
}
```

Add another entry to listen for a second sound. Each entry accepts a WAV `path` relative to the program folder or an absolute path, an optional display `name` and a `threshold`. Use `null` to inherit `detect.threshold`. See [Record a template](templates/README.en.md#record-a-template) for recording and trimming instructions.

## How detection works

1. WASAPI captures playback audio from the selected output device or process tree. AudioTrigger reads 20 ms blocks by default.
2. Every 5 ms, it applies a Hann window, computes a fast Fourier transform and groups the result into 96 mel bands. It takes the logarithm of each band’s energy.
3. A rolling window of these features is compared with each template using cosine similarity. Matching the spectrum makes the comparison less sensitive to changes in volume and waveform phase.
4. Once two consecutive frames meet the default similarity and volume thresholds, AudioTrigger sends a reel-in action through Windows `SendInput` or local OSC. It schedules the next cast if recasting is enabled.

### The bite sound

The included [diaoyu.wav](templates/diaoyu.wav) is a 0.306-second mono recording at 48 kHz. It has two short bursts separated by a quiet gap, a downward pitch sweep and strong energy below 2 kHz. This pattern helps distinguish it from other sounds.

![Waveform and spectrogram of the PokoPoko Farm bite sound](assets/diaoyu_waveform.png)

## Troubleshooting

**No response.** Run `.\Diagnose.bat --test --process VRChat.exe` to check the target audio and compare it with the supplied template over 20 seconds. The equivalent Python command is `python audiotrigger.py --doctor --test --process VRChat.exe`. With automatic device selection, diagnostics check each loopback device for two seconds and use the loudest active one.

**Diagnostic log.** In the source folder, `Diagnose.bat` runs `doctor.py`, which saves the report as `diagnostics.txt` in English or `诊断日志.txt` in Chinese. The `--doctor` option in the main program or packaged executable prints the report to the console.

**Mouse input.** A full diagnostic in mouse mode moves the pointer and **performs a real click**. Use `--test` to skip that step. If the log reports a click but the rod stays still, check which window has focus and whether VRChat runs with higher privileges. For OSC, use [the single-action test](#background-control-with-osc).

**Silence.** If the level stays at −120 dB, check that the game is playing sound. In process mode, confirm the PID belongs to the game itself. In device mode, check whether audio goes to a different headset or output. Run `--list-devices` and select the matching loopback device.

**Unexpected matches.** First isolate VRChat audio and lower in-game music. Then raise `detect.threshold`, increase `min_streak` to 3 or lengthen `refractory_ms`. If unrelated sounds still trigger a match, [record a more distinctive sample](templates/README.en.md).

**Missing dependencies.** The source launchers reuse the local `lib` folder. If you change Python versions, install matching wheels in a clean environment. Run the executable from PowerShell to see startup errors. If a packaged module is missing, check the build command and include the entire `_internal` directory.

**Security warnings and account rules.** A security warning deserves investigation. Verify the source before running a downloaded executable, or inspect the code and build it yourself. AudioTrigger does not inject DLLs, read game memory or modify game files. Automation can still violate the [VRChat Terms of Service](https://hello.vrchat.com/legal) or a world's rules. Check what is allowed before using it.

## Build a release

Use a 64-bit Python 3.11 or later environment. From the repository root, install the requirements and build the console program.

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --console --name AudioTrigger --paths . --paths lib --hidden-import pyaudiowpatch --hidden-import capture_system_or_process_audio --hidden-import numpy --hidden-import doctor --hidden-import atlib audiotrigger.py
```

If you installed all dependencies in the Python environment and have no local `lib` directory, omit `--paths lib`. The recommended `--onedir` build avoids extracting a single-file bundle on every launch.

1. Keep `dist\AudioTrigger\AudioTrigger.exe` and the generated `_internal` folder together.
2. Copy `config.json`, `LICENSE` and `templates\diaoyu.wav` into `dist\AudioTrigger\`, preserving the `templates` subfolder. Include any additional templates referenced by your configuration.
3. To ship the launchers, copy **`_launch.bat`** together with `Start.bat`, `Test.bat`, `Diagnose.bat` and `RunAsAdmin.bat` into the same folder. You can also include their Chinese equivalents. Only a source installation needs `_deps.bat`.
4. In the build folder, run `.\AudioTrigger.exe --help` and `.\AudioTrigger.exe --list-templates` to check the package. Return to the repository root to archive the entire top-level folder.

```powershell
Compress-Archive -Path "dist\AudioTrigger" -DestinationPath "VRChat-AudioTrigger-vX.Y.Z.zip"
```

Replace `vX.Y.Z` with your version. To publish on GitHub, open **Releases → Draft a new release**, select or create the tag, add a title and release notes, attach the ZIP and choose **Publish release**.

## Credits and license

- [capture-system-or-process-audio](https://pypi.org/project/capture-system-or-process-audio/) provides WASAPI process loopback.
- [PortAudio](https://www.portaudio.com/) and [PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch) provide device loopback.
- [NumPy](https://numpy.org/) handles signal processing and matching. [Librosa](https://librosa.org/) inspired the mel filter bank implementation.
- [PyInstaller](https://pyinstaller.org/) packages the Windows build.
- Thanks to the creator of [ぽこぽこファーム ｜ PokoPoko Farm](https://vrchat.com/home/world/wrld_ebe64485-d8f5-48fd-a21e-6f1df3c064bf/info) for the world and the fishing experience.

The source code is available under the [MIT License](LICENSE) © 2026. The creator of PokoPoko Farm retains the rights to the included sound. Check that you have permission before redistributing it. This project is intended for learning and personal use.
