"""Sensitivity study, run from repository root with ngspice on PATH."""
from pathlib import Path
from tempfile import TemporaryDirectory
from math import pi, sqrt
import subprocess
from layout import parts

def ohm(ref):
    value=parts[ref]['value']
    for unit,mul in dict(R=1,k=1000,M=1e6).items():
        if unit in value:
            a,b=value.split(unit,1)
            return float(a+('.'+b if b else ''))*mul
    return float(value)

def local_reference(stray_pf):
    # Single pole model for the closed-loop follower. Only common-mode
    # conversion is evaluated, not amplifier stability, CMRR or protection.
    r=ohm('R1')+ohm('R2')
    rr=ohm('R17')+ohm('R18')
    deck=f"""cheapBCI small-signal common mode sensitivity
Vcm cm 0 DC 0 AC 1
Rplus cm plus {r}
Cplus plus 0 20p
Rold cm old {rr}
Cold old 0 160p
Rnew cm follower {rr}
Cin follower 0 {4+stray_pf}p
Eunity src 0 follower 0 1
Rbw src pole 1k
Cbw pole 0 {1/(2*pi*1e3*10e6)}
Eout out 0 pole 0 1
R38 out ref0 {ohm('R38')}
"""
    deck+="Cnode ref0 0 160p\n"
    deck+=f""".control
ac lin 3 50 60
let before=mag(v(plus)-v(old))
let after=mag(v(plus)-v(ref0))
set wr_singlescale
wrdata results before after
quit
.endc
.end
"""
    with TemporaryDirectory() as d:
        Path(d,'ac.cir').write_text(deck)
        p=subprocess.run(['ngspice','-b','ac.cir'],cwd=d,capture_output=True,text=True)
        if p.returncode or 'error' in (p.stdout+p.stderr).lower():
            raise RuntimeError(p.stdout+p.stderr)
        rows=[list(map(float,s.split())) for s in Path(d,'results').read_text().splitlines()]
    assert len(rows)==3
    for f,before,after in rows:
        assert f in (50,55,60)
        def rc(res,pf):return 1/(1+2j*pi*f*res*pf*1e-12)
        expected=abs(rc(r,20)-rc(rr,160))
        assert abs(expected-before)<1e-7
        print(f'{stray_pf:3d} {f:2.0f} {100*before:10.5f} {100*after:10.5f}')

def window():
    from itertools import product
    r=[ohm(k) for k in ('R58','R59','R60')]
    corners=[]
    for label,levels in [('UV rise',(1.183,1.2,1.223)),('UV fall',(1.076,1.09,1.116)),('OV rise',(1.183,1.2,1.223)),('OV fall',(1.076,1.09,1.116))]:
        def threshold(t,a,b,c,i,j):
            if label.startswith('UV'):
                return t*(a+b+c)/(b+c)+a*(i+j*c/(b+c))
            return t*(a+b+c)/c+i*a+j*(a+b)
        vals=[threshold(t,r[0]*a,r[1]*b,r[2]*c,i,j) for t in levels for a,b,c in product((.99,1.01),repeat=3) for i,j in product((-1e-7,1e-7),repeat=2)]
        corners.append((min(vals),threshold(levels[1],*r,0,0),max(vals)))
        print(label,'LOCAL V min/typ/max',*(round(x,4) for x in corners[-1]))
    assert corners[0][2]<3.7 and corners[1][0]>3 and corners[3][0]>4.5
    return corners

def power(n,cell,tx,slave,usb=False,link=.092):
    # Constant power screen only. Aggregate series R assumed, not measured.
    p=[3.3*(d+2)/900 + boost*a/800 for d,a in [(tx,8.5)]+[(slave,7.5)]*(n-1)]
    bus=[cell]*n
    for _ in range(80):
        if min(bus)<1.8:break
        currents=[w/u for w,u in zip(p,bus)]
        drop=[link*sum(currents[k:]) for k in range(1,n)]
        nb=[cell-(.08 if usb else .30)*sum(currents)-sum(drop[:i]) for i in range(n)]
        change=max(abs(x-y) for x,y in zip(nb,bus))
        bus=nb
        if change<1e-8:break
    prefix=f'{link*1000:3.0f} {"USB" if usb else "BAT"} {n:2} {cell:.1f} {tx:4} {slave:3}'
    if change>=1e-8 or min(bus)<1.8:
        print(prefix,'outside model');return
    amps=sum(currents)
    limit=1500/(ohm('R51')*1.01) if usb else 2.0
    local=cell-(0 if usb else .24*amps)
    status=[]
    if cell<rise[2]:status.append('cold-start uncertain' if cell>=rise[0] else 'cold-start blocked')
    if local<fall[2]:status.append('UV possible' if local>=fall[0] else 'UV stop')
    if amps>limit:status.append('over budget')
    if min(bus)<2.5:status.append('low rail')
    if n==8 and tx==355 and slave==80 and cell in (3.7,4.3) and link==.092:
        assert not status
    print(prefix,f'{amps:.4f} {local:.3f} {min(bus):.3f}',', '.join(status) or 'screen')

def charger():
    low,nom,hi=[k/(ohm('R50')*m) for k,m in [(797,1.01),(890,1),(975,.99)]]
    imax=1720/(ohm('R51')*.99)
    print('CC A min/typ/max',low,nom,hi,'default termination A nominal',nom*.1)
    print('ILIM A min/typ/max',1500/(ohm('R51')*1.01),1610/ohm('R51'),imax)
    print('Fast timer hours min/typ/max',*[10*ohm('R52')/1000*k*m/3600 for k,m in [(36,.99),(48,1),(60,1.01)]])
    for vin,vbat,vout,load,cc in [(5,3.7,4.4,.2,nom),(5.25,2.9,4.3,imax-hi,hi),(5.25,0,4.3,imax,0)]:
        loss=(vin-vbat)*cc+(vin-vout)*load
        print(f'VIN {vin} BAT {vbat} OUT {vout} SYS {load:.3f} CC {cc:.3f} U9 W {loss:.3f}, Tj at 40 C and 44.5 K/W {40+44.5*loss:.1f} C')
    print('LM73100 2 A, 44.85 mOhm loss W / rise K',4*.04485,4*.04485*74.5)
    assert hi<.30 and imax<1.5

if __name__=='__main__':
    print('Engineering estimates only. No board or body involved.')
    print(next(s for s in subprocess.check_output(['ngspice','-v'],text=True).splitlines() if 'ngspice-' in s))
    print('One local 8-channel REF, 1 V CM. Added RIN pF / Hz / passive % / buffered %')
    for extra in (0,10,25):local_reference(extra)
    charger()
    rise,fall,_,_=window()
    print('BAT 240+60 / USB 0+80 mOhm. Forced-on DC solution even if inhibited. Cold start assumes unloaded LOCAL. Last rail screen 2.5 V.')
    print('Uncorrelated input and reference series resistors, 300 K, 0.5-45 Hz, uVrms')
    print('thermal',round(sqrt(4*1.380649e-23*300*sum(map(ohm,['R1','R2','R17','R18','R38']))*44.5)*1e6,4))
    print('Current screen. Voltage across chain, both intact / one short, uA, resistors -1%')
    for rail in (4.2,5.25,6.1):
        for ref in ('R1','R17','R19'):
            fault=rail/(.99*ohm(ref))*1e6
            print(f'{rail} {ref} {fault/2:.3f} {fault:.3f}')
    top,bot=ohm('R36'),ohm('R37')
    boost=1.233*(1+top/bot)
    lo=1.208*(1+.99*top/(1.01*bot))-1e-6*1.01*top
    hi=1.258*(1+1.01*top/(.99*bot))+1e-6*1.01*top
    print(f'BOOST ideal {boost:.4f} V, static sensitivity {lo:.4f}..{hi:.4f} V, no ripple')
    print('link_mOhm Source boards source_V root_mA slave_mA total_A LOCAL_V last_V result')
    for n in (1,2,4,8):
        for scenario in [(3.7,120,40),(3.7,355,80),(3.4,355,80),(3.0,355,80),(3.0,355,120),(4.3,120,40,True),(4.3,355,80,True),(4.3,355,120,True),(3.7,355,120,False,.12)]:
            power(n,*scenario)
    print('Boards / SPS / raw Mbit/s / framed Mbit/s / busiest link % / USB payload kB/s / serial delay us')
    for n in range(1,9):
        for rate in (250,500,1000):
            raw=n*24*8*rate
            air=(n*24*4+14)*rate//4
            links=[14+24*i for i in range(1,n)]
            print(f'{n} {rate:4} {raw/1e6:.3f} {air*8/1e6:.3f} {max(links,default=0)*rate/4000:.2f} {air/1000:.2f} {sum(links)*2.5:.1f}')
