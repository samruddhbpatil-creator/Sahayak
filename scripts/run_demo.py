"""Start isolated local dashboard with clearly labeled synthetic IMU and test events."""
import os
if __name__=='__main__':
    os.environ.update(DEMO_ENABLED='true',MQTT_ENABLED='false',MONGO_ENABLED='false',GROQ_ENABLED='false')
    import uvicorn
    uvicorn.run('main:app',host='127.0.0.1',port=8000)
