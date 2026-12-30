"""Sensitivity study, run from repository root with ngspice on PATH."""
from pathlib import Path
from tempfile import TemporaryDirectory
from math import pi, sqrt
import subprocess
from layout import parts

def ohm(ref):
    value=parts[ref]['value']
    return float(value[:-1])*dict(R=1,k=1000,M=1e6)[value[-1]]

def shared_reference(n, cable_pf, stray_pf):
    # Single pole model for the closed-loop follower. Only common-mode
    # conversion is evaluated, not amplifier stability, CMRR or protection.
    r=ohm('R1')+ohm('R2')
    rr=ohm('R17')+ohm('R18')
    deck=f"""cheapBCI small-signal common mode sensitivity
Vcm cm 0 DC 0 AC 1
Rplus cm plus {r}
Cplus plus 0 20p
Rold cm old {rr}
Cold old 0 {160*n+(n-1)*cable_pf}p
Rnew cm follower {rr}
Cin follower 0 {4+stray_pf}p
Eunity src 0 follower 0 1
Rbw src pole 1k
Cbw pole 0 {1/(2*pi*1e3*10e6)}
Eout out 0 pole 0 1
R38 out ref0 {ohm('R38')}
"""
    for j in range(n):
        deck+=f"Cnode{j} ref{j} 0 {160+(cable_pf if j else 0)}p\n"
        if j: deck+=f"Rwire{j} ref{j-1} ref{j} 0.05\n"
    deck+=f""".control
ac lin 3 50 60
let before=mag(v(plus)-v(old))
let after=mag(v(plus)-v(ref{n-1}))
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
        expected=abs(rc(r,20)-rc(rr,160*n+(n-1)*cable_pf))
        assert abs(expected-before)<1e-7
        print(f'{n:2d} {cable_pf:3d} {stray_pf:3d} {f:2.0f} {100*before:10.5f} {100*after:10.5f}')

def power(n,cell,tx,slave):
    # Constant-power DC chain, 60 milliohms round trip per link.
    p=[3.3*(d+2)/900 + boost*a/800 for d,a in [(tx,8.5)]+[(slave,7.5)]*(n-1)]
    bus=[cell]*n
    for _ in range(40):
        currents=[w/u for w,u in zip(p,bus)]
        drop=[.06*sum(currents[k:]) for k in range(1,n)]
        nb=[cell-sum(drop[:i]) for i in range(n)]
        change=max(abs(x-y) for x,y in zip(nb,bus))
        bus=nb
    assert change<1e-8 and min(bus)>1.8
    amps=sum(currents)
    hours=f'{2*.85/amps:.2f}' if tx==120 else '-'
    print(f'{n:2} {cell:.1f} {tx:4} {slave:3} {amps:.4f} {amps*cell:6.3f} {sum(currents[1:]):.4f} {min(bus):.3f} {hours}')

if __name__=='__main__':
    print('Engineering estimates only. No board or body involved.')
    print(next(s for s in subprocess.check_output(['ngspice','-v'],text=True).splitlines() if 'ngspice-' in s))
    print('AC 1V common input. Boards / pF per cable / added RIN pF / Hz / passive % / buffered %')
    for n in (1,2,4,8):
        for cable,extra in ((0,0),(10,10),(30,25)):
            shared_reference(n,cable,extra)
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
    print('Boards / cell V / root MCU mA / slave MCU mA / cell A / input W / first link A / last V / h for 2Ah x 85%')
    for n in (1,2,4,8):
        for scenario in [(3.7,120,40),(3.0,355,80),(3.0,355,120)]:
            power(n,*scenario)
    print('Boards / SPS / raw Mbit/s / framed Mbit/s / busiest link % / bridge % / serial delay us')
    for n in range(1,9):
        for rate in (250,500,1000):
            raw=n*24*8*rate
            air=(n*24*4+14)*rate//4
            links=[14+24*i for i in range(1,n)]
            print(f'{n} {rate:4} {raw/1e6:.3f} {air*8/1e6:.3f} {max(links,default=0)*rate/4000:.2f} {air/3000:.2f} {sum(links)*2.5:.1f}')
