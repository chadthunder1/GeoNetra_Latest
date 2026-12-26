"""Isolated FRAM import. Never send historical packets to live state or guidance."""
import asyncio, hashlib, hmac, json, math, os, re, sqlite3, struct, time, zlib
from fastapi import Request, HTTPException

LAYOUT=struct.Struct('<5I2f3h4H4B2xI')
KEY=os.getenv('GN_RECOVERY_KEY','').encode()
DB=os.getenv('GN_ARCHIVE','recovered.sqlite3')
status=dict(enabled=False,count=0,rejected=0,last=None)
def mac(key,data):
    return hmac.digest(key,data,'sha256')[:16]
def decode(packet,key):
    if len(key)<32 or len(packet)!=84 or packet[:4]!=b'GNR7' or not hmac.compare_digest(mac(key,packet[:68]),packet[68:]):
        raise ValueError('bad envelope')
    node=packet[4:16].rstrip(b'\0').decode('ascii')
    if not re.fullmatch('[a-zA-Z0-9]{1,11}',node):raise ValueError('bad node')
    r=packet[16:68]
    keys='magic seq boot ms epoch chain ratio ax ay az vin ch4_mv co_mv post event flags vent version crc'
    row=dict(zip(keys.split(),LAYOUT.unpack(r)))
    if row['magic']!=0x474E4132 or row['version']!=2 or not row['seq'] or row['crc']!=zlib.crc32(r[:48]):
        raise ValueError('invalid A2 record')
    if not all(math.isfinite(row[k]) for k in ('chain','ratio')):raise ValueError('float')
    row.update(node=node,anchor_valid=bool(row['flags']&1),historical=True)
    return row

def save(path,packet,key,carrier):
    row=decode(packet,key)
    ident=hashlib.sha256(packet[:68]).hexdigest()
    con=sqlite3.connect(path,timeout=3)
    try:
        with con:
            con.execute('CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, received REAL, carrier TEXT, payload TEXT, original BLOB)')
            con.execute('INSERT OR IGNORE INTO records VALUES (?,?,?,?,?)',(ident,time.time(),carrier,json.dumps(row),packet))
            total=con.execute('SELECT COUNT(*) FROM records').fetchone()[0]
    finally:con.close()
    body=b'ACK7'+packet[68:]
    return body+mac(key,body),total,dict(node=row['node'],seq=row['seq'],carrier=carrier)
def recent(limit):
    if not os.path.isfile(DB):return []
    con=sqlite3.connect(DB)
    try:
        return [dict(json.loads(p),received=t,carrier=c) for t,c,p in con.execute('SELECT received,carrier,payload FROM records ORDER BY received DESC LIMIT ?', (limit,))]
    finally:con.close()
class Receiver(asyncio.DatagramProtocol):
    def __init__(self,ips):self.ips={addr:k for k,addr in ips.items()};self.busy=False
    def connection_made(self,transport):self.transport=transport;status['enabled']=True
    def datagram_received(self,data,addr):
        if addr[0] not in self.ips or self.busy:return
        self.busy=True;asyncio.create_task(self.commit(data,addr))
    async def commit(self,data,addr):
        try:
            ack,total,last=await asyncio.to_thread(save,DB,data,KEY,self.ips[addr[0]])
            status.update(count=total,last=last)
            self.transport.sendto(ack,addr)
        except (ValueError,sqlite3.Error,OSError):status['rejected']+=1
        finally:self.busy=False
async def start(ips):
    if len(KEY)<32:return
    if os.path.isfile(DB):
        with sqlite3.connect(DB) as con:
            status['count']=con.execute('SELECT count(*) FROM records').fetchone()[0]
    await asyncio.get_running_loop().create_datagram_endpoint(lambda:Receiver(ips),local_addr=('0.0.0.0',9020))
def attach(app,token):
    @app.get('/api/recovered')
    async def records(request:Request,limit:int=512):
        if not token or not hmac.compare_digest(request.headers.get('x-operator','').encode(),token.encode()):
            raise HTTPException(403,'Token required')
        return await asyncio.to_thread(recent,max(1,min(10000,limit)))
