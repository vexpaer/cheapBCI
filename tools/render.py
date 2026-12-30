"""Export assembled board instances from KiCad, in millimetres, at real mating pitch."""
from pathlib import Path
import subprocess,sys
from layout import parts,W,H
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
def model(path,x,y,z,deg=0):
    return f'(model "{path}" (offset (xyz {x} {y} {z})) (scale (xyz 1 1 1)) (rotate (xyz 0 0 {deg})))\n'
if not sys.argv[1:] or 'views' in sys.argv:
    render(pcb,'top',1250,1250,.96)
    render(pcb,'back',1250,1250,.96,'--side','bottom')
    render(pcb,'iso',1350,1210,.76,'--rotate','318,0,332')
if not sys.argv[1:] or 'stack' in sys.argv:
    run('kicad-cli','pcb','export','vrml','-f','--units','tenths','--user-origin',f'{W/2}x{H/2}mm','-o',str(cache/'one.wrl'),str(pcb))
    models.out=['#VRML V2.0 utf8']
    for r in ['H1','H2','H3','H4']:
        d=parts[r];x=d['x']-W/2;y=d['y']-H/2
        models.disc(x,y,.8,2,12,'e0dbcd',6)
        models.disc(x,y,12.8,1,.02,'625f55')
    (cache/'spacers.wrl').write_text('\n'.join(models.out))
    raw=pcb.read_text().replace('${KIPRJMOD}',str(pcb.parent.resolve()))
    key='(model "'+str(pcb.parent.resolve())+'/models/TQFP64.wrl"'
    assert raw.count(key)==1
    cx=W/2-parts['U1']['x'];cy=parts['U1']['y']-H/2
    for n in ([int(sys.argv[2])] if len(sys.argv)>2 else [1,2,4,8,0]):
        extra=''
        count=n or 3
        mid=(count-1)//2
        pitch=13.6 if n else 31
        for j in range(count):
            z=(mid-j)*pitch-.8
            if j!=mid:extra+=model(cache/'one.wrl',cx,cy,z,180*((j-mid)%2))
            if j:extra+=model(cache/'spacers.wrl',cx,cy,z+(pitch-13.6)/2)
        temp=cache/f'stack{n}.kicad_pcb';temp.write_text(raw.replace(key,extra+key))
        render(temp,'n'+str(n) if n else 'exploded',980 if n else 1250,1620 if n else 1770,.337 if n else .475,'--rotate','297,0,328')
    if len(sys.argv)<3:
        run('montage',*[str(dest/f'n{i}.png') for i in [1,2,4,8]],'-geometry','500x810+5+0','-tile','4x1','-background','#e9eff1','-quality','94',str(dest/'stack.jpg'))
