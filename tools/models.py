"""Generate lightweight VRML envelopes in 0.1 inch units for KiCad.
Dimensions are nominal. Coordinates before rotation, y positive towards bottom.
These meshes are for assembly review, not vendor mating or tolerance models.
"""
from pathlib import Path
import math
from layout import parts
outdir=Path('hardware/models')
outdir.mkdir(exist_ok=True)
silver='bcc1c5'; white='eeecdf'; dark='262a31'; pin='c3a55c'; gray='44474d'
def prism(points,z,h,color):
    coords=' '.join('%.6f %.6f %.6f,'%(a/2.54,-b/2.54,c/2.54) for c in (z,z+h) for a,b in points)
    n=len(points)
    faces=[[*range(n)],list(reversed(range(n,n*2)))]+[[k,n+k,n+(k+1)%n,(k+1)%n] for k in range(n)]
    ix=' '.join(' '.join(map(str,f))+' -1,' for f in faces)
    rgb=' '.join('%.3f'%(v/255) for v in bytes.fromhex(color))
    metal=color in (pin,silver)
    out.append('Shape { appearance Appearance { material Material { diffuseColor '+rgb+' specularColor '+('0.53 0.53 0.53' if metal else '0.11 0.11 0.11')+' shininess 0.35 } } geometry IndexedFaceSet { solid TRUE coord Coordinate { point ['+coords+'] } coordIndex ['+ix+'] } }')
def box(x,y,z,w,d,h,color,cut=0):
    a=w/2;b=d/2;c=cut
    v=[(-a,-b),(a,-b),(a,b),(-a,b)] if not c else [(-a+c,-b),(a-c,-b),(a,-b+c),(a,b-c),(a-c,b),(-a+c,b),(-a,b-c),(-a,-b+c)]
    prism([(x+i,y+j) for i,j in v],z,h,color)
def disc(x,y,z,r,h,col,n=20):
    prism([(x+r*math.cos(2*math.pi*i/n),y+r*math.sin(2*math.pi*i/n)) for i in range(n)],z,h,col)
def make(fp):
    if fp not in ('RGT','RPW') and fp.startswith(('C','R')):
        w,d,h={'0603':(1.6,.8,.8),'0805':(2,1.25,1.25),'1210':(3.2,2.5,2.5)}[fp[1:]]
        if fp[0]=='R':h=.43
        box(0,0,.05,w*.76,d-.02,h-.04,dark if fp[0]=='R' else 'ac815b')
        for s in [-1,1]:box(s*w*.431,0,.02,w*.14,d,h,silver)
    elif fp=='TQFP64':
        box(0,0,.15,10,10,1.0,dark,.33);disc(-4.22,-4.22,1.15,.34,.02,'75797e')
        for i in range(16):
            a=(i-7.5)*.5
            for s in [-1,1]:
                for b,z,w,h in [(5.2,.54,.53,.13),(5.49,.13,.16,.54),(5.75,.04,.52,.16)]:
                    box(a,s*b,z,.22,w,h,silver);box(s*b,a,z,w,.22,h,silver)
    elif fp=='MINI':
        box(0,0,.08,15.4,15.4,.75,'223039',.25)
        for i in range(15):
            a=(i-7)*.85
            for s in [-1,1]:
                box(a,s*7.19,.01,.37,.78,.07,pin);box(s*7.19,a,.01,.78,.37,.07,pin)
        box(0,1.65,.83,14.55,11.25,1.52,'a6adb2',.42)
        box(0,1.65,2.35,14.18,10.88,.06,'c7cbce',.34)
        box(-5.3,-5.62,.83,2.74,2.66,.35,white)
        disc(-5.3,-5.62,1.18,1.02,1.02,pin);disc(-5.3,-5.62,2.20,.82,.02,'37393b')
        disc(-5.3,-5.62,2.22,.26,.03,pin);disc(-6.48,-3.1,2.41,.23,.015,gray)
    elif fp in ['RGT','RPW','SOT3']:
        w,h={'RGT':(3,3),'RPW':(2,2),'SOT3':(1.4,3)}[fp]
        box(0,0,.05,w,h,.95,dark,.1)
        disc(-w/2+.3,-h/2+.32,1,.12,.02,'aaaaaa')
    elif fp in ['SOT6','SOT5','VSON']:
        q=fp=='VSON';w=3 if q else 1.62
        box(0,0,.08,w,3,.92 if q else 1.02,dark,.11)
        disc(-w/2+.36,-1.04,1 if q else 1.1,.155,.02,'aaaaaa')
        for s in [-1,1]:
            for i in (range(-2,3) if q else range(-1,2)):
                if fp=='SOT5' and i==0 and s==1:continue
                if q:box(1.34*s,.5*i,.015,.47,.23,.13,silver)
                else:
                    box(1.24*s,.95*i,.04,.54,.37,.14,silver)
                    box(.96*s,.95*i,.08,.21,.37,.53,silver)
                    box(.89*s,.95*i,.49,.34,.37,.12,silver)
    elif fp=='SMA':
        box(0,0,.14,4.5,2.65,2.05,dark,.1);box(-1.48,0,2.19,.47,2.59,.01,'c5c1bb')
        for s in [-1,1]:box(s*2.33,0,.02,.56,1.6,.68,silver)
    elif fp in ('M4020','M4030'):
        h=2 if fp=='M4020' else 3
        box(0,0,.07,4.1,4.1,h-.07,gray,.37)
        for s in [-1,1]:box(s*1.2,0,0,1,3.6,.08,silver)
    elif fp in ('Up','Down'):
        socket=fp=='Up'
        if socket:
            box(0,0,0,15.24,5.08,7.85,'242733',.16)
            for i in range(7):box((i-3)*2.54,0,7.85,.51 if i in (0,6) else 1.02,5.08,.65,dark)
            for j in [-1,0,1]:box(0,j*2.28,7.85,15.24,.52 if j else 1.02,.65,dark)
        else:
            box(0,0,-4.1,15.24,5.08,2.5,'292c32',.22)
        for i in range(12):
            x=6.35-2.54*(i//2);y=1.27 if i%2==0 else -1.27
            if i==11:
                if socket:box(x,y,7.86,1.52,1.52,.64,'cf6d33')
                continue
            if socket:
                box(x,y,-3,.64,.64,3,silver)
                box(x,y,7.87,1.1,1.1,.075,pin)
                box(x,y,7.95,.78,.78,.05,'16181c')
            else:
                box(x,y,-10.1,.64,.64,6,pin,.065)
                box(x,y,-1.6,.64,.64,3,silver)
    elif fp=='USB':
        for z in [.03,3.05]:box(0,0,z,8.94,7.3,.16,silver,.32)
        for s in (-1,1):
            box(s*4.37,0,.19,.19,6.87,2.86,silver)
            for y in (-3.13,1.05):box(s*4.32,y,-1.92,.26,1,2.1,silver)
        box(0,-2.48,.19,8.52,2.25,2.86,dark)
        box(0,.68,1.31,6.64,4.12,.57,dark,.22)
        for i in range(12):
            x=(i-5.5)*.5
            box(x,1.1,1.89,.22,2.4,.035,pin)
            box(x,-3.94,.025,.22,1,.19,silver)
    elif fp=='DCU':
        box(0,0,.08,2.02,2.02,.8,dark,.11)
        disc(-.66,-.66,.88,.14,.02,'aaaaaa')
        for s in (-1,1):
            for i in range(4):
                box(1.32*s,(i-1.5)*.5,.03,.62,.22,.16,silver)
                box(1.08*s,(i-1.5)*.5,.1,.19,.22,.39,silver)
    else:
        ph=fp=='PH2';n=2 if ph else int(fp[2:])
        x=1 if ph else 0;w=5.9 if ph else n+2;h=4.8 if ph else 2.9
        y=2.45 if ph else 0;d=7.7 if ph else 4.35
        for z in [.03,h-.34]:box(x,y,z,w,d,.33,white)
        for s in [-1,1]:
            box(x+s*(w/2-.25),y,.35,.5,d,h-.69,white)
            if not ph:box(x+s*(w/2-.23),1.38,.02,1.06,1.5,.18,silver)
        box(x,y-d*.37,.35,w-.98,.26*d,h-.69,white)
        for i in range(n):
            a=x+(i-(n-1)/2)*(2 if ph else 1)
            box(a,y+.18,h/2,.45 if ph else .22,d*.73,.24,pin)
            if ph:box(a,0,-1.98,.48,.48,4.45,silver)
            else:box(a,-2.23,.02,.38,1.63,.24,silver)
if __name__=='__main__':
    for fp in sorted({v['fp'] for v in parts.values() if v['code']}):
        out=['#VRML V2.0 utf8'];make(fp)
        (outdir/(fp+'.wrl')).write_text('\n'.join(out)+'\n')
