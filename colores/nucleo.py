"""Copiar colores: toda edición se resume en un cubo de color (LUT) que se aplica a la foto entera."""
import numpy as np
M=np.array([[.4124,.2126,.0193],[.3576,.7152,.1192],[.1805,.0722,.9505]]); MI=np.linalg.inv(M); BL=np.array([.9505,1,1.089])
def lab(a):
    a=np.asarray(a,float)/255; a=np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4); x=a@M/BL
    f=np.where(x>.008856,np.cbrt(x),7.787*x+16/116); return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],-1)
def rgb(l):
    y=(l[...,0]+16)/116; f=np.stack([y+l[...,1]/500,y,y-l[...,2]/200],-1); x=np.where(f>.2069,f**3,(f-16/116)/7.787)*BL
    a=np.clip(x@MI,0,1); return np.where(a<=.0031308,a*12.92,1.055*a**(1/2.4)-.055)*255
N=17
def malla(n=N):
    v=np.linspace(0,255,n); return np.stack(np.meshgrid(v,v,v,indexing='ij'),-1)   # [r,g,b]
def aplicar(lut,a):
    """interpolación trilineal, para medir (la foto final usa Pillow)"""
    n=lut.shape[0]; s=np.asarray(a,float).reshape(-1,3)/255*(n-1); i=np.clip(s.astype(int),0,n-2); f=s-i; r=0
    for c in range(8):
        d=np.array([c>>2&1,c>>1&1,c&1]); r=r+np.prod(np.where(d,f,1-f),1)[:,None]*lut[tuple((i+d).T)]
    return r.reshape(np.shape(a))
def _raiz(c): w,v=np.linalg.eigh(c); return (v*np.sqrt(np.maximum(w,1e-6)))@v.T
def por_referencia(o,e,color=1.,piso=4.,tope=2.5):
    """Solo mirando la foto editada: reparte luces y colores como ella."""
    a,b=lab(o).reshape(-1,3),lab(e).reshape(-1,3); q=np.linspace(0,100,41); xa,xb=np.percentile(a[:,0],q),np.percentile(b[:,0],q)
    k=np.ones(5)/5; sua=lambda x:np.convolve(np.pad(x,2,'edge'),k,'valid'); xa,xb=sua(xa),sua(xb); xa=np.maximum.accumulate(xa+np.arange(41)*1e-3)
    xa=np.concatenate([[-1e-3],xa+1e-3,[max(100,xa[-1]+1)]]); xb=np.concatenate([[min(xb[0],xb[0]*.0)],xb,[max(xb[-1],min(100,xb[-1]+100-xa[-2]))]])
    A,B=a[:,1:],b[:,1:]; I=np.eye(2)*piso; ca,cb=np.cov(A.T)+I,np.cov(B.T)+I; s=_raiz(ca); si=np.linalg.inv(s); T=si@_raiz(s@cb@s)@si
    u,d,v=np.linalg.svd(T); T=(u*np.clip(d,1/tope,tope))@v
    g=lab(malla()); r=g.copy(); r[...,0]=np.interp(g[...,0],xa,xb); r[...,1:]=(1-color)*g[...,1:]+color*((g[...,1:]-A.mean(0))@T.T+B.mean(0)); return rgb(r)
def _med(l,c,q,anc,base):
    """color medio según la luz, suave; donde hay pocos datos tiende al color de la luz más cercana con datos"""
    b=np.clip((l/100*64).astype(int),0,63); h=np.bincount(b,minlength=64).astype(float); s=np.stack([np.bincount(b,c[:,i],64) for i in (0,1)],1)
    x=np.arange(64)*100/64+.78; K=np.exp(-.5*((q[:,None]-x)/anc)**2)+1e-3*np.exp(-np.abs(q[:,None]-x)/12); w=K@h; return (K@s+base*len(l)*1e-4)/(w+len(l)*1e-4)[:,None] if base is not None else (K@s)/w[:,None]
def tonos(a,b,mez):
    q=np.linspace(0,100,41); xa,xb=np.percentile(a,q),np.percentile(b,q); k=np.ones(5)/5; sua=lambda x:np.convolve(np.pad(x,2,'edge'),k,'valid'); xa,xb=sua(xa),sua(xb)
    xa=np.maximum.accumulate(xa+np.arange(41)*1e-3); Q=np.concatenate([[-1],xa,[max(100.,xa[-1]+1)]]); R=np.concatenate([[0],xb,[max(xb[-1],min(100,xb[-1]+100-xa[-1]))]])
    p=np.array([2,25,50,75,98]) ; u,v=np.percentile(a,p),np.percentile(b,p)
    f=lambda L:np.interp(L,Q,R)
    # versión suave: extremos + una sola gamma, sin importar cuánta foto ocupa cada tono
    lo,hi,lo2,hi2=u[0],max(u[4],u[0]+10),v[0],max(v[4],v[0]+5); m,m2=np.clip((a.mean()-lo)/(hi-lo),.05,.95),np.clip((b.mean()-lo2)/(hi2-lo2),.05,.95); g=np.clip(np.log(m2)/np.log(m),.5,2)
    def h(L): t=(L-lo)/(hi-lo); return np.where(t<0,lo2*np.clip(L,0,None)/max(lo,1e-3),np.where(t>1,hi2+(L-hi)*(100-hi2)/max(100-hi,1e-3)*min(1,.7),lo2+(hi2-lo2)*np.clip(t,0,1)**g))
    return lambda L:np.clip(mez*f(L)+(1-mez)*h(L),0,100)
def por_tonos(o,e,mez=.5,anc=8,piso=4.,tope=1.6,fz=1.):
    a,b=lab(o).reshape(-1,3),lab(e).reshape(-1,3); f=tonos(a[:,0],b[:,0],mez); g=lab(malla()); G=g.reshape(-1,3)
    qs=np.linspace(0,100,101); A=_med(a[:,0],a[:,1:],qs,anc,None); B=_med(b[:,0],b[:,1:],qs,anc,None); I2=lambda T,L:np.stack([np.interp(L,qs,T[:,i]) for i in (0,1)],-1)
    ra,rb=a[:,1:]-I2(A,a[:,0]),b[:,1:]-I2(B,b[:,0]); I=np.eye(2)*piso; ca,cb=np.cov(ra.T)+I,np.cov(rb.T)+I; s=_raiz(ca); si=np.linalg.inv(s); T=si@_raiz(s@cb@s)@si; u,d,v=np.linalg.svd(T); T=(u*np.clip(d,.15,tope))@v
    L2=f(G[:,0]); C=(G[:,1:]-I2(A,G[:,0]))@T.T+I2(B,L2); return rgb(np.concatenate([L2[:,None],C],1).reshape(g.shape))
def paleta(x):
    l=lab(x).reshape(-1,3); l=l[np.argsort(l[:,0])]; return np.stack([s[:,1:].mean(0) for s in np.array_split(l,3)])
def acuerdo(lut,o,e,d0=8.,d1=18.):
    """1 si aplicar ese cubo deja sombras, medios y luces del color de la referencia; 0 si va para otro lado"""
    D=np.sqrt(((paleta(np.clip(aplicar(lut,o),0,255))-paleta(e))**2).sum(1)).mean(); return float(np.clip((d1-D)/(d1-d0),0,1))
def _lap(x):
    r=np.zeros_like(x)
    for k in range(3): d=np.diff(x,axis=k); s=[slice(None)]*4; s[k]=slice(None,-1); t=[slice(None)]*4; t[k]=slice(1,None); r[tuple(s)]-=d; r[tuple(t)]+=d
    return r
def _pol(x):
    x=np.asarray(x,float).reshape(-1,3)/255; r,g,b=x.T; return np.stack([np.ones_like(r),r,g,b,r*r,g*g,b*b,r*g,g*b,r*b],1)
def aprender(pares,suave=.02,prior=None):
    """De antes y después: una base suave más una corrección por zona de color, donde hay datos."""
    X=np.concatenate([p[0].reshape(-1,3) for p in pares]).astype(float); Y=np.concatenate([p[1].reshape(-1,3) for p in pares]).astype(float)
    # fuera los bordes y lo que no coincide punto a punto
    ps=np.ones(len(X))
    for _ in range(2):
        P=_pol(X); W=np.linalg.solve((P*ps[:,None]).T@P+.002*len(X)*np.diag([0]+[.05]*3+[1]*6),(P*ps[:,None]).T@(Y-X)); r=Y-X-P@W; e=np.sqrt((r**2).sum(1)); ps=1/(1+(e/(2*np.median(e)+4))**2)
    G=malla(); base=np.clip(G+(_pol(G)@W).reshape(G.shape),-20,275)
    s=X/255*(N-1); i=np.clip(s.astype(int),0,N-2); f=s-i; w=np.zeros((N,)*3); m=np.zeros((N,)*3+(3,))
    for c in range(8):
        d=np.array([c>>2&1,c>>1&1,c&1]); p=np.prod(np.where(d,f,1-f),1)*ps; ix=tuple((i+d).T); np.add.at(w,ix,p); np.add.at(m,ix,p[:,None]*r)
    t=w.sum(); w=w/t*N**3; m=m/t*N**3; w1=w[...,None]
    A=lambda x:w1*x+suave*N*_lap(x)+.02*x
    x=np.zeros_like(m); z=m-A(x); p=z.copy(); zz=(z*z).sum()
    for _ in range(80):
        q=A(p); al=zz/max((p*q).sum(),1e-9); x+=al*p; z-=al*q; n=(z*z).sum(); p=z+n/zz*p; zz=n
        if n<1e-3: break
    return np.clip(base+x,0,255)
def dif(a,b): return float(np.sqrt(((lab(a)-lab(b))**2).sum(-1)).mean())
import re,hashlib
_COL=re.compile(r'^(Temperature|Tint|IncrementalT\w+|Contrast2012|Highlights2012|Shadows2012|Whites2012|Blacks2012|Dehaze|Vibrance|Saturation|(Hue|Saturation|Luminance)Adjustment\w+|ColorGrade\w+|SplitToning\w+|Parametric\w+|ShadowTint|(Red|Green|Blue)(Hue|Saturation)|ConvertToGrayscale|GrayMixer\w+|CameraProfile)$')
def ajustes(ruta):
    """Los ajustes de color de Lightroom que el JPG lleva adentro."""
    b=open(ruta,'rb').read(400000).decode('utf8','ignore'); c={k:v for k,v in re.findall(r'crs:([A-Za-z0-9]+)="([^"]*)"',b)}; cur=[re.sub(r'\s+','',x) for x in re.findall(r'<crs:ToneCurvePV2012\w*>(.*?)</crs:ToneCurvePV2012\w*>',b,re.S)]
    d={k:v for k,v in c.items() if _COL.match(k)}
    return (d,cur,c) if 'Exposure2012' in c else None
def firma(aj):
    f=lambda v:str(float(v)) if re.fullmatch(r'[+-]?[\d.]+',v) else v
    return hashlib.md5(repr((sorted((k,f(v)) for k,v in aj[0].items()),aj[1])).encode()).hexdigest()[:10]
