"""Finite-input inference from the original fitted sklearn 1.3.1 forest.
Trees store class weights; normalize leaf weights, then average tree probabilities.
No pickle is opened at runtime. sklearn compares input features as float32.
"""
from pathlib import Path
import hashlib
import json
import numpy as np

class PortableForest:
    def __init__(self, path: Path):
        self.path = Path(path)
        meta = json.loads(self.path.with_suffix('.json').read_text(encoding='utf-8'))
        if hashlib.sha256(self.path.read_bytes()).hexdigest() != meta['npz_sha256']:
            raise ValueError('Portable model checksum mismatch')
        with np.load(self.path, allow_pickle=False) as a:
            self.roots = a['roots']; self.left = a['left']; self.right = a['right']
            self.feature = a['feature']; self.threshold = a['threshold']; self.proba = a['proba']
            self.classes_ = a['classes']
        self.feature_names = meta['feature_names']
        self.n_features_in_ = len(self.feature_names)
        self.n_estimators = len(self.roots)
        self.meta = meta
        if self.n_estimators != 300 or list(self.classes_) != [0, 1]:
            raise ValueError('Unexpected original forest metadata')
    def predict_proba(self, X):
        X = np.asarray(X, dtype=np.float32)
        if X.ndim != 2 or X.shape[1] != self.n_features_in_ or not np.isfinite(X).all():
            raise ValueError('Expected finite feature matrix')
        result = []
        for x in X:
            nodes = self.roots.copy()
            for _ in range(len(self.left)):
                active = np.flatnonzero(self.left[nodes] != -1)
                if not len(active): break
                n = nodes[active]
                nodes[active] = np.where(x[self.feature[n]] <= self.threshold[n], self.left[n], self.right[n])
            else: raise ValueError('Invalid tree traversal')
            result.append(self.proba[nodes].mean(axis=0))
        return np.asarray(result)
