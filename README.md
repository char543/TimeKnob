# TimeKnob: Beat FX TIME knob for the Pioneer DDJ-1000 in rekordbox

The DDJ-1000 has no Beat FX TIME knob, so in rekordbox the effect time can only
be changed in beat steps (1/2, 3/4, 1 ...) with the BEAT ◀ ▶ buttons. TimeKnob
turns the DDJ-1000's **SAMPLER VOL** knob into a TIME knob that sets the Beat FX
time in milliseconds:

- fully left = **10 ms** (rekordbox's minimum)
- fully right = **4 s** (rekordbox's maximum), or a lower ceiling you choose
- evenly in between, and the same knob position always gives the same time

It's a small Python script that runs next to rekordbox. Tested with rekordbox 7
on macOS.

## Setup (macOS)

### 1. Add a virtual MIDI port called TimeKnob

The script talks to rekordbox through a virtual MIDI port.

1. Open **Audio MIDI Setup**, then **Window → Show MIDI Studio**.
2. Double-click **IAC Driver** and tick **Device is online**.
3. Under **Ports**, click **+** and name the new port `TimeKnob`. Click **Apply**.

Don't rename the IAC Driver itself or its existing ports (Bus 1 and so on).
Other music apps, such as Ableton, find those ports by name. Apps will see the
new port as **IAC Driver TimeKnob**.

### 2. Tell rekordbox what the port controls

Create this file (quit rekordbox first):

`~/Library/Application Support/Pioneer/rekordbox6/MidiMappings/IAC Driver TimeKnob.midi.csv`

```
@file,1,IAC Driver TimeKnob
FX1AdjustTime,,Rotary,B01E,,,,,,,,,,,
```

The folder is called `rekordbox6` in rekordbox 7 too. The file name has to
match the port name rekordbox sees: `IAC Driver TimeKnob`.

You can also make the same entry in rekordbox's MIDI settings window: device
**IAC Driver TimeKnob**, function **FX1 Adjust Time**, type **Rotary**, MIDI in
`B01E`. To control FX2 instead, use `FX2AdjustTime`.

### 3. Optional: stop SAMPLER VOL changing the sampler volume

The knob still changes the sampler volume as well. To turn that off, create
`~/Library/Application Support/Pioneer/rekordbox6/MidiMappings/DDJ-1000.midi.csv`
(or add the line to it if it exists):

```
@file,1,DDJ-1000
NoFunction,,KnobSliderHiRes,B603,,,,,,,,,,,Sampler Volume
```

### 4. Install Python's MIDI libraries and run

The script needs two Python packages: `mido` and `python-rtmidi`. The easiest
way is [uv](https://docs.astral.sh/uv/), which fetches them for you each run:

```
uv run --no-project --python 3.12 --with mido --with python-rtmidi ddj1000_time_knob.py
```

Or install them once with `pip3 install mido python-rtmidi` and run
`python3 ddj1000_time_knob.py`. That way hasn't been tested yet.

Python is pinned to 3.12 because python-rtmidi was reported to have no macOS
build for 3.13. That hasn't been checked again. The script needs nothing newer
than Python 3.9.

Start rekordbox, connect the DDJ-1000, then start the script. You should see:

```
TimeKnob port check: 20 of 20 messages got through

Running: 10 to 4000 ms, jitter 4, wake 80. Turn SAMPLER VOL. Ctrl+C to stop.
```

Leave it running while you play. Ctrl+C stops it.

## Using it

- **First turn:** give the knob a clear turn. The script then runs the time to
  one end once to line itself up with rekordbox, and from then on the time
  follows the knob.
- **BEAT ◀ ▶, SHIFT + BEAT ◀ ▶ and FX SELECT** still work as normal and take
  control back to beat steps. Your next knob turn takes over again.
- **Turning the knob fully to either end** lines the script up with rekordbox
  again.
- The script can't read rekordbox's time. It counts what it has sent. If you
  change the time another way, such as with the mouse, turn the knob to either
  end to line it up again.
- Above 1 s rekordbox only shows 0.01 s steps, so up there the time moves in
  10 ms steps.

## Options

```
--max 1000    ceiling at 1000 ms instead of 4 s (above 10, up to 4000)
--list        show the MIDI ports the script can see
```

Two more exist for fine-tuning how the knob responds. The defaults work, so
leave them unless the knob feels wrong:

```
--wake 80     how far the knob must turn before the script takes control
              (at startup and after BEAT ◀ ▶ / FX SELECT), out of 16383
--jitter 4    smallest knob movement it reacts to after that, out of 16383
```

## Troubleshooting

- **"No MIDI port containing 'TimeKnob'"**: the IAC port from step 1 is missing
  or the IAC Driver is offline. Run with `--list` to see what ports exist.
- **"No MIDI port containing 'DDJ-1000'"**: the controller isn't connected.
- **"Messages are being lost before they reach rekordbox"**: the port check
  failed. Check that only one port has `TimeKnob` in its name, because the script
  uses the first one it finds.
- **The port check passes but the time doesn't move**: rekordbox isn't using
  the mapping. Check that the file name in step 2 matches the port name exactly,
  then restart rekordbox.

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

## Windows (untested)

The same script should work on Windows with `mido` and `python-rtmidi`, but it
hasn't been tried. Two things differ:

- IAC is macOS only. Use a virtual MIDI port app such as loopMIDI, with a port
  whose name contains `TimeKnob`, and name the rekordbox mapping file after that
  port.
- Windows' classic MIDI system usually lets only one app open a device at a
  time. If so, the script and rekordbox can't both read the DDJ-1000. Check this
  first.

There is one script for both systems on purpose. On macOS, python-rtmidi is
already a thin layer over Apple's own MIDI system (CoreMIDI), so a Mac-only
version calling CoreMIDI directly would call the same thing. Any speed gain
would be microseconds, next to the 15 ms gap the script deliberately leaves
between groups. The only gain would be "no install", and the cost would be a
Mac-only version plus a separate one for Windows.
