from datetime import datetime,timezone
from threading import RLock
from uuid import uuid4
import logging
from schemas import AlertRecord
log=logging.getLogger(__name__)
class AlertManager:
    def __init__(self,database): self.db=database; self.active=set(); self.pending={}; self.lock=RLock()
    def trigger(self,device_id,alert_type,message,severity='HIGH',event_time=None):
        with self.lock:
            key=(device_id,alert_type)
            if key in self.active: return None
            a=AlertRecord(id=str(uuid4()),device_id=device_id,type=alert_type,message=message,severity=severity,timestamp=event_time or datetime.now(timezone.utc))
            self.active.add(key)
            try: self.db.save_alert(a)
            except Exception:
                self.pending[a.id]=a; log.error('Alert persistence failed; pending retry')
            return a
    def flush(self):
        with self.lock:
            for k,a in list(self.pending.items()):
                try: self.db.save_alert(a); del self.pending[k]
                except Exception: break
    def clear_condition(self,device_id,alert_type):
        with self.lock: self.active.discard((device_id,alert_type))
    def get_alerts(self,device_id,limit=100):
        with self.lock:
            try: rows=self.db.get_alerts(device_id,limit)
            except Exception: rows=[]; log.error('Alert retrieval degraded')
            merged={a.id:a for a in rows}; merged.update({k:a for k,a in self.pending.items() if a.device_id==device_id})
            return sorted(merged.values(),key=lambda a:a.timestamp,reverse=True)[:limit]
    def acknowledge(self,alert_id):
        with self.lock:
            if alert_id in self.pending: raise RuntimeError('Alert not yet persisted')
            return self.db.acknowledge_alert(alert_id)
