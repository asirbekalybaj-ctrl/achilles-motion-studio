"""Motion consistency diagnostics. The input estimate is not motion-capture ground truth."""
import json
from pathlib import Path
import numpy as np


def angle(a,b):
    ca = np.sum(a*b,axis=-1)/(np.linalg.norm(a,axis=-1)*np.linalg.norm(b,axis=-1)+1e-12)
    return np.degrees(np.arccos(ca.clip(-1,1)))


def summarize(a):
    return {'median':round(float(np.median(a)),3),'p95':round(float(np.percentile(a,95)),3)}


def measure(source,target,contact,fps):
    result = {}
    for key,idx in [('arms',[11,12,13,14]), ('legs',[23,24,25,26])]:
        links = [p[:,np.array(idx)+2]-p[:,idx] for p in (source,target)]
        result[key+'_deg'] = summarize(angle(*links))
    trunk = [p[:,11:13].mean(1)-p[:,23:25].mean(1) for p in (source,target)]
    result['torso_deg'] = summarize(angle(*trunk))
    side = [p[:,11,:2]-p[:,12,:2] for p in (source,target)]
    result['shoulder_yaw_deg'] = summarize(angle(*side))
    dt = max(1,min(len(source)//4,round(.2*fps)))
    for name,pair,base in [('wrists',[15,16],[11,12]),('ankles',[27,28],[23,24])]:
        curves = [p[:,pair,2]-p[:,base,2] for p in (source,target)]
        a,b = [x-x.mean(0) for x in curves]
        if min(np.linalg.norm(a),np.linalg.norm(b))<1e-6:
            result[name] = None
            continue
        def corr(i):
            x,y = (a[-i:],b[:i]) if i<0 else (a[:len(a)-i],b[i:])
            return float((x*y).sum()/max(1e-12,np.linalg.norm(x)*np.linalg.norm(y)))
        lag = max(range(-dt,dt+1),key=corr)
        result[name] = dict(height_corr=round(corr(0),4),best_lag_frames=lag)
    result['stance'] = []
    for side in range(2):
        on = contact[:,side]
        spans = np.flatnonzero(np.diff(np.r_[False,on,False])).reshape(-1,2)
        def drift(track):
            return max((np.linalg.norm(track[s:e,27+side,:2]-track[s,27+side,:2],axis=1).max()
                        for s,e in spans if e-s>1),default=None)
        result['stance'].append(dict(landed_frames=int(on.sum()),
            source_drift_m=drift(source),target_drift_units=drift(target),
            min_heel_z_units=float(target[on,29+side,2].min()) if on.any() else None))
    return result


def analyze(out):
    root = Path(out)
    with np.load(root/'motion.npz') as src, np.load(root/'target.npz') as dst:
        result = measure(src['points'].astype(float),dst['points'].astype(float),
                         src['contacts'],float(src['fps']))
    (root/'metrics.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    return result
