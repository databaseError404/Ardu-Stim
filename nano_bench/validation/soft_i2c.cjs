// Run from nano_bench. Arguments: baseline and candidate flat AVR flash binaries.
const a = require("avr8js"),
  fs = require("fs"),
  assert = require("node:assert/strict");
const framesByRpm = JSON.parse(
  require("node:child_process").execFileSync(
    "python",
    [
      "-c",
      `
from host.bench_client import Frame, encode_frame
import json,struct
frames={}
for rpm in (1000,20000):
    start=list(encode_frame(Frame(1,1,49,struct.pack('<H',rpm))))
    frames[str(rpm)]=[start]+[list(encode_frame(Frame(1,i,16,bytes([6+i%2,0xbc,10])))) for i in range(2,502)]
    frames['u'+str(rpm)]=[start]+[list(encode_frame(Frame(1,i,17,bytes([3+i%2])))) for i in range(2,502)]
print(json.dumps(frames))
`,
    ],
    { encoding: "utf8" },
  ),
);
console.log("rpm mode edges gaps maxErrorCycles replies writes stalled");
for (const spacing of [160, 320]) {
  console.log("RX spacing (cycles):", spacing);
  for (const rpm of [1000, 20000])
    for (const mode of [
      "base",
      "idle",
      "uart",
      "reject",
      "ack",
      "nack",
      "stuck",
    ]) {
      const code = new Uint16Array(16384);
      new Uint8Array(code.buffer).set(
        fs.readFileSync(
          ["base", "uart", "reject"].includes(mode)
            ? process.argv[2]
            : process.argv[3],
        ),
      );
      const c = new a.CPU(code),
        b = new a.AVRIOPort(c, a.portBConfig),
        d = new a.AVRIOPort(c, a.portDConfig),
        u = new a.AVRUSART(c, a.usart0Config, 16000000);
      new a.AVRTimer(c, a.timer0Config);
      new a.AVRTimer(c, a.timer1Config);
      const edges = [],
        frames = framesByRpm[mode === "uart" ? "u" + rpm : rpm],
        res = [];
      let lastTx = 0,
        next = 50000,
        i = 0,
        j = 0,
        ddr = 0,
        n = 0,
        bits = "",
        writes = 0,
        rx = [];
      d.setPin(4, true);
      d.setPin(5, mode !== "stuck");
      b.addListener((v, o) => {
        if ((v ^ o) & 1) edges.push(c.cycles);
      });
      u.onByteTransmit = (x) => {
        rx.push(x);
        if (!x) {
          res.push(rx);
          rx = [];
          next = c.cycles + 1200;
        }
      };
      while (c.cycles < 4000000) {
        if (
          c.cycles >= next &&
          i < frames.length &&
          (i === 0 || !["base", "idle"].includes(mode)) &&
          !u.rxBusy
        ) {
          next = c.cycles + spacing;
          u.writeByte(frames[i][j++]);
          if (j === frames[i].length) {
            i++;
            j = 0;
            lastTx = c.cycles;
            next = Infinity;
          }
        }
        a.avrInstruction(c);
        c.tick(); // DDRD bits 4/5: released lines read high unless the slave pulls low.
        let v = c.data[42] & 48;
        if (v !== ddr) {
          if (v === 16 && ddr === 0) {
            n = 0;
            bits = "";
          }
          if (v & 32 && !(ddr & 32))
            d.setPin(4, !(mode === "ack" && n % 9 === 8));
          if (!(v & 32) && ddr & 32) {
            n++;
            if (n % 9) bits += v & 16 ? "0" : "1";
            if (n === 27) {
              assert.equal(parseInt(bits, 2), writes % 2 ? 0xc20abc : 0xc00abc);
              writes++;
            }
          }
          ddr = v;
        }
      }
      const t = rpm === 1000 ? 1667 * 8 : 667;
      let max = 0,
        gaps = [];
      for (let k = 1; k < edges.length; k++) {
        if (edges[k - 1] < 100000) continue;
        let delta = edges[k] - edges[k - 1];
        let gap = delta > 3 * t;
        if (gap) gaps.push(k);
        max = Math.max(max, Math.abs(delta - (gap ? 5 : 1) * t));
      }
      const stalled = next === Infinity && c.cycles - lastTx > 80000;
      console.log(
        rpm,
        mode,
        edges.length,
        gaps.length,
        max,
        res.length,
        writes,
        stalled,
      );
      assert.equal(gaps.length, rpm === 1000 ? 4 : 81);
      assert(gaps.every((g, k) => !k || g - gaps[k - 1] === 68));
      assert(max < t / 4);
      if (mode === "ack") assert(writes > 0);
      if (["ack", "nack", "stuck", "reject"].includes(mode)) {
        assert(res.length > 1);
        for (const [index, reply] of res.slice(1).entries()) {
          const raw = [];
          for (let pos = 0; pos < reply.length - 1; ) {
            const count = reply[pos++];
            for (let j = 1; j < count; j++) raw.push(reply[pos++]);
            if (pos < reply.length - 1) raw.push(0);
          }
          assert.equal(raw[6], { ack: 0, nack: 5, stuck: 7, reject: 4 }[mode]);
          if (mode === "ack") assert.equal(raw[7], 6 + (index % 2));
        }
      }
      if (spacing === 320) assert(!stalled);
    }
}
