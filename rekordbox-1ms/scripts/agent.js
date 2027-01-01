// Finds memory holding a given FX time, and re-checks earlier finds.
function patterns(ms) {
  const out = [];
  for (const [kind, v] of [["f32ms", ms], ["f64ms", ms], ["f32s", ms / 1000], ["f64s", ms / 1000]]) {
    const size = kind.startsWith("f32") ? 4 : 8;
    const buf = Memory.alloc(size);
    if (size === 4) buf.writeFloat(v); else buf.writeDouble(v);
    const hex = Array.from(new Uint8Array(buf.readByteArray(size))).map(b => b.toString(16).padStart(2, "0")).join(" ");
    out.push({ kind, hex });
  }
  return out;
}
function read(addr, kind) {
  const p = ptr(addr);
  try { return kind.startsWith("f32") ? p.readFloat() : p.readDouble(); } catch (e) { return null; }
}
rpc.exports = {
  scan(ms) {
    const found = [];
    const pats = patterns(ms);
    for (const r of Process.enumerateRanges({ protection: "rw-", coalesce: true })) {
      for (const { kind, hex } of pats) {
        try {
          for (const m of Memory.scanSync(r.base, r.size, hex)) found.push([m.address.toString(), kind]);
        } catch (e) {}
      }
    }
    return found;
  },
  check(list, ms) {
    return list.filter(([a, kind]) => {
      const v = read(a, kind);
      const want = kind.endsWith("s") && !kind.endsWith("ms") ? ms / 1000 : ms;
      return v !== null && Math.abs(v - want) < 1e-4;
    });
  },
};
