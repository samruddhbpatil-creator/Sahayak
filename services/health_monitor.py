from dataclasses import dataclass
@dataclass
class HealthResult:
    bpm:float|None
    spo2:float|None
    ir:int|None
    red:int|None
    signal_available:bool
    data_quality:str
class HealthMonitor:
    def process(self,ppg):
        available=ppg.bpm is not None or ppg.spo2 is not None
        return HealthResult(ppg.bpm,ppg.spo2,ppg.ir,ppg.red,available,'OK' if available else 'UNAVAILABLE')
