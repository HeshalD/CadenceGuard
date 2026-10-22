#pragma once
#include <WiFi.h>
#include <PubSubClient.h>
#include "mqtt_config.h"

// WiFi + MQTT connection manager (auth, Last Will, persistent session).
//
// THREAD RULE: PubSubClient is not thread-safe. Every call on this object
// (begin, loop, publish, connected) must come from ONE task: the MQTT task.
// Other tasks hand finished messages over through a FreeRTOS queue.
class MqttTransport {
public:
    void begin(const char* ssid, const char* password,
               const char* brokerIp, uint16_t brokerPort,
               const char* clientId,
               const char* mqttUser, const char* mqttPass,
               const char* statusTopic) {
        _ssid = ssid;
        _password = password;
        _brokerIp = brokerIp;
        _brokerPort = brokerPort;
        _clientId = clientId;
        _mqttUser = mqttUser;
        _mqttPass = mqttPass;
        _statusTopic = statusTopic;

        _mqtt.setClient(_wifiClient);
        _mqtt.setServer(_brokerIp, _brokerPort);
        _bufferOk = _mqtt.setBufferSize(MQTT_BUFFER_SIZE);
        if (!_bufferOk) Serial.println("[MQTT] FATAL: setBufferSize failed (out of heap)");
        _mqtt.setSocketTimeout(5);   // a dead broker must not stall the task for 15 s

        connectWifi();
    }

    // Call often (about every 100 ms) from the MQTT task.
    void loop() {
        if (WiFi.status() != WL_CONNECTED) { connectWifi(); return; }
        if (!_mqtt.connected()) { connectMqtt(); return; }
        _mqtt.loop();
    }

    bool connected() {
        return WiFi.status() == WL_CONNECTED && _mqtt.connected();
    }

    // QoS 0, not retained: PubSubClient::publish cannot send QoS 1.
    // False if disconnected, or the packet does not fit the buffer.
    bool publish(const char* topic, const char* payload, size_t len) {
        if (!_bufferOk || !connected()) return false;
        return _mqtt.publish(topic, (const uint8_t*)payload, len, false);
    }

private:
    const char* _ssid; const char* _password;
    const char* _brokerIp; uint16_t _brokerPort;
    const char* _clientId; const char* _mqttUser; const char* _mqttPass;
    const char* _statusTopic;
    WiFiClient _wifiClient;
    PubSubClient _mqtt;
    bool _bufferOk = false;
    unsigned long _lastWifiAttempt = 0, _lastMqttAttempt = 0;
    bool _wifiBegun = false;

    void connectWifi() {
        if (WiFi.status() == WL_CONNECTED) return;
        if (_lastWifiAttempt != 0 && millis() - _lastWifiAttempt < MQTT_RECONNECT_MIN_MS) return;
        _lastWifiAttempt = millis();
        Serial.printf("[WiFi] connecting to %s...\n", _ssid);
        if (!_wifiBegun) {
            WiFi.mode(WIFI_STA);
            WiFi.setAutoReconnect(true);
            WiFi.begin(_ssid, _password);
            _wifiBegun = true;
        } else {
            WiFi.reconnect();
        }
    }

    void connectMqtt() {
        if (WiFi.status() != WL_CONNECTED) return;
        if (_lastMqttAttempt != 0 && millis() - _lastMqttAttempt < MQTT_RECONNECT_MIN_MS) return;
        _lastMqttAttempt = millis();
        Serial.printf("[MQTT] connecting to %s:%d as %s...\n",
                      _brokerIp, _brokerPort, _mqttUser);

        const char* willMsg = "{\"v\":1,\"status\":\"offline\"}";
        bool ok = _mqtt.connect(_clientId, _mqttUser, _mqttPass,
                                _statusTopic, 1, true, willMsg,
                                false /* persistent session */);
        if (ok) {
            Serial.println("[MQTT] connected");
            _mqtt.publish(_statusTopic, "{\"v\":1,\"status\":\"online\"}", true);
        } else {
            Serial.printf("[MQTT] connect failed, state=%d\n", _mqtt.state());
        }
    }
};
