import math
R={'duck':2041,'Cranberry Lemon':1791,'frog':1774,'Magnus Monte Carlsen':1748,'RATIRL':1728,'Instructors':1713,'IDK':1568,'smusebots':1516,"baby there's no plane":1510,'Odin':1505,'Apricot Squad':1452,'ADARSH':1434,'Mu1tip13 @g3nt$':1415,'Prickly Bush':1381,'TA Baseline P':1263,'Shadow Strategy':1243,'441A':1102,'baseline.py':1000}
raw="""v12 Instructors L|v12 Instructors W|v12 Mu1tip13 @g3nt$ W|v12 Odin L|v12 Mu1tip13 @g3nt$ W|v12 Odin W|v11 Odin L|v11 Odin W|v11 Shadow Strategy W|v11 Mu1tip13 @g3nt$ W|v11 Shadow Strategy L|v11 Mu1tip13 @g3nt$ W|v11 RATIRL L|v11 RATIRL W|v11 Apricot Squad W|v11 baseline.py W|v11 Apricot Squad L|v11 baseline.py W|v11 441A W|v11 441A W|v11 baseline.py W|v11 baseline.py W|v11 Prickly Bush W|v11 Prickly Bush W|v11 frog L|v11 frog L|v11 TA Baseline P W|v11 ADARSH W|v11 TA Baseline P W|v11 ADARSH W|v11 smusebots W|v11 smusebots W|v11 Prickly Bush W|v11 duck L|v11 Prickly Bush W|v11 duck L|v11 IDK W|v11 IDK W|v11 Odin W|v11 Odin W|v11 Apricot Squad W|v11 Apricot Squad W|v11 Magnus Monte Carlsen W|v11 Magnus Monte Carlsen L|v11 Cranberry Lemon L|v11 Cranberry Lemon L|v11 baby there's no plane W|v11 baby there's no plane L"""
g=[(x[:3],x[4:-2],x[-1]) for x in raw.split('|')]
def perf(gs):
    if not gs: return None
    s=sum(1 for _,_,r in gs if r=='W'); n=len(gs); avg=sum(R[o] for _,o,_ in gs)/n
    # solve sum E = s
    lo,hi=500,3000
    for _ in range(60):
        mid=(lo+hi)/2; e=sum(1/(1+10**((R[o]-mid)/400)) for _,o,_ in gs)
        lo,hi=(mid,hi) if e<s else (lo,mid)
    return f"{s}-{n-s} n={n} avgopp={avg:.0f} perf={mid:.0f}"
for v in ['v11','v12']:
    gs=[x for x in g if x[0]==v]
    print(v,'ALL',perf(gs))
    for lo,hi,lab in [(0,1300,'<1300'),(1300,1600,'1300-1599'),(1600,1900,'1600-1899'),(1900,3000,'1900+')]:
        sub=[x for x in gs if lo<=R[x[1]]<hi]
        if sub: print('  ',lab,perf(sub), sorted(set((x[1],sum(1 for y in sub if y[1]==x[1] and y[2]=='W'),sum(1 for y in sub if y[1]==x[1])) for x in sub)))
