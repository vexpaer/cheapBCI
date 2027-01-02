"""Create the bench-build archive. Order only with the nested fabrication files."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

m=Path('manufacturing')
v=Path('validation')
d=Path('dist')
firmware=d/'cheapBCI-S3.bin'
dest=d/'cheapBCI-v2.3.1-JLC.zip'

def digest(raw):return sha256(raw).hexdigest()
def rows(name):
    with (m/name).open(encoding='utf-8-sig') as fp:return list(csv.DictReader(fp))
def add(z,name,raw):
    info=ZipInfo(name)
    info.external_attr=0o100644<<16
    z.writestr(info,raw,compress_type=ZIP_DEFLATED,compresslevel=9)

def preflight():
    if not __debug__:raise RuntimeError('Assertions required')
    assert 'ERC messages: 0  Errors 0  Warnings 0' in (v/'erc.rpt').read_text()
    for item in ['DRC violations','unconnected pads','Footprint errors']:
        assert f'Found 0 {item}' in (v/'drc.rpt').read_text()
    assert (v/"power-states.txt").read_text().startswith("510 USB masks")
    db=json.loads((v/'catalog.json').read_text())['parts']
    assert len(db)==len(rows('Cost.csv'))==40
    materials=rows('BOM.csv')+rows('Manual.csv')
    assert set(db)=={item['LCSC Part #'] for item in materials}
    for item in materials:
        record=db[item['LCSC Part #']]
        assert item['Comment']==record['componentModelEn']
        assert record['stockCount']>=8*len(item['Designator'].split(','))
    refs=[r for group in rows('BOM.csv') for r in group['Designator'].split(',')]
    assert len(refs)==len(set(refs))==111
    cpl=rows('CPL.csv')
    assert sorted(refs)==sorted(r['Designator'] for r in cpl)
    assert all(r['Layer']=='Top' for r in cpl)
    assert [r['Designator'] for r in rows('Manual.csv')]==['J2','J3','J4']
    audit_lines=(v/'land-audit.csv').read_text().splitlines()
    assert len(audit_lines)==115 and 'CPL_vs_PadBBox_dX_mm' in audit_lines[0]
    checks=(v/'returns.txt').read_text().splitlines()[3:]
    assert len(checks)==28 and all(int(r.split()[3])==0 for r in checks)
    assert (v/'rebuild.txt').read_text().count(' matched\n')==13
    host=(v/'host.log').read_text()
    assert 'rows=10000 missing=0 stale_frames=0' in host and 'test_phase' in host
    assert '21000 shifted rows rejected' in host and 'control-frame resync' in host and '\nOK\n' in host
    for field in ['missing_rows','stale_frames','clipped_values']:
        assert (v/'transport.log').read_text().count(f'"{field}": 0')==2
    hashes=(v/'firmware.txt').read_text()
    entries=re.findall(r'^([a-f0-9]{64})  (firmware/\S+)$',hashes,re.M)
    assert len(entries)==9 and 'Project 2.3' in hashes
    for key,src in entries:assert digest(Path(src).read_bytes())==key
    expected=digest(firmware.read_bytes())+'  '+firmware.name
    assert expected==(d/'SHA256SUMS').read_text().strip() and expected in hashes
    with ZipFile(m/'Gerber.zip') as g, ZipFile(m/'Stencil-top.zip') as stencil:
        assert g.testzip() is None and len(g.namelist())==13
        assert sorted(stencil.namelist())==sorted(f for f in g.namelist() if f.endswith(('.gtp','.gm1')))
        assert len(stencil.namelist())==2
        for item in g.namelist():
            if item.endswith('.drl'):assert g.read(item)==(m/item).read_bytes()
            if item in stencil.namelist():assert stencil.read(item)==g.read(item)
    with ZipFile(m/'Interlock-STL.zip') as stl:
        assert stl.testzip() is None
        assert set(stl.namelist())=={'base.stl','sleeve.stl',*(f'slider-{i}.stl' for i in range(1,9))}
    assert (v/'mechanical.txt').read_text().count('port rays pass')==8

def package():
    files=[d/'SHA256SUMS',firmware,Path('README.md'),Path('README.zh-CN.md')]
    for name in ('manufacturing','validation','software','firmware','hardware','tools','tests','mechanical','docs'):
        for f in Path(name).rglob('*'):
            if not f.is_file() or any(s.startswith('.') or s in ('__pycache__','build') for s in f.parts):continue
            if f.suffix in ('.pyc','.kicad_prl','.lck') or f.name in ['sdkconfig','sdkconfig.old']:continue
            if f.is_symlink():raise ValueError(f)
            files.append(f)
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
            key,name=line.split('  ',1)
            assert digest(z.read(name))==key
    print(dest,dest.stat().st_size,'bytes,',len(checks),'verified files')
    summary=digest(dest.read_bytes())+'  '+dest.name+'\n'
    dest.with_suffix('.zip.sha256').write_text(summary)
    print(summary)

if __name__=='__main__':
    preflight()
    package()
