from pathlib import Path
from functools import lru_cache
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
ROOT = Path(__file__).resolve().parent
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT/'.env', env_file_encoding='utf-8-sig', extra='ignore')
    app_name: str = 'SahAyak Backend'
    device_id: str = 'band-01'
    api_host: str = '127.0.0.1'
    api_port: int = 8000
    demo_enabled: bool = False
    mqtt_enabled: bool = False
    mqtt_ca_file: str = ""
    mqtt_host: str = ''
    mqtt_port: int = 8883
    mqtt_user: str = ''
    mqtt_password: SecretStr = SecretStr('')
    mqtt_topic: str = 'sahayak/+/raw'
    mqtt_client_id: str = 'sahayak-backend'
    mongo_enabled: bool = False
    mongo_uri: SecretStr = SecretStr('')
    mongo_db: str = 'sahayak'
    model_path: Path = Path('models/fall_rf.joblib')
    model_config_path: Path = Path('config.yaml')
    sample_rate_hz: int = 50
    batch_seconds: int = 3
    window_size: int = 100
    step_size: int = 25
    fall_threshold: float = .6
    fall_votes_required: int = 2
    fall_vote_window: int = 3
    fall_cooldown_seconds: float = 5
    geo_enter_rssi: int = -66
    geo_exit_rssi: int = -73
    anchor_timeout_seconds: int = 10
    device_stale_seconds: int = 9
    device_offline_seconds: int = 15
    groq_enabled: bool = False
    groq_api_key: SecretStr = SecretStr('')
    groq_model: str = ''
    cors_origins: str = 'http://localhost:5173,http://localhost:3000'
    history_retention_days: int = 7
    log_level: str = 'INFO'
    @model_validator(mode='after')
    def check(self):
        self.model_path = ROOT/self.model_path
        self.model_config_path = ROOT/self.model_config_path
        if self.mqtt_ca_file: self.mqtt_ca_file=str(ROOT/Path(self.mqtt_ca_file))
        if (self.sample_rate_hz,self.batch_seconds,self.window_size,self.step_size)!=(50,3,100,25): raise ValueError('ML timing mismatch')
        if not (self.geo_exit_rssi < self.geo_enter_rssi and 0 < self.device_stale_seconds < self.device_offline_seconds): raise ValueError('Invalid thresholds')
        if not (0<=self.fall_threshold<=1 and 1<=self.fall_votes_required<=self.fall_vote_window and self.history_retention_days>0): raise ValueError('Invalid configuration')
        if self.demo_enabled and (self.mqtt_enabled or self.mongo_enabled or self.groq_enabled): raise ValueError("Demo mode requires cloud services disabled")
        if self.mqtt_enabled and not (self.mqtt_host and self.mqtt_user and self.mqtt_password.get_secret_value()): raise ValueError('MQTT credentials required')
        if self.mongo_enabled and not self.mongo_uri.get_secret_value(): raise ValueError('Mongo URI required')
        if self.groq_enabled and not (self.groq_model and self.groq_api_key.get_secret_value()): raise ValueError('Groq credentials required')
        return self
    @property
    def origins(self): return [x.strip() for x in self.cors_origins.split(',') if x.strip()]
@lru_cache
def get_settings(): return Settings()
settings = get_settings()
