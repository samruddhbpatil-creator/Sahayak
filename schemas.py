from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, FiniteFloat, field_validator
FallState = Literal['UNKNOWN','NORMAL','POSSIBLE_FALL','FALL_DETECTED']
GeofenceStatus = Literal['UNKNOWN','SAFE','OUTSIDE']
DeviceStatus = Literal['UNKNOWN','ONLINE','STALE','OFFLINE']
AlertType = Literal['SOS','FALL','GEOFENCE_EXIT','ANCHOR_LOST','DEVICE_OFFLINE']
class IMUPayload(BaseModel):
    sample_rate_hz: int
    samples: list[tuple[FiniteFloat,FiniteFloat,FiniteFloat,FiniteFloat,FiniteFloat,FiniteFloat,FiniteFloat]] = Field(max_length=150)
    @field_validator('samples')
    @classmethod
    def uptime(cls, rows):
        if any(not 0<=r[0]<=4294967295 or not r[0].is_integer() for r in rows): raise ValueError('Invalid uptime')
        return rows
class PPGPayload(BaseModel):
    red: int|None = Field(default=None,ge=0)
    ir: int|None = Field(default=None,ge=0)
    bpm: FiniteFloat|None = Field(default=None,gt=0)
    spo2: FiniteFloat|None = Field(default=None,ge=0,le=100)
class AnchorPayload(BaseModel):
    anchor_id: str|None=None
    rssi: int|None=Field(default=None,ge=-127,le=0)
class WearablePayload(BaseModel):
    device_id: str=Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')
    seq: int=Field(ge=0,le=4294967295)
    boot_id: str|None=Field(default=None,pattern=r"^[A-Za-z0-9_-]{1,64}$")
    timestamp: int|None=Field(default=None,ge=0,le=4102444800)
    imu: IMUPayload
    ppg: PPGPayload
    ble: AnchorPayload
    sos: bool
class LatestState(BaseModel):
    device_id: str
    bpm: float|None=None
    spo2: float|None=None
    fall_state: FallState='UNKNOWN'
    fall_probability: float|None=None
    geofence_status: GeofenceStatus='UNKNOWN'
    rssi: int|None=None
    sos: bool|None=None
    device_status: DeviceStatus='UNKNOWN'
    last_seen: datetime|None=None
    received_at: datetime|None=None
    data_quality: str='UNKNOWN'
    last_fall_at: datetime|None=None
class AlertRecord(BaseModel):
    id: str
    device_id: str
    type: AlertType
    severity: Literal['LOW','MEDIUM','HIGH','CRITICAL']='HIGH'
    timestamp: datetime
    message: str
    acknowledged: bool=False
    acknowledged_at: datetime|None=None
class ChatRequest(BaseModel):
    message: str=Field(min_length=1,max_length=1000)
    device_id: str='band-01'
class ChatResponse(BaseModel):
    reply: str
    generated_at: datetime
    sources: list[str]=Field(default_factory=list)
class HealthResponse(BaseModel):
    demo_enabled: bool=False
    mqtt_enabled: bool=False
    mongo_enabled: bool=False
    status: str
    mqtt_connected: bool
    database_connected: bool
    model_loaded: bool
    ai_enabled: bool
