"""Snapshot public PCBA catalog responses. No customer login or order submission."""
from datetime import datetime, timezone
import json, re, sys, time, urllib.request
from pathlib import Path

def get(code):
    assert re.fullmatch(r"C[0-9]+", code)
    url = 'https://cart.jlcpcb.com/shoppingCart/smtGood/getComponentDetail?componentCode='+code
    with urllib.request.urlopen(url, timeout=15) as f:
        data = json.load(f)['data']
    if not data or data.get('componentCode') != code:
        raise ValueError('catalog code not returned')
    return {k:v for k,v in data.items() if any(s in k.lower() for s in
            ('code','model','componentname','stock','price','brand','library','package','status','assembly','type','solder','mount','jlc','componentstandard','encapsulation','componentproduct','componentSpecification'.lower(),'componentattribute','componentstandard','componentencap','componentfoot','componentpack','componentdescription'))}

if __name__ == "__main__":
    out = Path("stock.json")
    result = {'utc':datetime.now(timezone.utc).isoformat(), 'parts':{}}
    for code in sorted(set(re.findall(r'\bC\d{3,}\b',Path(sys.argv[1]).read_text()))):
        try:
            record = get(code)
            print(code,record.get("componentModelEn"),record.get("stockCount"),str(record.get('prices'))[:150],flush=True)
        except Exception as e:
            record = {"error":str(e)}
            print(code,record,flush=True)
        result['parts'][code] = record
        out.write_text(json.dumps(result,ensure_ascii=False,indent=2))
        time.sleep(.6)
    if not result['parts'] or any("error" in v for v in result['parts'].values()):
        sys.exit('Incomplete quote')
