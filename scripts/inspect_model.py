import sys,numpy
from settings import settings
from services.fall_detector import FallDetector
if __name__=='__main__':
    print(sys.version, 'numpy',numpy.__version__,'portable forest (source sklearn 1.3.1)')
    f=FallDetector(settings); print('classes:',f.model.classes_,'features:',f.bundle['feature_names'],'trees:',f.model.n_estimators)
    r=f.process('synthetic',[(i*20,0,0,1,0,0,0) for i in range(150)],50)
    print('Synthetic smoke test:',r); assert r.valid_windows==3
