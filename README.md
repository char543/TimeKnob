# TimeKnob: Beat FX TIME knob for the Pioneer DDJ-1000 in rekordbox

Adds the missing Beat FX **TIME** knob to the Pioneer DDJ-1000 in rekordbox, using
the SAMPLER VOL knob. It sets the Beat FX time (echo, delay, spiral and so on) in
milliseconds instead of beats: fully left = 10 ms, fully right = 4 s, evenly in
between. The same turn always lands on the same time, however fast you turn.

rekordbox's FX1 Adjust Time only accepts a rotary encoder, and the DDJ-1000 has
no TIME encoder. This small Python script reads the knob and sends rekordbox
the encoder clicks it expects. Tested with rekordbox 7 on macOS.

## Setup (macOS)

1. **Audio MIDI Setup → Window → Show MIDI Studio → IAC Driver.** Add a device
   named `TimeKnob` and tick "Device is online". Make sure the device has one 
   port and that port is unnamed. this is what the script expects.
2. **rekordbox mapping.** The file
   `~/Library/Application Support/Pioneer/rekordbox6/MidiMappings/TimeKnob.midi.csv`
   contains:

   ```
   @file,1,TimeKnob
   FX1AdjustTime,,Rotary,B01E,,,,,,,,,,,
   ```
   But can be added generated manually in rekordbox MIDI settings and remapped where ever you like.

3. **Run:**

   ```
   uv run --no-project --python 3.12 --with mido --with python-rtmidi ddj1000_time_knob.py
   ```

   Or install the two MIDI libraries once (`pip3 install mido python-rtmidi`) and
   run `python3 ddj1000_time_knob.py`. That way hasn't been tested yet.

   Python is pinned to 3.12 because an earlier note said python-rtmidi had no
   macOS build for 3.13. That hasn't been checked again. The script itself needs
   no 3.12-only features.

## Options

```
ddj1000_time_knob.py              run
ddj1000_time_knob.py --max 1000   ceiling at 1000 ms instead of 4 s
ddj1000_time_knob.py --jitter 4   ignore movements smaller than this (of 16383)
ddj1000_time_knob.py --wake 80    movement needed to take over (of 16383)
ddj1000_time_knob.py --list       show the MIDI ports
```

Options can be combined, for example `--max 1000 --jitter 1 --wake 20`.

## What it does

- Maps SAMPLER VOL (`B6 03` / `B6 23`, 14-bit) to FX1 Adjust Time, 10 ms to 4 s
  (or `--max`).
- At startup, checks that messages get through the TimeKnob port.
- Only takes over after a clear first move (`WAKE`), then ignores very small
  movements (`JITTER`). See "Settings to tune".
- On the first move it runs the time to an end stop once to line up. Reaching
  either end lines it up again.
- Hands control back to rekordbox when you press BEAT ◀ ▶, SHIFT+BEAT or
  FX SELECT. Your next turn takes over again.
- Shows the current time in the terminal.

## Why it's built this way

rekordbox only accepts relative encoder clicks for Adjust Time (type `Rotary`),
and it speeds clicks up when they arrive less than 10 ms apart. A simple
knob-to-encoder conversion that sends clicks as fast as the knob moves lands on
different times depending on how fast you turn.

Measured on rekordbox 7 (macOS), the same in both directions:

| Clicks sent back to back | group starts at ≤ 100 ms | 101–1000 ms | > 1000 ms |
|---|---|---|---|
| 1 | 1 ms | 1 ms | 1 ms |
| 2 | 4 | 4 | 4 |
| 3 | 12 | 24 | 63 |
| n ≥ 4 | 6 × n | 10 × n | 61 × n |

Where a group starts sets its size, even if it crosses 100 ms or 1 s. Groups
spaced 15 ms apart never merge. The script breaks every move into these groups
and keeps count of the time in whole milliseconds.

No mapping option changes this. `Fast` and `Value=130` were both tried.

## One script for macOS and Windows

On macOS, python-rtmidi is already a thin layer over Apple's own MIDI system
(CoreMIDI), so a Mac-only version calling CoreMIDI directly would call the same
thing. Any speed gain would be microseconds, next to the 15 ms gap the script
deliberately leaves between groups. The only gain is "no install", and the cost
is a Mac-only version plus a separate one for Windows. So it stays as one script.

## Windows (untested)

The same script should work with mido and python-rtmidi, but it hasn't been
tried. Differences:

- IAC is macOS only. Use a virtual MIDI port app such as loopMIDI, with a port
  named `TimeKnob`.
- Windows' classic MIDI system usually lets only one app open a device at a
  time. If so, the script and rekordbox can't both read the DDJ-1000. Check this
  first.

## Settings to tune

Set them with `--jitter` and `--wake`, or change the defaults at the top of
`ddj1000_time_knob.py`. Still being tested by feel:

| Setting | Now | What it does |
|---|---|---|
| `JITTER` | 4 | Ignores movements smaller than 4 of 16,383 steps, about 1 ms of time. Kept from the old script. The DDJ sent no messages at all in a 10 s idle test, so it may not be needed. |
| `WAKE` | 80 | Movement needed to take over at startup or after rekordbox takes control: about 0.5% of travel, roughly 20 ms. |

Above 1 s, rekordbox only shows 0.01 s steps, so the target moves in 10 ms steps
there: about 41 steps of knob travel per change.
