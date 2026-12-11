"""Re-export the trusted original model in its training environment (sklearn 1.3.1)."""
import hashlib, json
from pathlib import Path
import numpy as np
import joblib

def export(source, target):
    b=joblib.load(source); m=b['model']; roots=[]; left=[]; right=[]; feature=[]; threshold=[]; proba=[]; offset=0
    for estimator in m.estimators_:
        t=estimator.tree_; roots.append(offset)
        left.extend(np.where(t.children_left==-1,-1,t.children_left+offset)); right.extend(np.where(t.children_right==-1,-1,t.children_right+offset))
        feature.extend(t.feature); threshold.extend(t.threshold)
        values=t.value[:,0,:].astype(float); proba.extend(values / values.sum(axis=1,keepdims=True))
        offset+=t.node_count
    np.savez_compressed(target,roots=np.array(roots),left=np.array(left),right=np.array(right),feature=np.array(feature),threshold=np.array(threshold),proba=np.array(proba),classes=m.classes_)
    meta={k:b[k] for k in ('feature_names','fs','win','step','sensors')}
    meta.update(original_sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest(),npz_sha256=hashlib.sha256(Path(target).read_bytes()).hexdigest(),trees=len(roots),source_sklearn='1.3.1')
    Path(target).with_suffix('.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':
    import sklearn
    if sklearn.__version__ != '1.3.1': raise SystemExit('Use requirements-ml.txt for re-export')
    root=Path(__file__).resolve().parents[1]; export(root/'models/fall_rf.joblib',root/'models/fall_rf.npz')
