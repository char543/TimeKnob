#!/usr/bin/env python3
"""
DDJ-1000 TIME knob for rekordbox Beat FX, using SAMPLER VOL (B603).

The knob covers the echo time range: fully left = 1 ms (the floor), fully
right = 4 s (the ceiling) or --max, evenly in between.

rekordbox stops at 10 ms. While this runs, it uses Frida to lower that floor to
1 ms inside the running rekordbox, in memory only, and applies it again whenever
rekordbox restarts. It also sets each time exactly, from one click. Without Frida
the floor stays at 10 ms, and the clicks below steer rekordbox instead. See
rekordbox-1ms/.

rekordbox's FX1 Adjust Time speeds up clicks that arrive less than 10 ms apart,
so the ms a click is worth depends on how fast they come. This script sends
clicks in groups whose size in ms has been measured, 15 ms apart, and keeps count
of the time in ms. A single click is always exactly 1 ms.

    ddj1000_time_knob.py              run
    ddj1000_time_knob.py --max 1000   ceiling at 1000 ms instead of 4 s
    ddj1000_time_knob.py --jitter 4   ignore movements smaller than this (of 16383)
    ddj1000_time_knob.py --wake 80    movement needed to take over (of 16383)
    ddj1000_time_knob.py --curve 1    knob curve for effects without their own
    ddj1000_time_knob.py --list       show the MIDI ports
    ddj1000_time_knob.py --learn      ping rekordbox for 20 s so its MIDI LEARN
                                      can pick up the TimeKnob code
"""
import sys
import threading
import time

IN_PORT = "DDJ-1000"
OUT_PORT = "TimeKnob"
BOTTOM_MS, TOP_MS = 10, 4000                     # rekordbox's echo time range
LOW_MS = 1                                       # the floor once rekordbox is patched

KNOB_CH, KNOB_MSB, KNOB_LSB = 6, 0x03, 0x23      # B6 03 / B6 23
FX_CH = 4                                        # 94 xx
FX_SELECT = range(0x20, 0x2E)                    # BEAT FX SELECT positions 1-14
# BEAT < >, SHIFT+BEAT < >, and the 14 BEAT FX SELECT positions
RESYNC_NOTES = {0x4A, 0x4B, 0x66, 0x6B} | set(FX_SELECT)
# Effects at the first BEAT FX SELECT positions, as rekordbox shows them
FX_NAMES = {0x20: "LOW CUT ECHO", 0x21: "ECHO", 0x22: "MT DELAY", 0x23: "SPIRAL"}
# Knob ceiling in ms per position. The rest use 4 s, or --max
FX_TOP = {0x21: 50}
# Knob curve per position: 1 = evenly spread, higher = more travel for short
# times (time = floor + range * position ** curve). The rest use --curve
FX_CURVE = {0x21: 1}
CURVE = 1
# rekordbox's own effect index for each BEAT FX SELECT position (measured)
RB_FX_INDEX = {21: 0x20, 1: 0x21, 5: 0x22, 2: 0x23, 3: 0x24, 8: 0x25, 18: 0x26,
               11: 0x27, 12: 0x28, 17: 0x29, 13: 0x2A, 14: 0x2B, 19: 0x2C, 20: 0x2D}
OUT_CH, OUT_CC = 0, 30                           # B0 1E
UP, DOWN = 1, 63                                 # one click each way in rekordbox
GAP = 0.001                                      # main loop period, seconds
SPACE = 0.015                                    # seconds between groups (under 10 ms
                                                 # and rekordbox merges them)
DIRECT_SPACE = 0.005                             # seconds between exact settings
GROUP_MAX = 32                                   # biggest group measured
HOME = 10                                        # groups that reach an end stop from anywhere
SETTLE = 2                                       # extra groups against an end stop
WAKE = 80                                        # movement needed to take over (of 16383)
JITTER = 4
LEARN_SECONDS = 20

# Runs inside rekordbox. Both limits are data, found by name (notes in rekordbox-1ms/).
FLOOR_JS = r"""
const m = Process.mainModule;

// Which effect FX1 has: the panel asks getFxIndex(slot) about 10 times a second.
// The unit number is at +0x138 of the panel (1 = FX1). Optional: skipped if missing.
const getFxIndex = m.findSymbolByName("_ZNK9effectGui19RbxMultiFxUnitPanel10getFxIndexEi");
if (getFxIndex !== null) {
  let fx = null;
  Interceptor.attach(getFxIndex, {
    onEnter(args) { this.fx1 = args[1].toInt32() === 0 && args[0].add(0x138).readS32() === 1; },
    onLeave(index) {
      if (this.fx1 && index.toInt32() !== fx) { fx = index.toInt32(); send({ fx }); }
    },
  });
}

const encoder = m.findSymbolByName("_ZN9effectGui15FxBeatParameter11timeEncoderEid");
const vtable = m.enumerateSymbols().find(s => s.name === "_ZTV15LinearParameter");
if (encoder === null || vtable === undefined) throw new Error("not a rekordbox this knows");

// The FX panel's encoder limits are ints at +0x30 (min) and +0x34 (max). The
// encoder stores its result at +0x2c, so writing the target there as it returns
// sets the time exactly, from one click. The target only applies to the clicks
// TimeKnob sends right after setTime().
let target = -1, until = 0;
Interceptor.attach(encoder, {
  onEnter(args) {
    this.p = args[0];
    const min = this.p.add(0x30);
    if (min.readS32() === 10 && this.p.add(0x34).readS32() === 4000) min.writeS32(1);
  },
  onLeave() {
    if (target >= 0 && Date.now() < until) this.p.add(0x2c).writeS32(target);
  },
});

// Each effect's own limits: floats at +0x70 (min) and +0x78 (max) of every
// LinearParameter, found by its vtable pointer. Set once at startup.
rpc.exports = {
  setTime(ms) { target = ms; until = Date.now() + 100; },
  sweep() {
    const vptr = Memory.alloc(8).writePointer(vtable.address.add(16));
    const hex = Array.from(new Uint8Array(vptr.readByteArray(8)))
      .map(b => b.toString(16).padStart(2, "0")).join(" ");
    let low = 0;
    for (const r of Process.enumerateRanges({ protection: "rw-", coalesce: true })) {
      let hits;
      try { hits = Memory.scanSync(r.base, r.size, hex); } catch (e) { continue; }
      for (const { address: o } of hits) {
        try {
          if (o.add(0x78).readFloat() !== 4000) continue;
          if (o.add(0x70).readFloat() === 10) o.add(0x70).writeFloat(1);
          if (o.add(0x70).readFloat() === 1) low++;
        } catch (e) {}
      }
    }
    return low;
  },
};
"""


def group_ms(now, n, up):
    """ms that n back-to-back clicks move rekordbox from `now`, or None if unknown.

    Measured: up to 100 ms 6 per click (2 clicks = 4, 3 = 12), 101-1000 ms 10 per
    click (2 = 4, 3 = 24), above 1000 ms 61 per click (2 = 4, 3 = 63). Always 1
    for one click. Where the group starts sets the size, both ways, even through
    100 ms and 1 s: 64 clicks up from 910 gave 1550, 8 down from 120 gave 40.
    """
    if n == 1:
        return 1
    if now <= 100:
        return {2: 4, 3: 12}.get(n, 6 * n)
    if now <= 1000:
        return {2: 4, 3: 24}.get(n, 10 * n)
    return {2: 4, 3: 63}.get(n, 61 * n)


def plan(now, goal):
    """Biggest group that doesn't go past the goal: (clicks, ms)."""
    up, dist = goal > now, abs(goal - now)
    for n in range(GROUP_MAX, 0, -1):
        ms = group_ms(now, n, up)
        if ms is not None and ms <= dist + 0.5:
            return n, ms
    return 1, 1


class Floor:
    """Keeps rekordbox's FX time floor at 1 ms while this runs, through Frida."""

    def __init__(self):
        self.active = False
        self.note = "starting"
        self.fx = None           # FX1's effect as rekordbox reports it (a FX SELECT note)
        self.api = None
        threading.Thread(target=self.run, daemon=True).start()

    def set_time(self, ms):
        """The next clicks set FX1's time to exactly this."""
        try:
            self.api.set_time(ms)
        except Exception:
            pass                 # rekordbox went away; run() notices

    def message(self, message, data):
        if message["type"] == "send" and "fx" in message["payload"]:
            self.fx = RB_FX_INDEX.get(message["payload"]["fx"])

    def run(self):
        try:
            import frida
        except ImportError:
            self.note = "Frida isn't installed, so the floor stays at 10 ms"
            return
        while True:
            try:
                session = frida.attach("rekordbox")
                lost = threading.Event()
                session.on("detached", lambda *_: lost.set())
                script = session.create_script(FLOOR_JS)
                script.on("message", self.message)
                script.load()
                low = script.exports_sync.sweep()
                while not low and not lost.wait(10):    # effects not set up yet
                    low = script.exports_sync.sweep()
                if low:
                    self.api = script.exports_sync
                    self.active, self.note = True, f"1 ms floor on ({low} FX limits)"
                    lost.wait()
                self.active, self.note = False, "rekordbox closed, waiting for it"
            except frida.ProcessNotFoundError:
                self.note = "waiting for rekordbox"
            except Exception as e:
                self.active, self.note = False, f"can't patch rekordbox: {e}"
            time.sleep(5)


class TimeKnob:
    """Call handle() for each message and tick() every GAP seconds."""

    def __init__(self, send, top, curve):
        self.send, self.top, self.default_top = send, top, top
        self.curve, self.default_curve = curve, curve
        self.bottom = BOTTOM_MS
        self.fx = None           # BEAT FX SELECT position; None until it moves
        self.msb = self.lsb = 0
        self.has_lsb = False
        self.pos = self.pending = None
        self.now = None          # ms rekordbox shows; None = unknown
        self.goal = None         # ms
        self.ready = 0.0         # when the next group may go
        self.push = 0            # groups still to send against an end stop
        self.direct = None       # set_time() while rekordbox is patched, else None
        self.primed = False      # rekordbox is in ms mode (after one click)

    def handle(self, m):
        if m.type == "control_change" and m.channel == KNOB_CH:
            if m.control == KNOB_MSB:
                self.msb = m.value
                if not self.has_lsb:
                    self.pending = self.msb << 7 | (127 if self.msb == 127 else 0)
            elif m.control == KNOB_LSB:
                self.has_lsb, self.lsb = True, m.value
                self.pending = self.msb << 7 | self.lsb
        elif (m.type == "note_on" and m.velocity and m.channel == FX_CH
              and m.note in RESYNC_NOTES):
            if m.note in FX_SELECT:
                self.select(m.note)
            self.now = self.goal = self.pending = None   # hand back to rekordbox
            self.push, self.primed = 0, False

    def select(self, note):
        """The effect at this BEAT FX SELECT position is now selected."""
        self.fx = note
        self.top = FX_TOP.get(note, self.default_top)
        self.curve = FX_CURVE.get(note, self.default_curve)
        self.now = self.goal = None              # its time is rekordbox's again
        self.push, self.primed = 0, False

    def read_knob(self):
        if self.pending is None:
            return
        pos, self.pending = self.pending, None
        if self.pos is None:                # first message: only note the position
            self.pos = pos
            return
        end = pos in (0, 16383) and pos != self.pos
        if abs(pos - self.pos) < (WAKE if self.now is None else JITTER) and not end:
            return
        self.pos = pos
        ms = self.bottom + (pos / 16383) ** self.curve * (self.top - self.bottom)
        if self.direct or ms < 1000:
            self.goal = round(ms)
        else:
            self.goal = round(ms, -1)            # clicks: what rekordbox can show

    def group(self, value, n):
        for _ in range(n):
            self.send(value)
        self.ready = time.monotonic() + SPACE

    def tick(self):
        """Send at most one group of clicks."""
        self.read_knob()
        if self.goal is None or time.monotonic() < self.ready:
            return
        if self.direct:                          # patched rekordbox: one exact click
            if self.goal != self.now:
                self.direct(self.goal)
                self.send(UP)
                self.ready = time.monotonic() + DIRECT_SPACE
                if self.primed:                  # the first click may only leave beat mode
                    self.now = self.goal
                self.primed = True
            return
        if self.now is None:                     # find an end stop first
            self.now = self.bottom if self.goal < 1000 else TOP_MS
            self.push = HOME
        if self.push:
            self.group(DOWN if self.now == self.bottom else UP, GROUP_MAX)
            self.push -= 1
        elif abs(self.goal - self.now) >= 0.5:
            up = self.goal > self.now
            n, ms = plan(self.now, self.goal)
            self.group(UP if up else DOWN, n)
            self.now += ms if up else -ms
            if abs(self.goal - self.now) < 0.5 and self.goal in (self.bottom, TOP_MS):
                self.now = self.goal
                self.push = SETTLE               # stay lined up with rekordbox


def option(name, default):
    """The number after `name` on the command line, or `default`."""
    if name not in sys.argv:
        return default
    try:
        return float(sys.argv[sys.argv.index(name) + 1])
    except (IndexError, ValueError):
        sys.exit(f"{name} needs a number, for example {name} {default:g}")


def find(names, wanted):
    for n in names:
        if wanted.lower() in n.lower():
            return n
    sys.exit(f"No MIDI port containing '{wanted}'. Found: {names}")


def port_check(mido, out, name):
    """Send 20 messages rekordbox isn't mapped to and count them coming back."""
    got = 0
    with mido.open_input(name) as back:
        time.sleep(0.1)
        for i in range(20):
            out.send(mido.Message("control_change", channel=OUT_CH,
                                  control=OUT_CC + 1, value=i))
            time.sleep(0.002)
        end = time.monotonic() + 0.5
        while time.monotonic() < end and got < 20:
            got += sum(m.type == "control_change" and m.control == OUT_CC + 1
                       for m in back.iter_pending())
            time.sleep(0.005)
    return got


def main():
    try:
        import mido
        # Not pygame: on Apple Silicon its MIDI library sends the first message,
        # then schedules the rest hours ahead, so rekordbox never gets them.
        mido.set_backend("mido.backends.rtmidi")
        inputs, outputs = mido.get_input_names(), mido.get_output_names()
    except ImportError:
        sys.exit("Needs the mido and python-rtmidi packages (Python 3.12).")
    if "--list" in sys.argv:
        print("Inputs: ", *inputs, sep="\n  ")
        print("Outputs:", *outputs, sep="\n  ")
        return
    global JITTER, WAKE
    top = option("--max", TOP_MS)
    if not BOTTOM_MS < top <= TOP_MS:
        sys.exit(f"--max must be between {BOTTOM_MS} and {TOP_MS}.")
    JITTER, WAKE = option("--jitter", JITTER), option("--wake", WAKE)
    curve = option("--curve", CURVE)
    if curve <= 0:
        sys.exit("--curve must be above 0 (1 = evenly spread).")

    in_name = find(inputs, IN_PORT)
    out = mido.open_output(find(outputs, OUT_PORT))
    got = port_check(mido, out, find(inputs, OUT_PORT))
    print(f"{OUT_PORT} port check: {got} of 20 messages got through")
    if got < 20:
        sys.exit("Messages are being lost before they reach rekordbox.")

    def send(value):
        out.send(mido.Message("control_change", channel=OUT_CH,
                              control=OUT_CC, value=value))

    if "--learn" in sys.argv:
        print(f"\nIn rekordbox's MIDI window, select FX1 Adjust Time on {OUT_PORT}"
              f" and turn LEARN on. Pinging for {LEARN_SECONDS} s.")
        try:
            for left in range(LEARN_SECONDS, 0, -1):
                print(f"\r{left:2d} s left ", end="", flush=True)
                send(UP)                     # one click up and one down: the time
                time.sleep(SPACE)            # ends where it started
                send(DOWN)
                time.sleep(1 - SPACE)
            print("\rDone. Close the MIDI window to save, then run without --learn.")
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            out.close()
        return

    try:
        knob = TimeKnob(send, top, curve)
        floor = Floor()
        print(f"\nRunning: up to {top:.0f} ms, jitter {JITTER:g}, wake {WAKE:g}."
              " Turn SAMPLER VOL. Ctrl+C to stop.")
        shown, fx, note, rb_fx = None, None, None, None
        with mido.open_input(in_name) as port:
            while True:
                for m in port.iter_pending():
                    knob.handle(m)
                if floor.fx != rb_fx:                          # rekordbox says which effect
                    rb_fx = floor.fx
                    if rb_fx is not None and rb_fx != knob.fx:
                        knob.select(rb_fx)
                if floor.note != note:
                    note = floor.note
                    print(f"\nrekordbox: {note}")
                    bottom = LOW_MS if floor.active else BOTTOM_MS
                    if bottom != knob.bottom:
                        knob.bottom, knob.now = bottom, None   # line up again on the next turn
                        knob.direct = floor.set_time if floor.active else None
                        knob.primed = False
                if knob.fx != fx:
                    fx = knob.fx
                    name = FX_NAMES.get(fx, f"BEAT FX {fx - 0x1F}")
                    print(f"\n{name}: {knob.bottom} to {knob.top:.0f} ms, curve {knob.curve:g}")
                knob.tick()
                if knob.now is not None and not knob.push and knob.now != shown:
                    shown = knob.now
                    print(f"\rTIME {shown:5.0f} ms ", end="", flush=True)
                time.sleep(GAP)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        out.close()


if __name__ == "__main__":
    main()
