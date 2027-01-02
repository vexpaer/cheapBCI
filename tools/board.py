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
spec['RGT']='Package_DFN_QFN/VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm'
spec['RPW']='Package_TO_SOT_SMD/SOT-363_SC-70-6'
spec['SOT3']='Package_TO_SOT_SMD/SOT-23'
spec['USB']='Connector_USB/USB_C_Receptacle_HRO_TYPE-C-31-M-12'
spec['DCU']='Package_SO/VSSOP-8_2.3x2mm_P0.5mm'
spec['Up']=spec['Down']='Connector_PinHeader_2.54mm/PinHeader_2x06_P2.54mm_Vertical'
for n in (10,):spec['SH'+str(n)]=f'Connector_JST/JST_SH_SM{n}B-SRSS-TB_1x{n}-1MP_P1.00mm_Horizontal'
mm=p.FromMM
def xy(x,y):return p.VECTOR2I(mm(x),mm(y))
def library():
    for fp,src in spec.items():
        if (Path(libdir)/(fp+'.kicad_mod')).exists():continue
        cat,name=src.split('/')
        obj=p.FootprintLoad('/usr/share/kicad/footprints/'+cat+'.pretty',name)
        obj.SetFPID(p.LIB_ID('CB',fp));obj.SetValue(fp);obj.Reference().SetVisible(False);obj.Models().clear()
        if fp not in ['Mount','Probe','Fid']:
            m=p.FP_3DMODEL();m.m_Filename='${KIPRJMOD}/models/'+fp+'.wrl';obj.Add3DModel(m)
        if fp=='RPW':
            # JLC C3210761 land pattern. Pins 5 and 6 are long inner power lands.
            for g in list(obj.GraphicalItems())+list(obj.Pads()):obj.Delete(g)
            obj.SetLibDescription('Texas Instruments RPW0010A 2x2 mm, C3210761')
            obj.SetKeywords('LM73100 VQFN-HR')
            for i,(x,y,w,h) in enumerate([(-.9,-.9,.6,.6),(-.9,-.225,.6,.25),(-.9,.225,.6,.25),(-.9,.9,.6,.6),(-.25,0,.3,2.4),(.25,0,.3,2.4),(.9,.9,.6,.6),(.9,.225,.6,.25),(.9,-.225,.6,.25),(.9,-.9,.6,.6)],1):
                pad=p.PAD(obj);pad.SetNumber(str(i));pad.SetAttribute(p.PAD_ATTRIB_SMD)
                pad.SetLayerSet(p.PAD.SMDMask());pad.SetShape(p.PAD_SHAPE_ROUNDRECT)
                pad.SetSize(xy(w,h));pad.SetRoundRectRadiusRatio(.05/min(w,h))
                pad.SetPosition(xy(x,y));obj.Add(pad)
            for ly,w in [(p.F_CrtYd,1.46),(p.F_Fab,1)]:
                for a,b,c,d in [(-w,-w,w,-w),(w,-w,w,w),(w,w,-w,w),(-w,w,-w,-w)]:
                    g=p.PCB_SHAPE(obj);g.SetShape(p.SHAPE_T_SEGMENT);g.SetStart(xy(a,b));g.SetEnd(xy(c,d));g.SetLayer(ly);g.SetWidth(mm(.05));obj.Add(g)
            g=p.PCB_SHAPE(obj);g.SetShape(p.SHAPE_T_CIRCLE);g.SetCenter(xy(-1.5,-1.45));g.SetEnd(xy(-1.42,-1.45));g.SetWidth(mm(.13));g.SetLayer(p.F_SilkS);obj.Add(g)
        if fp=='SH10':
            for g in list(obj.GraphicalItems())+list(obj.Pads()):g.Move(xy(0,-.45))
        if fp in ('USB','PH2'):
            for g in list(obj.GraphicalItems()):
                if g.GetLayer()==p.F_SilkS and g.GetBoundingBox().GetBottom()>mm(2.55 if fp=='USB' else 5.7):obj.Delete(g)
        if fp=='PH2':
            for pad in obj.Pads():
                pad.SetDrillSize(xy(.88,.88))
                pad.SetSize(xy(1.36,1.80))
        if fp=='DCU':
            for pad in obj.Pads():pad.SetSize(xy(.9,.30))
        if fp in ('Up','Down'):
            obj.SetLibDescription('Keyed 2x6, 2.54mm pitch, hole 12 deleted. Fit '+('from underside' if fp=='Down' else 'from top'))
            for g in list(obj.GraphicalItems()):obj.Delete(g)
            for layer,x,y in [(p.B_CrtYd if fp=='Down' else p.F_CrtYd,7.9,2.85),(p.B_SilkS if fp=='Down' else p.F_SilkS,7.65,2.55)]:
                for a,b,c,d in [(-x,-y,x,-y),(x,-y,x,y),(x,y,-x,y),(-x,y,-x,-y)]:
                    g=p.PCB_SHAPE(obj);g.SetShape(p.SHAPE_T_SEGMENT);g.SetStart(xy(a,b));g.SetEnd(xy(c,d));g.SetWidth(mm(.05 if layer in (p.F_CrtYd,p.B_CrtYd) else .12));g.SetLayer(layer);obj.Add(g)
        for pad in list(obj.Pads()):
            if fp in ('Up','Down'):
                i=int(pad.GetNumber())-1
                if i==11:obj.Delete(pad);continue
                pad.SetPosition(xy(round(6.35-2.54*(i//2),3),1.27 if i%2==0 else -1.27))
            if fp=='USB' and pad.GetNumber():
                n=pad.GetNumber()
                if n in ('B1','B4','B9','B12'):obj.Delete(pad);continue
                n={'A1':'A1B12','A4':'A4B9','A9':'B4A9','A12':'B1A12'}.get(n,n)
                pad.SetNumber(str(usb_pads.index(n)+1))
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
    label('cheapBCI',7.7,41.45,1.05)
    label('Vexpaer',19,20,1.9,0,True)
    label('UP',6.95,4.9);label('DOWN',34,41.7)
    label('USB',47.4,19.6)
    for i,t in enumerate(['G','IO0','EN']):label(t,46.5,9+i*2,.8)
    label('1',22.4,6.4,.8,0,True);label('1',27.6,42.6,.8,0,True)
    for i,t in enumerate(['8','7','6','5','4','3','2','1','R','B']):
        label(t,2.55+1.3*(i%2),15.85+i,.8,0,True)
    label('J1',3.2,13.5,.85,0,True)
    label('REF = R    BIAS = B',9,29,.8,0,True)
    for i,t in enumerate(['+','-']):label(t,13.5+2*i,45.3,.9,0,True)
    label('1S PH2',14.5,47.6,.8,0,True)
    for i,t in enumerate(['G','IO0','EN']):label(t,46.8,9+i*2,.8,0,True)
    label('UP',16,7.4,.9,0,True);label('DOWN',34,41.6,.9,0,True)
    label('BENCH ONLY',35,21,.85,0,True)
    label('USB-C',46,27,1,90,True)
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
        for n,layer,pts in [(rail,ly,[(0,0),(W,0),(W,H),(0,H)]) for rail,ly in [(G,p.In1_Cu),(V,p.In2_Cu)]]:
            z=p.ZONE(b);z.SetLayer(layer);z.SetNet(net(n));z.SetLocalClearance(mm(.2));z.SetMinThickness(mm(.2));z.SetPadConnection(p.ZONE_CONNECTION_FULL)
            z.Outline().NewOutline()
            for x,y in pts:z.Outline().Append(mm(x),mm(y))
            b.Add(z)
        p.ZONE_FILLER(b).Fill(b.Zones())
    p.SaveBoard('cheapBCI.kicad_pcb',b)
if __name__=='__main__':
    if 'lib' in sys.argv:library()
    make();build()
