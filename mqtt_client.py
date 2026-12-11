import logging,queue,threading,ssl
from datetime import datetime,timezone
from schemas import WearablePayload
log=logging.getLogger(__name__)
class MQTTSubscriber:
    def __init__(self,settings,on_payload,on_discontinuity=None):
        self.s=settings; self.handler=on_payload; self.gap=on_discontinuity; self.q=queue.Queue(128); self.stop_event=threading.Event(); self.client=None; self.worker=None; self._connected=False; self.dropped=set(); self.lock=threading.Lock()
    @property
    def connected(self): return self._connected
    def start(self):
        if not self.s.mqtt_enabled: return
        import paho.mqtt.client as mqtt
        import certifi
        self.stop_event.clear(); c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=self.s.mqtt_client_id); self.client=c
        c.username_pw_set(self.s.mqtt_user,self.s.mqtt_password.get_secret_value()); c.tls_set(ca_certs=self.s.mqtt_ca_file or certifi.where(),tls_version=ssl.PROTOCOL_TLS_CLIENT); c.reconnect_delay_set(1,30)
        def on_connect(c,u,flags,reason,properties):
            self._connected=False
            if not reason.is_failure: c.subscribe(self.s.mqtt_topic,qos=1)
            else: log.error('MQTT connection rejected: %s',reason)
        def on_subscribe(c,u,mid,reasons,properties): self._connected=bool(reasons) and not any(r.is_failure for r in reasons)
        def on_disconnect(c,u,flags,reason,properties): self._connected=False
        def on_message(c,u,msg):
            if msg.retain: return
            parts=msg.topic.split('/')
            if len(parts)!=3 or parts[0]!='sahayak' or parts[2]!='raw': return
            try:
                if len(msg.payload)>65536: raise ValueError('Oversized message')
                p=WearablePayload.model_validate_json(msg.payload)
                if p.device_id!=parts[1]: raise ValueError('Topic mismatch')
                with self.lock:
                    gap=p.device_id in self.dropped
                    self.q.put_nowait((p,datetime.now(timezone.utc),gap)); self.dropped.discard(p.device_id)
            except (ValueError,queue.Full):
                with self.lock: self.dropped.add(parts[1])
                log.warning('MQTT payload rejected or queue full')
        c.on_connect=on_connect; c.on_subscribe=on_subscribe; c.on_disconnect=on_disconnect; c.on_message=on_message
        self.worker=threading.Thread(target=self._work,daemon=True); self.worker.start(); c.connect_async(self.s.mqtt_host,self.s.mqtt_port,60); c.loop_start()
    def _work(self):
        while not self.stop_event.is_set() or not self.q.empty():
            try: p,t,gap=self.q.get(timeout=.2)
            except queue.Empty: continue
            try:
                if gap and self.gap: self.gap(p.device_id)
                self.handler(p,t)
            except Exception: log.exception('Payload processing failed')
            finally: self.q.task_done()
    def stop(self):
        if self.client: self.client.disconnect(); self.client.loop_stop()
        self.stop_event.set()
        if self.worker: self.worker.join(timeout=10)
        self._connected=False
