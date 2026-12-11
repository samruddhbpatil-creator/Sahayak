import argparse,time,ssl,json,csv
from uuid import uuid4
import certifi,paho.mqtt.client as mqtt
from settings import settings as s

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--scenario',choices=['normal','sos','geofence-exit','anchor-lost','missing-samples','duplicate','reboot','disconnect','unavailable-ppg','recorded-fall'],default='normal'); ap.add_argument('--csv'); ap.add_argument('--count',type=int,default=0); a=ap.parse_args()
    if not s.mqtt_enabled: raise SystemExit('Enable MQTT in .env first')
    data=[]
    if a.scenario=='recorded-fall':
        if not a.csv: raise SystemExit('--csv required')
        with open(a.csv) as f:
            for row in csv.reader(f):
                try: data.append([float(x) for x in row[1:7]])
                except ValueError: continue
        if len(data)<150: raise SystemExit('Recording too short')
    c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='test-'+uuid4().hex[:12]); c.username_pw_set(s.mqtt_user,s.mqtt_password.get_secret_value()); c.tls_set(ca_certs=s.mqtt_ca_file or certifi.where(),tls_version=ssl.PROTOCOL_TLS_CLIENT); c.connect(s.mqtt_host,s.mqtt_port,60); c.loop_start()
    try:
        n=0; seq=0; t=0; boot_id=uuid4().hex
        while not a.count or n<a.count:
            if a.scenario=='disconnect' and n==3: break
            if a.scenario=='reboot' and n==3: seq=0; t=0; boot_id=uuid4().hex
            rows=[]
            for i in range(150):
                vals=data[(n*150+i)%len(data)] if data else [0,0,1,0,0,0]
                if not (a.scenario=='missing-samples' and i==60): rows.append([t,*vals])
                t+=20
            p={'device_id':'test-band-01','seq':seq,'boot_id':boot_id,'timestamp':int(time.time()),'imu':{'sample_rate_hz':50,'samples':rows},'ppg':{'red':None,'ir':None,'bpm':None,'spo2':None},'ble':{'anchor_id':None if a.scenario=='anchor-lost' and n>=2 else 'anchor-01','rssi':None if a.scenario=='anchor-lost' and n>=2 else -80 if a.scenario=='geofence-exit' and n>=2 else -62},'sos':a.scenario=='sos' and n>=1}
            info=c.publish('sahayak/test-band-01/raw',json.dumps(p),qos=1); info.wait_for_publish(timeout=8); print('SYNTHETIC',seq,a.scenario,info.is_published())
            if a.scenario=='duplicate': c.publish('sahayak/test-band-01/raw',json.dumps(p),qos=1).wait_for_publish(timeout=8)
            seq+=1; n+=1; time.sleep(3)
    except KeyboardInterrupt: pass
    finally: c.disconnect(); c.loop_stop()
if __name__=='__main__': main()
