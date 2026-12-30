"""Exercise both actual PC ingress paths with timed data, using Linux PTYs and UDP."""
import asyncio, json, os, pty, socket, sys
import numpy as np
sys.path.insert(0,'software')
from measure import spectrum

async def exercise(serial):
    duration=12
    fd,slave=pty.openpty()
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
        gen=await asyncio.create_subprocess_exec('.cache/chain','8','1000',str((duration+1)*250),
                                                 stdout=asyncio.subprocess.PIPE)
        try:
            t=loop.time()
            for i in range((duration+1)*250):
                data=await gen.stdout.readexactly(782)
                await asyncio.sleep(max(0,t+.004*i-loop.time()))
                if serial:
                    assert os.write(fd,data[:17])==17
                    assert os.write(fd,data[17:])==765
                else:await loop.sock_sendto(sock,data,peer)
                if proc.returncode is not None:break
            out,_=await asyncio.wait_for(proc.communicate(),5)
            assert proc.returncode==0
            metrics=json.loads(out)
            del metrics['band_0p5_45_uVrms']
            assert metrics['channels']==64 and metrics['received_rows']>=11800
            assert abs(metrics['application_Mbit_s']-1.564)<.05
            print('Linux PTY' if serial else 'UDP loopback',json.dumps(metrics),flush=True)
        finally:
            if gen.returncode is None:gen.kill()
            await gen.communicate()
    finally:
        if proc.returncode is None:proc.kill()
        await proc.wait()
        os.close(fd);os.close(slave);sock.close()

if __name__=='__main__':
    t=np.arange(2000)/1000
    x=7+np.sin(t*2*np.pi*10)*3+np.cos(t*2*np.pi*60)*4
    np.testing.assert_allclose(spectrum(x,1000),[4.5],rtol=1e-5)
    print('Synthetic 10 Hz / 60 Hz band power test passed. No RF or physical UART.')
    for mode in (False, True):asyncio.run(exercise(mode))
