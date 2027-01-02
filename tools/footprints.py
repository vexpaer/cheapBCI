"""Compare public catalog land coordinates against actual PCB pads at delivered CPL angles."""
from pathlib import Path
from math import hypot
import csv, json, sys
import pcbnew
from layout import H,manual,usb_pads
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
report=['Ref,Code,Pads,PCB_deg,CPL_deg,Best_deg,Max_center_difference_mm,Pad1_X_mm,Pad1_Y_mm,CPL_vs_PadBBox_dX_mm,CPL_vs_PadBBox_dY_mm,Origin_basis']
# Asymmetric connectors whose KiCad/CPL origin is housing center rather than EasyEDA pad-bbox center.
expected_origin_offset={'J1':(-0.5125,0.0),'J5':(1.4975,0.0)}
def rotate(x,y,angle):
    return [(x,y),(-y,x),(-x,-y),(y,-x)][angle//90]
def compare(f):
    ref=f.GetReference()
    if ref not in manual and ref not in cpl:return
    code=f.GetField('LCSC').GetText()
    v=geometry[code]
    fpangle=int(f.GetOrientationDegrees())%360
    pins=[(p.GetNumber(),pcbnew.ToMM(p.GetPosition().x),H-pcbnew.ToMM(p.GetPosition().y),p) for p in f.Pads() if p.IsOnLayer(pcbnew.F_Cu)]
    if ref=='J5':
        # Rename the four shell stakes and paired lands to the KiCad IDs.
        v=[('13' if k.isdigit() else str(usb_pads.index(k)+1),x,y) for k,x,y in v]
        pins=[p for p in pins if p[0]]
    if ref in ('J2','J3'):
        # Nonpolar headers. Keyed physical numbering is defined on our top view.
        # Remove the last pair's second contact and reflect the row direction.
        v=[(k,-x,y) for k,x,y in v if k!='12']
        cx=mean(t[1] for t in v);cy=mean(t[2] for t in v)
        v=[(k,x-cx,y-cy) for k,x,y in v]
    assert len(v)==len(pins),(ref,len(v),len(pins))
    mx=mean(p[1] for p in pins)
    my=mean(p[2] for p in pins)
    bx=(min(p[1] for p in pins)+max(p[1] for p in pins))/2
    by=(min(p[2] for p in pins)+max(p[2] for p in pins))/2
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
    angle=int(cpl[ref]['Rotation']) if ref not in manual else best
    one=next(p for p in pins if p[0]=='1')
    if ref not in manual:
        cpl_x=float(cpl[ref]['Mid X'][:-2])
        cpl_y=float(cpl[ref]['Mid Y'][:-2])
        dx,dy=cpl_x-bx,cpl_y-by
        exp_dx,exp_dy=expected_origin_offset.get(ref,(0.0,0.0))
        assert hypot(dx-exp_dx,dy-exp_dy)<.01,(ref,dx,dy,exp_dx,exp_dy)
        basis='housing_center_verify_jlc_preview' if ref in expected_origin_offset else 'pad_bbox_verified'
    else:
        dx=dy=0.0;basis='manual_tht'
    report.append(f'{ref},{code},{len(v)},{fpangle},{angle if ref not in manual else "manual"},{best},{err[angle]:.4f},{one[1]:.4f},{one[2]:.4f},{dx:.4f},{dy:.4f},{basis}')
    if err[angle]>err[best]+.001 or err[angle]>.35:
        print('Review',ref,angle,err)
        failures.append(ref)
    deviation(angle,inside=True)
    if ref=='U2':assert len(pins)==73 and err[angle]<.01
failures=[]
for f in sorted(b.GetFootprints(),key=lambda f:f.GetReference()):compare(f)
assert len(report)==111 and {r.split(',')[1] for r in report[1:]}==set(geometry)
Path('validation/land-audit.csv').write_text('\n'.join(report)+'\n')
assert not failures,failures
print('110 placements, 39 public part geometries matched (relative geometry + absolute CPL origin audit)')
