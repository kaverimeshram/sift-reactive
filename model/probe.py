"""Writes probe.txt (R flagged, . not) and asserts monotonicity of the integer model on the grid and on random points."""
import json,os,random,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from infer_int import infer
H=os.path.dirname(os.path.abspath(__file__)); W=json.load(open(os.path.join(H,'weights.json'))); T=W['threshold']
assert all(v>=0 for r in W['W1'] for v in r[:3]) and all(v>=0 for v in W['W2'])
U=[3000,5000,7000,8000,9000,9500,9800,10000]; D=[0,2000,5000]; P=[0,2000,20000,50000]; L=8600
f=lambda u,d,p:infer([u,d,p,L],W)>=T
lines=['lltv_bps=%d  columns: util_bps %s ; R=flagged .=not'%(L,U)]
for p in P:
    for d in D: lines.append('premium=%5d delta=%4d  '%(p,d)+' '.join('R' if f(u,d,p) else '.' for u in U))
open(os.path.join(H,'probe.txt'),'w').write('\n'.join(lines)+'\n')
for p in P:
    for d in D:
        r=[f(u,d,p) for u in U]; assert r==sorted(r),('util',p,d)
for u in U:
    for p in P:
        r=[f(u,d,p) for d in D]; assert r==sorted(r),('delta',u,p)
for u in U:
    for d in D:
        r=[f(u,d,p) for p in P]; assert r==sorted(r),('prem',u,d)
random.seed(1)
for _ in range(20000):
    x=[random.randint(0,10000),random.randint(-10000,10000),random.randint(-5000,50000),random.randint(3000,9800)]
    o=infer(x,W)
    for i,s in ((0,500),(1,500),(2,2000)):
        y=list(x); y[i]+=random.randint(1,s); assert infer(y,W)>=o,(x,i)
print('monotone ok'); print('\n'.join(lines))
