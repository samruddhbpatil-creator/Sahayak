from datetime import datetime,timezone
from fastapi.testclient import TestClient
from main import app
from schemas import WearablePayload
from settings import settings
if __name__=='__main__':
    if settings.mongo_enabled or settings.mqtt_enabled or settings.groq_enabled: raise SystemExit('Disable all cloud services first')
    with TestClient(app) as c:
        for n in range(3):
            p=WearablePayload(device_id='test-band-01',seq=n,timestamp=None,imu={'sample_rate_hz':50,'samples':[[n*3000+i*20,0,0,1,0,0,0] for i in range(150)]},ppg={},ble={'anchor_id':'anchor-01','rssi':-62 if n==0 else -80},sos=n>0)
            app.state.processor.process(p,datetime.now(timezone.utc))
        for path in ('latest','history','alerts'):
            print(path,c.get('/api/'+path,params={'device_id':'test-band-01'}).json())
