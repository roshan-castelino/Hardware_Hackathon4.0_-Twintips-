from check import *; import itertools
seen={}; n=0
SK={frozenset(('Rack motor 1','Rack gear 1')),frozenset(('Rack motor 2','Rack gear 2')),frozenset(('Table motor','Table gear')),frozenset(('Swing motor','Swing gear')),frozenset(('Lift servo','Lift gear'))}  # gear on its own shaft
Rr=[(138,62),(62,138),(70.6,62),(62,70.6),(138,129.4),(129.4,138),(111.9,83.6),(100,91.4)]
for lift in(0,5,10):
    for sw in(-25,-12,0,12,25):
        for r1,r2 in Rr[(n%2)::2] if lift==5 else Rr:
            n+=1
            for a,b,v,lo,hi in clash(place(table=(n*37)%360,lift=lift,swing=sw,r1=r1,r2=r2),h=.4):
                if frozenset((a,b)) in SK: continue
                k=(a,b); 
                if v>seen.get(k,(0,))[0]: seen[k]=(round(v,2),lo,hi,(lift,sw,r1,r2))
print(n,'poses'); [print(k,v) for k,v in seen.items()]
