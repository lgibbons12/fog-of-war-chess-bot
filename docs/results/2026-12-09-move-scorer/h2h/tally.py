import math
s={}
for l in open('/root/work/h2h/results.txt'):
    p=l.split(); w,b,r=p[1],p[2],p[3].rstrip(':')
    opp=b if w=='ms' else w
    sc={'1-0':1,'0-1':0}.get(r,0.5)
    if w!='ms': sc=1-sc
    s.setdefault(opp,[]).append(sc)
for k,v in s.items():
    n=len(v);m=sum(v)/n;sd=math.sqrt(sum((x-m)**2 for x in v)/max(n-1,1))/math.sqrt(n)
    print(k,f"{sum(v)}/{n} = {m:.2f} ±{1.96*sd:.2f}")
