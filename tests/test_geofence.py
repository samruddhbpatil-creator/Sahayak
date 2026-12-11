from settings import Settings
from services.geofence import GeofenceMonitor
def test_hysteresis():
    g=GeofenceMonitor(Settings(mqtt_enabled=False,mongo_enabled=False,groq_enabled=False))
    assert g.process('a','anchor',-70).status=='UNKNOWN'
    assert g.process('a','anchor',-62).status=='SAFE'
    assert g.process('a','anchor',-70).status=='SAFE'
    assert g.process('a','anchor',-80).exited
    assert not g.process('a','anchor',-80).exited
    assert g.process('a',None,None).anchor_lost
