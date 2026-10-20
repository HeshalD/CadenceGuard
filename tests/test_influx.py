"""
test_influx.py 

Reads the InfluxDB token from a .env file instead of hardcoding it.
Make sure you have a .env file in this same folder containing:

And that .env is listed in your .gitignore so it never gets committed.
"""

import os
from dotenv import load_dotenv
from influxdb_client_3 import InfluxDBClient3, Point

load_dotenv()  # reads .env in the current folder

TOKEN = os.getenv("INFLUXDB_TOKEN")
HOST = "http://localhost:8181"
DATABASE = "component_b_data"

if not TOKEN:
    raise ValueError("INFLUXDB_TOKEN not found. Check your .env file exists and is correct.")

client = InfluxDBClient3(host=HOST, token=TOKEN, database=DATABASE)

point = Point("test_measurement").tag("pump_id", "pump1").field("value", 42.0)
client.write(point)
print("Write successful!")

result = client.query("SELECT * FROM test_measurement")
print(result.to_pandas())