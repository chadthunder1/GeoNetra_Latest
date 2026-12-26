import sys, time, os, json, base64, asyncio
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'groundstation'),str(root/'mec')]
os.environ.update(GN_SIM='1',GN_KEY='x'*32)
import formation as f,gs_server as gs,mec_server as mec
def pair():
 p=f.Pair()
 for k,x in [('lidar',2.),('gas',0.)]:
  p.frames[k]=dict(x=x,y=0.,z=-1.,alt=1.,speed=0.,ready=1,front=4.,live=1,peer=1,active=1,yaw=0.,rx=0.,mode=4,boot=1,ms=5,id=k,rssi=-60,held=1)
 return p
p=pair();assert not p.start(0)
for i in range(300):
 p.lease=i/10
 for x in p.frames.values():x['rx']=p.lease
 move=p.plan(p.lease)
 if not move:break
 for k,v in move.items():p.frames[k]['x']+=min(.025,v[0]-p.frames[k]['x'])
 assert 1.9<p.frames['lidar']['x']-p.frames['gas']['x']<2.2
assert p.reason=='Segment complete' and p.frames['lidar']['x']>=4.92
for k,col,val in [('lidar','front',.4),('gas','x',1.8),('gas','rx',-3),('lidar','peer',0),('gas','ready',0),('gas','alt',2),('lidar','yaw',45),('gas','speed',1)]:
 p=pair();assert not p.start(0);p.frames[k][col]=val
 assert not p.plan(.1) and p.mode=='HOLD'
p=pair();p.start(0);p.hold('manual');assert not p.plan(.2)
p=pair();p.start(0);assert not p.plan(1) and 'heartbeat' in p.reason
f.SIM=False
a=f.Pair(); d=f.sign(json.dumps(pair().frames['gas']).encode())
a.receive(d,f.IPS['lidar'],1);assert not a.frames
a.receive(d+b'x',f.IPS['gas'],1);assert not a.frames
a.receive(d,f.IPS['gas'],1);a.receive(d,f.IPS['gas'],2);assert a.frames['gas']['rx']==1
f.SIM=True
rx=gs.Ingest()
for ms,valid in [(50,1),(51,0),(50,1)]:
 rx.handle(dict(t='node',id='N1',chain=8,peers=[],a2=dict(anchor=valid,ms=ms,boot=1)),('127.0.0.1',9300))
assert gs.S.nodes['N1']['msg']['chain'] is None
class Req:
 async def body(self):
  return json.dumps([dict(t='scan',pose=1,x=x,y=0,z=1,d=base64.b64encode(bytes([100]*360)).decode()) for x in range(8)]+[dict(t='gas',mq4_mv=435,mq7_mv=125)]).encode()
asyncio.run(mec.ingest(Req()));r=mec.analyse()
assert r['cloud_points']==2880 and r['gas']['mq4_mv']==435 and r['cloud'][360][0]==4.2 and 'NO ENTRY' in r['verdict']
print('PASS: path, hover, loss gates, packet checks, node invalidation, MEC registration and raw gas')
