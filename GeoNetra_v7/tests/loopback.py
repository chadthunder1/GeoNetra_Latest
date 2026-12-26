"""Pi formation module, local UDP only, two emulated companions. No hardware."""
import subprocess,sys,os,socket,time,urllib.request,json,hmac,hashlib,threading,secrets
from pathlib import Path
key=secrets.token_hex(32)
root=Path(__file__).resolve().parents[1]
env=dict(os.environ,GN_KEY=key,GN_SIM='0',GN_LIVE='1',GN_TOKEN=key,GN_LEADER='127.0.0.11',GN_FOLLOWER='127.0.0.12',GEONETRA_MEC='')
sockets=[]
for addr in [env['GN_LEADER'],env['GN_FOLLOWER']]:
 s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind((addr,9010));s.settimeout(.3);sockets.append(s)
# Bind the coordinator only to loopback for this test.
code=(root/'groundstation/formation.py').read_text().replace('0.0.0.0','127.0.0.1')
import types,asyncio
f=types.ModuleType('coordinator')
os.environ.update(env);exec(code,f.__dict__)
def tag(b):return hmac.new(key.encode(),b,hashlib.sha256).hexdigest().encode()+b' '+b
async def run():
 task=asyncio.create_task(f.runner())
 await asyncio.sleep(.1)
 loop=asyncio.get_running_loop()
 for sock in sockets:sock.setblocking(False)
 for step in range(12):
  for i,sock in enumerate(sockets):
   d=dict(id=['lidar','gas'][i],x=2-i*2,y=0,z=-1,alt=1,yaw=0,front=4,ready=1,peer=1,active=int(step>2),held=int(step<3),boot=55+i,ms=step+10,speed=0,rssi=-44,mode=4,live=1)
   sock.sendto(tag(json.dumps(d).encode()),('127.0.0.1',9010))
  for i,sock in enumerate(sockets):
   packet=await asyncio.wait_for(loop.sock_recv(sock,1200),1)
   assert tag(packet[65:])==packet
   fields=packet[65:].decode().split()
   assert fields[0]==['lidar','gas'][i] and int(fields[1])==55+i
   assert int(fields[3])==int(2<step<8)
  if step==2:assert not f.pair.start(time.monotonic())
  if step==7:f.pair.hold('Operator')
 task.cancel()
 print('PASS: two signed loopback companions, hold / auto / hold')
asyncio.run(run())
