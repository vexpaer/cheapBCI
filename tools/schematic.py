from layout import *
from pathlib import Path
from uuid import uuid5,NAMESPACE_DNS
def uid(s):
    return str(uuid5(NAMESPACE_DNS,'cheapbci.v2.'+s))
def fx(sz,just='',hide=False):
    return f'(effects (font(size {sz} {sz})) '+(f'(justify {just})' if just else '')+(' (hide yes)' if hide else '')+')'
def netname(ref,i,n):
    return n if n!='-' else f'unconnected-({ref}-{parts[ref]["pins"][i-1]}-Pad{i})'
def make():
    root=uid('sheet')
    lib={};cache={};items=[]
    def text(x,y,t,size=2):
        items.append(f'(text "{t}" (exclude_from_sim no)(at {x} {y} 0){fx(size,"left")}(uuid {uid(t)}))')
    text(15,17,'cheapBCI    /    02.3.1   +     8 CH SYNCHRONOUS NODE',4)
    text(15,25,'CBM24AD99Q     |     ESP32-S3-MINI-1U     |     1S BATTERY     |     BENCH ONLY',2)
    text(15,33,'01    ELECTRODES   /   2 x 120k per input   /   local REF, root BIAS')
    text(172,33,'02    ANALOG FRONT END   /   4.5 V reference')
    text(329,33,'03    CONTROLLER   /   3.3 V I/O')
    text(455,33,'04    LINK   /   180 degree stack')
    text(15,199,'05    LOCAL BYPASS   /   VCAP + VREF + AFE supplies')
    text(200,199,'06    DIGITAL   /   reset, biasing and termination')
    text(414,199,'07    PROGRAMMING   /   native USB-C')
    text(15,290,'08    POWER   /   protected cell at root   /   3.3 V buck-boost + 5 V filtered boost')
    text(421,290,'09    MECHANICAL')
    pos={'U1':(213,111),'U2':(368,111),'J1':(126,63),'J2':(500,61),'J3':(500,110),
         'U3':(500,160),'J4':(44,311),'U4':(135,317),'U5':(240,313),'U6':(345,313)}
    pos.update(U7=(126,168),R38=(430,371),C27=(477,371),R39=(524,371))
    text(414,354,'10    LOCAL REFERENCE   /   follower isolation + bypass + gate')
    for i in range(20): pos['R'+str(i+1)]=(32+45*(i%2),46+14*(i//2))
    for i,k in enumerate(['R21','C1']): pos[k]=(126,120+i*17)
    for i in range(12): pos['C'+str(i+2)]=(33+i%4*43,215+i//4*19)
    for i,k in enumerate([f'R{j}' for j in range(22,35)]+['C14','C15','C16','C17']):
        pos[k]=(216+i%4*51,213+i//4*15)
    pos.update(TP1=(415,225),TP2=(415,245),TP3=(415,265),H4=(562,309),U8=(557,160),U9=(544,221),J5=(477,239))
    for i,k in enumerate([f'R{j}' for j in range(40,51)]+['C28','C29','C30']):
        pos[k]=(33+40*(i%4),272) if i<4 else (79+44*(i-4),382)
    pos.update(R50=(538,248),C28=(553,186),C29=(539,262),C30=(539,275))
    for i,k in enumerate(['L1','C18','C19','C20','R35','C21','L2','D1','R36','R37','C22','C23','C24','C25','C26']):
        pos[k]=(35+i%7*57,347+i//7*16)
    for j in range(3):
        pos['H'+str(j+1)]=(436+44*j,309)
        pos['FID'+str(j+1)]=(436+44*j,331)
    text(16,393,'SPI MODE 1   /   27 BYTES PER NODE   /   CLKSEL = ROOT   /   IN1..8N = REF   /   PH2 PIN 1 +   /   VBAT = STACK SYSTEM RAIL')
    pos.update(U10=(423,457),Q1=(85,456),Q2=(148,456),Q3=(211,456),Q4=(274,456),U9=(352,462))
    for i in range(7):pos['R'+str(i+51)]=(40+62*i,430)
    pos['C31']=(480,430)
    pos.update(R58=(481,451),R59=(481,467),R60=(481,483),C32=(538,451))
    for ref,d in parts.items():
        x,y=pos[ref];x=round(x/1.27)*1.27;y=round(y/1.27)*1.27
        value,pins,nets,fp=d['value'],d['pins'],d['nets'],d['fp']
        key='Feed' if ref=='R35' else fp if ref[0]!='U' else value
        pr=ref.rstrip('0123456789')
        count=len(nets);simple=count<=2
        w=12.7 if not simple else 3.81
        rows=(count+1)//2
        h=(rows+1)*1.905 if not simple else 2.54
        h=round(h/1.27)*1.27
        pinlist=[];instance=[]
        for i,(name,net) in enumerate(zip(pins,nets),1):
            left=i<=rows
            off=-(w+2.54) if left else w+2.54
            dy=0 if simple else (rows//2-((i-1)%rows))*3.81
            ang=0 if left else 180
            kind='passive'
            if ref.startswith('U'):
                if name in ['VDD','VSS','AVDD','AVDD1','AVSS','AVSS1','DGND','DVDD','3V3','GND','PGND','VCC','VINA','VIN','EP'] or (ref=='U6' and name=='IN'): kind='power_in'
                elif (ref,name) in [('U4','VOUT'),('U6','OUT')]:kind='power_out'
                elif ref=='U7' and name=='OUT':kind='tri_state'
                elif name in ['DOUT','DRDY_N','BIASOUT','1Y','2Y','SW']: kind='output'
                elif name.startswith(('IN','IO','GPIO')) or name=='CLK':kind='bidirectional' if not name.startswith('IN') else 'input'
                elif name in ['SHDN_N','CS_N','DIN','SCLK','PWDN_N','RESET_N','START','DAISY_IN','CLKSEL','RESV1','EN','1A','2A','FB','PS_SYNC']:kind='input'
            if (ref,i) in [('J5',1),('J5',2),('J4',1),('U10',6),('U9',10),('D1',1),('R35',2)]:kind='power_out'
            pinlist.append(f'(pin {kind} line (at {off} {dy} {ang})(length 2.54)(name "{name}" {fx(1.0)})(number "{i}" {fx(0.9)}))')
            xx=x+off; yy=y-dy
            u=uid('end'+ref+'.'+str(i))
            instance.append(f'(pin "{i}" (uuid {uid("pin"+ref+str(i))}))')
            if net=='-':items.append(f'(no_connect(at {xx} {yy})(uuid {u}))')
            else:
                ax=xx+(-2.54 if left else 2.54)
                items.append(f'(wire (pts(xy {xx} {yy})(xy {ax} {yy}))(stroke(width 0)(type default))(uuid {uid("w"+u)}))')
                items.append(f'(label "{net}" (at {ax} {yy} {180-ang}) {fx(1.1,"right bottom" if not left else "left bottom")}(uuid {u}))')
        drawing=f'(rectangle(start {-w} {h})(end {w} {-h})(stroke(width 0.254)(type default))(fill(type background)))'
        if pr=='C':
            drawing=''.join(f'(polyline(pts {pts})(stroke(width 0.28)(type default))(fill(type none)))' for pts in ['(xy -3.81 0)(xy -0.7 0)','(xy -0.7 2)(xy -0.7 -2)','(xy 0.7 2)(xy 0.7 -2)','(xy 0.7 0)(xy 3.81 0)'])
        if pr=='D':drawing+='(polyline(pts(xy -1.5 2)(xy -1.5 -2)(xy -1.5 0)(xy 1.5 1.7)(xy 1.5 -1.7)(xy -1.5 0))(stroke(width 0.25)(type default))(fill(type none)))'
        common=f'''(pin_names (offset 0.7) {'(hide yes)' if simple and pr!='D' else ''})(exclude_from_sim no)(in_bom yes)(on_board yes)
        (property "Reference" "{pr}" (at 0 {h+2} 0){fx(1.2)})
        (property "Value" "{key}" (at 0 {-h-2} 0){fx(1.2)})
        (property "Footprint" "CB:{fp}" (at 0 0 0){fx(1,'',True)})
        (symbol "{key}_0_1" {drawing})(symbol "{key}_1_1" {''.join(pinlist)}))'''
        lib[key]=f'(symbol "{key}" '+common
        cache[key]=f'(symbol "CB:{key}" '+common
        items.append(f'''(symbol(lib_id "CB:{key}")(at {x} {y} 0)(unit 1)(exclude_from_sim no)(in_bom {'yes' if d['code'] else 'no'})(on_board yes)(dnp no)
        (uuid {uid(ref)})(property "Reference" "{ref}"(at {x} {y-h-2} 0){fx(1.27)})
        (property "Value" "{value}"(at {x} {y+h+2} 0){fx(1.15)})
        (property "Footprint" "CB:{fp}"(at {x} {y} 0){fx(1,'',True)})
        (property "LCSC" "{d['code']}"(at {x} {y} 0){fx(1,'',True)})
        {''.join(instance)}
        (instances(project "cheapBCI"(path "/{root}"(reference "{ref}")(unit 1)))))''')
    for kind,end in [('sym','kicad_sym'),('fp','pretty')]:
        Path(kind+'-lib-table').write_text(f'({kind}_lib_table\n (version 7)\n (lib (name "CB") (type "KiCad") (uri "${{KIPRJMOD}}/CB.{end}") (options "") (descr "cheapBCI v2")))\n')
    Path('CB.kicad_sym').write_text('(kicad_symbol_lib(version 20250114)(generator "cheapBCI")\n'+'\n'.join(lib.values())+')')
    Path('cheapBCI.kicad_sch').write_text(f'''(kicad_sch(version 20250114)(generator "cheapBCI")(uuid {root})(paper "A1")
    (title_block(title "cheapBCI / Eight-channel acquisition node")(rev "2.3.1")(company "Ximing Wang"))
    (lib_symbols {' '.join(cache.values())})
    '''+'\n'.join(items)+'(sheet_instances(path "/"(page "1"))))')
if __name__=='__main__':
    import os
    os.chdir(Path(__file__).resolve().parents[1]/'hardware')
    make()
