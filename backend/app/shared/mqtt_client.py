import paho.mqtt.client as mqtt

from app.core.config import get_settings


def get_mqtt_client() -> mqtt.Client:
    """Create an MQTT client (not connected; call .connect(host, port) yourself)."""
    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)


def mqtt_address() -> tuple[str, int]:
    s = get_settings()
    return s.mqtt_host, s.mqtt_port
