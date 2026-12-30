"""KiCad 10 layout compiler. Run with the distribution Python and pcbnew."""
from schematic import *
import os,sys,json,subprocess
import pcbnew as p
os.chdir(Path(__file__).resolve().parents[1]/'hardware')
libdir=str(Path('CB.pretty').absolute())
spec={'R0603':'Resistor_SMD/R_0603_1608Metric','C0603':'Capacitor_SMD/C_0603_1608Metric',
      'C0805':'Capacitor_SMD/C_0805_2012Metric','C1210':'Capacitor_SMD/C_1210_3225Metric',
      'MINI':'RF_Module/ESP32-S2-MINI-1U','TQFP64':'Package_QFP/TQFP-64_10x10mm_P0.5mm',
      'VSON':'Package_SON/Texas_DRC0010J','SOT5':'Package_TO_SOT_SMD/SOT-23-5','SOT6':'Package_TO_SOT_SMD/SOT-23-6',
      'SMA':'Diode_SMD/D_SMA','M4020':'Inductor_SMD/L_Wuerth_MAPI-4020','M4030':'Inductor_SMD/L_Wuerth_MAPI-4030',
      'PH2':'Connector_JST/JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal','Probe':'TestPoint/TestPoint_Pad_D1.0mm',
      'Mount':'MountingHole/MountingHole_2.2mm_M2','Fid':'Fiducial/Fiducial_1mm_Mask2mm'}
for n in (10,12):spec['SH'+str(n)]=f'Connector_JST/JST_SH_SM{n}B-SRSS-TB_1x{n}-1MP_P1.00mm_Horizontal'
mm=p.FromMM
def xy(x,y):return p.VECTOR2I(mm(x),mm(y))
def library():
    for fp,src in spec.items():
        cat,name=src.split('/')
        obj=p.FootprintLoad('/usr/share/kicad/footprints/'+cat+'.pretty',name)
        obj.SetFPID(p.LIB_ID('CB',fp));obj.SetValue(fp);obj.Reference().SetVisible(False);obj.Models().clear()
        if fp not in ['Mount','Probe','Fid']:
            m=p.FP_3DMODEL();m.m_Filename='${KIPRJMOD}/models/'+fp+'.wrl';obj.Add3DModel(m)
        for pad in obj.Pads():
            if pad.GetNumber()=='MP' or fp=='Fid':pad.SetNumber('')
        if fp=='Probe':
            for g in list(obj.GraphicalItems()):
                if g.GetLayer()==p.F_SilkS:obj.Delete(g);continue
                if g.GetLayer()==p.F_CrtYd:g.SetEnd(xy(.75,0))
        if fp=='MINI':
            obj.SetLibDescription('ESP32-S3-MINI-1U, Espressif v1.7 fig 11-2. Same land geometry as S2-MINI-1U.')
        p.PCB_IO_KICAD_SEXPR().FootprintSave(libdir,obj)
def build():
    b=p.BOARD();b.SetCopperLayerCount(4)
    b.GetDesignSettings().SetAuxOrigin(xy(0,H))
    nets={}
    def net(n):
        if n not in nets:
            a=p.NETINFO_ITEM(b,n if n.startswith('unconnected') else '/'+n);b.Add(a);nets[n]=a
        return nets[n]
    for x,y,a,d in [(0,0,W,0),(W,0,W,H),(W,H,0,H),(0,H,0,0)]:
        s=p.PCB_SHAPE(b);s.SetShape(p.SHAPE_T_SEGMENT);s.SetStart(xy(x,y));s.SetEnd(xy(a,d));s.SetWidth(mm(.05));s.SetLayer(p.Edge_Cuts);b.Add(s)
    data=[]
    for ref,obj in parts.items():
        f=p.FootprintLoad(libdir,obj['fp']);b.Add(f)
        f.SetReference(ref);f.SetValue(obj['value']);f.SetFPID(p.LIB_ID('CB',obj['fp']))
        f.SetPosition(xy(obj['x'],obj['y']));f.SetOrientationDegrees(obj['angle'])
        f.SetField('LCSC',obj['code']);f.GetField('LCSC').SetVisible(False)
        f.SetPath(p.KIID_PATH('/'+uid('sheet')+'/'+uid(ref)))
        for pad in f.Pads():
            num=pad.GetNumber();name='block'
            if num:
                i=int(num);name=netname(ref,i,obj['nets'][i-1]);pad.SetNet(net(name))
                pad.SetPinFunction(obj['pins'][i-1])
            if not pad.IsOnLayer(p.F_Cu) and not pad.GetDrillSize().x:continue
            bb=pad.GetBoundingBox()
            data.append((name,ref+':'+num,*p.ToMM(pad.GetPosition()),*p.ToMM(bb.GetSize()),int(pad.GetDrillSize().x>0)))
    def label(string,x,y,sz=.8,angle=0,back=False):
        t=p.PCB_TEXT(b);t.SetText(string);t.SetLayer(p.B_SilkS if back else p.F_SilkS)
        t.SetMirrored(back);t.SetPosition(xy(x,y));t.SetTextSize(xy(sz,sz));t.SetTextThickness(mm(.15));t.SetTextAngleDegrees(angle);b.Add(t)
    label('cheapBCI  2.0',15.3,2.4,1.1)
    label('BENCH',7.8,5.4)
    label('8..1 R B',4.1,26.3,.80)
    label('UP',14.9,35.0);label('DOWN',26,35.1)
    label('+',43.5,35.7,1.1);label('-',43.5,27.05,1.1)
    label('cheapBCI    /    8 CHANNELS',23,5.5,1.2,0,True)
    label('BATTERY ONLY    +    NO HUMAN USE',23,8.4,.85,0,True)
    label('8 7 6 5 4 3 2 1 REF BIAS',3,17.75,.8,-90,True)
    label('IN  /  FROM PARENT',13.5,40,.82,0,True)
    label('OUT  /  TO CHILD',30,40,.82,0,True)
    for i,t in enumerate(['TX','RX','G','IO0','EN']):label(t,41.6,19.6+i*1.6,.8)
    dest=Path('../.cache');dest.mkdir(exist_ok=True)
    (dest/'pads').write_text(f'{W} {H}\n'+'\n'.join(' '.join(map(str,s)) for s in data))
    if 'route' in sys.argv:
        subprocess.run(['../.cache/router'],stdin=open(dest/'pads'),stdout=open(dest/'copper','w'),check=True)
    if 'route' in sys.argv or 'reuse' in sys.argv:
        for line in (dest/'copper').read_text().splitlines():
            n,layer,x,y,u,v,width=line.split()
            if layer=='V':
                t=p.PCB_VIA(b);t.SetPosition(xy(float(x),float(y)));t.SetWidth(mm(.55));t.SetDrill(mm(.30));t.SetLayerPair(p.F_Cu,p.B_Cu)
            else:
                t=p.PCB_TRACK(b);t.SetStart(xy(float(x),float(y)));t.SetEnd(xy(float(u),float(v)));t.SetWidth(mm(float(width)));t.SetLayer(p.F_Cu if layer=='F' else p.B_Cu)
            t.SetNet(net(n));b.Add(t)
        for n,layer,pts in [(G,p.In1_Cu,[(0,0),(W,0),(W,H),(0,H)]),
            (A,p.In2_Cu,[(0,0),(22.45,0),(22.45,18),(18.2,22),(18.2,27),(8,27),(8,H),(0,H)]),
            (V,p.In2_Cu,[(22.85,0),(W,0),(W,H),(8.4,H),(8.4,27.4),(18.6,27.4),(18.6,22.3),(22.85,18.1)])]:
            z=p.ZONE(b);z.SetLayer(layer);z.SetNet(net(n));z.SetLocalClearance(mm(.2));z.SetMinThickness(mm(.2));z.SetPadConnection(p.ZONE_CONNECTION_FULL)
            z.Outline().NewOutline()
            for x,y in pts:z.Outline().Append(mm(x),mm(y))
            b.Add(z)
        p.ZONE_FILLER(b).Fill(b.Zones())
    p.SaveBoard('cheapBCI.kicad_pcb',b)
if __name__=='__main__':
    if 'lib' in sys.argv:library()
    make();build()
