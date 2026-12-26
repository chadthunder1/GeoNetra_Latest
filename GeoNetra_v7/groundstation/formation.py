"""Two-aircraft straight-corridor controller. Distances in metres, axes NED."""
import asyncio, hashlib, hmac, json, math, os, secrets, socket, time
from fastapi import Request, HTTPException

IDS=('lidar','gas')
IPS=dict(zip(IDS,[os.getenv('GN_LEADER','192.168.50.11'),os.getenv('GN_FOLLOWER','192.168.50.12')]))
KEY=os.getenv('GN_KEY','').encode()
TOKEN=os.getenv('GN_TOKEN','')
SIM=os.getenv('GN_SIM')=='1'
LIVE=not SIM and os.getenv('GN_LIVE')=='1' and len(KEY)>=32 and len(TOKEN)>=12
def sign(data):
    return hmac.new(KEY,data,hashlib.sha256).hexdigest().encode()+b' '+data

class Pair:
    def __init__(self):
        self.frames={}
        self.mode='HOLD'
        self.reason='Awaiting operator'
        self.lease=0
        self.route=None
        self.seq={}
    def receive(self,data,ip,now):
        if SIM or len(KEY)<32 or len(data)>1400:return
        if not hmac.compare_digest(sign(data[65:]),data):return
        try:
            a=json.loads(data[65:])
            i=a['id']
            if IPS[i]!=ip or not all(type(a[k]) in (float,int) and math.isfinite(a[k]) for k in
                ('x','y','z','alt','yaw','front','ready','peer','active','held','boot','ms','speed','rssi','mode','live')):return
            if not all(type(a[k])==int and 0<=a[k]<2**32 for k in ('boot','ms')):return
            if a['ms']<=self.seq.get((i,a['boot']),-1):return
            if i in self.frames and self.frames[i]['boot']!=a['boot']:self.hold('Companion restarted')
            self.seq[i,a['boot']]=a['ms']
            self.frames[i]={**a,'rx':now}
        except (ValueError,KeyError,TypeError,OverflowError):return
    def hold(self,reason):
        self.mode='HOLD';self.reason=reason
    def check(self,now):
        for i in IDS:
            f=self.frames.get(i)
            if not f or now-f['rx']>.45:return i+' telemetry stale'
            if not f['live']:return i+' guidance disabled'
            if not f['ready']:return i+' FC / EKF / clearance not ready'
            if not f['peer']:return i+' direct link missing'
            if not .45<=f['alt']<=1.5 or f['speed']>.55:return i+' altitude or speed limit'
            if abs(f['yaw'])>12:return i+' must face NED north'
        a,b=[self.frames[k] for k in IDS]
        if a['front']<1.5:return 'Front blocked or scan incomplete'
        if not 1.55<=a['x']-b['x']<=2.55 or abs(a['y']-b['y'])>.35 or abs(a['z']-b['z'])>.3:return 'Formation outside bounds'
        return ''
    def start(self,now):
        fault=self.check(now)
        if fault:return fault
        if not (LIVE or SIM):return 'Monitoring only'
        if self.mode=='AUTO':return 'Already active'
        if not all(self.frames[i]['held'] for i in IDS):return 'Wait for both hold targets'
        if not self.route:
            a,b=[self.frames[k] for k in IDS]
            self.route=(a['x']+3,a['y'],a['z'],b['z'])
        end,y,*_=self.route
        if self.frames['lidar']['x']>=end-.08:return 'Route complete'
        self.mode='AUTO';self.reason='Straight segment';self.lease=now;self.since=now
        return ''
    def plan(self,now):
        if self.mode!='AUTO':return {}
        fault=self.check(now)
        if now-self.lease>.9:fault='Dashboard heartbeat lost'
        if not fault and now-self.since>60:fault='Segment timeout'
        if not fault and now-self.since>0.55 and not all(self.frames[k]['active'] for k in IDS):fault='Pair not tracking'
        if fault:self.hold(fault);return {}
        a,b=[self.frames[k] for k in IDS]
        end,y,za,zb=self.route
        if any(abs(f['y']-y)>.35 or abs(f['z']-z)>.25 for f,z in [(a,za),(b,zb)]):
            self.hold('Path deviation');return {}
        if a['x']>=end-.08:self.hold('Segment complete');return {}
        # Short position steps bound travel on lost uplink. Never chase a stale moving point.
        lead=min(end,a['x']+.16,b['x']+2.25)
        follow=min(b['x']+.16,max(b['x'],a['x']-2))
        return {'lidar':[max(a['x'],lead),y,za],'gas':[follow,y,zb]}
    def snapshot(self):
        now=time.monotonic()
        return dict(mode=self.mode,reason=self.reason,block=self.check(now),sim=SIM,live=LIVE,
                    craft={k:dict(v,age=round(now-v['rx'],2)) for k,v in self.frames.items()})
pair=Pair()
def attach(app):
    @app.post('/formation/{action}')
    async def control(action:str,request:Request):
        if not SIM and (not TOKEN or not secrets.compare_digest(request.headers.get('x-operator','').encode(),TOKEN.encode())):
            raise HTTPException(403,'Operator token required')
        now=time.monotonic()
        if action=='auto':
            err=pair.start(now)
            if err:raise HTTPException(409,err)
        elif action=='hold':pair.hold('Operator requested hover')
        elif action=='keep':
            if pair.mode=='AUTO' and now-pair.lease<.9:pair.lease=now
        else:raise HTTPException(404)
        return pair.snapshot()
class Receiver(asyncio.DatagramProtocol):
    def datagram_received(self,data,addr):pair.receive(data,addr[0],time.monotonic())
async def runner():
    if SIM:
        for i,x in zip(IDS,[2.,0.]):
            pair.frames[i]=dict(id=i,x=x,y=0,z=-1,alt=1,yaw=0,speed=0,front=6,peer=1,ready=1,live=1,rx=time.monotonic(),active=0,held=1,mode=4,rssi=-53)
    else:
        transport,_=await asyncio.get_running_loop().create_datagram_endpoint(Receiver,local_addr=('0.0.0.0',9010))
    while True:
        now=time.monotonic()
        targets=pair.plan(now)
        for i,f in list(pair.frames.items()):
            if SIM:
                f.update(rx=now,active=int(bool(targets)),held=int(not targets))
                if targets:f['x']+=min(.025,max(0,targets[i][0]-f['x']))
            elif LIVE and now-f['rx']<.45:
                x,y,z=targets.get(i,[0.,0.,0.])
                cmd=f"{i} {f['boot']} {f['ms']} {int(bool(targets))} {x:.4f} {y:.4f} {z:.4f}"
                transport.sendto(sign(cmd.encode()),(IPS[i],9010))
        await asyncio.sleep(.1)
