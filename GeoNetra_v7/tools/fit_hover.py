"""Fit a narrow matched-height response model from paired ADC bench measurements."""
import argparse,csv,json,statistics as st,math
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('input',type=Path)
p.add_argument('output',type=Path)
args=p.parse_args()
rows=list(csv.DictReader(args.input.open()))
profiles={}
for name in ('mq4','mq7'):
    group=[r for r in rows if r['channel']==name]
    if not group:continue
    if len(group)<10:raise ValueError('Need >=10 matched pairs for '+name)
    def col(k):
        a=[float(r[k]) for r in group]
        if not all(math.isfinite(x) for x in a):raise ValueError(k)
        return a
    h=col('height_m');lag=col('lag_ms');warm=col('warmup_ms')
    ref=col('reference_mv');test=col('hover_mv')
    if min(h)<.45 or max(h)>1.5 or max(h)-min(h)>.1:raise ValueError('height spread')
    if min(lag)<0 or max(lag)>60000 or min(warm)<0:raise ValueError('timing')
    if min(ref+test)<=10 or max(ref+test)>=2100:raise ValueError('ADC rail')
    if name=='mq7' and any(x!=1 for x in col('phase_valid')):raise ValueError('MQ7 phase required')
    diff=[a-b for a,b in zip(test,ref)];bias=st.median(diff)
    profiles[name]=dict(height_m=st.median(h),lag_ms=round(st.median(lag)),warmup_ms=int(max(warm)),
                        hover_bias_mv=bias,median_abs_residual_mv=st.median(abs(x-bias) for x in diff),pairs=len(group))
if not profiles:raise ValueError('No matched rows')
with args.output.open('x') as f:json.dump(profiles,f,indent=2)
