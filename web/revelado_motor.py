"""Simula los ajustes de Revelar de Lightroom para la vista previa. Es una aproximación, ajustada con las fotos de quien lo usa."""
import numpy as np
G = {"exp":1.0,"con":.5,"alt":.35,"som":.45,"bla":.25,"neg":.25,"sat":1.0,"int":.6,"hue":30.0,"psat":.5,"mez":30.0,"tin":.35,"base":0.0,"dh":.25}
L = np.array([.2126,.7152,.0722])
CAL=("RedHue","GreenHue","BlueHue","RedSaturation","GreenSaturation","BlueSaturation")
_ini={"RedHue":((0,.35,0),(0,0,0)),"GreenHue":((0,-.1,.1),(0,-.1,-.1)),"BlueHue":((0,0,0),(.05,-.35,0)),"RedSaturation":((.2,-.1,-.1),(0,0,0)),"GreenSaturation":((-.1,-.2,-.1),(-.1,-.2,-.1)),"BlueSaturation":((0,0,0),(-.1,-.1,.2))}
for k,m in _ini.items():
    for j in range(2):
        for i in range(3): G[f"{k}{i}{j}"]=m[j][i]
G.update(bc=0.0,bs=0.0,bsat=0.0,mc=1.0); G.pop("hue"); G.pop("psat")
def lin(x): return np.where(x<=.04045,x/12.92,((np.maximum(x,0)+.055)/1.055)**2.4)
def gam(x): return np.where(x<=.0031308,x*12.92,1.055*np.maximum(x,1e-9)**(1/2.4)-.055)
def num(s,k):
    try: return float(s.get(k,0) or 0)
    except (TypeError,ValueError): return 0.
def puntos(s,k):
    p=s.get(k)
    if not p or len(p)<2: return
    p=np.array([[float(a) for a in x.split(',')] for x in p])/255
    if len(p)==2 and np.allclose(p,[[0,0],[1,1]]): return
    return p
def curva(x,p):
    """Curva suave que no se pasa de los puntos (Hermite monótona)."""
    X,Y=p[:,0],p[:,1]; h=np.diff(X); h[h==0]=1e-6; d=np.diff(Y)/h; m=np.empty(len(X)); m[0],m[-1]=d[0],d[-1]
    m[1:-1]=np.where(d[:-1]*d[1:]>0,2*d[:-1]*d[1:]/(d[:-1]+d[1:]+1e-12),0)
    x=np.clip(x,X[0],X[-1]); i=np.clip(np.searchsorted(X,x,side='right')-1,0,len(h)-1); t=(x-X[i])/h[i]
    return (2*t**3-3*t*t+1)*Y[i]+(t**3-2*t*t+t)*h[i]*m[i]+(3*t*t-2*t**3)*Y[i+1]+(t**3-t*t)*h[i]*m[i+1]
def hsv(x):
    M,m=x.max(-1),x.min(-1); c=M-m; e=c+1e-9; r,g,b=x[...,0],x[...,1],x[...,2]
    h=np.where(M==r,((g-b)/e)%6,np.where(M==g,(b-r)/e+2,(r-g)/e+4))*60
    return h,c,M
def color(h):
    h=np.asarray(h,float)%360; return np.stack([np.clip(np.abs((h/60+k)%6-3)-1,0,1) for k in (0,4,2)],-1)
def girar(x,grados,sat=0):
    """Gira el tono de cada punto manteniendo su luminosidad."""
    h,c,M=hsv(x); y=x@L; n=color(h+grados)*c[...,None]*(1+np.asarray(sat))[...,None]; return n+(y-n@L)[...,None]
TONOS=(('Red',0),('Orange',30),('Yellow',60),('Green',120),('Aqua',180),('Blue',240),('Purple',275),('Magenta',315))
def aplicar(x,s,g=G,ev=None):
    """x: colores sRGB 0-1 (…,3). s: ajustes con los nombres de Lightroom."""
    e=num(s,'Exposure2012') if ev is None else ev
    x=lin(x)*2.**(e*g['exp']+(g['base'] if s.get('_raw') else 0))
    it,tt=num(s,'IncrementalTemperature')/100,num(s,'IncrementalTint')/100
    if it or tt: x=x*np.array([1+.35*it+.12*tt,1-.12*tt,1-.35*it+.12*tt])
    # calibración: cuánto corre cada control los colores, dejando quietos los grises
    dif=None
    for k in CAL:
        v=num(s,k)/100
        if v:
            if dif is None: dif=np.stack([x[...,0]-x[...,1],x[...,2]-x[...,1]],-1); y0=x@L
            x=x+v*(dif@np.array([[g[f'{k}{i}{j}'] for i in range(3)] for j in range(2)]))
    x=np.maximum(x,0); alto=x.max(-1,keepdims=True); x=np.where(alto>.8,x*(.8+.2*(1-np.exp(-(alto-.8)/.2)))/np.maximum(alto,1e-6),x)
    x=np.clip(gam(x),0,1); y=np.clip(x@L,0,1)
    con,alt,som,bla,neg=(num(s,k+'2012')/100 for k in('Contrast','Highlights','Shadows','Whites','Blacks'))
    d=num(s,'Dehaze')/100*g['dh']
    raw=1. if s.get('_raw') else 0.
    f=y+raw*(g['bc']*y*(1-y)*(2*y-1)*2+g['bs']*y*(1-y)**2*2.2)+(con*g['con']+d)*y*(1-y)*(2*y-1)*2+alt*g['alt']*y**2*(1-y)*2.2+som*g['som']*y*(1-y)**2*2.2+bla*g['bla']*y**4+neg*g['neg']*(1-y)**4*np.minimum(1,y*6)-d*.25*(1-y)*y
    f=np.clip(f,0,1); x=x*((f+.004)/(y+.004))[...,None]; M=x.max(-1); q=M>1
    if q.any(): x[q]=1-(1-f[q])[...,None]*((M[q][...,None]-x[q])/np.maximum(M[q]-f[q],1e-4)[...,None])
    x=np.clip(x,0,1); p=puntos(s,'ToneCurvePV2012')
    if p is not None: x=curva(x,p)
    for i,k in enumerate(('Red','Green','Blue')):
        p=puntos(s,'ToneCurvePV2012'+k)
        if p is not None: x=np.concatenate([x[...,:i],curva(x[...,i:i+1],p),x[...,i+1:]],-1)
    if any(num(s,a+k) for k,_ in TONOS for a in('HueAdjustment','SaturationAdjustment','LuminanceAdjustment')):
        h,c,M=hsv(x); gi,sa,lu=(np.zeros(h.shape) for _ in range(3))
        for j,(k,h0) in enumerate(TONOS):
            izq,der=(h0-TONOS[j-1][1])%360,(TONOS[(j+1)%8][1]-h0)%360; r=(h-h0+180)%360-180
            w=np.clip(1-np.where(r<0,-r/izq,r/der),0,1); gi+=w*num(s,'HueAdjustment'+k)/100*g['mez']; sa+=w*num(s,'SaturationAdjustment'+k)/100; lu+=w*num(s,'LuminanceAdjustment'+k)/100
        x=girar(x,gi,np.maximum(sa,-1))*(1+lu*.45*np.clip(c/(M+1e-6),0,1))[...,None]
    y=(x@L)[...,None]; sat=num(s,'Saturation')/100; vib=num(s,'Vibrance')/100
    if str(s.get('ConvertToGrayscale')).lower()=='true': x=np.repeat(y,3,-1)
    elif sat or vib or d or raw:
        c=np.ptp(x,-1)[...,None] if False else (x.max(-1)-x.min(-1))[...,None]
        x=y+(x-y)*np.maximum(0,1+sat*(g['sat'] if sat<0 else g['sat']*.8)+vib*g['int']*(1-np.clip(c,0,1))+d*.6+raw*g['bsat'])
    y=np.clip(x@L,0,1)[...,None]
    for w,a in ((1-y)**2,'Shadow'),(y**2,'Highlight'):
        q=num(s,'SplitToning'+a+'Saturation')/100
        if q: t=color(num(s,'SplitToning'+a+'Hue')); x=x+w*q*g['tin']*(t-t@L)*(4*y*(1-y)+.15)
        x=x+w*num(s,'ColorGrade'+a+'Lum')/100*.2
    for w,a in (4*y*(1-y),'Midtone'),(np.ones_like(y),'Global'):
        q=num(s,'ColorGrade'+a+'Sat')/100
        if q: t=color(num(s,'ColorGrade'+a+'Hue')); x=x+w*q*g['tin']*(t-t@L)*(4*y*(1-y)+.15)
        x=x+w*num(s,'ColorGrade'+a+'Lum')/100*.2
    return np.clip(x,0,1)
