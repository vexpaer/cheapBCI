import sys, os, socket, subprocess, time, tempfile, unittest, binascii
from pathlib import Path
sys.path.insert(0, 'software')
os.environ['MPLBACKEND']='Agg'
import cheapbci as c
import numpy as np
import pyedflib
def source(n=8,rate=1000,count=1):
    return subprocess.check_output(['.cache/chain',str(n),str(rate),str(count)])
def frame(first, val):
    body = c.HEADER.pack(b'C2',3,1,1,1,24,0,first)+int(val).to_bytes(3,'big',signed=True)*8
    return body+binascii.crc_hqx(body,65535).to_bytes(2,'little')
def verify(f):
    expected = (f.first+np.arange(4)[:,None])*64+np.arange(f.counts.shape[1])[None,:]-320000
    np.testing.assert_array_equal(f.counts,expected)
class Tests(unittest.TestCase):
    def test_usb_config(self):
        import serial
        from unittest.mock import MagicMock,patch
        fake=MagicMock()
        port=fake.__enter__.return_value
        port.readline.side_effect=[b'ROM log',b'CB2 READY\n',b'OK\n']
        with patch.object(serial,'Serial',side_effect=[serial.SerialException('removed'),fake]):
            c.configure(c.arguments(['--set','TEST','--boards','8','--sps','1000','--mux','0','--radio','wifi']))
        port.write.assert_called_once_with(b'SET 1000 12 0 1 8\n')
    def test_phase(self):
        import phase
        import csv
        lag=np.array([0.,1.,-.125,.5,-1.,.15,.25,.375])
        with tempfile.TemporaryDirectory() as tmp:
            f=tmp+'/sim.csv'
            for rate in c.RATES:
                with open(f,'w',newline='') as fp:
                    writer=csv.writer(fp)
                    writer.writerow(['seq','sps','gain','mux','missing_before']+[f'CH{i+1}_uV' for i in range(64)])
                    for i in range(4*rate+1):
                        channels=50*np.sin(2*np.pi*25*(i-lag)/rate)+14
                        writer.writerow([(i-10)&c.MASK,rate,12,0,0,*np.repeat(channels,8)])
                result=phase.analyze(f,25)
                np.testing.assert_allclose(result['median_lag_samples'],lag)
                self.assertEqual(max(result['max_abs_lag_samples']),1)
                with self.assertRaises(ValueError):phase.analyze(f,17)
                with open(f,'a') as fp:fp.write('9,250,12,0,1,'+'0,'*63+'0\n')
                with self.assertRaises(ValueError):phase.analyze(f,25)
    def test_all_depths_rates(self):
        for n in range(1,9):
            for rate in c.RATES:
                f = c.decode(source(n,rate))
                self.assertEqual(f.shape_key,(n*8,rate,12,1))
                verify(f)
    def test_bad_stream(self):
        good = source()
        buf = bytearray(good)
        buf[32]^=1
        for bad in [buf,good[1:],good[:10],good[:-2]]:
            with self.assertRaises(ValueError): c.decode(bad)
        stream = b'boot\nC2'+buf+good+good
        parser = c.Framer()
        out = [f for j in range(0,len(stream),9) for f in parser.feed(stream[j:j+9])]
        self.assertEqual((len(out),parser.bad),(2,1))
        for f in out: verify(f)
    def test_wrap_gap_and_bdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            stem = tmp+'/bench'
            rec = c.Session(c.arguments(['--csv',stem+'.csv','--bdf',stem+'.bdf']))
            for i,v in [(c.MASK,-8388608),(0,8388607),(0,0),(3,-2)]:
                rec.accept(c.decode(frame(i,v)))
            rec.close()
            self.assertEqual((rec.total,rec.lost,rec.stale,rec.segments),(3,2,1,2))
            self.assertEqual(len(Path(stem+'.csv').read_text().splitlines()),4)
            for name, data in [('.bdf',[-8388608,8388607]),('-001.bdf',[-2])]:
                with pyedflib.EdfReader(stem+name) as r:
                    np.testing.assert_array_equal(r.readSignal(7,digital=True),data)
                    self.assertEqual(r.getSampleFrequency(7),250)
    def test_view(self):
        viewer = c.Viewer(8,250,100)
        self.assertTrue(viewer.update(c.decode(source(1,250)).uv,0))
        viewer.plt.close(viewer.fig)
    def test_lsl(self):
        from pylsl import StreamInlet,resolve_byprop
        rec=c.Session(c.arguments(['--lsl','cb2-load-test']))
        rec.accept(c.decode(source(1,250)))
        streams=resolve_byprop('source_id','cb2-load-test',timeout=3)
        self.assertTrue(streams)
        inlet=StreamInlet(streams[0]);inlet.open_stream(timeout=3)
        time.sleep(.1)
        f=c.decode(source(1,250,2)[110:])
        rec.accept(f)
        sample,t=inlet.pull_sample(timeout=2)
        np.testing.assert_allclose(sample,f.uv[0],rtol=1e-6)
        inlet.close_stream();rec.close()
    def test_loopback(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0));sock.settimeout(3)
            logfile=tmp+'/full.bdf'
            rec=c.Session(c.arguments(['--bdf',logfile,'--csv',tmp+'/full.csv']))
            t=time.monotonic()
            with subprocess.Popen(['.cache/chain','8','1000','2500',str(sock.getsockname()[1])]) as proc:
                for k in range(2500):
                    f=c.decode(sock.recv(2048))
                    verify(f)
                    rec.accept(f)
                self.assertEqual(proc.wait(),0)
            rec.close()
            elapsed=time.monotonic()-t
            print('Local C -> UDP -> Python + CSV + BDF, 2500 x 782 bytes, 10000 rows, %.3f s, %.4f Mbit/s'%(elapsed,1.955*8/elapsed))
            self.assertEqual((rec.total,rec.lost,rec.stale),(10000,0,0))
            with pyedflib.EdfReader(logfile) as reader:
                self.assertEqual(reader.signals_in_file,64)
                self.assertEqual(reader.getSampleFrequency(63),1000)
                for i in range(64):
                    np.testing.assert_array_equal(reader.readSignal(i,digital=True),(np.arange(10000)+4)*64+i-320000)
if __name__=='__main__':
    unittest.main(verbosity=2)
