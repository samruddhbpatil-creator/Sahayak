import socket,threading,ssl
import certifi
from uuid import uuid4
from settings import settings as s
from database import Database
from services.fall_detector import FallDetector

def main():
    failures=[]
    def run(name,enabled,fn):
        if not enabled: print(name,'SKIPPED'); return
        try: fn(); print(name,'PASS')
        except Exception as e: failures.append(name); print(name,'FAIL',type(e).__name__)
    def broker():
        import paho.mqtt.client as mqtt
        socket.getaddrinfo(s.mqtt_host,s.mqtt_port); done=threading.Event(); ok=[]
        c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='check-'+uuid4().hex[:10]); c.username_pw_set(s.mqtt_user,s.mqtt_password.get_secret_value()); c.tls_set(ca_certs=s.mqtt_ca_file or certifi.where(),tls_version=ssl.PROTOCOL_TLS_CLIENT)
        def connected(c,u,f,r,p): ok.append(not r.is_failure); done.set()
        c.on_connect=connected; c.connect_async(s.mqtt_host,s.mqtt_port); c.loop_start()
        try:
            if not done.wait(10) or not ok[0]: raise RuntimeError('MQTT unavailable')
        finally: c.disconnect(); c.loop_stop()
    def mongo():
        from pymongo import MongoClient
        with MongoClient(s.mongo_uri.get_secret_value(),tls=True,tlsCAFile=certifi.where(),serverSelectionTimeoutMS=5000) as c: c.admin.command('ping')
    def ai():
        from groq import Groq
        Groq(api_key=s.groq_api_key.get_secret_value(),timeout=8).models.retrieve(s.groq_model)
    run('Model',True,lambda:FallDetector(s).process('test-model',[[i*20,0,0,1,0,0,0] for i in range(150)],50)); run('MQTT',s.mqtt_enabled,broker); run('MongoDB',s.mongo_enabled,mongo); run('Groq',s.groq_enabled,ai)
    return bool(failures)
if __name__=='__main__': raise SystemExit(main())
