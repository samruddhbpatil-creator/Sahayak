from threading import RLock
from schemas import LatestState
class StateManager:
    def __init__(self): self.states={}; self.lock=RLock()
    def get(self,device_id):
        with self.lock: return self.states.get(device_id,LatestState(device_id=device_id)).model_copy(deep=True)
    def update(self,device_id,**fields):
        with self.lock:
            data=self.get(device_id).model_dump(); data.update(fields); data['device_id']=device_id
            self.states[device_id]=LatestState.model_validate(data); return self.get(device_id)
    def all_devices(self):
        with self.lock: return [v.model_copy(deep=True) for v in self.states.values()]
    def clear(self,device_id):
        with self.lock: self.states.pop(device_id,None)
