"""Synthetic local demo only. Never publishes to MQTT or uses a real wearable ID."""
import asyncio, math
from datetime import datetime,timezone
from uuid import uuid4
from schemas import WearablePayload

def demo_payload(n,boot_id):
    rows=[]
    for i in range(150):
        j=n*150+i; x=j/50
        rows.append([j*20,.06*math.sin(x*4),.08*math.cos(x*3),1+.03*math.sin(x*8),2*math.sin(x),3*math.cos(x*2),.4*math.sin(x*3)])
    phase=n%12
    return WearablePayload(device_id='test-band-01',seq=n,boot_id=boot_id,timestamp=None,imu={'sample_rate_hz':50,'samples':rows},ppg={},ble={'anchor_id':None if phase==8 else 'anchor-01','rssi':None if phase==8 else -80 if 5<=phase<=7 else -62},sos=3<=phase<=4)

async def run_demo(processor):
    n=0; boot_id=uuid4().hex
    while True:
        await asyncio.to_thread(processor.process,demo_payload(n,boot_id),datetime.now(timezone.utc)); n+=1
        await asyncio.sleep(3)
