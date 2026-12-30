"""cheapBCI v2.1 bench client. The importable decode API uses signed raw counts."""
import argparse, asyncio, binascii, csv, datetime, socket, struct, sys, time
from dataclasses import dataclass
from pathlib import Path
import numpy as np

HEADER = struct.Struct('<2s6BI')
GAINS = (1, 2, 4, 6, 8, 12, 24)
RATES = (250, 500, 1000)
RADIOS = ('now', 'wifi', 'ble', 'bridge')
MASK = (1 << 32) - 1

@dataclass
class Frame:
    first: int
    rate: int
    gain: int
    mux: int
    counts: np.ndarray

    @property
    def uv(self):
        return self.counts * (4500000 / (self.gain * 8388608))

    @property
    def shape_key(self):
        return (self.counts.shape[1], self.rate, self.gain, self.mux)

def decode(packet):
    if len(packet) < 14:
        raise ValueError('short')
    magic, kind, nodes, rows, divider, gain, mux, first = HEADER.unpack_from(packet)
    if (magic != b'C2' or kind != 3 or not 1 <= nodes <= 8 or not 1 <= rows <= 4
        or divider * 250 not in RATES or gain not in GAINS or mux not in (0, 1, 5)
        or len(packet) != 14 + 24 * nodes * rows):
        raise ValueError('header')
    if binascii.crc_hqx(packet[:-2], 65535) != int.from_bytes(packet[-2:], 'little'):
        raise ValueError('CRC')
    a = np.frombuffer(packet, np.uint8, len(packet)-14, 12).reshape(rows, -1, 3).astype(np.int32)
    raw = (a[:,:,0] << 16) | (a[:,:,1] << 8) | a[:,:,2]
    return Frame(first, divider*250, gain, mux, (raw ^ 0x800000) - 0x800000)

class Framer:
    def __init__(self):
        self.buf = bytearray()
        self.bad = 0

    def feed(self, chunk):
        self.buf.extend(chunk)
        while len(self.buf) >= 14:
            at = self.buf.find(b'C2\x03')
            if at < 0:
                del self.buf[:-2]
                return
            del self.buf[:at]
            if len(self.buf) < 14:
                return
            nodes, rows = self.buf[3:5]
            n = 14 + 24*nodes*rows
            if 1 <= nodes <= 8 and 1 <= rows <= 4:
                if n > len(self.buf):
                    return
                try:
                    item = decode(self.buf[:n])
                except ValueError:
                    pass
                else:
                    del self.buf[:n]
                    yield item
                    continue
            del self.buf[:1]
            self.bad += 1

def configure(args):
    import serial
    cmd = f'SET {args.sps} {args.gain} {args.mux} {RADIOS.index(args.radio)} {args.boards}\n'
    print('Power-cycle the detached root with USB connected. Waiting for native USB.',file=sys.stderr)
    deadline=time.monotonic()+40
    last_error=None
    while time.monotonic()<deadline:
        try:
            with serial.Serial(args.set,115200,timeout=.25,write_timeout=1) as dev:
                while time.monotonic()<deadline:
                    if b'CB2 READY' not in dev.readline():
                        continue
                    dev.write(cmd.encode())
                    ack_until=time.monotonic()+1.5
                    while time.monotonic()<ack_until:
                        if dev.readline().strip()==b'OK':
                            print('Stored',cmd.strip())
                            return
                    raise RuntimeError('No configuration acknowledgement')
        except serial.SerialException as exc:
            last_error=exc
            time.sleep(.15)
    raise TimeoutError('Missing CB2 READY on '+args.set) from last_error

async def packets(args):
    if args.serial:
        import serial
        with serial.Serial(args.serial, 3000000, timeout=.2) as dev:
            parser = Framer()
            while True:
                chunk = await asyncio.to_thread(dev.read, max(1, min(dev.in_waiting, 8192)))
                for f in parser.feed(chunk):
                    yield f
                if parser.bad:
                    print('Serial invalid frames', parser.bad, file=sys.stderr)
                    parser.bad = 0
    elif args.ble:
        from bleak import BleakClient, BleakScanner
        obj = await BleakScanner.find_device_by_name('cheapBCI') if args.ble=='auto' else args.ble
        if obj is None:
            raise RuntimeError('No advertising device')
        queue = asyncio.Queue(256)
        def callback(_, data):
            if not queue.full():
                queue.put_nowait(bytes(data))
        async with BleakClient(obj) as client:
            await client.start_notify('0000ffe1-0000-1000-8000-00805f9b34fb', callback)
            while client.is_connected:
                try:
                    yield decode(await asyncio.wait_for(queue.get(), 10))
                except ValueError as e:
                    print(e, file=sys.stderr)
    else:
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024*1024)
            sock.setblocking(False)
            sock.connect((args.wifi, 9270))
            ping = 0
            while True:
                if time.monotonic() >= ping:
                    await loop.sock_sendall(sock, b'CB2?')
                    ping = time.monotonic()+2
                try:
                    buf = await asyncio.wait_for(loop.sock_recv(sock, 2048), 2)
                    yield decode(buf)
                except (asyncio.TimeoutError, ConnectionRefusedError):
                    await asyncio.sleep(.1)
                except ValueError as e:
                    print(e, file=sys.stderr)

class BDF:
    """Continuous 24-bit BDF. One 4 ms record at the nominal rate, no zero padding."""
    def __init__(self, name, frame):
        self.file = Path(name).open('xb')
        self.records = 0
        self.n, rate, gain, mux = frame.shape_key
        self.rows = rate//250
        now = datetime.datetime.now()
        def field(x, n):
            return str(x).encode('ascii')[:n].ljust(n)
        names = ['EEG '+str(i+1) for i in range(self.n)]
        full_scale = 4500000//gain
        head = (b'\xffBIOSEMI'+field('X',80)+field(f'cheapBCI v2 mux={mux} seq={frame.first}',80)
                +now.strftime('%d.%m.%y%H.%M.%S').encode()+field(256*(1+self.n),8)
                +field('24BIT',44)+field(-1,8)+field('0.004',8)+field(self.n,4))
        head += b''.join(field(n,16) for n in names)
        for v,w in [('',80),('uV',8),(-full_scale,8),(full_scale,8),(-8388608,8),
                    (8388607,8),('',80),(self.rows,8),('',32)]:
            head += field(v,w)*self.n
        self.file.write(head)
        self.pending = np.empty((0,self.n), dtype=np.int32)

    def write(self, counts):
        a = np.concatenate([self.pending, counts])
        stop = len(a)//self.rows*self.rows
        self.pending = a[stop:].copy()
        if stop:
            x = np.ascontiguousarray(a[:stop].reshape(-1,self.rows,self.n).transpose(0,2,1),dtype='<i4')
            self.file.write(x.view('u1').reshape(-1,4)[:,:3].tobytes())
            self.records += stop//self.rows

    def close(self):
        if self.pending.size:
            print('Incomplete BDF record, omitted samples', len(self.pending), file=sys.stderr)
        self.file.seek(236)
        self.file.write(str(self.records).ljust(8).encode())
        self.file.close()

class Viewer:
    def __init__(self, n, rate, span):
        import matplotlib.pyplot as plt
        self.plt = plt
        self.scale = span
        self.data = np.full((3*rate, n), np.nan)
        self.i = 0
        self.last = 0
        plt.ion()
        self.fig, ax = plt.subplots(figsize=(11, max(4,n*.2)))
        self.base = -np.arange(n)
        self.lines = ax.plot(np.arange(-3*rate,0)/rate, self.data, lw=.8)
        ax.set(ylim=(-n+.4,.6), xlim=(-3,0), xlabel='seconds', title=f'cheapBCI   ·   {rate} SPS   ·   {span:g} µV / channel spacing')
        ax.set_yticks(self.base, [str(i+1) for i in range(n)], fontsize=7)
        ax.grid(axis='x', alpha=.3)
        plt.show(block=False)
    def update(self, uv, gap):
        if gap:
            self.data.fill(np.nan)
        idx = (np.arange(len(uv))+self.i)%len(self.data)
        self.data[idx] = uv
        self.i = (self.i+len(uv))%len(self.data)
        if time.monotonic()-self.last > .08:
            self.last = time.monotonic()
            v = np.roll(self.data, -self.i, axis=0)
            v -= np.nanmedian(v, axis=0)
            for i, line in enumerate(self.lines):
                line.set_ydata(v[:,i]/self.scale-i)
            self.fig.canvas.draw_idle()
            self.fig.canvas.flush_events()
        return self.plt.fignum_exists(self.fig.number)

class Session:
    def __init__(self, args):
        self.opt = args
        self.expected = self.key = self.csv = self.bdf = self.viewer = self.lsl = None
        self.total = self.lost = self.stale = self.segments = 0
    def start(self, f):
        self.key = f.shape_key
        n, rate, gain, mux = self.key
        if self.opt.boards and self.opt.boards*8 != n:
            raise ValueError('Unexpected stack depth')
        print(f'{n} channels · {rate} SPS · gain {gain} · mux {mux} · first {f.first}',file=sys.stderr)
        if self.opt.csv:
            self.csv = open(self.opt.csv,'x',newline='')
            self.writer = csv.writer(self.csv)
            self.writer.writerow(['seq','sps','gain','mux','missing_before']+[f'CH{i+1}_uV' for i in range(n)])
        if self.opt.plot:
            self.viewer = Viewer(n,rate,self.opt.span)
        if self.opt.lsl:
            import pylsl
            info = pylsl.StreamInfo('cheapBCI','EEG',n,rate,'float32',self.opt.lsl)
            ch = info.desc().append_child('channels')
            for i in range(n):
                item = ch.append_child('channel')
                item.append_child_value('label',f'CH{i+1}')
                item.append_child_value('unit','microvolts')
            self.lsl = pylsl.StreamOutlet(info)
            self.epoch = pylsl.local_clock()-(len(f.counts)-1)/rate
    def accept(self, f):
        if self.key is None:
            self.start(f)
        if f.shape_key != self.key:
            raise ValueError('Configuration changed during session')
        gap = (f.first-self.expected)&MASK if self.expected is not None else 0
        if gap >= 1<<31:
            self.stale += 1
            return True
        if gap:
            print('Missing', gap, 'before', f.first, file=sys.stderr)
            self.lost += gap
        self.expected = (f.first+len(f.counts))&MASK
        if self.opt.bdf:
            if gap and self.bdf:
                self.bdf.close()
                self.bdf = None
            if not self.bdf:
                p = Path(self.opt.bdf)
                if self.segments:
                    p = p.with_name(f'{p.stem}-{self.segments:03}.bdf')
                self.bdf = BDF(p, f)
                self.segments += 1
            self.bdf.write(f.counts)
        uv = f.uv
        if self.csv:
            for i,row in enumerate(uv):
                self.writer.writerow([(f.first+i)&MASK,f.rate,f.gain,f.mux,gap if i==0 else 0,*row])
        self.total += len(uv)
        if self.lsl:
            self.lsl.push_chunk(uv.astype('f4'), self.epoch+(self.total+self.lost-1)/f.rate)
        return not self.viewer or self.viewer.update(uv,gap)
    def close(self):
        if self.csv: self.csv.close()
        if self.bdf: self.bdf.close()
        print(f'rows={self.total} missing={self.lost} stale_frames={self.stale}',file=sys.stderr)

async def run(args):
    output = Session(args)
    try:
        async for f in packets(args):
            if not output.accept(f) or (args.samples and output.total >= args.samples):
                break
    finally:
        output.close()

def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group()
    src.add_argument('--set', metavar='USB_CDC')
    src.add_argument('--wifi', default='192.168.4.1')
    src.add_argument('--ble', nargs='?', const='auto')
    src.add_argument('--serial')
    p.add_argument('--radio',choices=RADIOS,default='now')
    p.add_argument('--gain',type=int,choices=GAINS,default=12)
    p.add_argument('--mux',type=int,choices=(0,1,5),default=1)
    p.add_argument('--sps',type=int,choices=RATES,default=250)
    p.add_argument('--boards',type=int,choices=range(9),default=0)
    p.add_argument('--samples',type=int,default=0)
    p.add_argument('--csv')
    p.add_argument('--bdf')
    p.add_argument('--lsl',nargs='?',const='cb2-bench')
    p.add_argument('--plot',action='store_true')
    p.add_argument('--span',type=float,default=100)
    a = p.parse_args(argv)
    if a.set and a.mux==0 and not a.boards and a.radio!="bridge":
        p.error("external inputs require --boards 1..8 for topology verification")
    if a.span <= 0 or (a.radio=='ble' and max(a.boards,1)*a.sps > 500):
        p.error('invalid span or BLE rate')
    return a

if __name__=='__main__':
    opt = arguments()
    if opt.set:
        configure(opt)
    else:
        try: asyncio.run(run(opt))
        except KeyboardInterrupt: pass
