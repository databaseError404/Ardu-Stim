import subprocess,time,zipfile,statistics,sys,pathlib
from host.bench_client import BenchClient
rpm=int(sys.argv[1]);rate=8;pitch=60e6/rpm/36
with BenchClient('COM140',retries=1,timeout=.15) as b:
 h=b.hello();print(h,b.status());assert h.fw_minor==6 and b.scan()==[96,97]
 try:
  print(b.crank_set_rpm(rpm));time.sleep(.12);assert b.status().rpm==rpm
  for mode in ('idle','load'):
   if mode=='load':b.set_output(3,2048);b.set_output(4,2048);b.nano_adc_stream_start(5000)
   f=f'{sys.argv[2]}-{rpm}-{mode}.sr';assert not pathlib.Path(f).exists();n=0
   p=subprocess.Popen([r'C:\Program Files\sigrok\sigrok-cli\sigrok-cli.exe','-d','fx2lafw','-c',f'samplerate={rate*1000000}','-C','D0,D1,D2,D3,D4,D5,D6,D7','--samples','1600000','-o',f]);start=time.monotonic()
   while p.poll() is None:
    if time.monotonic()-start>8:p.kill();raise TimeoutError()
    if mode=='load':
     if n%20==0:
      v=4000 if n%40 else 1000
      for i,m in [(3,v),(4,5000-v)]:assert b.regulate(i,m,step=32)[0]==1
     n+=1;b.get_event(timeout=.02);b.get_event(timeout=.02)
    else:time.sleep(.005)
   assert p.returncode==0
   if mode=='load':print([b.regulator_status(i) for i in (3,4)]);b.nano_adc_stream_stop()
   print(mode,n,b.status())
   with zipfile.ZipFile(f) as z:d=b''.join(z.read(k) for k in z.namelist() if k.startswith('logic'))
   assert len(d)==1600000
   for bit in (1,2):
    e=[i for i in range(1,len(d)) if d[i]&bit and not d[i-1]&bit];t=[(y-x)/rate for x,y in zip(e,e[1:])];g=[i for i,v in enumerate(t) if v>2*pitch];print(bit,'teeth',set(y-x for x,y in zip(g,g[1:])))
    for a in [[v for v in t if v<=2*pitch],[t[i] for i in g],[(e[y]-e[x])/rate for x,y in zip(g,g[1:])]]:print(len(a),min(a),round(statistics.mean(a),4),max(a),round(statistics.pstdev(a),4))
 finally:
  b.crank_set_rpm(1000);b.nano_adc_stream_stop();b.set_output(3,2048);b.set_output(4,2048);print(b.status())
