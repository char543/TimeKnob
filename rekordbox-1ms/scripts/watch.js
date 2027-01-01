// Hardware write-watch on one address; records the writing code and its callers.
const hits = [];
let target = null;
function arm(t) { try { t.setHardwareWatchpoint(0, target, 4, "w"); } catch (e) {} }
function where(p) {
  const m = Process.findModuleByAddress(p);
  const s = DebugSymbol.fromAddress(p);
  return `${p} ${m ? m.name + "+0x" + p.sub(m.base).toString(16) : "?"} ${s.name || ""}`;
}
Process.setExceptionHandler(d => {
  if (d.type !== "breakpoint" && d.type !== "single-step" && !String(d.type).includes("watch")) return false;
  const tid = Process.getCurrentThreadId();
  const t = Process.enumerateThreads().find(x => x.id === tid);
  if (t) t.unsetHardwareWatchpoint(0);
  if (hits.length < 40) {
    hits.push({
      type: d.type, before: target.readFloat(),
      pc: where(d.context.pc), lr: where(d.context.lr),
      bt: Thread.backtrace(d.context, Backtracer.FUZZY).slice(0, 8).map(where),
    });
  }
  setTimeout(() => { if (t) arm(t); }, 50);   // re-arm after the write finishes
  return true;
});
rpc.exports = {
  watch(addr) {
    target = ptr(addr);
    for (const t of Process.enumerateThreads()) arm(t);
    return Process.enumerateThreads().length;
  },
  hits() { return hits; },
  stop() { for (const t of Process.enumerateThreads()) { try { t.unsetHardwareWatchpoint(0); } catch (e) {} } },
};
