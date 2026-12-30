"""Measure received application rate, discontinuities and bench noise from a live CB2 stream."""
import argparse, asyncio, json, math, time
import numpy as np
import cheapbci as cb

def spectrum(x, sps):
    """Non-overlapping 2 s Hann windows. Remove per-window DC and integrate one-sided PSD."""
    m=sps*2
    data=np.asarray(x,dtype=float).reshape(m,-1)
    win=np.hanning(m)[:,None]
    fft=np.fft.rfft((data-data.mean(axis=0))*win,axis=0)
    p=2*np.abs(fft)**2/(m*np.sum(win**2))
    p[[0,-1]]*=.5
    f=np.fft.rfftfreq(m,1/sps)
    return p[(f>=.5)&(f<=45)].sum(axis=0)

async def measure(a):
    source=cb.packets(a)
    t0=last=None
    rows=received=lost=stale=clips=windows=0
    pending=[]
    energy=0
    expected=key=None
    try:
        while True:
            f=await asyncio.wait_for(anext(source),a.timeout)
            t=time.monotonic()
            if t0 is None:
                key=f.shape_key
                n,sps,gain,mux=key
                if (n,sps)!=(a.boards*8,a.sps):
                    raise ValueError(f'Expected {a.boards} boards at {a.sps} SPS, got {key}')
                t0=t
                expected=f.first
                first_rows=len(f.counts)
                first_bytes=14+3*n*first_rows
            if f.shape_key!=key:raise ValueError('Configuration changed')
            gap=(f.first-expected)&cb.MASK
            if gap>=1<<31:
                stale+=1
                if t-t0>=a.seconds:raise RuntimeError('Repeated or restarted sample stream')
                continue
            if gap:
                pending.clear()
                lost+=gap
            expected=(f.first+len(f.counts))&cb.MASK
            last=t
            rows+=len(f.counts)
            received+=14+3*n*len(f.counts)
            clips+=int(np.count_nonzero((f.counts==-8388608)|(f.counts==8388607)))
            pending.extend(f.uv)
            if len(pending)>=2*sps:
                energy+=spectrum(pending[:2*sps],sps)
                windows+=1
                del pending[:2*sps]
            if t-t0>=a.seconds:break
    finally:
        await source.aclose()
    elapsed=last-t0
    result=dict(channels=n,sps=sps,gain=gain,mux=mux,seconds=round(elapsed,6),
                received_rows=rows,missing_rows=lost,stale_frames=stale,
                observed_sps=(rows-first_rows)/elapsed,
                application_Mbit_s=(received-first_bytes)*8/elapsed/1e6,
                clipped_values=clips,complete_2s_windows=windows)
    if windows:result['band_0p5_45_uVrms']=np.sqrt(energy/windows).round(5).tolist()
    print(json.dumps(result,indent=2))
    return int(bool(lost or stale or clips or abs(result['observed_sps']-sps)>.03*sps))

def arguments():
    p=argparse.ArgumentParser(description=__doc__)
    src=p.add_mutually_exclusive_group()
    src.add_argument('--wifi',default='192.168.4.1')
    src.add_argument('--serial')
    src.add_argument('--ble',nargs='?',const='auto')
    p.add_argument('--seconds',type=float,default=60)
    p.add_argument('--timeout',type=float,default=15)
    p.add_argument('--boards',type=int,choices=range(1,9),default=8)
    p.add_argument('--sps',type=int,choices=cb.RATES,default=1000)
    a=p.parse_args()
    if any(not math.isfinite(v) or v<=0 for v in (a.seconds,a.timeout)):p.error('positive times required')
    return a

if __name__=='__main__':raise SystemExit(asyncio.run(measure(arguments())))
