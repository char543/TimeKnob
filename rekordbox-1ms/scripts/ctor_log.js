// Logs how FX parameters get their limits. Changes nothing.
const base = Process.mainModule.base;
const counts = {}, seen = [];
function where(p) { const s = DebugSymbol.fromAddress(p); return s.name || p.toString(); }
function hook(off, label, named) {
  Interceptor.attach(base.add(off), {
    onEnter(args) {
      counts[label] = (counts[label] || 0) + 1;
      this.o = args[0]; this.name = named ? safe(args[1]) : "";
      this.caller = where(this.returnAddress);
      this.arg = label.startsWith("set") ? (label.endsWith("(int)") ? args[1].toInt32() : this.context.s0) : "";
    },
    onLeave() {
      const min = this.o.add(0x70).readFloat(), max = this.o.add(0x78).readFloat();
      if (((min >= 5 && min <= 20) || (max >= 3900 && max <= 4100)) && seen.length < 300)
        seen.push(`${label} ${this.name} arg=${this.arg} -> min ${min} max ${max} | from ${this.caller}`);
    },
  });
}
function safe(p) { try { return p.readUtf8String(); } catch (e) { return "?"; } }
hook(0x28cab20, "ctor(named,float)", true);
hook(0x28cad38, "ctor(float)", false);
hook(0x28cc6ec, "setMin(float)", false);
hook(0x28cd4a4, "setMin(int)", false);
hook(0x28cbfe8, "setMax(float)", false);
hook(0x28ccda0, "setMax(int)", false);
rpc.exports = { result() { return { counts, seen }; } };
