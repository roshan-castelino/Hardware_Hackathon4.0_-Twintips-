import sys; from check import *; from zlib import compress; import struct
COL={'Base plate':(120,126,134),'Turntable post':(150,156,164),'Lift tower':(150,156,164),'Turntable':(196,58,66),'Lift column':(226,146,52),'Arm body':(44,104,178),'Arm cover':(120,170,220),'Rack 1':(226,146,52),'Rack 2':(226,146,52),'Test PCB':(34,130,76),'Control PCB':(34,130,76)}
def png(fn,a):
    h,w,_=a.shape; raw=b''.join(b'\0'+a[i].tobytes() for i in range(h)); ch=lambda t,d: struct.pack('>I',len(d))+t+d+struct.pack('>I',__import__('zlib').crc32(t+d))
    open(fn,'wb').write(b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+ch(b'IDAT',compress(raw))+ch(b'IEND',b''))
def render(fn,q,view,px=.3,hide=(),step=.45,explode=None):
    v=np.array(view,float); v/=np.linalg.norm(v); r=np.cross([0,0,1],v); r/=np.linalg.norm(r); u=np.cross(v,r); B=np.stack([r,u,v])
    q={k:m for k,m in q.items() if k not in hide}; C={}
    for k,(p,m) in q.items():
        s=SOL[p]; c=np.array(list(itertools.product(*zip(s.lo,s.hi))))@m[:3,:3].T+m[:3,3]; w=c@B.T; C[k]=(w.min(0),w.max(0))
    lo=np.min([c[0] for c in C.values()],0)-8; hi=np.max([c[1] for c in C.values()],0)+8; W,H=((hi-lo)[:2]/px).astype(int)+1
    Zb=np.full((H,W),-1e9); Cb=np.zeros((H,W,3)); Cb[:]=(244,246,248)
    for k,(p,m) in q.items():
        a,b=C[k]; i0,j0=((a-lo)[:2]/px).astype(int); i1,j1=((b-lo)[:2]/px).astype(int)+1; I,Jy=np.meshgrid(np.arange(i0,i1),np.arange(j0,j1)); x=lo[0]+I*px; y=lo[1]+Jy*px; im=np.linalg.inv(m)
        live=np.ones(x.size,bool); X,Y=x.ravel(),y.ravel(); d=np.full(x.size,-1e9)
        for z in np.arange(b[2],a[2]-step,-step):
            idx=np.flatnonzero(live); 
            if not len(idx): break
            w=X[idx,None]*B[0]+Y[idx,None]*B[1]+z*B[2]; h=SOL[p].inside(w@im[:3,:3].T+im[:3,3]); d[idx[h]]=z; live[idx[h]]=False
        d=d.reshape(x.shape)        # refine is unnecessary: shading uses smoothed depth
        rows=H-1-Jy; cur=Zb[rows,I]; t=d>cur; col=COL.get(k) or next((v for kk,v in COL.items() if k.startswith(kk+' ')),None) or ((236,184,60) if 'gear' in k.lower() else (70,74,82) if 'motor' in k or 'servo' in k else (40,160,170) if 'Clamp' in k else (225,90,60) if 'cap' in k else (180,184,190))
        D=np.where(d<-1e8,np.nan,d); gx=np.nan_to_num(np.gradient(D,px*1.0,axis=1)) if D.shape[1]>2 else 0*D; gy=np.nan_to_num(np.gradient(D,px*1.0,axis=0)) if D.shape[0]>2 else 0*D
        n=np.stack([-gx,-gy,np.ones_like(D)],2); n/=np.linalg.norm(n,axis=2,keepdims=True); lum=np.clip(n@np.array([-.35,.55,.76]),0,1)*.6+.45
        cc=np.clip(np.array(col)*lum[...,None],0,255); Zb[rows[t],I[t]]=d[t]; Cb[rows[t],I[t]]=cc[t]
    Zs=np.where(Zb<-1e8,-200,Zb); e=np.zeros((H,W),bool); e[:,1:]|=abs(np.diff(Zs,axis=1))>3; e[1:]|=abs(np.diff(Zs,axis=0))>3; Cb[e]=Cb[e]*.45
    A=Cb; A=(A[:H//2*2,:W//2*2].reshape(H//2,2,W//2,2,3).mean((1,3))); png(fn,A.astype(np.uint8).copy(order='C')); print(fn,A.shape)
if __name__=='__main__':
    q=place(swing=0,lift=5,r1=112,r2=84); render('view1.png',q,(-.75,-1,.75),.16); render('view2.png',q,(.9,1,.6),.16)
    render('view3.png',q,(-.5,-1,.9),.16,hide=('Arm cover','Rack motor 1','Rack motor 2'))
