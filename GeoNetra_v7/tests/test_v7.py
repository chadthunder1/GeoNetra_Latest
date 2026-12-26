from pathlib import Path
import sys,tempfile,asyncio,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'groundstation'))
import quality,recovery as r
key=b'a'*32
packet=Path(sys.argv[1]).read_bytes()
assert r.decode(packet,key)['event']==2
with tempfile.TemporaryDirectory() as tmp:
 r.DB=tmp+'/db';r.KEY=key
 ack,n,last=r.save(r.DB,packet,key,'gas')
 assert n==1 and last['node']=='N1' and ack==b'ACK7'+packet[68:]+r.mac(key,b'ACK7'+packet[68:])
 assert r.save(r.DB,packet,key,'lidar')[1]==1 and len(r.recent(5))==1
 bad=bytearray(packet);bad[29]^=2
 for invalid in [bad,bytes(bad[:68])+r.mac(key,bad[:68]),packet[:60]]:
  try:r.save(r.DB,invalid,key,'gas')
  except ValueError:continue
  raise AssertionError('corruption accepted')
 async def check():
  loop=asyncio.get_running_loop()
  server,_=await loop.create_datagram_endpoint(lambda:r.Receiver({'gas':'127.0.0.1'}),local_addr=('127.0.0.1',0))
  import socket
  with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
   s.setblocking(False);s.sendto(packet,server.get_extra_info('sockname'))
   assert await asyncio.wait_for(loop.sock_recv(s,256),1)==ack
  server.close()
 asyncio.run(check())
print("PASS: A2 FRAM to authenticated frame, C5 queue dedup, CRC, SQLite replay, UDP ACK")
cfg=dict(lag_ms=600,height_m=1,hover_bias_mv=20,warmup_ms=0)
q=quality.Quality(dict(mq4=cfg,mq7=cfg))
def sample(t,**extra):
 a=dict(ms=t,boot=1,x=t/100000,y=0,z=-1,pose=1,range=1,alt=1,roll=0,pitch=0,speed=.01,vz=0,armed=1,mq4_mv=400+t//150%5,mq7_mv=550+t//150%7)
 a.update(extra);return q.process(a)
for i in range(31):out=sample(i*150)
assert out['channels']['mq4']['adjusted_mv']==380 and out['channels']['mq4']['position_ned'][0]==.039
assert out['channels']['mq7']['adjusted_mv'] is None
assert sample(4650,heater_sample_valid=1)['channels']['mq7']['adjusted_mv'] is None
for t in range(4800,5251,150):h=sample(t,heater_sample_valid=1)
assert h['channels']['mq7']['adjusted_mv'] is not None
assert sample(5400,speed=.3)['channels']['mq4']['adjusted_mv'] is None
assert 'settling' in sample(5550)['flags']
assert sample(5700,mq4_mv=0)['channels']['mq4']['signal'].startswith('check')
assert sample(4900) is None
assert quality.channel([40]*15)=='flat signal'
assert quality.channel([10,450]*8)=='rapid variation'
print('PASS: disturbance rejection, lag alignment, offset, heater validity, flatline, noise and ordering')
