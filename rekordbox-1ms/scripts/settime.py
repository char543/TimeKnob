"""Set FX1 Adjust Time to an exact ms value: run to the floor, then measured groups up."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import mido
import ddj1000_time_knob as tk

mido.set_backend("mido.backends.rtmidi")
out = mido.open_output(next(n for n in mido.get_output_names() if "TimeKnob" in n))
send = lambda v: out.send(mido.Message("control_change", channel=0, control=30, value=v))
target = int(sys.argv[1])
for _ in range(tk.HOME + tk.SETTLE):
    for _ in range(tk.GROUP_MAX): send(tk.DOWN)
    time.sleep(tk.SPACE)
now = tk.BOTTOM_MS
while now != target:
    n, ms = tk.plan(now, target)
    for _ in range(n): send(tk.UP if target > now else tk.DOWN)
    now += ms if target > now else -ms
    time.sleep(tk.SPACE)
time.sleep(0.3)
print("FX1 time set to", now, "ms")
