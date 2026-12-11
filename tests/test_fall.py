from settings import Settings
from services.fall_detector import FallDetector
def test_windows():
    f=FallDetector(Settings(mqtt_enabled=False,mongo_enabled=False,groq_enabled=False))
    rows=lambda start:[[start+i*20,0,0,1,0,0,0] for i in range(150)]
    assert f.process('test',rows(0),50).valid_windows==3
    assert f.process('test',rows(3000),50).valid_windows==6
    assert f.process('other',rows(3000),50).valid_windows==3
