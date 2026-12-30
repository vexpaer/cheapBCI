"""Compare public catalog land coordinates against actual PCB pads at delivered CPL angles."""
from pathlib import Path
from math import hypot
import csv, json, sys
import pcbnew
from layout import H
from statistics import mean
out=Path('validation/land-centers.json')
if len(sys.argv)>1:
    records={}
    for name in sys.argv[1:]:
        records.update(json.loads(Path(name).read_text()))
    snapshot={}
    for code in sorted(json.loads(Path('validation/catalog.json').read_text())['parts']):
        v=records[code]
        x=mean(q[1] for q in v)
        y=mean(q[2] for q in v)
        # EasyEDA standard library uses 10 mil (0.254 mm) per coordinate unit.
        snapshot[code]=[[str(k),round((u-x)*.254,5),round((y-w)*.254,5)] for k,u,w,*unused in v]
    out.write_text(json.dumps(snapshot,separators=(',',':'),sort_keys=True)+'\n')
geometry=json.loads(out.read_text())
b=pcbnew.LoadBoard(str(Path('hardware/cheapBCI.kicad_pcb').resolve()))
cpl={r['Designator']:r for r in csv.DictReader(open('manufacturing/CPL.csv',encoding='utf-8-sig'))}
report=['Ref,Code,Pads,PCB_deg,CPL_deg,Best_deg,Max_center_difference_mm,Pad1_X_mm,Pad1_Y_mm']
def rotate(x,y,angle):
    return [(x,y),(-y,x),(-x,-y),(y,-x)][angle//90]
def compare(f):
    ref=f.GetReference()
    if ref!='J4' and ref not in cpl:return
    code=f.GetField('LCSC').GetText()
    v=geometry[code]
    fpangle=int(f.GetOrientationDegrees())%360
    pins=[(p.GetNumber(),pcbnew.ToMM(p.GetPosition().x),H-pcbnew.ToMM(p.GetPosition().y),p) for p in f.Pads() if p.IsOnLayer(pcbnew.F_Cu)]
    assert len(v)==len(pins),(ref,len(v),len(pins))
    mx=mean(p[1] for p in pins)
    my=mean(p[2] for p in pins)
    def deviation(deg,inside=False):
        pool=pins.copy()
        errors=[]
        for k,x,y in v:
            u,w=rotate(x,y,deg)
            def dist(p):return hypot(p[1]-mx-u,p[2]-my-w)
            # Two mechanical hold-downs on SH have no electrical pin number.
            group=[p for p in pool if p[0]==k or (not p[0] and int(k)>len(pins)-2) or ref[0] in 'RCL']
            p=min(group,key=dist);pool.remove(p)
            if inside:
                x=pcbnew.FromMM(mx+u)
                y=pcbnew.FromMM(H-(my+w))
                assert p[3].HitTest(pcbnew.VECTOR2I(x,y)),(ref,k,deg)
            errors.append(dist(p))
        assert not pool
        return max(errors)
    err={deg:deviation(deg) for deg in range(0,360,90)}
    best=min(err,key=err.get)
    angle=int(cpl[ref]['Rotation']) if ref!='J4' else best
    one=next(p for p in pins if p[0]=='1')
    report.append(f'{ref},{code},{len(v)},{fpangle},{angle if ref!="J4" else "manual"},{best},{err[angle]:.4f},{one[1]:.4f},{one[2]:.4f}')
    if err[angle]>err[best]+.001 or err[angle]>.35:
        print('Review',ref,angle,err)
        failures.append(ref)
    deviation(angle,inside=True)
    if ref=='U2':assert len(pins)==73 and err[angle]<.01
failures=[]
for f in sorted(b.GetFootprints(),key=lambda f:f.GetReference()):compare(f)
assert len(report)==81 and {r.split(',')[1] for r in report[1:]}==set(geometry)
Path('validation/land-audit.csv').write_text('\n'.join(report)+'\n')
assert not failures,failures
print('80 placements, 27 public part geometries matched by pad number or passive axis')
