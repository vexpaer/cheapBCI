"""Sample the actual filled inner layers below sensitive routes. Exclude own via barrels."""
from pathlib import Path
import math, pcbnew as p
b=p.LoadBoard('hardware/cheapBCI.kicad_pcb')
planes={z.GetLayer():z.GetFilledPolysList(z.GetLayer()) for z in b.Zones()}
assert len(planes)==2 and all(poly.OutlineCount()==1 for poly in planes.values())
nets='VREF VC1 VC2 VC3 VC4 REF RIN BINV BIAS CLK CLK_IN FCLK START ST_IN FSTART USB_N USB_P DM DP SCLK'.split()+[f'CH{i}' for i in range(1,9)]
tracks=list(b.GetTracks())
records=['One connected polygon each on In1 (GND) and In2 (V33). Adjacent-plane samples every <=0.05 mm.',
         'Exclude same-net vias/PTH within pad radius + 0.21 mm. Remaining misses are local voids, not a field solution.',
         'Net       length_mm   checks  misses  longest_miss_mm (one segment)']
for net in nets:
    selfholes=[(p.ToMM(t.GetPosition()),.485) for t in tracks if isinstance(t,p.PCB_VIA) and t.GetNetname()=='/'+net]
    selfholes.extend((p.ToMM(t.GetPosition()),1.07) for t in b.GetPads() if t.GetDrillSize().x and t.GetNetname()=='/'+net)
    total=miss=checks=longest=0
    for t in tracks:
        if isinstance(t,p.PCB_VIA) or t.GetNetname()!='/'+net:continue
        ax,ay=p.ToMM(t.GetStart());bx,by=p.ToMM(t.GetEnd())
        dist=math.hypot(bx-ax,by-ay)
        plane=planes[{p.F_Cu:p.In1_Cu,p.B_Cu:p.In2_Cu}[t.GetLayer()]]
        total+=dist
        k=math.ceil(dist/.05);streak=0
        for i in range(k):
            f=(i+.5)/k
            x=ax+(bx-ax)*f;y=ay+(by-ay)*f
            if any(math.hypot(x-u,y-v)<=r for (u,v),r in selfholes):streak=0;continue
            checks+=1
            if plane.Contains(p.VECTOR2I(p.FromMM(x),p.FromMM(y))):streak=0;continue
            miss+=1;streak+=dist/k;longest=max(streak,longest)
    assert total and checks
    records.append(f'{net:9s} {total:9.3f} {checks:8d} {miss:7d}  {longest:7.3f}')
print(*records,sep='\n')
Path('validation/returns.txt').write_text('\n'.join(records)+'\n')
assert sum(int(r.split()[3]) for r in records[3:])==0
