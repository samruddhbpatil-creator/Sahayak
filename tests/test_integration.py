"""Local contract tests: no cloud or actual wearable needed."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient
from settings import settings
from main import app
from schemas import WearablePayload
from services.portable_forest import PortableForest

pytestmark=pytest.mark.skipif(settings.mqtt_enabled or settings.mongo_enabled or settings.groq_enabled or settings.demo_enabled,reason='Tests require isolated local mode')

def payload(n,boot='session-a',sos=False,rssi=-62,rate=50,rows=150):
    return WearablePayload(device_id='test-band-01',seq=n,boot_id=boot,timestamp=None,
      imu={'sample_rate_hz':rate,'samples':[[n*3000+i*20,0,0,1,0,0,0] for i in range(rows)]},
      ppg={'ir':None,'bpm':None,'spo2':None},ble={'anchor_id':'anchor-01' if rssi is not None else None,'rssi':rssi},sos=sos)

def test_portable_model_reference():
    root=Path(__file__).resolve().parents[1]/'models'; forest=PortableForest(root/'fall_rf.npz')
    with np.load(root/'regression_vectors.npz',allow_pickle=False) as v:
        assert np.allclose(forest.predict_proba(v['X']),v['expected'],rtol=0,atol=1e-12)

def test_dashboard_and_sensors_contract():
    with TestClient(app) as c:
        assert c.get('/').status_code==200
        assert 'accChart' in c.get('/').text
        empty=c.get('/api/sensors?device_id=test-band-01').json(); assert empty['samples']==[] and not empty['fresh']
        t=datetime.now(timezone.utc); proc=app.state.processor
        proc.process(payload(0),t); proc.process(payload(1,sos=True,rssi=-80),t)
        d=c.get('/api/latest?device_id=test-band-01').json(); assert d['device_status']=='ONLINE' and d['bpm'] is None and d['spo2'] is None and d['sos'] and d['geofence_status']=='OUTSIDE'
        s=c.get('/api/sensors?device_id=test-band-01').json(); assert s['fresh'] and len(s['samples'])==150 and s['batch_count']==2 and s['sample_count']==300 and s['source']=='SIMULATED'
        alerts=c.get('/api/alerts?device_id=test-band-01').json(); assert {a['type'] for a in alerts}=={'SOS','GEOFENCE_EXIT'}
        sos=next(a for a in alerts if a['type']=='SOS'); assert c.post('/api/alerts/'+sos['id']+'/acknowledge').json()['acknowledged']
        proc.process(payload(1,sos=True,rssi=-80),t); assert c.get('/api/sensors?device_id=test-band-01').json()['batch_count']==2
        proc.process(payload(2,sos=True,rssi=-80),t); assert len(c.get('/api/alerts?device_id=test-band-01').json())==2
        assert c.get('/api/latest?device_id=band-01').json()['device_status']=='UNKNOWN'
        assert c.get('/api/history?device_id=test-band-01&limit=2').json()[0]['seq']==2
        assert c.get('/api/history?limit=0').status_code==422

def test_reboot_and_missing_imu():
    with TestClient(app) as c:
        p=app.state.processor; t=datetime.now(timezone.utc)
        p.process(payload(0),t); p.process(payload(1),t)
        p.process(payload(0,boot='session-b',sos=True,rows=0),t)
        state=c.get('/api/latest?device_id=test-band-01').json()
        assert state['fall_state']=='UNKNOWN' and state['fall_probability'] is None and state['sos'] is True
        raw=c.get('/api/sensors?device_id=test-band-01').json(); assert raw['boot_id']=='session-b' and raw['batch_count']==3 and raw['gap_count']==1
        p.process(payload(1,boot='session-b'),t); assert c.get('/api/sensors?device_id=test-band-01').json()['batch_count']==4

def test_offline_and_recovery():
    with TestClient(app) as c:
        t=datetime.now(timezone.utc); p=app.state.processor; p.process(payload(0),t)
        app.state.states.update('test-band-01',last_seen=t-timedelta(seconds=30))
        p.check_timeouts(); p.check_timeouts()
        assert c.get('/api/latest?device_id=test-band-01').json()['device_status']=='OFFLINE'
        a=c.get('/api/alerts?device_id=test-band-01').json(); assert sum(x['type']=='DEVICE_OFFLINE' for x in a)==1
        p.process(payload(1),datetime.now(timezone.utc)); assert c.get('/api/latest?device_id=test-band-01').json()['device_status']=='ONLINE'

def test_bad_payloads():
    from pydantic import ValidationError
    d=payload(0).model_dump(); d['imu']['samples']=[(0,1,2)]
    with pytest.raises(ValidationError): WearablePayload.model_validate(d)
    d=payload(0).model_dump(); d['imu']['samples']=[(0,0,0,1,float('nan'),0,0)]
    with pytest.raises(ValidationError): WearablePayload.model_validate(d)
