# Audio templates

[简体中文](README.md) · **English** · [Back to AudioTrigger](../README.en.md)

The default template, [diaoyu.wav](diaoyu.wav), contains the bite sound from PokoPoko Farm. It is a 0.306-second mono recording at 48 kHz. The supplied [configuration](../config.json) already points to it. See [the waveform and spectrogram](../README.en.md#the-bite-sound) for a closer look.

## Record a template

Run these commands from the **repository root** using the [source installation](../README.en.md#run-from-source).

1. Start the game or application that plays the sound. Lower any music, voice chat and ambient sounds you can control.
2. Start a recording. The recorder gives you a three-second countdown. During the next 12 seconds, play the target sound once.

   ```powershell
   python record_template.py --process VRChat.exe --seconds 12 --out templates/target.wav
   ```

   Omit `--process VRChat.exe` to use the audio source in `config.json`. You can also choose `--window "Exact window title"`, `--pid 1234` or `--device auto`. Use only one source option at a time.

3. The recorder trims leading and trailing silence automatically. Listen back before replacing the default template.

   ```powershell
   python record_template.py --play templates/target.wav
   ```

4. Replace the `templates` array in `config.json` with the one below. Keep the other settings. To keep both sounds, add the new entry alongside the original.

   ```json
   {
     "templates": [
       { "path": "templates/target.wav", "threshold": null }
     ]
   }
   ```

5. Restart AudioTrigger in test mode with `python audiotrigger.py --test`. Play the cue again and check the match score. Test mode sends no clicks or OSC commands.

## Recording tips

- Aim for a distinctive sound about 0.2–2 seconds long. Longer templates take more time to recognize.
- Use a fresh output filename to avoid overwriting an existing recording. Add `--no-trim` to keep the original recording, including the silence.
- To trim a WAV file later, run `python record_template.py --trim templates/target.wav --out templates/target_trim.wav`.
- A threshold of `null` uses the global `detect.threshold`. Set a number to tune just this template.
- Run `python selftest.py` to check the matching algorithm with synthetic audio. Use `--test` to check your actual recording.

## Rights

The PokoPoko Farm world creator retains the rights to `diaoyu.wav`. The recording is included for learning and personal use. Check that you have permission before redistributing it.
