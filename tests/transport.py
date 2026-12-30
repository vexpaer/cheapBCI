"""Exercise both actual PC ingress paths with timed data, using Linux PTYs and UDP."""
import asyncio, json, os, pty, socket, sys
import numpy as np
sys.path.insert(0,'software')
from measure import spectrum

async def exercise(serial):
    duration=12
    fd,slave=pty.openpty()
    os.set_blocking(fd,False)
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    sock.setblocking(False)
    loop=asyncio.get_running_loop()
    if not serial:sock.bind(('127.0.0.1',9270))
    base=[sys.executable,'software/measure.py','--seconds',str(duration)]
    args=['--serial',os.ttyname(slave)] if serial else ['--wifi','127.0.0.1']
    proc=await asyncio.create_subprocess_exec(*base,*args,stdout=asyncio.subprocess.PIPE)
    try:
        if not serial:
            req,peer=await asyncio.wait_for(loop.sock_recvfrom(sock,256),8)
            assert req==b'CB2?'
        else:
            import termios
            for _ in range(100):
                if termios.tcgetattr(slave)[4]==termios.B3000000:break
                await asyncio.sleep(.05)
            else:raise RuntimeError('Client failed to configure UART')
            os.close(slave)
            slave=None
        async def write(data):
            deadline=loop.time()+2
            while data:
                try:
                    count=os.write(fd,data)
                    data=data[count:]
                except BlockingIOError:
                    if loop.time()>deadline:raise TimeoutError('PTY stalled')
                    await asyncio.sleep(.001)
                except OSError as exc:
                    # Linux signals EIO once the measurement client closes the slave.
                    import errno
                    if exc.errno!=errno.EIO:raise
                    return False
            return True
        gen=await asyncio.create_subprocess_exec('.cache/chain','8','1000',str((duration+1)*250),
                                                 stdout=asyncio.subprocess.PIPE)
        try:
            t=loop.time()
            for i in range((duration+1)*250):
                data=await gen.stdout.readexactly(782)
                await asyncio.sleep(max(0,t+.004*i-loop.time()))
                if serial:
                    if not await write(data[:17]) or not await write(data[17:]):break
                else:await loop.sock_sendto(sock,data,peer)
                if proc.returncode is not None:break
            out,_=await asyncio.wait_for(proc.communicate(),5)
            assert proc.returncode==0
            metrics=json.loads(out)
            del metrics['band_0p5_45_uVrms']
            assert metrics['channels']==64 and metrics['received_rows']>=11800
            if metrics["missing_rows"] or metrics["stale_frames"]:raise AssertionError(metrics)
            assert abs(metrics['application_Mbit_s']-1.564)<.05
            print('Linux PTY' if serial else 'UDP loopback',json.dumps(metrics),flush=True)
        finally:
            if gen.returncode is None:gen.kill()
            await gen.communicate()
    finally:
        if proc.returncode is None:proc.kill()
        await proc.wait()
        os.close(fd);sock.close()
        if slave is not None:os.close(slave)

if __name__=='__main__':
    t=np.arange(2000)/1000
    x=7+np.sin(t*2*np.pi*10)*3+np.cos(t*2*np.pi*60)*4
    np.testing.assert_allclose(spectrum(x,1000),[4.5],rtol=1e-5)
    print('Synthetic 10 Hz / 60 Hz band power test passed. No RF or physical UART.')
    for mode in (False, True):asyncio.run(asyncio.wait_for(exercise(mode),45))
