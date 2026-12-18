// Run from nano_bench with the candidate flat flash .bin and avr8js 0.21.0.
const a = require("avr8js"),
  assert = require("node:assert/strict");
const flash = new Uint16Array(16384);
new Uint8Array(flash.buffer).set(require("fs").readFileSync(process.argv[2]));
const python = (script, input) =>
  require("node:child_process").execFileSync("python", ["-c", script], {
    input,
    encoding: "utf8",
  });
for (const rpm of [1000, 20000]) {
  const frames = JSON.parse(
    python(`
from host.bench_client import Frame,encode_frame
import json,struct
pulse=struct.pack('<IB',5000,3)
items=[(49,struct.pack('<H',${rpm})),(83,b''),(81,b''),(82,b''),(84,pulse),(84,pulse),(82,b''),(83,b''),(84,pulse),(80,b''),(83,b'')]
print(json.dumps([list(encode_frame(Frame(1,5 if i==6 else i,cmd,data))) for i,(cmd,data) in enumerate(items,1)]))`),
  );
  const c = new a.CPU(flash),
    d = new a.AVRIOPort(c, a.portDConfig),
    b = new a.AVRIOPort(c, a.portBConfig),
    u = new a.AVRUSART(c, a.usart0Config, 16000000);
  new a.AVRTimer(c, a.timer0Config);
  new a.AVRTimer(c, a.timer1Config);
  let sync = [],
    crank = [],
    rx = [],
    replies = [],
    i = 0,
    j = 0,
    next = 50000;
  d.addListener((v, o) => {
    if ((v ^ o) & 64) sync.push(c.cycles);
    assert.equal(v & 4, 0);
  });
  b.addListener((v, o) => {
    if ((v ^ o) & 1) crank.push(c.cycles);
  });
  u.onByteTransmit = (x) => {
    rx.push(x);
    if (!x) {
      replies.push(rx);
      rx = [];
      next = c.cycles + (i === 7 ? 500000 : i === 10 ? 200000 : 5000);
    }
  };
  while (c.cycles < 4000000) {
    if (c.cycles >= next && i < frames.length && !u.rxBusy) {
      next = c.cycles + 320;
      u.writeByte(frames[i][j++]);
      if (j === frames[i].length) {
        i++;
        j = 0;
        next = Infinity;
      }
    }
    a.avrInstruction(c);
    c.tick();
  }
  assert.equal(replies.length, frames.length);
  python(
    `
from host.bench_client import decode_frame
import json,sys,struct
r=[decode_frame(bytes(x)) for x in json.load(sys.stdin)]
assert [x.payload[0] for x in r]==[0]*6+[8]+[0]*4
assert r[4]==r[5]
for k,high,left in [(1,0,0),(2,1,0),(3,0,0),(4,1,3),(7,0,0),(8,1,3),(9,0,0),(10,0,0)]:
    h,n,edge,now=struct.unpack('<BBII',r[k].payload[1:]);assert (h,n)==(high,left) and edge<=now
`,
    JSON.stringify(replies),
  );
  assert.equal(sync.length, 10); // ON, TOGGLE, 3 full pulses, 1 aborted
  const widths = sync.slice(3, 8).map((t, k) => (t - sync[k + 2]) / 16);
  assert(widths.every((us) => us >= 4996 && us < 5250));
  assert(sync[9] - sync[8] < 80000);
  const t = rpm === 1000 ? 13336 : 667,
    gaps = [];
  let jitter = 0;
  for (let k = 1; k < crank.length; k++) {
    if (crank[k - 1] < 100000) continue;
    const dt = crank[k] - crank[k - 1],
      gap = dt > 3 * t;
    if (gap) gaps.push(k);
    jitter = Math.max(jitter, Math.abs(dt - t * (gap ? 5 : 1)));
  }
  assert.equal(gaps.length, rpm === 1000 ? 4 : 81);
  assert(gaps.every((g, k) => !k || g - gaps[k - 1] === 68));
  assert(jitter < t / 4);
  console.log({ rpm, widths, jitter, edges: crank.length });
}
