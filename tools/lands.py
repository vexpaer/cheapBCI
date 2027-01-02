"""Retrieve only package pad geometry to compare assembly rotations."""
import urllib.request, json, re, time, sys
from pathlib import Path
dest=Path(sys.argv[2]) if len(sys.argv)>2 else Path('lands.json')
codes=set(re.findall(r'\bC\d{3,}\b',Path(sys.argv[1]).read_text()))
out=json.loads(dest.read_text()) if dest.is_file() else {}
for code in sorted(codes-out.keys()):
    try:
        url=f'https://easyeda.com/api/products/{code}/components?version=6.4.19.5'
        with urllib.request.urlopen(urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'cheapBCI CAD audit 2.3'}),timeout=12) as f:
            package=json.load(f)['result']['packageDetail']['dataStr']
        pads=[s.split('~') for s in package['shape'] if s.startswith('PAD~')]
        out[code]=[[x[8],float(x[2]),float(x[3]),float(x[4]),float(x[5]),x[11]] for x in pads]
        print(code,len(pads),flush=True)
    except Exception as exc:
        print(code,str(exc),flush=True)
    dest.write_text(json.dumps(out,indent=1))
    time.sleep(5)
if codes-out.keys():raise SystemExit('Missing CAD responses: '+str(sorted(codes-out.keys())))
