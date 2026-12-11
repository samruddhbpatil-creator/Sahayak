from dataclasses import dataclass
from collections import deque
from threading import RLock
import numpy as np, yaml
from .portable_forest import PortableForest
from .features import window_features
@dataclass
class FallResult:
    state: str='UNKNOWN'
    probability: float|None=None
    peak_probability: float|None=None
    alert_triggered: bool=False
    valid_windows: int=0
    data_quality: str='UNKNOWN'
class FallDetector:
    def __init__(self,settings):
        self.s=settings; self.streams={}; self.lock=RLock()
        self.model=PortableForest(settings.model_path.with_suffix('.npz'))
        self.bundle=self.model.meta; self.index=list(self.model.classes_).index(1)
        b=self.bundle
        if (b['fs'],b['win'],b['step'],b['sensors'])!=(50,100,25,['imu']): raise ValueError('Model metadata mismatch')
        names,_=window_features({'imu':np.zeros((100,6))},b['sensors'],50)
        if list(b['feature_names'])!=names or self.model.n_features_in_!=len(names): raise ValueError('Feature mismatch')
        cfg=yaml.safe_load(settings.model_config_path.read_text(encoding='utf-8'))
        if cfg['sampling_rate_hz'] != 50 or cfg['window_s'] != 2 or cfg['step_s'] != .5: raise ValueError('ML configuration mismatch')
    @property
    def model_loaded(self): return True
    def reset(self,device_id):
        with self.lock: self.streams.pop(device_id,None)
    def process(self,device_id,samples,sample_rate_hz,discontinuity=False):
        with self.lock:
            if discontinuity: self.reset(device_id)
            if sample_rate_hz!=50 or not samples:
                self.reset(device_id); return FallResult(data_quality='INVALID')
            st=self.streams.setdefault(device_id,{'buf':deque(maxlen=100),'votes':deque(maxlen=self.s.fall_vote_window),'since':0,'last':None,'clock':0,'alert':-1e12})
            out=FallResult(data_quality='OK' if len(samples)==150 else 'PARTIAL')
            for row in samples:
                t=int(row[0]); delta=20 if st['last'] is None else (t-st['last'])%2**32
                if not 10<=delta<=30:
                    st['buf'].clear(); st['votes'].clear(); st['since']=0; out.data_quality='GAP'
                st['clock']+=delta if 0<delta<60000 else 20; st['last']=t
                st['buf'].append(row[1:]); st['since']+=1
                if len(st['buf'])<100 or st['since']<25: continue
                st['since']=0
                _,x=window_features({'imu':np.asarray(st['buf'])},self.bundle['sensors'],50)
                p=float(self.model.predict_proba(x.reshape(1,-1))[0,self.index]); st['votes'].append(p>=self.s.fall_threshold)
                out.valid_windows+=1; out.probability=p; out.peak_probability=max(p,out.peak_probability or 0)
                confirmed=sum(st['votes'])>=self.s.fall_votes_required
                if confirmed and st['clock']-st['alert']>=self.s.fall_cooldown_seconds*1000:
                    out.alert_triggered=True; st['alert']=st['clock']
                out.state='FALL_DETECTED' if confirmed or out.alert_triggered else 'POSSIBLE_FALL' if p>=self.s.fall_threshold else 'NORMAL'
            return out
