import sys,time,itertools,numpy as np, importlib, model as Z
from model import P,place,S
RES=.08
def raster(loops,x0,y0,nx,ny):
    m=np.zeros((nx,ny),bool); xs=x0+np.arange(nx)*RES; ys=y0+np.arange(ny)*RES
    for L in loops:
        if L[0]=='c': m|=(xs[:,None]-L[1])**2+(ys[None]-L[2])**2<=L[3]**2; continue
        k=np.zeros((nx,ny),bool)      # scanline even-odd along y for each x column
        pts=np.array(L)
        for (ax,ay),(bx,by) in zip(pts,np.roll(pts,-1,0)):
            if ax==bx: continue
            lo,hi=sorted((ax,bx)); i0=int(np.ceil((lo-x0)/RES-1e-9)); i1=int(np.ceil((hi-x0)/RES-1e-9)); i=np.arange(max(i0,0),min(i1,nx))
            if len(i)==0: continue
            yc=ay+(xs[i]-ax)/(bx-ax)*(by-ay); j=np.clip(np.ceil((yc-y0)/RES),0,ny).astype(int)
            ok=j<ny; np.logical_xor.at(k,(i[ok],j[ok]),True)
        m|=np.logical_xor.accumulate(k,1)
    return m
class Solid:
    def __init__(s,ops):
        s.ops=[]; lo=np.full(3,1e9); hi=-lo
        for kind,pl,o,h,a,b,_ in ops:
            q=np.array([p for L in o for p in ([(L[1]-L[3],L[2]-L[3]),(L[1]+L[3],L[2]+L[3])] if L[0]=='c' else L)]); mn=q.min(0)-2*RES; mx=q.max(0)+2*RES
            n=np.ceil((mx-mn)/RES).astype(int)+1; m=raster(o,*mn,*n)&~raster(h,*mn,*n); s.ops.append((kind,pl,mn,m,a,b))
            if kind=='add':
                l,u=((mn[0],mn[1],a),(mx[0],mx[1],b)) if pl=='Z' else ((a,mn[0],mn[1]),(b,mx[0],mx[1])); lo=np.minimum(lo,l); hi=np.maximum(hi,u)
        s.lo,s.hi=lo,hi
    def inside(s,p):
        r=np.zeros(len(p),bool)
        for kind,pl,mn,m,a,b in s.ops:
            u,v,w=(p[:,0],p[:,1],p[:,2]) if pl=='Z' else (p[:,1],p[:,2],p[:,0])
            i=np.rint((u-mn[0])/RES).astype(int); j=np.rint((v-mn[1])/RES).astype(int); ok=(w>=a)&(w<=b)&(i>=0)&(j>=0)&(i<m.shape[0])&(j<m.shape[1]); t=np.zeros(len(p),bool); t[ok]=m[i[ok],j[ok]]
            r=(r|t) if kind=='add' else (r&~t)
        return r
SOL={k:Solid(v['ops']) for k,v in P.items()}
def grid(lo,hi,h):
    ax=[np.arange(l+h/2,u,h) for l,u in zip(lo,hi)]
    if any(len(a)==0 for a in ax): return np.zeros((0,3)),None
    g=np.meshgrid(*ax,indexing='ij'); return np.stack([a.ravel() for a in g],1),g[0].shape
def wbox(sol,m):
    c=np.array(list(itertools.product(*zip(sol.lo,sol.hi)))); w=c@m[:3,:3].T+m[:3,3]; return w.min(0),w.max(0)
def clash(q,h=.3,skip=()):
    R=[]; N=list(q); B={n:wbox(SOL[q[n][0]],q[n][1]) for n in N}; I={n:np.linalg.inv(q[n][1]) for n in N}
    for a,b in itertools.combinations(N,2):
        lo=np.maximum(B[a][0],B[b][0]); hi=np.minimum(B[a][1],B[b][1])
        if (hi-lo<.02).any(): continue
        g,_=grid(lo,hi,h) if min(hi-lo)>h else grid(lo,hi,max(min(hi-lo)/2,.05))
        if len(g)==0: continue
        if len(g)>3e6: g=g[::int(len(g)/3e6)+1]
        x=SOL[q[a][0]].inside(g@I[a][:3,:3].T+I[a][:3,3]); g=g[x]
        if len(g)==0: continue
        y=SOL[q[b][0]].inside(g@I[b][:3,:3].T+I[b][:3,3]); g=g[y]
        if len(g): R.append((a,b,len(g)*h**3,g.min(0).round(1).tolist(),g.max(0).round(1).tolist()))
    return R
def volume(k,h=.5):
    g,sh=grid(SOL[k].lo,SOL[k].hi,h); m=SOL[k].inside(g).reshape(sh); v=m.sum()*h**3
    lab=np.zeros(sh,bool); i=np.argwhere(m)[0]; lab[tuple(i)]=1; n=0      # flood fill: one piece?
    while True:
        e=lab.copy()
        for ax in range(3):
            for d in (1,-1):
                r=np.roll(lab,d,ax); sl=[slice(None)]*3; sl[ax]=0 if d==1 else -1; r[tuple(sl)]=0; e|=r
        e&=m; c=e.sum()
        if c==n: break
        lab,n=e,c
    return v,n*h**3/v
if __name__=='__main__':
    tot=0
    for k,v in P.items():
        vol,one=volume(k); ex=SOL[k].hi-SOL[k].lo; g=vol/1000*1.24; q=v.get('qty',1)
        if v['how']=='3D print': tot+=g*q
        print(f"{k:24s} {v['how']:11s} x{q} size {ex.round(1)} vol {vol/1000:6.1f} cm3 solid {g:5.1f} g  one-piece {one:.3f}")
    print('printed, fully solid: %.0f g'%tot)
    for pose in [dict(),dict(lift=10)]:
        print(pose)
        for r in clash(place(**pose)): print('   ',r)
