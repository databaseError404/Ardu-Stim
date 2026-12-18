// Ideal loopback, not an electrical model. Run from nano_bench with candidate .bin.
const a = require("avr8js"),
  assert = require("node:assert/strict");
const program = new Uint16Array(16384);
new Uint8Array(program.buffer).set(require("fs").readFileSync(process.argv[2]));
const requests = JSON.parse(
  require("node:child_process").execFileSync(
    "python",
    [
      "-c",
      `
from host.bench_client import Frame,encode_frame
import json,struct
frames=[]
def add(cmd,fmt,*args):
    frames.append(list(encode_frame(Frame(1,len(frames)+1,cmd,struct.pack('<'+fmt,*args)))))
ids=(3,4,6,7)
for i in ids: add(16,'BH',i,2048)
add(33,'BBI',5,15,5000)
for i,mv in zip(ids,(2000,3000,1500,3500)): add(64,'BHHH',i,mv,5000,128)
add(16,'BH',6,0)
for i in ids: add(65,'B',i)
add(34,'B',5)
for i in ids: add(65,'B',i)
print(json.dumps(frames))
`,
    ],
    { encoding: "utf8" },
  ),
);
const c = new a.CPU(program),
  d = new a.AVRIOPort(c, a.portDConfig),
  b = new a.AVRIOPort(c, a.portBConfig),
  u = new a.AVRUSART(c, a.usart0Config, 110000000),
  adc = new a.AVRADC(c, a.adcConfig),
  tw = new a.AVRTWI(c, a.twiConfig, 110000000);
new a.AVRTimer(c, a.timer0Config);
new a.AVRTimer(c, a.timer1Config);
let channel,
  bytes = [];
tw.eventHandler = {
  start() {
    tw.completeStart();
  },
  stop() {
    tw.completeStop();
  },
  connectToSlave(addr) {
    channel = 7 - (addr - 96);
    bytes = [];
    tw.completeConnect(true);
  },
  writeByte(v) {
    bytes.push(v);
    if (bytes.length === 2)
      adc.channelValues[channel] = (5 * (bytes[0] * 256 + v)) / 4096;
    tw.completeWrite(true);
  },
};
const overlap = process.argv.includes("--overlap");
let deadline,
  retries = 0,
  retried = false;
let rx = [],
  next = 50000,
  i = 0,
  j = 0,
  ddr = 0,
  n = 0,
  bits = 0,
  events = 0,
  edges = [],
  results = [];
b.addListener((v, o) => {
  if ((v ^ o) & 1) edges.push(c.cycles);
});
d.setPin(4, true);
d.setPin(5, true);
u.onByteTransmit = (x) => {
  if (x) {
    rx.push(x);
    return;
  }
  const raw = [];
  for (let p = 0; p < rx.length; ) {
    const count = rx[p++];
    for (let k = 1; k < count; k++) raw.push(rx[p++]);
    if (p < rx.length) raw.push(0);
  }
  rx = [];
  const packet = Buffer.from(raw);
  if (raw[1] === 3) {
    assert.equal(raw[6], 5);
    assert.equal(raw[7], [6, 7, 0, 1][events % 4]);
    assert.equal(raw[18], 0);
    events++; // Schedule commands between four-event bursts, except for settling time.
    if (
      (!overlap || retried) &&
      events % 4 === 0 &&
      (i !== 10 || retried) &&
      j === 0 &&
      next !== Infinity
    )
      next = c.cycles + 2000;
    return;
  }
  assert.equal(packet.readUInt16LE(2), i);
  assert.equal(raw[6], i === 10 ? 8 : 0, `request ${i}: status ${raw[6]}`);
  if (raw[4] === 65) {
    assert.equal(raw[7], i < 15 ? 1 : 0);
    if (i < 15) {
      const target = packet.readUInt16LE(8),
        actual = packet.readUInt16LE(10);
      assert(Math.abs(target - actual) <= 1);
      assert.equal(target, [409, 614, 307, 716][results.length]);
      results.push(actual);
    }
  }
  retried = false;
  next =
    c.cycles +
    (i === 10 ? 1600000 : !overlap && i >= 5 && i < 15 ? 80000 : 4000);
};
while (c.cycles < 10000000) {
  if (next === Infinity && c.cycles > deadline) {
    assert(!retried, `no response after retry: ${i}`);
    // Repeat exactly the same bytes and sequence, between event bursts.
    retries++;
    retried = true;
    i--;
    requests[i].unshift(0); // Client sends a COBS delimiter before the identical retry.
    next = c.cycles + 80000;
  }
  if (c.cycles >= next && i < requests.length && !u.rxBusy) {
    next = c.cycles + 320;
    u.writeByte(requests[i][j++]);
    if (j === requests[i].length) {
      i++;
      j = 0;
      deadline = c.cycles + 400000; // 25 ms simulated timeout
      next = Infinity;
    }
  }
  a.avrInstruction(c);
  c.tick();
  const v = c.data[42] & 48;
  if (v !== ddr) {
    if (v === 16 && ddr === 0) {
      n = bits = 0;
    }
    if (v & 32 && !(ddr & 32)) d.setPin(4, n % 9 !== 8);
    if (!(v & 32) && ddr & 32) {
      n++;
      if (n % 9) bits = bits * 2 + (v & 16 ? 0 : 1);
      if (n === 27) {
        const ch = (bits >> 17) - 96;
        assert(ch === 0 || ch === 1);
        adc.channelValues[1 - ch] = (5 * (bits & 4095)) / 4096;
      }
    }
    ddr = v;
  }
}
assert(i === requests.length && next !== Infinity);
assert(events >= 80);
assert.equal(results.length, 4);
const gaps = edges.flatMap((e, k) =>
  k && e - edges[k - 1] > 40000 ? [k] : [],
);
assert(gaps.length >= 4 && gaps.every((g, k) => !k || g - gaps[k - 1] === 68));
const jitter = Math.max(
  ...edges
    .slice(1)
    .map((e, k) =>
      Math.abs(e - edges[k] - 13336 * (gaps.includes(k + 1) ? 5 : 1)),
    ),
);
assert(jitter < 667);
console.log({ retries, events, results, gaps, jitter });
