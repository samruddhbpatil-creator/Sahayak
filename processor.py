from datetime import datetime,timezone
from threading import RLock
from uuid import uuid4
import logging
from telemetry import Telemetry
log=logging.getLogger(__name__)
class DataProcessor:
    def __init__(self,settings,database,state_manager,fall_detector,geofence_monitor,health_monitor,alert_manager):
        self.s=settings; self.db=database; self.states=state_manager; self.fall=fall_detector; self.geo=geofence_monitor; self.health=health_monitor; self.alerts=alert_manager; self.lock=RLock(); self.streams={}; self.gaps=set(); self.telemetry=Telemetry()
    def mark_discontinuity(self,device_id):
        with self.lock: self.gaps.add(device_id)
    def process(self,payload,received_at):
        with self.lock:
            d=payload.device_id; old=self.states.get(d); prev=self.streams.get(d); rows=payload.imu.samples; first=int(rows[0][0]) if rows else None; last=int(rows[-1][0]) if rows else None
            event=datetime.fromtimestamp(payload.timestamp,timezone.utc) if payload.timestamp else None
            if event and ((received_at-event).total_seconds()>self.s.device_stale_seconds or (event-received_at).total_seconds()>30): return old
            if (datetime.now(timezone.utc)-received_at).total_seconds()>self.s.device_stale_seconds: return old
            gap=d in self.gaps; session=prev['session'] if prev else str(uuid4())
            if prev:
                new_boot=bool(payload.boot_id and payload.boot_id!=prev.get('boot_id'))
                if not new_boot and payload.seq==prev['seq'] and last==prev['last']: return old
                reboot=new_boot or first is not None and prev['last'] is not None and first<prev['last'] and prev['last']<0xffffffff-10000 and payload.seq<=prev['seq'] and payload.seq<5
                if reboot: session=str(uuid4()); gap=True
                elif payload.seq<=prev['seq'] and not (prev['seq']==0xffffffff and payload.seq==0): return old
                elif payload.seq!=(prev['seq']+1)%2**32: gap=True
            self.gaps.discard(d)
            self.streams[d]={'seq':payload.seq,'last':last,'session':session,'boot_id':payload.boot_id}
            self.telemetry.record(payload,received_at,gap)
            try: f=self.fall.process(d,rows,payload.imu.sample_rate_hz,gap)
            except Exception:
                from services.fall_detector import FallResult
                log.exception('ML inference failed'); self.fall.reset(d); f=FallResult(data_quality='ERROR')
            g=self.geo.process(d,payload.ble.anchor_id,payload.ble.rssi); h=self.health.process(payload.ppg)
            def alert(kind,message,severity='HIGH'): self.alerts.trigger(d,kind,message,severity,event or received_at)
            if payload.sos: alert('SOS','SOS button activated','CRITICAL')
            else: self.alerts.clear_condition(d,'SOS')
            if f.alert_triggered:
                self.alerts.clear_condition(d,'FALL'); alert('FALL','Possible fall detected; verify wearer status')
            elif f.state=='NORMAL': self.alerts.clear_condition(d,'FALL')
            if g.exited: alert('GEOFENCE_EXIT','Anchor signal crossed exit threshold')
            if g.status=='SAFE': self.alerts.clear_condition(d,'GEOFENCE_EXIT')
            if g.anchor_lost: alert('ANCHOR_LOST','Anchor signal unavailable','MEDIUM')
            if g.rssi is not None: self.alerts.clear_condition(d,'ANCHOR_LOST')
            self.alerts.clear_condition(d,'DEVICE_OFFLINE')
            state=self.states.update(d,bpm=h.bpm,spo2=h.spo2,fall_state=f.state,fall_probability=f.peak_probability,geofence_status=g.status,rssi=g.rssi,sos=payload.sos,device_status='ONLINE',last_seen=received_at,received_at=received_at,data_quality=f.data_quality,last_fall_at=(event or received_at) if f.alert_triggered else old.last_fall_at)
            try:
                self.db.save_telemetry({**state.model_dump(),'seq':payload.seq,'timestamp':event,'event_id':f'{d}:{session}:{payload.seq}'})
                self.db.save_device_state(state)
            except Exception: log.error('Telemetry persistence failed')
            return state
    def check_timeouts(self):
        with self.lock:
            now=datetime.now(timezone.utc); self.alerts.flush()
            for state in self.states.all_devices():
                if not state.last_seen: continue
                age=(now-state.last_seen).total_seconds(); status='OFFLINE' if age>self.s.device_offline_seconds else 'STALE' if age>self.s.device_stale_seconds else 'ONLINE'
                if status==state.device_status: continue
                d=state.device_id
                if status=='OFFLINE': self.alerts.trigger(d,'DEVICE_OFFLINE','Wearable telemetry stopped','HIGH')
                self.fall.reset(d); self.gaps.add(d)
                new=self.states.update(d,device_status=status,bpm=None,spo2=None,rssi=None,geofence_status='UNKNOWN',fall_state='UNKNOWN',fall_probability=None,data_quality='STALE')
                try: self.db.save_device_state(new)
                except Exception: log.error('Device state persistence failed')
