"""Bounded latest raw sensor batch and transport counters, separate from stored history."""
from threading import RLock
from datetime import datetime, timezone
class Telemetry:
    def __init__(self):
        self.lock=RLock(); self.devices={}
    def record(self,payload,received_at,gap):
        with self.lock:
            old=self.devices.get(payload.device_id,{})
            self.devices[payload.device_id]={'device_id':payload.device_id,'seq':payload.seq,'boot_id':payload.boot_id,
                'received_at':received_at,'timestamp':payload.timestamp,'sample_rate_hz':payload.imu.sample_rate_hz,
                'samples':[list(r) for r in payload.imu.samples], 'ppg':payload.ppg.model_dump(),
                'anchor':payload.ble.model_dump(),'sos':payload.sos,'batch_count':old.get('batch_count',0)+1,
                'sample_count':old.get('sample_count',0)+len(payload.imu.samples),
                'gap_count':old.get('gap_count',0)+int(gap),'source':'SIMULATED' if payload.device_id.startswith('test-') else 'WEARABLE'}
    def get(self,device_id,stale_seconds):
        with self.lock:
            d=self.devices.get(device_id)
            if d is None: return {'device_id':device_id,'samples':[],'batch_count':0,'sample_count':0,'gap_count':0,'fresh':False,'source':'SIMULATED' if device_id.startswith('test-') else 'WEARABLE'}
            fresh=(datetime.now(timezone.utc)-d['received_at']).total_seconds()<=stale_seconds
            return {**d,'fresh':fresh,'samples':d['samples'] if fresh else [],'ppg':d['ppg'] if fresh else None,'anchor':d['anchor'] if fresh else None}
