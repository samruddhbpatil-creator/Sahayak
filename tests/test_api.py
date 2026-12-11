from fastapi.testclient import TestClient
from main import app
from settings import settings
import pytest
@pytest.mark.skipif(settings.mqtt_enabled or settings.mongo_enabled or settings.groq_enabled,reason='Local-only test')
def test_api():
    with TestClient(app) as c:
        r=c.get('/api/latest'); assert r.status_code==200; assert r.json()['bpm'] is None
        assert c.get('/api/health').json()['model_loaded']
        assert c.post('/api/alerts/unknown/acknowledge').status_code==404
        assert c.get('/api/history').json()==[]
        assert c.post('/api/chat',json={'message':'status'}).status_code==200
