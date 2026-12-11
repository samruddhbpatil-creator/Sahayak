import yaml


def load_config(path="config.yaml"):
    with open(path) as f:
        return yaml.safe_load(f)


def parse_line(line):
    """'t_ms,ax,ay,az,gx,gy,gz' -> (t_ms, [6 floats]) or None if invalid/comment."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    parts = line.split(",")
    if len(parts) != 7:
        return None
    try:
        v = [float(p) for p in parts]
    except ValueError:
        return None
    return v[0], v[1:]


def serial_samples(port, baud):
    """Generator yielding (t_ms, [ax..gz]) from the ESP32 over USB."""
    import serial
    with serial.Serial(port, baud, timeout=1) as ser:
        while True:
            raw = ser.readline().decode(errors="ignore")
            s = parse_line(raw)
            if s:
                yield s


def mqtt_samples(broker, port, topic):
    """Generator yielding samples from MQTT. Each message holds several CSV lines."""
    import queue
    import paho.mqtt.client as mqtt
    q = queue.Queue()
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:  # paho-mqtt 1.x
        client = mqtt.Client()

    def on_connect(c, *args):
        c.subscribe(topic)

    def on_message(c, userdata, msg):
        for ln in msg.payload.decode(errors="ignore").splitlines():
            s = parse_line(ln)
            if s:
                q.put(s)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker, port)
    client.loop_start()
    while True:
        yield q.get()
