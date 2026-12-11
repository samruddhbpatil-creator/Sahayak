from datetime import datetime,timezone
from settings import Settings
from database import Database
from services.alert_manager import AlertManager

def test_dedup_ack():
    db=Database(Settings(mqtt_enabled=False,mongo_enabled=False,groq_enabled=False)); db.connect(); a=AlertManager(db)
    first=a.trigger('test','SOS','test'); assert first
    assert a.trigger('test','SOS','test') is None
    assert a.acknowledge(first.id).acknowledged
    assert a.trigger('test','SOS','test') is None
    a.clear_condition('test','SOS'); assert a.trigger('test','SOS','test')
