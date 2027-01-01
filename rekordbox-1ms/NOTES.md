# rekordbox Beat FX time below 10 ms

rekordbox limits Beat FX time to 10 ms. This folder lowers that floor to 1 ms in a
running rekordbox, in memory only, with Frida. Nothing on disk is changed, and
restarting rekordbox undoes it.

**Status (31 Dec 2026):** working. ECHO was confirmed by ear from 1 to 50 ms.

Everything here is for **rekordbox 7.3.0.0379, Apple Silicon (arm64)**. Binary
SHA-256 and symbol addresses are in `logs/symbols_7.3.0.0379_arm64.txt`. The
offsets below change with every rekordbox update. The function names should
not, so look the offsets up again with `nm` after an update.

## How it's used

It's built into `ddj1000_time_knob.py` (`FLOOR_JS` and the `Floor` class).
While TimeKnob runs, it attaches to rekordbox, lowers every FX time floor once,
keeps the encoder floor at 1 ms, and re-attaches whenever rekordbox restarts.
The functions and the vtable are looked up by symbol name, not by fixed offset.
The scripts in `scripts/` are the tools used to find all this.

## What sets the 10 ms floor

There are two separate limits. Both are stored as data, not hard-coded:

1. **The FX panel: `effectGui::FxBeatParameter`**, `timeEncoder(int, double)`
   at `+0x927390`. This turns encoder clicks into a new time. Its min and max
   are ints at `+0x30` (10) and `+0x34` (4000). The current time is at `+0x2c`.
   It runs once per MIDI message, so hooking it is cheap.
2. **The effect itself: `LinearParameter`**, `setParameter(float)` at
   `+0x28cb258`. It clamps to floats at `+0x70` (min) and `+0x78` (max) and
   stores the value at `+0x58`. **It runs thousands of times a second**, from
   the audio engine. Don't hook it, because that risks dropouts.

Each effect gets its own `LinearParameter` objects when rekordbox starts.
Switching effects creates none and changes no limits: the constructors and
`setMin`/`setMaxParameter` were all hooked, and none fired during a switch.
Lowering one effect's parameter therefore doesn't affect the others.
`scripts/sweep.js` finds every object by its vtable pointer
(`__ZTV15LinearParameter` at `+0x5455848`, object pointer = vtable + 16).

Ranges found in 90 objects: 22 × 10..4000 (the FX time parameters, lowered to
1), 4 × 10..12000 (left alone, purpose unknown), and the rest 0..1 or similar.
One effect-layer parameter seen early on had 10..3990.

After lowering, the active effect's parameter read 1.9955 ms for a 2 ms
setting: 88 samples at 44.1 kHz. So the audio engine works in whole samples.

## Call chain (write-watch on the effect time, `logs/write_watch_hits.json`)

```
juce Timer → effectGui::RbxMultiFxUnitPanel::timerCallback
  → RekordboxMultiFxUnitContainer::setEffectTimeMs(int, int, int)
  → AbstractFxUnit::setEffectTimeMs
  → RekordboxDJMultiFxLayer::setEffectTimeMs(int)
  → RekordboxDJMultiFxLayer::applySpecialCycleTimeMs(double)
  → LinearParameter::setParameter(float)
```

The time is passed as a whole number of ms. Single-FX mode has its own layer,
`RekordboxDJSingleFxLayer::setEffectTimeMs` at `+0x29ae71c`, which hasn't been
traced yet.

## Setting the time exactly

`timeEncoder` ends with `str w8, [x19, #0x2c]` (the new time) and
`str 1, [x19, #0x4]` (time mode). Overwriting `+0x2c` in an `onLeave` hook
sets the time exactly, whatever the click's delta was. Tested: one click each
gave the effect exactly 237, 3333 and 3 ms. The click goes to all three slot
objects of FX1.

If FX1 is in beat mode, the first click only switches it to ms mode and the
written value doesn't stick. The script sends one extra click after each hand
back (startup, BEAT, FX SELECT) for that. TimeKnob applies the target only to
the calls within 100 ms of `setTime()`, so other units' encoders aren't touched.

## Which effect FX1 has

`effectGui::RbxMultiFxUnitPanel::getFxIndex(int slot) const` returns the
effect index of a slot. The panel calls it about 10 times a second, so a hook
on it sees the current effect straight away. There's one panel per FX unit, and
the unit number is the int at `+0x138` (1 = FX1, 2 = FX2). Measured index for
each BEAT FX SELECT position, going 1 → 14 and back, with the same result both
ways:

| Position | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Effect | LOW CUT ECHO | ECHO | MT DELAY | SPIRAL | | | | | | | | | | |
| Index | 21 | 1 | 5 | 2 | 3 | 8 | 18 | 11 | 12 | 17 | 13 | 14 | 19 | 20 |

TimeKnob uses this (`RB_FX_INDEX`) to know the effect at startup without
FX SELECT moving.

## rekordbox's encoder acceleration (from the `timeEncoder` disassembly)

The step depends on how many clicks arrive together (the delta) and on the
current time. It matches what TimeKnob measured from outside:

| Current time | 1 click | 2 | 3 | 4 or more |
|---|---|---|---|---|
| ≤ 100 ms | ×1 | ×2 | ×4 | ×6 |
| 101–1000 ms | ×1 | ×2 | ×8 | ×10 |
| > 1000 ms | ×1 | ×2 | ×21 | ×61 |

Then `new = clamp(current + step, min, max)`. Full listing in
`logs/timeEncoder_disassembly.txt`.

## How it was found

1. `scripts/settime.py` sets FX1 to an exact ms value through TimeKnob.
2. `scripts/scan.py` with `agent.js` scans memory for that value and narrows it
   down: 237 → 412 → 1530 → 89 ms left 51 floats
   (`logs/memory_scan_51_places.json`).
3. `scripts/watch.py` with `watch.js` puts a hardware write-watch on one of
   them, which caught `LinearParameter::setParameter` and the chain above.
4. The symbol table names `FxBeatParameter::timeEncoder`. Disassembling it
   showed the acceleration table and the min/max offsets.
5. Hooking `timeEncoder` showed min 10, max 4000 in three panel objects
   (`logs/timeEncoder_limits.log`). Lowering those to 1 let the panel reach
   1 ms, but the effect stayed at 10, which led to `LinearParameter`'s own limit.
6. `scripts/ctor_log.*` showed that switching effects creates no parameters,
   which led to the one-time sweep instead of a hook.

Frida attached without root, because SIP is off on this Mac and rekordbox
carries `com.apple.security.cs.disable-library-validation`. Frida is the
pipx install (`frida-tools` 17.32.3).

## Open questions

- **Single-FX mode:** is it the same path? The trace above was multi-FX.
- **Other effects:** which of the 22 parameters belongs to which effect? Are
  any of them not time parameters?
- **The 10..12000 parameters:** what are they?
- **The two odd values:** what are the two scan places at `0xb8166b890/898`,
  which read 5 while everything else read 2?
- **Done:** it runs automatically with TimeKnob, and offsets are looked up
  by symbol name.
- **Done:** TimeKnob uses a 1 ms floor (`LOW_MS`) when the patch is on.
