from collections import deque
from threading import RLock
from datetime import datetime,timezone
from schemas import LatestState,AlertRecord
class Database:
    def __init__(self,settings):
        self.s=settings; self.client=None; self.db=None; self.lock=RLock(); self.history=deque(maxlen=10000); self.states={}; self.alerts={}
    def connect(self):
        if not self.s.mongo_enabled: return True
        from pymongo import MongoClient
        import certifi
        self.client=MongoClient(self.s.mongo_uri.get_secret_value(),tls=True,tlsCAFile=certifi.where(),tz_aware=True,serverSelectionTimeoutMS=4000,connectTimeoutMS=4000,socketTimeoutMS=5000)
        self.client.admin.command('ping'); self.db=self.client[self.s.mongo_db]
        self.db.telemetry.create_index('received_at',expireAfterSeconds=self.s.history_retention_days*86400)
        self.db.telemetry.create_index([('device_id',1),('received_at',-1)])
        self.db.alerts.create_index([('device_id',1),('timestamp',-1)])
        return True
    def ping(self):
        if not self.s.mongo_enabled: return False
        try: return bool(self.client is not None and self.client.admin.command('ping')['ok'])
        except Exception: return False
    def close(self):
        if self.client is not None: self.client.close()
    def _cloud(self):
        if self.s.mongo_enabled and self.db is None: raise RuntimeError('MongoDB unavailable')
        return self.s.mongo_enabled
    def save_telemetry(self,record):
        if self._cloud(): self.db.telemetry.replace_one({'_id':record['event_id']},dict(record),upsert=True)
        else:
            with self.lock: self.history.append(dict(record))
    def save_device_state(self,state):
        if self._cloud(): self.db.device_state.replace_one({'_id':state.device_id},state.model_dump(),upsert=True)
        else:
            with self.lock: self.states[state.device_id]=state.model_copy(deep=True)
    def get_device_state(self,device_id):
        if self._cloud():
            d=self.db.device_state.find_one({'_id':device_id}); return LatestState.model_validate(d) if d else None
        with self.lock: return self.states.get(device_id)
    def get_history(self,device_id,limit=100):
        if self._cloud(): return list(self.db.telemetry.find({'device_id':device_id},{'_id':0}).sort('received_at',-1).limit(limit))
        with self.lock: return [dict(x) for x in reversed(self.history) if x['device_id']==device_id][:limit]
    def save_alert(self,alert):
        if self._cloud(): self.db.alerts.update_one({'_id':alert.id},{'$setOnInsert':alert.model_dump()},upsert=True)
        else:
            with self.lock: self.alerts.setdefault(alert.id,alert.model_copy(deep=True))
    def get_alerts(self,device_id,limit=100):
        if self._cloud(): return [AlertRecord.model_validate(x) for x in self.db.alerts.find({'device_id':device_id}).sort('timestamp',-1).limit(limit)]
        with self.lock: return [x.model_copy(deep=True) for x in sorted(self.alerts.values(),key=lambda a:a.timestamp,reverse=True) if x.device_id==device_id][:limit]
    def acknowledge_alert(self,alert_id):
        now=datetime.now(timezone.utc)
        if self._cloud():
            self.db.alerts.update_one({'_id':alert_id,'acknowledged':False},{'$set':{'acknowledged':True,'acknowledged_at':now}})
            d=self.db.alerts.find_one({'_id':alert_id}); return AlertRecord.model_validate(d) if d else None
        with self.lock:
            a=self.alerts.get(alert_id)
            if a and not a.acknowledged: a.acknowledged=True; a.acknowledged_at=now
            return a.model_copy(deep=True) if a else None
