"""Diagnostic gates, not calibrated safety confidence. Times use the aircraft clock."""
import collections,json,math,os,statistics,time
def finite(x):
    return type(x) in (float,int) and math.isfinite(x)
def profile():
    path=os.getenv('GN_GAS_PROFILE')
    if not path:return {}
    with open(path) as f:cfg=json.load(f)
    for name,row in cfg.items():
        if name not in ('mq4','mq7') or not all(finite(row.get(k)) for k in ('lag_ms','height_m','warmup_ms','hover_bias_mv')) or row['warmup_ms']<0:
            raise ValueError('Invalid profile for '+name)
    return cfg
def channel(values):
    if not values or not finite(values[-1]) or not 10<values[-1]<2100:return 'check wiring / rail'
    if len(values)<12:return 'collecting'
    if max(values)-min(values)<=1:return 'flat signal'
    if statistics.pstdev(values)>100:return 'rapid variation'
    return 'responsive'
def interpolate(history,ts):
    for i in range(len(history)-1,0,-1):
        a,b=history[i-1],history[i]
        if a['ms']<=ts<=b['ms'] and b['ms']-a['ms']<=450 and a['pose'] and b['pose']:
            t=(ts-a['ms'])/(b['ms']-a['ms'])
            return [round(a[k]+(b[k]-a[k])*t,3) for k in ('x','y','z')]
class Quality:
    def __init__(self,profiles=None):
        self.profiles=profile() if profiles is None else profiles
        self.hist=collections.deque(maxlen=480);self.nodes={};self.boot=None;self.retired=set()
        self.phase_since=None;self.last_motion=None;self.scan=None;self.gas=None
    def node(self,n):
        a=n.get('a2',{});window=self.nodes.setdefault(n['id'],collections.deque(maxlen=12))
        if window and window[-1].get('boot')!=a.get('boot'):window.clear()
        window.append(a)
        issues=[]
        if not a.get('anchor') or a.get('trip'):issues.append('position withheld')
        if not a.get('imu'):issues.append('IMU fault')
        if not a.get('fram'):issues.append('storage fault')
        if a.get('eco'):issues.append('supply low')
        if a.get('vent')!=1:issues.append('inlet unverified')
        for key in ('ch4_adc_mV','co_adc_mV'):
            vals=[v.get(key) for v in window]
            state=channel(vals) if all(map(finite,vals)) else 'missing'
            if state!='responsive':issues.append(key+' '+state)
        return issues
    def scan_check(self,m):
        import base64
        try:b=base64.b64decode(m.get('d',''),validate=True)
        except ValueError:b=b''
        coverage=sum(2<x<255 for x in b)/360 if len(b)==360 else 0
        self.scan=dict(at=time.time(),coverage=round(coverage,2),state='pose lost' if not m.get('pose') else
            'sparse' if coverage<.45 else 'front unknown' if m.get('front',-1)<0 else 'tracking')
    def process(self,m):
        fields='ms boot x y z roll pitch speed vz alt mq4_mv mq7_mv'.split()
        if not all(finite(m.get(k)) for k in fields) or not all(k in m for k in ('pose','range','armed')):return None
        if m['boot']!=self.boot:
            if m['boot'] in self.retired:return None
            self.retired.add(self.boot);self.boot=m['boot'];self.hist.clear()
        if self.hist and m['ms']<=self.hist[-1]['ms']:return None
        if not self.hist or m['ms']-self.hist[-1]['ms']>500 or m['armed']!=self.hist[-1]['armed']:
            self.hist.clear();self.phase_since=None;self.last_motion=m['ms']
        if not m.get('heater_sample_valid'):self.phase_since=None
        elif self.phase_since is None:self.phase_since=m['ms']
        self.hist.append(m)
        reasons=[]
        if not m['pose'] or not m['range']:reasons.append('missing pose or range')
        if m['speed']>.15 or abs(m['vz'])>.1 or max(abs(m['roll']),abs(m['pitch']))>7:reasons.append('motion')
        if reasons:self.last_motion=m['ms']
        if m['ms']-self.last_motion<3000:reasons.append('settling')
        result=dict(at=time.time(),flags=reasons,channels={})
        for k in ('mq4','mq7'):
            values=[p[k+'_mv'] for p in list(self.hist)[-15:]]
            state=channel(values)
            raw=values[-1]
            out=dict(signal=state,raw_mv=raw,median_mv=statistics.median(values[-5:]),
                     adjusted_mv=None,position_ned=None,reason='no calibrated profile')
            result['channels'][k]=out
            cfg=self.profiles.get(k)
            if reasons or state!='responsive':
                out['reason']='resample';continue
            if not cfg:continue
            # A matched experiment supplies a fixed rotor-on bias and a separate lag per channel.
            lag=cfg['lag_ms'];bias=cfg['hover_bias_mv']
            if not all(map(finite,(lag,bias,cfg['height_m']))) or not 0<=lag<=60000:continue
            if not m['armed'] or abs(m['alt']-cfg['height_m'])>.1:
                out['reason']='outside calibrated hover';continue
            if k=='mq7' and (self.phase_since is None or self.phase_since>m['ms']-lag):
                out['reason']='heater phase unknown';continue
            t=m['ms']-lag
            if self.last_motion>t or m['ms']<cfg['warmup_ms']:
                out['reason']='warm-up or disturbed history';continue
            pose=interpolate(self.hist,t)
            if pose is None:out['reason']='lag history missing';continue
            corrected=raw-bias
            if not 0<corrected<2100:out['reason']='correction out of bounds';continue
            out.update(adjusted_mv=round(corrected,2),position_ned=pose,reason='experimental hover correction')
        self.gas=result
        return result
    def snapshot(self):
        now=time.time()
        return {k:v if v and 0<=now-v['at']<1.5 else None for k,v in [('scan',self.scan),('gas',self.gas)]}
