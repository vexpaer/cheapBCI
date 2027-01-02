"""Price purchased board parts and the signal connectors at actual lot quantities."""
import csv,json
from decimal import Decimal as D
from pathlib import Path
from layout import parts,manual
m=Path('manufacturing')
db=json.loads(Path('validation/catalog.json').read_text())
acc=json.loads(Path('validation/accessories.json').read_text())
counts=(1,2,4,8)
def price(v,n):
    return n*next(D(str(p['productPrice'])) for p in v['prices'] if p['startNumber']<=n and (p['endNumber']<0 or n<=p['endNumber']))
def write(name,rows):
    with (m/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
rows=[['Use','Code','MPN or specification','Stock','Unit USD','1 PCB','2 PCBs','4 PCBs','8 PCBs','Basis','URL']]
extras={n:D(0) for n in counts}
def row(use,code,name,quantities):
    if code:
        v=acc['parts'][code]
        assert name==v['componentModelEn'] and v['stockCount']>=max(quantities)
        for n,q in zip(counts,quantities):extras[n]+=price(v,q)
        rows.append([use,code,name,v['stockCount'],price(v,1),*quantities,acc['utc'],'https://jlcpcb.com/partdetail/'+code])
    else:
        rows.append([use,'',name,'','',*quantities,'not quoted',''])
row('J1 per layer','C394370','SHR-10V-S-B',counts)
row('8 signals + REF each, BIAS on root only','C263995','SSH-003T-P0.2-H',[9*n+1 for n in counts])
for use,name,q in [
 ('Cell','Protected 1S 4.20 V Li-ion pack matched 24 AWG PH2.0 pin 1 positive, 800-1200 mAh, use fully charged for stack startup, >=300 mA charging, >=2 A load',1),
 ('Simulator loom','SH crimp-compatible insulated leads (set), strain relief, isolate unpopulated pin 10 on followers',1),
 ('Antenna','2.4 GHz 50 ohm I-PEX-compatible external antenna for S3-MINI-1U, verify mating series',1),
 ('J2 key','Insulating blind plug in position 12, flush fit',counts),
 ('Column','M2 nylon M/F 12 mm body, 4 mm stud, OD <=4 mm',[4*(n-1) for n in counts]),
 ('Base foot','M2 nylon F/F 12 mm, OD <=4 mm',4),
 ('Top fastener','M2 x 5 nylon pan head',4),
 ('Base fastener','M2 x 6 flush countersunk nylon',4),
 ('Retainer','M2 x 10 nylon, OD 6 washer, 3 OD x 2.2 ID x 2.75 mm shoulder sleeve, captive nut',4),
 ('J1 cable stop','Print one sleeve.stl per J1 and bond rigidly to rear with insulating strain relief',counts),
 ('Guard','Print insulating base + matching N-board slider from Interlock-STL.zip',1),
 ('USB','USB 2.0 data cable, overmold <=12 x 7.2 mm, discharge-safe handling',1),
 ('Optional NOW bridge','Generic 8 MB ESP32-S3 devkit with native USB-C (or one extra cheapBCI board + battery/guard) if using ESP-NOW',1)
]:row(use,'',name,[q]*4 if isinstance(q,int) else q)
write('Harness',rows)
table=[['PCBs','SMT USD','Hand-fit J2 J3 J4 USD','All board parts USD','Per board USD','Quoted harness items USD','Quoted subtotal USD','Excluded']]
for n in counts:
    allparts=sum(price(v,n*sum(d['code']==code for d in parts.values())) for code,v in db['parts'].items())
    hand=sum(price(db['parts'][parts[r]['code']],n) for r in manual)
    table.append([n,allparts-hand,hand,allparts,allparts/n,extras[n],allparts+extras[n],'PCB, PCBA fees, attrition, unquoted accessories, receiver, tax and shipping'])
write('Budget',table)
