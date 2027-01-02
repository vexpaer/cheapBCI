"""Generate procurement tables from the snapshot and parse actual CAM geometry."""
import collections, csv, io, json, math, shutil, sys, warnings, zipfile
from pathlib import Path
import gerbonara as gn
from layout import parts, W, H, manual as hand
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor as hexcolor
from subprocess import run

dest=Path('manufacturing')
db=json.loads(Path('validation/catalog.json').read_text())
evidence=json.loads(Path('.cache/audit.json').read_text())
data=db['parts']
groups=collections.defaultdict(list)
for r,d in parts.items():
    if d['code']:groups[d['code']].append(r)
assert groups.keys()==data.keys()
offset={'U1':270,'U3':270,'U5':270,'U6':180,'U7':180,'U8':270,'U9':0,'U10':0,'Q1':180,'Q2':180,'Q3':180,'Q4':180}
names={'RPW':'VQFN-HR-10_RPW_2x2','TQFP64':'TQFP-64_10x10_P0.5','MINI':'ESP32-S3-MINI-1U','SOT6':'SOT-23-6',
       'VSON':'VSON-10-EP_3x3','SOT5':'SOT-23-5','PH2':'JST-PH-2_RA','Up':'2x6-P2.54-H8.5','Down':'2x6-P2.54-H2.5','DCU':'VSSOP-8_P0.5','USB':'TYPE-C-31-M-12','SH10':'JST-SH-10_RA','SH12':'JST-SH-12_RA',
       'M4020':'WE-MAPI-4020','M4030':'WE-MAPI-4030'}
bom=[['Comment','Designator','Footprint','LCSC Part #']]
manual=bom.copy()
cpl=[['Designator','Mid X','Mid Y','Layer','Rotation']]
cost=[['Code','Brand','MPN','Value','Footprint','Catalog package','Assembly','Library','References','Qty','Stock at '+db['utc'],'Unit USD','One node USD','Two nodes USD','Eight nodes USD','URL']]
def price(code,q):
    v=data[code]
    for x in v['prices']:
        if x['startNumber']<=q and (x['endNumber']<0 or x['endNumber']>=q):
            return q*x['productPrice']
    raise ValueError((code,q))
for code,refs in groups.items():
    refs.sort(key=lambda s:int(s[1:]))
    v=data[code];d=parts[refs[0]];qty=len(refs)
    assert all(parts[r]['fp']==d['fp'] and parts[r]['value']==d['value'] for r in refs)
    assert v['stockCount']>=8*qty and v['componentStatus']=='yes',code
    fp=names.get(d['fp'],d['fp']);mpn=v['componentModelEn']
    if refs[0] in hand:
        assert v['assemblyMode']=='manualWeld'
        table=manual
    else:
        assert v['assemblyMode']=='smtWeld'
        table=bom
        for r in refs:
            rec=parts[r]
            cpl.append([r,"%.4fmm"%rec['x'],"%.4fmm"%(H-rec['y']),'Top',(rec['angle']+offset.get(r,0))%360])
    table.append([mpn,','.join(refs),fp,code])
    cost.append([code,v['componentBrandEn'],mpn,d['value'],fp,v['componentSpecificationEn'],v['assemblyMode'],v['componentLibraryType'],','.join(refs),qty,v['stockCount'],v['initialPrice'],*['%.4f'%price(code,n*qty) for n in [1,2,8]],'https://jlcpcb.com/partdetail/'+code])
for filename,rows in [('BOM',bom),('Manual',manual),('CPL',cpl),('Cost',cost)]:
    with (dest/(filename+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows(rows)
def reread(name):
    with (dest/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
a=[r for row in reread('BOM') for r in row['Designator'].split(',')]
b=[row['Designator'] for row in reread('CPL')]
assert sorted(a)==sorted(b)==evidence['refs'] and len(set(a))==111
for row in reread('CPL'):
    r=row['Designator'];d=parts[r]
    assert abs(float(row['Mid X'][:-2])-d['x'])<1e-5 and abs(float(row['Mid Y'][:-2])+d['y']-H)<1e-5
    assert (float(row['Rotation'])-offset.get(r,0)-d['angle'])%360==0
for row in reread('BOM')+reread('Manual'):
    for r in row['Designator'].split(','):
        assert parts[r]['code']==row['LCSC Part #'] and data[parts[r]['code']]['componentModelEn']==row['Comment']

plots=Path(sys.argv[1]);files=sorted(plots.iterdir())
assert len(files)==13 and {p.suffix for p in files}==set('.gbrjob .drl .gtl .gbl .g1 .g2 .gbs .gts .gto .gbo .gtp .gm1'.split())
logs=['Catalog snapshot UTC '+db['utc'],'BOM / CPL / top paste / schematic = 111 SMT references, hand-fit J2/J3/J4 excluded.',f'{len(groups)} in-stock part numbers. Standalone component subtotals in USD without wastage or fees.']
for n in [1,2,8]:
    total=sum(price(code,n*len(refs)) for code,refs in groups.items())
    logs.append(f'{n} nodes   {total:.4f} USD   {total/n:.4f} per board   SMT only {total-sum(price(parts[r]["code"],n) for r in hand):.4f}')
holes=[];slots=[]
with zipfile.ZipFile(dest/'Gerber.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    for file in files:
        if file.suffix=='.gbrjob':
            assert len(json.loads(file.read_text())['FilesAttributes'])==10
        elif file.suffix=='.drl':
            with warnings.catch_warnings(record=True) as ws:
                x=gn.ExcellonFile.open(file)
            for w in ws:
                logs.append('Gerbonara parser note '+file.name+' '+str(w.message).split(': ',1)[-1])
                assert 'G90 header statement found after end of header' in str(w.message)
            assert len(x.objects)==(6 if 'NPTH' in file.name else len(evidence['holes'])-6+4)
            for o in x.objects:
                if hasattr(o,'x'):holes.append((o.x,o.y,o.tool.diameter))
                else:
                    assert o.y1==o.y2 and 'NPTH' not in file.name
                    slots.append(((o.x1+o.x2)/2,o.y1,o.aperture.diameter,o.aperture.diameter+abs(o.x1-o.x2)))
            shutil.copyfile(file,dest/file.name)
        else:
            x=gn.GerberFile.open(file)
            assert x.objects and file.read_text().strip().endswith('M02*')
            if file.suffix=='.gtp':
                paste=collections.Counter((o.attrs['.C'][0],round(o.x,5),round(o.y,5)) for o in x.objects)
                assert paste==collections.Counter(tuple(p) for p in evidence['paste'])
                assert {k[0] for k in paste}==set(a)
            if file.suffix=='.gm1':
                assert len(x.objects)==4
                assert {(o.x1,o.y1) for o in x.objects}=={(0,0),(W,0),(W,H),(0,H)}
            logs.append(file.name+'    objects '+str(len(x.objects)))
        z.write(file,file.name)
def drills(s):return sorted(tuple(round(i,4) for i in row) for row in s)
assert drills(holes)==drills(evidence['holes']) and drills(slots)==drills(evidence['slots'])
logs+=[f'All {len(holes)} round holes and four plated slots agree with PCB. M48, metric decimal, G90 absolute.',f'All {sum(paste.values())} top paste flash centers and references agree with the PCB. No bottom paste.','CAM origin (0,0) is bottom left. Edge center lines give 50 x 49 mm.','No vendor order, proprietary DFM, RF test, or physical inspection performed.']
Path('validation/production.txt').write_text('\n'.join(logs)+'\n')
print('\n'.join(logs[:7]))

# Draw pin markers at the PCB pad positions, not inferred from CPL angles.
pdf=Canvas(str(dest/'Assembly.pdf'),pagesize=(1220,880))
navy='#163249';teal='#007971';red='#c43f21';muted='#496373'
sizes={'RGT':(3,3),'RPW':(2,2),'SOT3':(1.4,3),'R0603':(2.48,1.02),'C0603':(2.48,1.04),'C0805':(3.13,1.46),'C1210':(4.05,2.58),'TQFP64':(10,10),'MINI':(15.4,15.4),'M4020':(4.1,4.1),'M4030':(4.1,4.1),'SOT5':(1.7,3),'SOT6':(1.7,3),'VSON':(3,3),'SMA':(4.5,2.7),'SH10':(12,4.3),'SH12':(14,4.3),'PH2':(5.9,7.6),'USB':(8.94,7.3),'DCU':(2.0,2),'Up':(15.24,5.08),'Down':(15.24,5.08),'Probe':(1,1),'Fid':(1,1),'Mount':(2.2,2.2)}
S=14.8;origin=(35,81)
def label(x,y,text,size=11,col=navy,bold=False,center=False):
    pdf.setFont('Helvetica-Bold' if bold else 'Helvetica',size);pdf.setFillColor(hexcolor(col))
    (pdf.drawCentredString if center else pdf.drawString)(x,y,text)
def xy(x,y):return origin[0]+x*S,origin[1]+(H-y)*S
for page in [1,2]:
    label(35,836,'cheapBCI    /    2.3.1',21,teal,True)
    label(270,836,'TOP ASSEMBLY' if page==1 else 'PIN 1   /   POLARITY',21,navy,True)
    label(840,837,'BENCH PROTOTYPE     /     50 x 49 mm     /     0'+str(page),13,muted,True)
    pdf.setStrokeColor(hexcolor(navy));pdf.setLineWidth(1.3);pdf.setFillColor(hexcolor('#f3f6f7'))
    pdf.rect(*origin,W*S,H*S,fill=1)
    for r,d in parts.items():
        special=r[0] in 'UJDQ'
        fp=d['fp'];w,h=sizes[fp];x=d['x'];y=d['y']
        if fp=='PH2':x+=1;y+=2.45

        if fp=='SH12':y+=.45
        x,y=xy(x,y)
        fill='#e2eeed' if r[0] in 'CL' else '#ffffff'
        if special:fill='#c8e9e5' if r not in hand else '#ffe2bb'
        if not special and page==2:fill='#e8edf0'
        pdf.saveState();pdf.translate(x,y);pdf.rotate(d['angle'])
        pdf.setFillColor(hexcolor(fill));pdf.setStrokeColor(hexcolor(teal if special else '#93a9b4'));pdf.setLineWidth(.8)
        if fp in ['Mount','Probe','Fid']:pdf.circle(0,0,w*S/2,fill=1)
        else:pdf.roundRect(-w*S/2,-h*S/2,w*S,h*S,2.8,fill=1)
        if page==1 or special:
            if fp in ['TQFP64','MINI','Up','Down','SH10','PH2','USB']:
                label(0,2,r,13,navy,True,True)
                label(0,-12,d['value'],8,muted,False,True)
            else:label(0,-3,r,7 if fp in ['Probe','Fid'] else 10,navy,True,True)
        pdf.restoreState()
        if special:
            px,py=xy(*evidence['pad1'][r]);pdf.setFillColor(hexcolor(red));pdf.circle(px,py,4.4 if page==1 else 6.8,fill=1,stroke=0)
            if page==2:label(px,py-2.7,'K' if r=='D1' else '+' if r=='J4' else '1',8,'#ffffff',True,True)
    if page==1:
        label(844,770,'Placement key',18,teal,True)
        groups2=[('INPUT  /  J1','Pins 1-8   CH8 to CH1','9   REF      10   BIAS'),('LINK  /  J2, J3','J2   UP     J3   DOWN','J2 top / J3 underside / remove 12'),('POWER  /  J4','PH-2 (0.88 mm) 1 CELL+  2 PACK-','Root only, protected 1S, ~270 mA'),('BENCH  /  J5 native USB','TP1 GND   TP2 IO0   TP3 EN','Solder 4 shell slots; USB-only flash'),('MECHANICAL','Four M2 mounts, 12 mm spacers','13.6 mm pitch / 180 deg per layer'),('RF  /  U2','S3-MINI-1U-N8, external antenna','Only root transmits; S3 devkit bridge OK')]
        for i,(h,l1,l2) in enumerate(groups2):
            y=716-103*i;label(844,y,h,13,navy,True);label(844,y-24,l1,13,muted);label(844,y-44,l2,13,muted)
    else:
        label(844,770,'Assembly library rotation',17,teal,True)
        label(844,740,'Ref          LCSC                    PCB       + trim       CPL',12,muted,True)
        for i,r in enumerate(['U1','U2','U3','U4','U5','U6','U7','U8','U9','U10','Q1','Q2','Q3','Q4','J1','J5','D1']):
            d=parts[r];ang=d['angle'];s=offset.get(r,0);y=709-22*i
            for x,v in zip([844,896,1007,1071,1131],[r,d['code'],ang,s,(ang+s)%360]):label(x,y,str(v),13,navy,True)
        for i,t in enumerate(['Dots indicate pad 1, K or battery +.','CPL uses housing center, CCW degrees.','Do not apply the offset twice.','Verify J1/J5 XY + angle & U2 in JLC 3D.','Order >=5 mm edge rails + ENIG finish.','Confirm/touch-up J5 four shell slots.','Hand solder J2 top, J3 underside, J4 top.','U2 requires 15.4 mm module, not QFN.']):
            label(844,329-25*i,t,12,red if i in (3,5,7) else muted)
    label(35,39,'F.Cu    /    LOOKING DOWN ON COMPONENTS       +       PLACEMENT MAP, NOT TO SCALE       +       RED DOT = PIN 1 OR CATHODE',11,muted,True)
    pdf.showPage()
pdf.save()
run(['pdftoppm','-singlefile','-scale-to','1650','-png',str(dest/'Assembly.pdf'),'docs/img/assembly'],check=True)
