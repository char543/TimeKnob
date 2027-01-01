import collections, sys, time
from pathlib import Path
import frida
s = frida.attach("rekordbox")
sc = s.create_script(Path(__file__).with_name("ctor_log.js").read_text()); sc.load()
print("logging - switch FX SELECT now", flush=True)
time.sleep(float(sys.argv[1]))
r = sc.exports_sync.result()
print("calls:", r["counts"])
for k, n in collections.Counter(r["seen"]).most_common(30): print(f"  {n:3d} x {k}")
s.detach()
