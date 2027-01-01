import json, sys, time
from pathlib import Path
import frida
addr, seconds = sys.argv[1], float(sys.argv[2])
s = frida.attach("rekordbox")
sc = s.create_script(Path(__file__).with_name("watch.js").read_text()); sc.load()
print("watching", addr, "on", sc.exports_sync.watch(addr), "threads", flush=True)
time.sleep(seconds)
hits = sc.exports_sync.hits(); sc.exports_sync.stop()
Path(__file__).with_name("hits.json").write_text(json.dumps(hits, indent=1))
print(len(hits), "writes caught")
for h in hits[:6]:
    print(json.dumps(h, indent=1))
s.detach()
