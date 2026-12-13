from host.bench_client import BenchClient,decode_adc_event
with BenchClient('COM140',retries=0) as b:
 print(b.hello());assert b.scan()==[96,97]
 try:
  b.set_output(3,2048);b.set_output(4,2048);assert b.scan()==[96,97]
  b.crank_set_rpm(10000);b.nano_adc_stream_start(5000);last=None
  for n in range(50):
   v=1000 if n%2 else 4000
   for i,x in [(3,v),(4,5000-v)]:assert b.regulate(i,x,step=128)[0]==1
   for j in range(60):
    a=decode_adc_event(b.get_event(timeout=.15));assert a.channel==6+j%2 and not a.flags and (last is None or a.sample_number==last+1);last=a.sample_number
   rows=[b.regulator_status(i) for i in [3,4]];print(n,rows)
   assert all(r[0]==1 and abs(r[1]-r[2])<=1 for r in rows)
  print('PASS',b.status())
 finally:
  b.crank_set_rpm(1000);b.nano_adc_stream_stop();b.set_output(3,2048);b.set_output(4,2048);print(b.scan(),b.status())
