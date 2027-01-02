"""Cross-check electrical, placement and drilling data against independent KiCad outputs."""
from pathlib import Path
import csv, json, math, xml.etree.ElementTree as ET
import pcbnew as p
from schematic import parts, netname, W, H, manual
def mm(v):
    return round(p.ToMM(v),5)
def xy(v):
    return mm(v.x),mm(v.y)
b=p.LoadBoard(str(Path('hardware/cheapBCI.kicad_pcb').resolve()))
sch=ET.parse('.cache/sch.xml')
schrefs={c.get('ref'):c for c in sch.findall('components/comp')}
pcbs={f.GetReference():f for f in b.GetFootprints()}
assert len(pcbs)==len(b.GetFootprints())==len(schrefs)==len(parts)
assert set(pcbs)==set(schrefs)==set(parts)
assert b.GetCopperLayerCount()==4 and xy(b.GetDesignSettings().GetAuxOrigin())==(0,H)
nodes={(o.get('ref'),o.get('pin')):n.get('name').lstrip('/') for n in sch.findall('nets/net') for o in n}
pads=[];holes=[];vias=[];pins={};pad1={};smd=[];paste=[]
slots=[]
pos={v['Ref']:v for v in csv.DictReader(open('.cache/pos.csv'))}
for r,f in pcbs.items():
    d=parts[r];c=schrefs[r];a=d['angle']
    assert f.GetValue()==c.findtext('value')==d['value'],r
    assert f.GetFPID().GetLibItemName()==d['fp'] and c.findtext('footprint')=='CB:'+d['fp'],r
    assert (f.GetField('LCSC').GetText() if f.GetField('LCSC') else '')==(c.findtext('fields/field[@name="LCSC"]') or '')==d['code'],r
    assert xy(f.GetPosition())==(round(d['x'],5),round(d['y'],5)) and f.GetOrientationDegrees()==a and f.GetLayer()==p.F_Cu,r
    if d['code']:
        v=pos[r]
        assert v['Val']==d['value'] and v['Package']==d['fp'] and v['Side']=='top'
        assert abs(float(v['PosX'])-d['x'])<1e-5 and abs(float(v['PosY'])+d['y']-H)<1e-5 and float(v['Rot'])==a
        if r not in manual:smd.append(r)
    for pad in f.Pads():
        num=pad.GetNumber();x,y=xy(pad.GetPosition());bb=pad.GetBoundingBox();dx,dy=xy(bb.GetSize())
        if pad.GetDrillSize().x:
            a,bh=xy(pad.GetDrillSize())
            if a==bh:
                if r=='J4':assert a==.88
                holes.append([x,H-y,a])
            else:
                assert r=='J5' and int(pad.GetOrientationDegrees())%180==90
                slots.append([x,H-y,min(a,bh),max(a,bh)])
        if pad.IsOnLayer(p.F_Cu):pads.append((x,y,dx,dy,r))
        assert not pad.IsOnLayer(p.B_Paste)
        if pad.IsOnLayer(p.F_Paste):paste.append([r,x,round(H-y,5)])
        if not num:continue
        net=pad.GetNetname().lstrip('/');i=int(num)
        assert net==nodes[r,num]==netname(r,i,d['nets'][i-1]),(r,num,net)
        pins[r,num]=net
        if num=='1':pad1[r]=[x,y]
    assert {i for ref,i in pins if ref==r}=={str(k+1) for k in range(len(d['nets']))}
assert nodes==pins and len(smd)==111
for t in b.GetTracks():
    if isinstance(t,p.PCB_VIA):
        x,y=xy(t.GetPosition());drill=mm(t.GetDrillValue())
        assert drill==.3 and mm(t.GetWidth(p.F_Cu))==.55
        vias.append((x,y));holes.append([x,H-y,drill])
minimum=min(math.hypot(max(0,abs(x-u)-w/2),max(0,abs(y-v)-h/2))-.15 for x,y in vias for u,v,w,h,r in pads)
assert minimum>.15
# Separate board-level invariants, independent of symbol names.
def row(r):
    return [pins[r,str(i+1)] for i in range(len(parts[r]['nets']))]
assert row('U1')[:16]==[n for i in range(8,0,-1) for n in ('REF','CH'+str(i))]
for i in range(1,9):
    assert row('J1')[8-i]=='E'+str(i)
    assert row('R'+str(2*i-1))+row('R'+str(2*i))==[n+str(i) for n in ['E','LIM','LIM','CH']]
    assert all(parts['R'+str(2*i-j)]['value']=='120k' for j in [0,1])
assert row('J4')==['CELL','BATN']
assert row('U1')[32:41]==['GND','MOSI','V33','RESET_N','CLK','START','CS_N','SCLK','GND']
assert row('U1')[51]=='ROOT' and row('U1')[62]=='BIAS'
assert row('U2')[7:20]=='DRDY_N MISO SCLK CS_N START RESET_N MOSI ROOT CHILD_N PTX PRX CTX CRX'.split()
assert row('U2')[20]=='PGOOD_N' and row('U2')[22:24]==['DM','DP'] and row('U2')[44]=='EN'
assert row('U3')=='PR_IN GND CR_IN CRX V33 PRX'.split()
assert row('U4')=='V33 L2 GND L1 VBAT VBAT VBAT VA GND V33 GND'.split()
assert row('U5')=='SW GND FB VBAT VBAT'.split() and row('U6')=='BOOST GND BOOST BYP AV5'.split()
assert list(zip(row('J3'),row('J2')))==list(zip('VBAT VBAT GND GND FCLK FSTART GND GND CTX CR_IN CHILD_N'.split(),'VBAT VBAT GND GND CLK_IN ST_IN TOP ROOT PR_IN PTX GND'.split()))
assert 'BIAS' not in row('J2')+row('J3')
assert row('U7')=='BUF GND RIN BUF REFEN AV5'.split() and row('U2')[5]=='REFEN'
assert row('R38')==['BUF','REF'] and row('R39')==['REFEN','GND']
assert row('R17')+row('R18')==['E_REF','LIM_REF','LIM_REF','RIN']
assert row('R19')+row('R20')==['E_BIAS','LIM_BIAS','LIM_BIAS','BIAS']
assert all(parts[r]['value']=='499k' for r in ('R19','R20'))
assert all(parts[r]['value']=='120k' for r in ('R17','R18'))
assert len(vias)>0 and len(holes)==len(vias)+30 and len(slots)==4
assert row('U8')=='ROOT CLK_IN START GND ST_IN CLK ROOT V33'.split()
assert [v.split('unconnected')[0] or '-' for v in row('U9')]=='TS CELL CELL GND VBUS HOLD PGOOD_N GND - LOCAL LOCAL ILIM VBUS TMR - ISET GND'.split()
assert ['-' if n.startswith('unconnected') else n for n in row('U10')]=='UV OV - - LOCAL VBAT SLEW GND GND -'.split()
for k,n,v in [('R58','LOCAL UV','33k'),('R59','UV OV','7k5'),('R60','OV GND','10k'),('C32','SLEW GND','10n')]:
    assert row(k)==n.split() and parts[k]['value']==v

for i,n in enumerate(['GATE GND BATN','CELL BATN REV','REV GND GATE','TOP GND HOLD'],1):
    assert row('Q'+str(i))==n.split()
for i,n in enumerate(['ILIM GND','TMR GND','TS GND','REV GND','CELL GATE','TOP VBUS','HOLD VBUS'],51):
    assert row('R'+str(i))==n.split()
assert row('J5')[:5]==['GND','VBUS','CC1','USB_P','USB_N']
assert row('J5')[6:11]==['VBUS','GND','CC2','USB_P','USB_N']
assert row('J5')[-1]=='GND'
for i,n in enumerate(['DM USB_N','DP USB_P','CC2 GND','CC1 GND','ISET GND'],46):
    assert row(f'R{i}')==n.split() and parts[f'R{i}']['value']==('22R' if i<=47 else '5k1' if i<50 else '3k3')
for r,n in [(29,'RESET_N'),(40,'CLK'),(41,'CLK_IN'),(42,'ST_IN'),(44,'PR_IN'),(45,'CR_IN')]:
    assert row(f'R{r}')==[n,'GND']
for n,owners in [('VBUS',{'J5','U9','C29','R56','R57'}),('CELL',{'J4','U9','C30','Q2','R55'}),('LOCAL',{'U9','U10','C31','R58'})]:
    assert {r for (r,i),v in pins.items() if v==n}==owners
assert {z.GetLayer():z.GetNetname() for z in b.Zones()}=={p.In1_Cu:'/GND',p.In2_Cu:'/V33'}
def point(ref,i):
    return xy(pcbs[ref].FindPadByNumber(str(i)).GetPosition())
for i in range(1,12):
    x,y=point('J2',i);u,v=point('J3',i)
    assert abs(x+u-W)<1e-6 and abs(y+v-H)<1e-6
mounts={xy(pcbs[f'H{i}'].GetPosition()) for i in range(1,5)}
assert mounts=={(W-x,H-y) for x,y in mounts}
labels={(xy(t.GetPosition()),t.GetText()) for t in b.GetDrawings() if isinstance(t,p.PCB_TEXT) and t.GetLayer()==p.B_SilkS}
for i,key in enumerate('87654321RB',1):assert ((round(2.55+1.3*((i-1)%2),2),point('J1',i)[1]),key) in labels
for x,y in [(32.7,35.8),(36.9,35.8),(34.8,11.7),(34.8,15),(40.2,11.7),(40.2,15)]:
    assert any(isinstance(t,p.PCB_VIA) and t.GetNetname()=='/GND' and xy(t.GetPosition())==(x,y) for t in b.GetTracks())
lengths={}
for t in b.GetTracks():
    net=t.GetNetname().lstrip('/')
    if net in ['L1','L2','SW','FB','VREF','BINV','RIN','USB_P','USB_N','DP','DM']:
        assert t.GetLayer()==p.F_Cu and not isinstance(t,p.PCB_VIA),net
    if not isinstance(t,p.PCB_VIA):
        a=xy(t.GetStart());q=xy(t.GetEnd())
        lengths[net]=lengths.get(net,0)+math.dist(a,q)
        if net=='VBAT':assert mm(t.GetWidth())>=.34
        if net in ['L1','L2','SW']:assert mm(t.GetWidth())>=.32
for net,limit in [('L1',2),('L2',2),('SW',6),('FB',7),('VREF',3),('BINV',5),('SCLK',15)]:
    assert lengths[net]<limit,(net,lengths[net])
print('Routed lengths',lengths['SCLK'],len(smd),len(paste))
data=dict(slots=slots,holes=holes,pad1=pad1,refs=sorted(smd),paste=paste)
Path('.cache/audit.json').write_text(json.dumps(data))
report=f"""KiCad XML netlist vs PCB vs layout.py
References {len(pcbs)}, unique electrical pin keys {len(nodes)}, nets excluding NC {len(set(v for v in pins.values() if not v.startswith('unconnected')))}
Four layers, top assembly {len(smd)}, manual J2/J3/J4, no bottom paste
All references, values, footprint IDs, LCSC fields, signal pad numbers and nets matched.
Position and orientation vs KiCad POS checked for {len(smd)+3} purchased components.
Pin checks passed for local AFE bus, distributed link, supply pinouts and channel ladders.
Through vias {len(vias)}, 0.30 / 0.55 mm, PTH pins 24, plated slots 4, NPTH 6
Net lengths mm (sum of branches) { {n: round(lengths[n],2) for n in ("L1","L2","SW","FB","VREF","BINV","SCLK","CLK","START","USB_P","USB_N")} }
Minimum via drill edge to top pad bounding box {minimum:.3f} mm, no drill in pad.
"""
Path('validation/netlist.txt').write_text(report);print(report)
