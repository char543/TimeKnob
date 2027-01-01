# TimeKnob: Beat FX TIME knob for the Pioneer DDJ-1000 in rekordbox

The DDJ-1000 has no Beat FX TIME knob, so in rekordbox the effect time can only
be changed in beat steps (1/2, 3/4, 1 ...) with the BEAT ◀ ▶ buttons. TimeKnob
turns the DDJ-1000's **SAMPLER VOL** knob into a TIME knob that sets the Beat FX
time in milliseconds:

- fully left = **1 ms** (rekordbox's own minimum is 10 ms, see below)
- fully right = **4 s** (rekordbox's maximum), or a lower ceiling you choose
- evenly in between, and the same knob position always gives the same time

It's a small Python script that runs next to rekordbox. Tested with rekordbox
7.3.0 on macOS (Apple Silicon).

## Below 10 ms

rekordbox won't set Beat FX time below 10 ms. While TimeKnob runs, it lowers that
floor to 1 ms inside the running rekordbox using [Frida](https://frida.re). It
only changes rekordbox's memory, never its files, and applies it again each time
rekordbox starts. Quit TimeKnob and restart rekordbox and everything is back to
normal. If it can't do this, the knob works from 10 ms, and the terminal says
why. How it was found, and what it changes, is in
[`rekordbox-1ms/NOTES.md`](rekordbox-1ms/NOTES.md).

This needs a Mac where Frida can attach to rekordbox. Here, System Integrity
Protection is off, and Frida attached without root.

## Setup (macOS)

### 1. Add a virtual MIDI port called TimeKnob

The script talks to rekordbox through a virtual MIDI port.

1. Open **Audio MIDI Setup**, then **Window → Show MIDI Studio**.
2. Double-click **IAC Driver** and tick **Device is online**.
3. Under **Ports**, click **+** and name the new port `TimeKnob`. Click **Apply**.

Don't rename the IAC Driver itself or its existing ports (Bus 1 and so on).
Other music apps, such as Ableton, find those ports by name. Apps will see the
new port as **IAC Driver TimeKnob**.

### 2. Map it in rekordbox

In rekordbox's **PERFORMANCE** mode, click the **MIDI** button at the top right
to open the MIDI settings window.

1. **Free up SAMPLER VOL.** Choose the **DDJ-1000**, select **Sampler Volume**
   (MIDI in `B603`) and click **DELETE**. The knob then stops changing the
   sampler volume.
2. **Map the TimeKnob port.** Choose **IAC Driver TimeKnob**, click **ADD** on
   the tab with the FX functions and pick **FX1 Adjust Time**. Then, in a
   terminal, run the script with `--learn` (see step 3 for the full command).
   It pings rekordbox for 20 s. Within that time, select the FX1 Adjust Time
   row and turn **LEARN** on, and rekordbox picks up the code. You can also
   click the row's MIDI in cell and type `B01E` instead.
3. Close the window. rekordbox saves the mapping when it closes.

To control FX2 instead, pick **FX2 Adjust Time**.

### 3. Install the Python packages and run

The script needs three Python packages: `mido` and `python-rtmidi` for MIDI, and
`frida` for the 1 ms floor. The easiest way is
[uv](https://docs.astral.sh/uv/), which fetches them for you:

```
uv run --no-project --python 3.12 --with mido --with python-rtmidi --with frida==17.32.3 ddj1000_time_knob.py
```

Or install them once with `pip3 install mido python-rtmidi frida==17.32.3` and
run `python3 ddj1000_time_knob.py`. That way hasn't been tested yet. Without
`frida` the script still runs, with a 10 ms floor.

Python is pinned to 3.12 because python-rtmidi was reported to have no macOS
build for 3.13. That hasn't been checked again. The script needs nothing newer
than Python 3.9.

Start rekordbox, connect the DDJ-1000, then start the script. You should see:

```
TimeKnob port check: 20 of 20 messages got through

Running: up to 4000 ms, jitter 4, wake 80. Turn SAMPLER VOL. Ctrl+C to stop.

rekordbox: 1 ms floor on (26 FX limits)
```

Leave it running while you play. Ctrl+C stops it.

## Using it

- **First turn:** give the knob a clear turn, and from then on the time follows
  the knob.
- **BEAT ◀ ▶, SHIFT + BEAT ◀ ▶ and FX SELECT** still work as normal and take
  control back to beat steps. Your next knob turn takes over again.
- With Frida, every knob movement sets the exact time in rekordbox, in 1 ms
  steps across the whole range. Above 1 s the display rounds to 0.01 s, but the
  effect uses the exact time.
- The script reads the selected effect from rekordbox and prints its range and
  curve whenever it changes, e.g. `ECHO: 1 to 50 ms, curve 1`. Without Frida,
  turn BEAT FX SELECT once after starting so it knows the effect.

Without Frida, the script steers rekordbox with counted clicks instead:

- The first turn runs the time to one end once to line up with rekordbox, and
  turning the knob fully to either end lines it up again.
- It can't read rekordbox's time, only count what it has sent. If you change
  the time another way, such as with the mouse, turn the knob to either end.
- Above 1 s the time moves in 10 ms steps.

## Settings

Every setting has a default, and by default the knob is even (linear) for every
effect.

### Command-line options

| Option | Default | What it does |
|---|---|---|
| `--max N` | 4000 | Ceiling in ms for effects without their own (above 10, up to 4000) |
| `--curve N` | 1 | Curve for effects without their own (see Curve below) |
| `--wake N` | 80 | How far the knob must turn, out of 16383, before the script takes control (at startup and after BEAT ◀ ▶ or FX SELECT) |
| `--jitter N` | 4 | Smallest knob movement it reacts to after that, out of 16383 |
| `--list` | | Show the MIDI ports, then exit |
| `--learn` | | Ping rekordbox for 20 s so its MIDI LEARN can pick up the code, then exit |

For example: `ddj1000_time_knob.py --max 1000 --curve 2`

### Per effect

The range and curve follow the BEAT FX SELECT knob. Set them per effect at the
top of `ddj1000_time_knob.py`:

| Setting | Default | What it does |
|---|---|---|
| `FX_TOP` | `{0x21: 50}` | Ceiling in ms per effect: ECHO 50 ms. Others use `--max` |
| `FX_CURVE` | `{0x21: 1}` | Curve per effect: ECHO even. Others use `--curve` |

Effects are keyed by the MIDI note of their BEAT FX SELECT position: `0x20` is
position 1 (LOW CUT ECHO), `0x21` ECHO, `0x22` MT DELAY, `0x23` SPIRAL, up to
`0x2D` for position 14. The floor is 1 ms for every effect (10 ms without Frida).

### Curve

`time = floor + (ceiling − floor) × position ^ curve`, where position runs from
0 (fully left) to 1 (fully right).

| Curve | Shape | ECHO (1–50 ms) at 25% / 50% / 75% of the knob |
|---|---|---|
| 1 | straight line, even (the default) | 13 / 26 / 38 ms |
| 2 | slow start, steep finish ("exponential") | 4 / 13 / 29 ms |
| 3 | the same, bent more strongly | 2 / 7 / 22 ms |
| 0.5 | steep start, slow finish ("logarithmic") | 26 / 36 / 43 ms |

Any value above 0 works, including values in between such as 1.5. Above 1
gives more of the knob to short times, and below 1 gives more to long times.

## Troubleshooting

- **"No MIDI port containing 'TimeKnob'"**: the IAC port from step 1 is missing
  or the IAC Driver is offline. Run with `--list` to see what ports exist.
- **"No MIDI port containing 'DDJ-1000'"**: the controller isn't connected.
- **"Messages are being lost before they reach rekordbox"**: the port check
  failed. Check that only one port has `TimeKnob` in its name, because the script
  uses the first one it finds.
- **The port check passes but the time doesn't move**: rekordbox isn't using
  the mapping. Open the MIDI settings window and check that **IAC Driver
  TimeKnob** has FX1 Adjust Time on `B01E`.

## How it works

rekordbox only accepts encoder clicks ("Rotary") for FX Adjust Time, not a knob
position. The catch is that rekordbox **speeds clicks up when they arrive less
than 10 ms apart**, so a plain knob-to-encoder converter lands on different times
depending on how fast you turn. That was the original problem.

So the script never lets rekordbox guess. It sends clicks in groups, at least
15 ms apart so groups never merge, and every group size was measured on
rekordbox 7. The results were the same up and down and repeated exactly:

| Clicks sent at once | group starts at ≤ 100 ms | 101–1000 ms | above 1000 ms |
|---|---|---|---|
| 1 | 1 ms | 1 ms | 1 ms |
| 2 | 4 ms | 4 ms | 4 ms |
| 3 | 12 ms | 24 ms | 63 ms |
| 4 or more (n) | 6 × n ms | 10 × n ms | 61 × n ms |

Where a group starts decides its size, even if it crosses 100 ms or 1 s. To
reach a time, the script uses the biggest group that doesn't overshoot, then
smaller ones. It keeps count in whole milliseconds and finishes with single 1 ms
clicks, so it lands exactly. The longest move takes about a third of a second.

rekordbox's mapping options for Rotary (`Fast`, `Value=130`) were tried and
don't change the speed-up.

With Frida, none of that is needed. rekordbox's FX panel turns each click into
a new time in one function and stores the result. The script writes the exact
time there as the function returns, so a single click sets any time directly.
Click groups and end stops are only used without Frida.

## Windows (untested)

The same script should work on Windows with `mido` and `python-rtmidi`, but it
hasn't been tried. Two things differ:

- IAC is macOS only. Use a virtual MIDI port app such as loopMIDI, with a port
  whose name contains `TimeKnob`, and map it in rekordbox as in step 2.
- Windows' classic MIDI system usually lets only one app open a device at a
  time. If so, the script and rekordbox can't both read the DDJ-1000. Check this
  first.

There is one script for both systems on purpose. On macOS, python-rtmidi is
already a thin layer over Apple's own MIDI system (CoreMIDI), so a Mac-only
version calling CoreMIDI directly would call the same thing. Any speed gain
would be microseconds, next to the 15 ms gap the script deliberately leaves
between groups. The only gain would be "no install", and the cost would be a
Mac-only version plus a separate one for Windows.
