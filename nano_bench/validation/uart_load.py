"""Opt-in Nano 0.9 UART load check. Opening COM resets crank; isolated bench only."""
import argparse
import json
from pathlib import Path
import sys
import time
from dataclasses import asdict
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host.bench_client import BenchClient, decode_adc_event


def run(c, period, seconds):
    timings = []
    events = gaps = flags = wrong_order = timeouts = 0
    prev = None
    def drain():
        nonlocal events, gaps, flags, wrong_order, prev
        while c.events:
            event = decode_adc_event(c.get_event())
            if prev is not None:
                gaps += (event.sample_number - prev.sample_number - 1) & 0xffffffff
                wrong_order += event.channel == prev.channel
            events += 1
            flags += bool(event.flags)
            prev = event
    c.events.clear()
    before = c.status()
    bad = c.bad_frames
    host_drops = c.event_drops
    if period:
        c.nano_adc_stream_start(period, (6, 7))
    start = time.monotonic()
    try:
        while time.monotonic() - start < seconds:
            t = time.monotonic()
            try:
                if len(timings) % 2:
                    sync = c.sync_get()
                    assert not sync.high
                else:
                    status = c.status()
                    assert status.crank_running and status.rpm == 1000
            except TimeoutError:
                timeouts += 1
                if timeouts >= 3:
                    break
            else:
                timings.append(1000 * (time.monotonic()-t))
            drain()
    finally:
        if period:
            c.nano_adc_stream_stop()
    after = c.status()
    drain()
    assert not after.stream_running
    timings.sort()
    errors = {k: v - getattr(before, k) for k,v in asdict(after).items()
              if k in ('rx_errors','adc_missed','tx_dropped','i2c_errors')}
    print(json.dumps(dict(period_us=period, seconds=round((after.uptime_us-before.uptime_us)/1e6,3),
              replies=len(timings), timeouts=timeouts, events=events, gaps=gaps,
              bad_frames=c.bad_frames-bad, flags=flags, wrong_order=wrong_order, host_drops=c.event_drops-host_drops,
              rtt_ms=[round(timings[int((len(timings)-1)*q)],3) for q in (.5,.99,1)] if timings else [],
              **errors)),flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',required=True)
    p.add_argument('--seconds',type=float,default=3)
    p.add_argument('--periods',type=int,nargs='+',default=[0,10000,5000,1000])
    args=p.parse_args()
    with BenchClient(args.port,timeout=.25,retries=0) as c:
        print(c.hello(),c.status(),flush=True)
        if not c.hello().capabilities & 0x800 or c.status().stream_running or c.sync_get().high:
            raise RuntimeError('need idle SYNC-capable board')
        for period in args.periods:
            run(c,period,args.seconds)
        print(c.status())
