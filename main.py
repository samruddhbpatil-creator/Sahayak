import asyncio,logging
from pathlib import Path
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager,suppress
from fastapi import FastAPI,HTTPException,Query,Request
from fastapi.middleware.cors import CORSMiddleware
from settings import settings
from schemas import LatestState,AlertRecord,ChatRequest,ChatResponse,HealthResponse
from database import Database
from state_manager import StateManager
from mqtt_client import MQTTSubscriber
from processor import DataProcessor
from services.fall_detector import FallDetector
from services.geofence import GeofenceMonitor
from services.health_monitor import HealthMonitor
from services.alert_manager import AlertManager
from services.ai_chat import AIChatService
logging.basicConfig(level=settings.log_level)
@asynccontextmanager
async def lifespan(app):
    db=Database(settings); states=StateManager(); fall=FallDetector(settings); alerts=AlertManager(db)
    try: await asyncio.to_thread(db.connect)
    except Exception: logging.error('MongoDB startup failed; service degraded')
    processor=DataProcessor(settings,db,states,fall,GeofenceMonitor(settings),HealthMonitor(),alerts)
    mqtt=MQTTSubscriber(settings,processor.process,processor.mark_discontinuity)
    app.state.db=db; app.state.states=states; app.state.fall=fall; app.state.alerts=alerts; app.state.processor=processor; app.state.mqtt=mqtt; app.state.chat=AIChatService(settings,db,states)
    mqtt.start()
    async def tick():
        while True:
            try: await asyncio.to_thread(processor.check_timeouts)
            except Exception: logging.exception('Timeout checker failed')
            await asyncio.sleep(1)
    task=asyncio.create_task(tick())
    demo_task=None
    if settings.demo_enabled:
        from scripts.demo_data import run_demo
        demo_task=asyncio.create_task(run_demo(processor))
    try: yield
    finally:
        if demo_task:
            demo_task.cancel()
            with suppress(asyncio.CancelledError): await demo_task
        task.cancel()
        with suppress(asyncio.CancelledError): await task
        await asyncio.to_thread(mqtt.stop); db.close()
app=FastAPI(title=settings.app_name,lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=settings.origins,allow_methods=['GET','POST'],allow_headers=['Content-Type','Authorization'])
@app.middleware('http')
async def no_cache(request,call_next):
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    return response
@app.get('/api/latest',response_model=LatestState)
@app.get('/api/vitals/latest',response_model=LatestState,include_in_schema=False)
def latest(request:Request,device_id:str=settings.device_id): return request.app.state.states.get(device_id)
@app.get('/api/history')
@app.get('/api/vitals/history',include_in_schema=False)
def history(request:Request,device_id:str=settings.device_id,limit:int=Query(100,ge=1,le=1000)):
    try: return request.app.state.db.get_history(device_id,limit)
    except Exception: raise HTTPException(503,'Database unavailable')
@app.get('/api/alerts',response_model=list[AlertRecord])
def alerts(request:Request,device_id:str=settings.device_id,limit:int=Query(100,ge=1,le=1000)): return request.app.state.alerts.get_alerts(device_id,limit)
@app.post('/api/alerts/{id}/acknowledge',response_model=AlertRecord)
def acknowledge(id:str,request:Request):
    try: a=request.app.state.alerts.acknowledge(id)
    except Exception: raise HTTPException(503,'Alert storage unavailable')
    if a is None: raise HTTPException(404,'Alert not found')
    return a
@app.post('/api/chat',response_model=ChatResponse)
def chat(body:ChatRequest,request:Request):
    try: return request.app.state.chat.reply(body)
    except Exception: raise HTTPException(503,'Chat context unavailable')
@app.get('/api/health',response_model=HealthResponse)
def health(request:Request):
    s=request.app.state; m=s.mqtt.connected; d=s.db.ping(); degraded=(settings.mqtt_enabled and not m) or (settings.mongo_enabled and not d) or bool(s.alerts.pending)
    return HealthResponse(demo_enabled=settings.demo_enabled,mqtt_enabled=settings.mqtt_enabled,mongo_enabled=settings.mongo_enabled,status='degraded' if degraded else 'ok',mqtt_connected=m,database_connected=d,model_loaded=s.fall.model_loaded,ai_enabled=settings.groq_enabled)

@app.get('/',include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).resolve().parent/'frontend'/'index.html',media_type='text/html',headers={'Cache-Control':'no-store'})
@app.get('/api/sensors')
def sensors(request:Request,device_id:str=settings.device_id):
    return request.app.state.processor.telemetry.get(device_id,settings.device_stale_seconds)
