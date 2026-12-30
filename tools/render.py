"""Build 3D views from the production board. Only a temporary copy carries stacked instances."""
from pathlib import Path
import subprocess,sys
from layout import parts
import models
pcb=Path('hardware/cheapBCI.kicad_pcb')
cache=Path('.cache').resolve()
dest=Path('docs/img');dest.mkdir(exist_ok=True,parents=True);cache.mkdir(exist_ok=True)
def run(*args):
    subprocess.run(args,check=True,stdout=subprocess.DEVNULL)
def render(f,name,w,h,zoom,*args):
    path=dest/(name+'.png')
    run('kicad-cli','pcb','render','--quality','high','--width',str(w),'--height',str(h),'--zoom',str(zoom),*args,'-o',str(path),str(f))
    print(name,flush=True)
def model(path,x,y,z):
    return f'(model "{path}" (offset (xyz {x} {y} {z})) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n'
if not sys.argv[1:] or 'views' in sys.argv:
    render(pcb,'top',1200,1100,1.05)
    render(pcb,'back',1200,1100,1.05,'--side','bottom')
    render(pcb,'iso',1360,1180,.79,'--rotate','318,0,332')
if not sys.argv[1:] or 'stack' in sys.argv:
    run('kicad-cli','pcb','export','vrml','-f','--units','tenths','--user-origin','23x21mm','-o',str(cache/'one.wrl'),str(pcb))
    # 10 mm M2 nylon spacers between 1.6 mm boards
    models.out=['#VRML V2.0 utf8']
    for r in ['H1','H2','H3']:
        d=parts[r];models.disc(d['x']-23,d['y']-21,.8,2,10,'bbc3c6',6)
    (cache/'spacers.wrl').write_text('\n'.join(models.out))
    raw=pcb.read_text().replace('${KIPRJMOD}',str(pcb.parent.resolve()))
    key='(model "'+str(pcb.parent.resolve())+'/models/TQFP64.wrl"'
    assert raw.count(key)==1
    for n in ([int(sys.argv[2])] if len(sys.argv)>2 else [1,2,4,8]):
        extra=''
        for j in range(1-n//2-1,n-n//2):
            for obj in ['one','spacers']:
                if (obj=='one' and j==0) or (obj=='spacers' and j==-(n//2)):continue
                extra+=model(cache/(obj+'.wrl'),3.6,-4.15,-.8-j*11.6)
        temp=cache/'stack.kicad_pcb';temp.write_text(raw.replace(key,extra+key))
        render(temp,'n'+str(n),850,1450,.415,'--rotate','297,0,328')
    if len(sys.argv)<3:
        run('montage',*[str(dest/f'n{i}.png') for i in [1,2,4,8]],'-geometry','500x850+8+0','-tile','4x1','-background','#e9eff1','-quality','94',str(dest/'stack.jpg'))
