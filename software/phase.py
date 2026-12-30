"""Estimate inter-board lag from CH1 on each board and a common floating sine source."""
import argparse
import csv
import json
import numpy as np

def analyze(path, hz):
    data = []
    with open(path, newline='') as fp:
        reader = csv.reader(fp)
        header = next(reader)
        channels = len(header)-5
        if channels not in range(16, 65, 8) or header != [
            'seq','sps','gain','mux','missing_before',*[f'CH{i+1}_uV' for i in range(channels)]
        ]:
            raise ValueError('Expected a 2-8 board cheapBCI CSV')
        for row in reader:
            seq, rate, gain, mux, gap = map(int, row[:5])
            if not data:
                key = (rate, gain)
                expected = seq
            if (len(row)!=len(header) or mux!=0 or gap or seq!=expected or
                key!=(rate,gain) or rate not in (250,500,1000) or gain<=0):
                raise ValueError('Require a continuous external simulator capture')
            expected = (seq+1) & 0xffffffff
            data.append(list(map(float,row[5::8])))
    if not data or not 1 <= hz < rate/2 or len(data)<rate*4:
        raise ValueError('Use >=4 seconds and a valid tone frequency')
    x = np.asarray(data)
    if not np.isfinite(x).all() or np.max(np.abs(x)) >= 0.999*4500000/gain:
        raise ValueError('Non-finite or near clipping')
    # Compare channels in the same two-second window, including the last partial tail.
    offsets = list(range(0,len(x)-2*rate+1,2*rate))
    if offsets[-1] != len(x)-2*rate:
        offsets.append(len(x)-2*rate)
    a = 2*np.pi*hz*np.arange(rate*2)/rate
    basis = np.column_stack((np.sin(a),np.cos(a),np.ones(len(a))))
    estimates = []
    quality = []
    for i in offsets:
        y = x[i:i+len(a)]
        coef = np.linalg.lstsq(basis,y,rcond=None)[0]
        phasor = coef[0]+1j*coef[1]
        rms_error = np.sqrt(np.mean((y-basis@coef)**2,axis=0))
        if np.any(np.abs(phasor)<1) or np.any(rms_error>.15*np.abs(phasor)):
            raise ValueError('Weak or distorted signal, check common source and frequency')
        quality.append(rms_error/np.abs(phasor))
        estimates.append(-np.angle(phasor/phasor[0])*rate/(2*np.pi*hz))
    lag = np.array(estimates)
    return dict(boards=channels//8,sps=rate,source_Hz=hz,windows=len(lag),
                median_lag_samples=np.median(lag,axis=0).round(6).tolist(),
                max_abs_lag_samples=np.max(np.abs(lag),axis=0).round(6).tolist(),
                max_residual_rms_over_peak=float(np.max(quality)),
                ambiguity_samples=rate/hz)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv')
    parser.add_argument('--hz',type=float,default=25)
    parser.add_argument('--limit',type=float,default=0.25,help='screening limit in samples')
    args = parser.parse_args()
    if not np.isfinite(args.limit) or args.limit<=0:
        parser.error('invalid lag limit')
    report = analyze(args.csv,args.hz)
    print(json.dumps(report,indent=2))
    raise SystemExit(int(max(report['max_abs_lag_samples'])>args.limit))
