"""One electrical and mechanical definition. Coordinates in mm, top view."""
W,H=46,42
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
          '22R':'C23345','33k':'C4216','100R':'C22775'}[val]
    put('R'+str(num),val,'R0603',x,y,angle,[n1,n2],code=code)
def c(num,val,x,y,n1,n2=G,angle=0):
    fp,code={'100u':('1210','C23742'),'1u':('0603','C106858'),'100n':('0603','C14663'),
             '10u':('0805','C380347'),'1n5':('0603','C107039'),'4u7':('0805','C354262'),
             '220p':('0603','C27675'),'10n':('0603','C57112')}[val]
    put('C'+str(num),val,'C'+fp,x,y,angle,[n1,n2],code=code)

channels=list(range(8,0,-1))
put('J1','SM10B-SRSS-TB','SH10',3.35,17.75,-90,
    [f'E{i}' for i in channels]+['E_REF','E_BIAS'],code='C160409')
for row,i in enumerate(channels):
    yy=11.6+row*1.5
    r(2*i-1,'120k',8.16,yy,f'E{i}',f'LIM{i}')
    r(2*i,'120k',11.16,yy,f'LIM{i}',f'CH{i}')
for k,s,v in [(0,'REF','120k'),(1,'BIAS','499k')]:
    r(17+k*2,v,8.16,23.6+1.5*k,'E_'+s,'LIM_'+s)
    r(18+k*2,v,11.16,23.6+1.5*k,'LIM_'+s,'RIN' if k==0 else s)

# The gate stays low at reset and on all child nodes (TI SBOS839N Fig. 5-4).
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
for k in range(4): r(22+k,'10k',27.75,17.0-k*1.55,'GP'+str(k+1))
r(26,'10k',24.5,5.2,'ROOT',V)
r(27,'10k',27.75,20.6,'START')
r(28,'10k',27.75,19,'CS_N',V)
r(29,'10k',27.75,22.2,'RESET_N',V)
# ESP32-S3-MINI-1U, pin 61 is the central nine-pad array
io=list(range(22))+[26,47,33,34,48,35,36,37,38,39,40,41,42,43,44,45]
gpio={0:'BOOT',2:'REFEN',4:'DRDY_N',5:'MISO',6:'SCLK',7:'CS_N',8:'START',9:'RESET_N',10:'MOSI',
      11:'ROOT',12:'CHILD_N',13:'PTX',14:'PRX',15:'CTX',16:'CRX',43:'TXD',44:'RXD'}
mpins=['GND','GND','3V3']+['IO'+str(i) for i in io]+['GND','GND','IO46','EN']+['GND']*20
mnets=[G,G,V]+[gpio.get(i,'-') for i in io]+[G,G,'-','EN']+[G]*20
assert len(mnets)==65
put('U2','ESP32-S3-MINI-1U-N8','MINI',37.4,10.35,0,mnets,mpins,'C2980299')
c(14,'10u',27,5.6,V,angle=90)
c(15,'100n',27,8.95,V,angle=90)
r(30,'10k',39.8,1.3,'EN',V)
c(16,'1u',43.1,1.3,'EN')
r(31,'10k',36.55,1.3,'BOOT',V)
r(32,'10k',31,19.5,'CHILD_N',V)
# Side cable, 1-to-1. The incoming clock and START terminate on this board.
put('J2','SM12B-SRSS-TB','SH12',13.5,38.65,0,'REF GND CLK GND START PRX PTX ROOT GND VBAT VBAT GND',code='C160411')
put('J3','SM12B-SRSS-TB','SH12',30,38.65,0,'REF GND FCLK GND FSTART CTX CRX GND CHILD_N VBAT VBAT GND',code='C160411')
put('U3','SN74LVC2G17DBVR','SOT6',26.4,32.85,0,'CLK GND START DS V33 DC','1A GND 2A 2Y VCC 1Y','C10429')
r(33,'22R',30.2,31.9,'DC','FCLK')
r(34,'22R',30.2,33.5,'DS','FSTART')
c(17,'100n',26.4,30.25,V)
# Power group. No connection between local rails on adjacent boards.
put('J4','S2B-PH-K-S','PH2',39.45,32,90,[B,G],code='C173752')
put('U4','TPS63001DRCR','VSON',35.3,26.9,-90,
    'V33 L2 GND L1 VBAT VBAT VBAT VA GND V33 GND',
    'VOUT L2 PGND L1 VIN EN PS_SYNC VINA GND FB EP','C28060')
put('L1','2u2','M4020',35.3,22.2,180,'L2 L1',code='C5521727')
c(18,'10u',31.7,24.25,B,angle=90)
c(19,'10u',38.95,21.65,V,angle=90)
c(20,'10u',38.95,25.75,V,angle=90)
r(35,'100R',35.35,29.85,B,'VA',0)
c(21,'100n',35.35,31.4,'VA')
put('U5','TPS61040DBVR','SOT5',15.1,32.55,0,'SW GND FB VBAT VBAT','SW GND FB EN VIN','C7722')
put('L2','10uH','M4030',10.55,32.55,180,'SW VBAT',code='C2651175')
put('D1','SS14','SMA',11.48,28.35,0,'BOOST SW','K A','C2480')
r(36,'120k',18.7,33.95,'BOOST','FB')
r(37,'33k',22.0,33.95,'FB',G)
c(22,'220p',18.7,32.35,'BOOST','FB')
c(23,'10u',18.95,30.45,B)
c(24,'10u',5.8,28.15,'BOOST')
put('U6','LP2985-50DBVR','SOT5',5.6,32.55,0,'BOOST GND BOOST BYP AV5','IN GND EN BYP OUT','C74511')
c(25,'10n',5.65,35.25,'BYP')
c(26,'4u7',2.15,32.05,A,angle=90)
# Spring probe access on the right edge, no VBUS
for i,n in enumerate(['TXD','RXD','GND','BOOT','EN']):
    put('TP'+str(i+1),n,'Probe',44.35,19.6+i*1.6,0,[n])
for i,(x,y) in enumerate([(3.1,3.1),(3.1,38.9),(42.9,38.9)]):
    put('H'+str(i+1),'M2','Mount',x,y,0,[])
for i,(x,y) in enumerate([(7,2),(31,1.05),(39.7,35.9)]):
    put('FID'+str(i+1),'1mm','Fid',x,y,0,[])
