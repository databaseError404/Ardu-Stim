import csv,sys,time,json
from host.bench_client import BenchClient,decode_adc_event
with open(sys.argv[1]) as f: rows=[tuple(map(int,r)) for r in list(csv.reader(f))[1:]]
ref=int(sys.argv[2]);assert 3000<=ref<=5500
for rpm,tps,map_mv,ms in rows:assert 500<=rpm<=10000 and 0<=min(tps,map_mv)<=max(tps,map_mv)<=ref and 300<=ms<=30000
with BenchClient('COM140',timeout=.15,retries=1) as b:
 h=b.hello();print(h);assert h.fw_minor==6 and b.scan()==[96,97]
 def sync():
  end=time.monotonic()+.2
  while time.monotonic()<end:
   x=decode_adc_event(b.get_event(timeout=.1))
   if x.channel==7:return
  raise TimeoutError()
 try:
  b.set_output(3,2048);b.set_output(4,2048);b.nano_adc_stream_start(10000)
  for rpm,tps,map_mv,ms in rows:
   sync();b.crank_set_rpm(rpm)
   for i,v in [(3,tps),(4,map_mv)]:
    sync();assert b.regulate(i,v,ref,128)[0]==1
   end=time.monotonic()+ms/1000
   while time.monotonic()<end:sync()
   data=[]
   for i in [3,4]:sync();data.append(b.regulator_status(i))
   sync();s=b.status();print(rpm,tps,map_mv,data,s,flush=True)
   if s.rpm!=rpm or not all(r[0]==1 and abs(r[1]-r[2])<=1 for r in data):raise RuntimeError('not settled')
 finally:
  try:b.crank_set_rpm(1000)
  finally:
   b.nano_adc_stream_stop();b.set_output(3,2048);b.set_output(4,2048);print(b.status())
