"""Rebuild from local footprint library in a throwaway directory and compare parsed CAM."""
import itertools, json, shutil, subprocess, sys, tempfile
from pathlib import Path
from zipfile import ZipFile
from gerbonara import GerberFile

def geometry(p):
    items = (primitive for obj in GerberFile.open(p).objects for primitive in obj.to_primitives())
    # Footprint UUIDs can change draw order, never reorder across polarity changes.
    return [(pol, sorted(map(repr,grp))) for pol,grp in itertools.groupby(items,lambda x:x.polarity_dark)]

def compare(gold, trial):
    report = ['KiCad rebuild from layout, router, local footprints and catalog.',
              'Compared polarity runs of Gerbonara primitives, excluding plot time and object order within runs.']
    with ZipFile(gold/'manufacturing/Gerber.zip') as a, ZipFile(trial/'manufacturing/Gerber.zip') as b:
        assert sorted(a.namelist())==sorted(b.namelist())
        for f in sorted(a.namelist()):
            if f.endswith('.gbrjob'):
                x,y=[json.loads(z.read(f)) for z in (a,b)]
                for obj in (x,y):del obj['Header']['CreationDate']
                assert x==y
            elif f.endswith('.drl'):
                lines=lambda z:[r for r in z.read(f).splitlines() if not r.startswith((b'; DRILL file',b'; #@! TF.CreationDate'))]
                assert lines(a)==lines(b)
            else:
                x,y=[geometry(Path(z.extract(f,trial/'.cache'/s))) for z,s in ((a,'ref'),(b,'rebuilt'))]
                assert x==y, f
            report.append(f+' matched')
    names=['hardware/cheapBCI.kicad_sch','hardware/CB.kicad_sym','validation/land-audit.csv',
           'validation/netlist.txt','validation/returns.txt','validation/production.txt']
    names.extend(str(f.relative_to(gold)) for f in sorted((gold/'manufacturing').glob('*.csv')))
    names.extend(str(f.relative_to(gold)) for f in sorted((gold/'hardware/models').glob('*.wrl')))
    for name in names:
        assert (gold/name).read_bytes()==(trial/name).read_bytes(), name
    report.append(f'{len(names)} schematic, symbol, model, CSV and audit files matched byte for byte.')
    return '\n'.join(report)+'\n'

if __name__=='__main__':
    root=Path.cwd()
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)
        for sub in ('validation','hardware','docs/img','manufacturing','.cache'):
            (path/sub).mkdir(parents=True)
        for sub in ('tools','hardware/CB.pretty'):
            shutil.copytree(root/sub,path/sub,ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('hardware/cheapBCI.kicad_pro','validation/catalog.json','validation/land-centers.json','validation/accessories.json'):
            shutil.copy2(root/name,path/name)
        for cmd in [['g++','-std=c++17','-O3','tools/router.cpp','-o','.cache/router'],
                    ['/usr/bin/python3','tools/board.py','route'],
                    [sys.executable,'tools/models.py'],['bash','tools/fabricate.sh']]:
            subprocess.run(cmd,cwd=path,check=True)
        result=compare(root,path)
        print(result,end='')
        (root/'validation/rebuild.txt').write_text(result)
