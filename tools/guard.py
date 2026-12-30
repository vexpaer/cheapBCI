"""Parameter sweep of assembled dimensions and independent check of exported shutter geometry."""
from pathlib import Path
from subprocess import run
from zipfile import ZipFile, ZIP_DEFLATED
import math, json, struct
from layout import parts,W,H
out=Path('.cache/guard')
out.mkdir(parents=True,exist_ok=True)
report=[]
def export(name,n):
    file=out/(name+('' if name=='base' else '-'+str(n))+'.stl')
    run(['openscad','--export-format','binstl','-D','count='+str(n),'-D',f'part="{name}"','-o',str(file),'mechanical/interlock.scad'],check=True)
    raw=file.read_bytes()
    size=struct.unpack_from('<I',raw,80)[0]
    assert len(raw)==84+50*size
    triangles=[]
    from collections import Counter
    edges=Counter()
    for i in range(size):
        p=[struct.unpack_from('<fff',raw,84+i*50+12+j*12) for j in range(3)]
        assert len(set(p))==3
        edges.update([tuple(sorted([p[j],p[(j+1)%3]])) for j in range(3)])
        triangles.append(p)
    assert set(edges.values())=={2}
    return triangles
def blocked(mesh,left,y,z):
    # Ray normal to the outer wall at the indicated port centre.
    x=-3.2 if left else 53.2
    for tri in mesh:
        if any(abs(p[0]-x)>.001 for p in tri):continue
        signs=[]
        for j,(_,a,b) in enumerate(tri):
            _,c,d=tri[(j+1)%3]
            signs.append((c-a)*(z-b)-(d-b)*(-y-a))
        if min(signs)>=-1e-4 or max(signs)<=1e-4:return True
    return False
def audit(n):
    mesh=export('slider',n)
    top=19.35+(n-1)*13.6
    for j in range(n):
        for port in ['J1','J5']:
            left=(port=='J1')==(j%2==0)
            y=parts[port]['y']
            if j%2:y=H-y
            z=top-j*13.6+(1.45 if port=='J1' else 1.63)
            assert blocked(mesh,left,y,z)==(port=='J5')
            assert blocked(mesh,left,y-18,z)==(port=='J1' or j>0)
    # Width of the *whole* aperture versus a mating tongue. A seated
    # lead cannot coexist with even the start of USB metal-shell insertion.
    # Conservative lateral margins include +0.5 mm registration at both ports.
    signal_limit=(14.2-10)/2+.5
    service_limit=18-(13-8)/2-.5
    assert signal_limit<service_limit and 13.6>8.4/2+6.8/2+.5
    report.append(f'{n} boards | PCB envelope {1.6+13.6*(n-1):.1f} mm | headers included {18.6+13.6*(n-1):.1f} mm | STL {len(mesh)} faces | {4*n} port rays pass')
assert W==50 and H==49
assert (parts['J2']['x']+parts['J3']['x'],parts['J2']['y']+parts['J3']['y'])==(W,H)
export('base',1)
for n in range(1,9):audit(n)
# Sensitivity bounds, not guaranteed tolerances.
for gap in (11.8,12.2):
    for socket in (8.3,8.7):
        for shoulder in (2.4,2.6):
            for length in (5.8,6.2):
                assert gap-socket-shoulder>=.49
                assert 4.29<=length+socket+shoulder-gap<=5.71
report+=['12 mm clear, 13.6 mm pitch. Nominal 5.0 mm engagement, 1.0 mm shoulder gap.',
         'Assumed dimensional stress corners only. Confirm working depth and contact force on samples.',
         'Mesh checks cover endpoint aperture centres. Manually validate stiffness, plug envelopes and stops.',
         'Never attach humans. This fixture is a mechanical exclusion guard, not galvanic isolation.']
with ZipFile('manufacturing/Interlock-STL.zip','w',ZIP_DEFLATED) as z:
    for p in sorted(out.glob('*.stl')):z.write(p,p.name)
    assert len(z.namelist())==9
Path('validation/mechanical.txt').write_text('\n'.join(report)+'\n')
print(*report,sep='\n')
