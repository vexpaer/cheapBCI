"""Make a single bench-build download, with a distinct PCB upload archive."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
from hashlib import sha256
from decimal import Decimal as D
import csv, json, re
m=Path('manufacturing')
v=Path('validation')
d=Path('dist')
firmware=d/'cheapBCI-S3.bin'
def digest(raw):return sha256(raw).hexdigest()
def rows(name):
    with (m/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def add(z,name,raw):
    info=ZipInfo(name)
    info.external_attr=0o100644<<16
    z.writestr(info,raw,compress_type=ZIP_DEFLATED,compresslevel=9)

def preflight():
    assert 'ERC messages: 0  Errors 0  Warnings 0' in (v/'erc.rpt').read_text()
    for item in ['DRC violations','unconnected pads','Footprint errors']:
        assert f'Found 0 {item}' in (v/'drc.rpt').read_text()
    assert len(rows('Cost.csv'))==27
    refs=[r for group in rows('BOM.csv') for r in group['Designator'].split(',')]
    assert len(refs)==len(set(refs))==79
    assert sorted(refs)==sorted(r['Designator'] for r in rows('CPL.csv'))
    assert [r['Designator'] for r in rows('Manual.csv')]==['J4']
    assert 'rows=10000 missing=0 stale_frames=0' in (v/'host.log').read_text()
    assert (v/'transport.log').read_text().count('"missing_rows": 0')==2
    hashes=(v/'firmware.txt').read_text()
    entries=re.findall(r'^([a-f0-9]{64})  (firmware/\S+)$',hashes,re.M)
    assert len(entries)==8
    for key,src in entries:assert digest(Path(src).read_bytes())==key
    expected=digest(firmware.read_bytes())+'  '+firmware.name
    assert expected==(d/'SHA256SUMS').read_text().strip() and expected in hashes
    with ZipFile(m/'Gerber.zip') as g, ZipFile(m/'Stencil-top.zip','w') as stencil:
        assert g.testzip() is None and len(g.namelist())==13
        for item in g.namelist():
            if item.endswith('.drl'):assert g.read(item)==(m/item).read_bytes()
            if item.endswith(('.gtp','.gm1')):add(stencil,item,g.read(item))
        assert len(stencil.namelist())==2

def budget():
    costs=rows('Cost.csv')
    count=sum(c['Library']=='expand' and c['Assembly']=='smtWeld' for c in costs)
    assert count==17
    with (m/'Budget.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['Boards','BOM incl J4 USD','BOM per board','Setup','Stencil','Extended loading','Joints proxy','X-ray proxy','Assembly + materials','Per assembled board','Housings + contacts per stack (separate, no wires)'])
        for n,word in [(1,'One node USD'),(2,'Two nodes USD'),(8,'Eight nodes USD')]:
            parts=sum(D(c[word]) for c in costs)
            shell=sum(D(r['Unit USD'])*int(r[str(n)+(' board' if n==1 else ' boards')]) for r in rows('Harness.csv'))
            fee=[D('8.18'),D('1.53'),D('3.07')*count,D('.0016')*353*n,D('1.64' if 2*n<=10 else '.82')*2*n]
            estimate=parts+sum(fee)
            # One board is a material quantity, not a PCBA minimum quote.
            w.writerow([n,parts,parts/n,*([*fee,estimate,estimate/n] if n>1 else ['']*7),shell])

def package():
    dest=d/'cheapBCI-v2-JLC.zip'
    files=[f for base in [m,v,Path('software')] for f in base.iterdir() if f.is_file()]
    files.extend([d/'SHA256SUMS',firmware,Path('docs/design.md'),Path('docs/protocol.md'),Path('docs/validation.md'),Path('docs/img/architecture.svg')])
    files.extend(Path('firmware/main').glob('*.[ch]'))
    files.extend([Path(s) for s in ('firmware/CMakeLists.txt','firmware/main/CMakeLists.txt','firmware/sdkconfig.defaults','tools/flash_image.sh')])
    files.extend([Path('tools/bench.py'),Path('tools/layout.py')])
    checks=[]
    with ZipFile(dest,'w') as z:
        for f in sorted(files):
            data=f.read_bytes()
            add(z,str(f),data)
            checks.append(digest(data)+'  '+str(f))
        add(z,'CHECKSUMS.sha256',('\n'.join(checks)+'\n').encode())
    with ZipFile(dest) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(set(z.namelist()))==len(checks)+1
        for line in z.read('CHECKSUMS.sha256').decode().splitlines():
            key,name=line.split('  ')
            assert digest(z.read(name))==key
    print(dest,dest.stat().st_size,'bytes,',len(checks),'verified files')
    summary=digest(dest.read_bytes())+'  '+dest.name+'\n'
    dest.with_suffix('.zip.sha256').write_text(summary)
    print(summary)

if __name__=='__main__':
    preflight()
    budget()
    package()
