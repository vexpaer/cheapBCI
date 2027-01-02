"""One electrical and mechanical definition. Coordinates in mm, top view."""
W,H=50,49
G,V,A,B='GND','V33','AV5','VBAT'
parts={}
def put(ref,value,fp,x,y,angle,nets,pins='',code=''):
    if isinstance(nets,str): nets=nets.split()
    if isinstance(pins,str): pins=pins.split()
    assert ref not in parts and (not pins or len(nets)==len(pins)),ref
    parts[ref]=dict(value=value,fp=fp,x=x,y=y,angle=angle,nets=nets,
                    pins=pins or [str(i+1) for i in range(len(nets))],code=code)
def r(num,val,x,y,n1,n2=G,angle=0):
    code={'120k':'C25808','499k':'C26751','1M':'C22935','10k':'C25804',
          '7k5':'C23234','5k1':'C23186','22R':'C23345','33k':'C4216','100k':'C25803','68k':'C23231','3k3':'C22978','1k5':'C22843','100R':'C22775'}[val]
    put('R'+str(num),val,'R0603',x,y,angle,[n1,n2],code=code)
def c(num,val,x,y,n1,n2=G,angle=0):
    fp,code={'100u':('1210','C23742'),'1u':('0603','C106858'),'100n':('0603','C14663'),
             '10u':('0805','C380347'),'1n5':('0603','C107039'),
             '220p':('0603','C27675'),'10n':('0603','C57112')}[val]
    put('C'+str(num),val,'C'+fp,x,y,angle,[n1,n2],code=code)

channels=list(range(8,0,-1))
put('J1','SM10B-SRSS-TB','SH10',2.9,17.75,-90,
    [f'E{i}' for i in channels]+['E_REF','E_BIAS'],code='C160409')
for row,i in enumerate(channels):
    yy=11.6+row*1.5
    r(2*i-1,'120k',8.16,yy,f'E{i}',f'LIM{i}')
    r(2*i,'120k',11.16,yy,f'LIM{i}',f'CH{i}')
for k,s,v in [(0,'REF','120k'),(1,'BIAS','499k')]:
    r(17+k*2,v,8.16,23.6+1.5*k,'E_'+s,'LIM_'+s)
    r(18+k*2,v,11.16,23.6+1.5*k,'LIM_'+s,'RIN' if k==0 else s)

# The gate stays low at reset until the local input is armed (TI SBOS839N Fig. 5-4).
put('U7','TLV9061SIDBVR','SOT6',9.6,8.45,0,'BUF GND RIN BUF REFEN AV5',
    'OUT VSS IN+ IN- SHDN_N VDD','C2058350')
r(38,'100R',6,8.65,'BUF','REF',90)
c(27,'100n',13.05,8.4,A,angle=90)
r(39,'10k',12.4,5.45,'REFEN')

pin_names=[f'IN{i}{sign}' for i in channels for sign in 'NP']+'''
SRB1 SRB2 AVDD AVSS AVDD AVDD AVSS VREFP VREFN VCAP4 NC27 VCAP1 NC29 VCAP2 RESV1 AVSS
DGND DIN PWDN_N RESET_N CLK START CS_N SCLK DAISY_IN GPIO1 DOUT GPIO2 GPIO3 GPIO4 DRDY_N DVDD
DGND DVDD DGND CLKSEL AVSS1 AVDD1 VCAP3 AVDD AVSS AVSS AVDD BIASREF BIASINV BIASIN BIASOUT RSV64'''.split()
afe=[n for i in channels for n in ('REF',f'CH{i}')]+'''
- - AV5 GND AV5 AV5 GND VREF GND VC4 - VC1 - VC2 GND GND
GND MOSI V33 RESET_N CLK START CS_N SCLK GND GP1 MISO GP2 GP3 GP4 DRDY_N V33
GND V33 GND ROOT GND AV5 VC3 AV5 GND GND AV5 - BINV - BIAS -'''.split()
assert len(afe)==64
put('U1','CBM24AD99Q','TQFP64',19.4,16.85,0,afe,pin_names,'C23376608')
r(21,'1M',15.8,8.95,'BIAS','BINV')
c(1,'1n5',15.8,7.4,'BIAS','BINV')
for i,x in enumerate([18.3,19.9,21.5]): c(i+2,'1u',x,8.4,A if i!=1 else 'VC3',angle=90)
c(5,'100n',19.9,5.25,'VC3',angle=90)
c(6,'1u',23.1,8.4,V,angle=90)
c(7,'1u',24.7,8.4,V,angle=90)
c(8,'1u',15.72,25.25,A,angle=-90)
c(9,'1u',17.23,25.25,A,angle=-90)
c(10,'100u',19.65,26.2,'VREF',angle=-90)
c(11,'1u',22.0,25.25,'VC4',angle=-90)
c(12,'100u',24.5,26.2,'VC1',angle=-90)
c(13,'1u',27,25.25,'VC2',angle=-90)
# Four independent pull-downs per CBM table 6.1
for k in range(4): r(22+k,'10k',28.05,17.0-k*1.55,'GP'+str(k+1))
r(26,'10k',24.5,5.2,'ROOT',V)
r(27,'10k',27.75,20.6,'START')
r(28,'10k',27.75,19,'CS_N',V)
r(29,'10k',27.75,22.2,'RESET_N',G)
# Clear room for the north socket without disturbing the input fanout.
for d in parts.values():d['y']+=2.6
for k,y in [(27,31.9),(28,33.45),(29,35)]:parts[f'R{k}'].update(x=22.8,y=y)
# ESP32-S3-MINI-1U, pin 61 is the central nine-pad array
io=list(range(22))+[26,47,33,34,48,35,36,37,38,39,40,41,42,43,44,45]
gpio={0:'BOOT',2:'REFEN',4:'DRDY_N',5:'MISO',6:'SCLK',7:'CS_N',8:'START',9:'RESET_N',10:'MOSI',
      11:'ROOT',12:'CHILD_N',13:'PTX',14:'PRX',15:'CTX',16:'CRX',17:'PGOOD_N',19:'DM',20:'DP'}
mpins=['GND','GND','3V3']+['IO'+str(i) for i in io]+['GND','GND','IO46','EN']+['GND']*20
mnets=[G,G,V]+[gpio.get(i,'-') for i in io]+[G,G,'-','EN']+[G]*20
assert len(mnets)==65
put('U2','ESP32-S3-MINI-1U-N8','MINI',37.5,13.35,0,mnets,mpins,'C2980299')
c(14,'10u',27,8.2,V,angle=90)
c(15,'100n',27,11.55,V,angle=90)
r(30,'10k',39.65,1.8,'EN',V)
c(16,'1u',42.9,1.8,'EN')
r(31,'10k',36.4,1.8,'BOOT',V)
r(32,'10k',31,22.75,'CHILD_N',V)
# Pin 12 is a physical key. Remove both tails before fitting, block socket 12.
# J3 is inserted from the back. Pin numbers use top-view coordinates.
put('J2','PM254-2-06-Z-8.5','Up',16,3.3,0,
    'VBAT VBAT GND GND CLK_IN ST_IN TOP ROOT PR_IN PTX GND',code='C2897407')
put('J3','B-2100S12P-B110','Down',W-16,H-3.3,180,
    'VBAT VBAT GND GND FCLK FSTART GND GND CTX CR_IN CHILD_N',code='C124388')
# Ioff receivers on all four inter-board inputs. ROOT also disables U8.
put('U3','SN74LVC2G17DBVR','SOT6',32.5,25.3,0,'PR_IN GND CR_IN CRX V33 PRX','1A GND 2A 2Y VCC 1Y','C10429')
c(17,'100n',35.45,25.35,V,angle=90)
put('U8','SN74LVC2G125DCUR','DCU',28,3.5,0,
    'ROOT CLK_IN START GND ST_IN CLK ROOT V33','OE1_N 1A 2Y GND 2A 1Y OE2_N VCC','C21404')
c(28,'100n',31.25,2.35,V,angle=90)
r(33,'22R',29.4,28.6,'CLK','FCLK',-90)
r(34,'22R',31.05,28.6,'START','FSTART',-90)
r(40,'10k',24.68,3.2,'CLK',angle=90)
r(41,'10k',27.45,1.3,'CLK_IN')
r(42,'10k',33.35,2.35,'ST_IN',angle=90)
r(43,'10k',26.25,34.4,'PGOOD_N',V)
r(44,'10k',26.25,32.8,'PR_IN')
r(45,'10k',29.5,31.1,'CR_IN')
# Protected 1S. BATN floats during reversal.
put('J4','S2B-PH-K-S(LF)(SN)','PH2',13.5,42.9,0,'CELL BATN',code='C173752')
put('U4','TPS63001DRCR','VSON',34.8,35.8,-90,
    'V33 L2 GND L1 VBAT VBAT VBAT VA GND V33 GND',
    'VOUT L2 PGND L1 VIN EN PS_SYNC VINA GND FB EP','C28060')
put('L1','2u2','M4020',34.8,31.3,180,'L2 L1',code='C5521727')
c(18,'10u',31.65,35.6,B,angle=-90)
c(19,'10u',37.95,35.6,V,angle=-90)
c(20,'10u',40.08,35.6,V,angle=-90)
r(35,'100R',33.1,38.9,B,'VA')
c(21,'100n',36.35,38.9,'VA')
put('U5','TPS61040DBVR','SOT5',14.5,35.5,0,'SW GND FB VBAT VBAT','SW GND FB EN VIN','C7722')
put('L2','10uH','M4030',9.95,35.5,180,'SW VBAT',code='C2651175')
put('D1','SS14','SMA',11.1,31.4,0,'BOOST SW','K A','C2480')
r(36,'120k',13.9,40.25,'BOOST','FB')
r(37,'33k',17.1,40.25,'FB',G)
c(22,'220p',13.9,38.7,'BOOST','FB')
c(23,'10u',17.8,35.25,B,angle=-90)
c(24,'10u',5.55,31.4,'BOOST',angle=180)
put('U6','LP2985-50DBVR','SOT5',5,35.5,180,'BOOST GND BOOST BYP AV5','IN GND EN BYP OUT','C74511')
c(25,'10n',5.05,38.25,'BYP')
c(26,'10u',1.8,35.0,A,angle=90)
usb_pads='A1B12 A4B9 A5 A6 A7 A8 B4A9 B1A12 B5 B6 B7 B8 SH'.split()
put('J5','TYPE-C-31-M-12','USB',47.2,26.8,90,
    'GND VBUS CC1 USB_P USB_N - VBUS GND CC2 USB_P USB_N - GND',usb_pads,'C165948')
r(46,'22R',37.45,23.3,'DM','USB_N',-90)
r(47,'22R',39,23.3,'DP','USB_P',-90)
r(48,'5k1',41.1,23,'CC2',angle=90)
r(49,'5k1',41.1,30.3,'CC1',angle=-90)
# EN2 high. Q4 pulls EN1 low only when no upper board grounds J2.7.
put('U9','BQ24074RGTR','RGT',45.05,35.75,0,
    'TS CELL CELL GND VBUS HOLD PGOOD_N GND - LOCAL LOCAL ILIM VBUS TMR - ISET GND',
    'TS BAT BAT CE_N EN2 EN1 PGOOD_N VSS CHG_N OUT OUT ILIM IN TMR ITERM ISET EP','C54313')
put('U10','LM73100RPWR','RPW',44.65,40.55,90,
    'UV OV - - LOCAL VBAT SLEW GND GND -','EN_UVLO OVLO PG PGTH IN OUT DVDT GND IMON DNC','C3210761')
# Sense the actual input of the ideal diode, including pack, protection and U9 drop.
r(58,'33k',44,43.25,'LOCAL','UV',180)
r(59,'7k5',42.25,46,'UV','OV',-90)
r(60,'10k',43.8,46,'OV',angle=90)
c(32,'10n',48,41.29,'SLEW')
c(29,'1u',48.45,35,'VBUS',angle=-90)
c(30,'10u',40.15,38.9,'CELL',angle=180)
c(31,'10u',48.55,38.7,'LOCAL',angle=-90)
r(50,'3k3',42.1,32.95,'ISET',angle=180)
r(51,'1k5',48,42.78,'ILIM',angle=180)
r(52,'68k',38.85,32.4,'TMR')
r(53,'10k',38.85,30.6,'TS',angle=180)
def fet(i,x,y,g,s,d,pm=False,angle=0):
    put('Q'+str(i),'AO3401A' if pm else 'AO3400A','SOT3',x,y,angle,[g,s,d],'G S D','C15127' if pm else 'C20917')
# Low-side isolator, pack-relative polarity detector and gate clamp.
fet(1,20.1,43.1,'GATE',G,'BATN',angle=180)
fet(2,20.1,47,'CELL','BATN','REV',True)
fet(3,24,43.1,'REV',G,'GATE',angle=180)
r(54,'100k',23.95,46,'REV')
r(55,'100k',23.95,47.6,'CELL','GATE')
fet(4,26.8,37.9,'TOP',G,'HOLD')
r(56,'10k',23,37.9,'TOP','VBUS',-90)
r(57,'10k',29.9,37.9,'HOLD','VBUS',-90)
for i,n in enumerate(['GND','BOOT','EN']):
    put('TP'+str(i+1),n,'Probe',48.3,9+i*2,0,[n])
for i,(x,y) in enumerate([(3,3),(W-3,3),(W-3,H-3),(3,H-3)]):
    put('H'+str(i+1),'M2','Mount',x,y,0,[])
for i,(x,y) in enumerate([(6.8,2),(48,17),(8.3,46.2)]):
    put('FID'+str(i+1),'1mm','Fid',x,y,0,[])
manual={'J2','J3','J4'}
