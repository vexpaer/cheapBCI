"""Static connection and mode checks, with ideal logic and intact stack contacts."""
from itertools import product
from layout import parts

def pins(ref):
    return parts[ref]['nets']

assert pins('J4')==['CELL','BATN']
assert pins('J2')[6]=='TOP' and pins('J3')[6]=='GND'
assert pins('J2')[:4]==pins('J3')[:4]==['VBAT','VBAT','GND','GND']
assert not {'CELL','LOCAL','VBUS','BATN'}.intersection(pins('J2')+pins('J3'))
assert pins('U9')[4:6]==['VBUS','HOLD'] and pins('U9')[12]=='VBUS'
assert pins('U9')[1:3]==['CELL']*2 and pins('U9')[9:11]==['LOCAL']*2
assert pins('U10')=='UV OV - - LOCAL VBAT SLEW GND GND -'.split()
assert pins('Q4')==['TOP','GND','HOLD']
assert pins('R56')==['TOP','VBUS'] and pins('R57')==['HOLD','VBUS']
assert pins('Q1')==['GATE','GND','BATN'] and pins('Q2')==['CELL','BATN','REV']
assert pins('Q3')==['REV','GND','GATE']
assert pins('R54')==['REV','GND'] and pins('R55')==['CELL','GATE']
assert pins('U9')[6]==pins('U2')[20]=='PGOOD_N'
assert pins('R50')==['ISET','GND'] and pins('R51')==['ILIM','GND']
# BQ24074 table 7-2, binary EN2:EN1. Ignore analog ramps and leakage.
def modes(vbus,upper_contact):
    q4=vbus and not upper_contact
    en1=vbus and not q4
    return ['100mA','500mA','ILIM','suspend'][2*int(vbus)+int(en1)] if vbus else 'off'

total=0
for n in range(1,9):
    for mask in product((False,True),repeat=n):
        enabled=[i for i,plugged in enumerate(mask) if modes(plugged,i>0) in ('ILIM','500mA','100mA')]
        assert enabled==([0] if mask[0] else [])
        total+=1
print(total,'USB masks across 1..8 boards match root-only input with intact contacts')
assert modes(True,False)=='ILIM'
print('Open TOP on a plugged follower defeats suspend. Mechanical exclusion required.')
print('Logic only. No test of analog startup, hot-plug, isolation, reverse current, or battery safety.')
