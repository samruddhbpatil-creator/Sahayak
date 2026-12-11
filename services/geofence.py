from dataclasses import dataclass
from threading import RLock
@dataclass
class GeofenceResult:
    status:str
    previous_status:str
    rssi:int|None
    exited:bool
    anchor_lost:bool
class GeofenceMonitor:
    def __init__(self,settings): self.s=settings; self.zones={}; self.available={}; self.lock=RLock()
    def reset(self,device_id):
        with self.lock: self.zones.pop(device_id,None); self.available.pop(device_id,None)
    def process(self,device_id,anchor_id,rssi):
        with self.lock:
            old=self.zones.get(device_id,'UNKNOWN'); present=anchor_id is not None and rssi is not None
            lost=self.available.get(device_id,False) and not present; self.available[device_id]=present
            if not present: return GeofenceResult('UNKNOWN',old,None,False,lost)
            zone='SAFE' if rssi>=self.s.geo_enter_rssi else 'OUTSIDE' if rssi<self.s.geo_exit_rssi else old
            self.zones[device_id]=zone
            return GeofenceResult(zone,old,rssi,old=='SAFE' and zone=='OUTSIDE',False)
