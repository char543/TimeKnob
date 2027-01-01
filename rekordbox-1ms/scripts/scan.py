"""scan.py first <ms> | scan.py next <ms>: find or narrow memory holding the FX time."""
import json, sys
from pathlib import Path
import frida

SAVE = Path(__file__).with_name("candidates.json")
mode, ms = sys.argv[1], float(sys.argv[2])
session = frida.attach("rekordbox")
script = session.create_script(Path(__file__).with_name("agent.js").read_text())
script.load()
api = script.exports_sync
found = api.scan(ms) if mode == "first" else api.check(json.loads(SAVE.read_text()), ms)
SAVE.write_text(json.dumps(found))
kinds = {}
for _, k in found: kinds[k] = kinds.get(k, 0) + 1
print(f"{mode} {ms:g} ms: {len(found)} places {kinds}")
if len(found) <= 20:
    for a, k in found: print("  ", a, k)
session.detach()
