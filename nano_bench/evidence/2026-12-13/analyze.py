import sys,zipfile,statistics as st,re,collections,itertools
for f in sys.argv[1:]:
 rpm=int(re.search(r'-(\d+)-(load|idle)',f)[1]);pitch=60e6/rpm/36
 with zipfile.ZipFile(f) as z:d=b''.join(z.read(k) for k in z.namelist() if k.startswith('logic'))
 assert len(d)==1600000
 e=[[],[]];n=0;bad=0;longest=0
 for k,g in itertools.groupby(d):
  l=len(bytes(g));
  if k&3 in (0,3):bad+=l;longest=max(l,longest)
  for i in [0,1]:
   if n and (k^prev)&(1<<i):e[i].append(n)
  prev=k;n+=l
 print(f,'same samples',bad,'longest',longest,'skew',max(abs(x-y) for x,y in zip(*e))/8 if len(e[0])==len(e[1]) else 'edge mismatch')
 for i in (0,1):
  a=e[0][i::2];t=[(y-x)/8 for x,y in zip(a,a[1:])];g=[j for j,v in enumerate(t) if v>pitch*2];r=[(a[y]-a[x])/8 for x,y in zip(g,g[1:])];v=[x for x in t if x<pitch*2];print('D0',int(bool(d[a[0]]&1)),len(v),min(v),max(v),max(v)-min(v),round(st.pstdev(v),3),set(y-x for x,y in zip(g,g[1:])),round(60e6/st.mean(r),2))
