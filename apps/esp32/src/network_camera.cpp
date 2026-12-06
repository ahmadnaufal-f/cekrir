#include <Arduino.h>
#include <esp_camera.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <time.h>

#include "camera_pins.h"
#include "detection_sequence.h"
#include "proximity_policy.h"
#include "scan_policy.h"

#if __has_include("network_camera_config.h")
#include "network_camera_config.h"
#else
#include "network_camera_config.example.h"
#endif
#ifndef CEKRIR_CCTV_ID
#define CEKRIR_CCTV_ID ""
#endif

namespace {
constexpr int kTriggerPin = 14;
constexpr int kEchoPin = 21;
constexpr int kBuzzerPin = 47;
constexpr int kRgbLedPin = 48;
constexpr uint32_t kSampleIntervalMs = 200;
constexpr uint32_t kDistanceLogIntervalMs = 1000;
DetectionSequence sequence;
ProximityPolicy proximity(25.0f, 30.0f, 35.0f);
camera_fb_t* frame = nullptr;
bool cameraReady = false;
bool buzzerOn = false;
int lightState = -1;
uint32_t lastSample = 0;
uint32_t lastDistanceLog = 0;
uint32_t lastWifiAttempt = 0;

void setLight(int state) {
  if (lightState == state) return;
  lightState = state;
  // WS2812 LEDs need a reset/latch gap between consecutive color updates.
  delayMicroseconds(300);
  rgbLedWrite(kRgbLedPin, state == 1 ? 32 : 0, state == 2 ? 32 : 0,
              state == 0 ? 32 : 0);
}

void setBuzzer(bool on) {
  if (on == buzzerOn) return;
  buzzerOn = on;
  digitalWrite(kBuzzerPin, on ? HIGH : LOW);
}

float distanceCm() {
  digitalWrite(kTriggerPin, LOW);
  delayMicroseconds(2);
  digitalWrite(kTriggerPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(kTriggerPin, LOW);
  unsigned long pulse = pulseIn(kEchoPin, HIGH, 30000);
  return pulse ? pulse * 0.0343f / 2.0f : 0;
}

bool startCamera() {
  if (!psramFound()) {
    Serial.println("ERROR: PSRAM not detected.");
    return false;
  }
  camera_config_t camera = {};
  camera.ledc_channel = LEDC_CHANNEL_0;
  camera.ledc_timer = LEDC_TIMER_0;
  camera.pin_d0 = camera_pins::kD0;
  camera.pin_d1 = camera_pins::kD1;
  camera.pin_d2 = camera_pins::kD2;
  camera.pin_d3 = camera_pins::kD3;
  camera.pin_d4 = camera_pins::kD4;
  camera.pin_d5 = camera_pins::kD5;
  camera.pin_d6 = camera_pins::kD6;
  camera.pin_d7 = camera_pins::kD7;
  camera.pin_xclk = camera_pins::kXclk;
  camera.pin_pclk = camera_pins::kPclk;
  camera.pin_vsync = camera_pins::kVsync;
  camera.pin_href = camera_pins::kHref;
  camera.pin_sccb_sda = camera_pins::kSda;
  camera.pin_sccb_scl = camera_pins::kScl;
  camera.pin_pwdn = camera_pins::kPwdn;
  camera.pin_reset = camera_pins::kReset;
  camera.xclk_freq_hz = 20000000;
  camera.pixel_format = PIXFORMAT_JPEG;
  camera.frame_size = FRAMESIZE_UXGA;
  camera.jpeg_quality = 5;
  camera.fb_count = 1;
  camera.fb_location = CAMERA_FB_IN_PSRAM;
  camera.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  esp_err_t result = esp_camera_init(&camera);
  if (result != ESP_OK) {
    Serial.printf("ERROR: Camera initialization failed (0x%x).\n", static_cast<unsigned>(result));
    return false;
  }
  sensor_t* sensor = esp_camera_sensor_get();
  if (sensor && sensor->set_hmirror) sensor->set_hmirror(sensor, 1);
  return true;
}

void releaseFrame() {
  if (frame) esp_camera_fb_return(frame);
  frame = nullptr;
}

void sendCctvRequest() {
  String base = network_camera_config::kApiBaseUrl;
  bool tls = base.startsWith("https://");
  if (WiFi.status() != WL_CONNECTED || (!tls && (!base.startsWith("http://") ||
      !network_camera_config::kAllowPlainHttp)) ||
      (tls && (!strlen(network_camera_config::kApiRootCa) || time(nullptr) < 1700000000))) {
    Serial.println("CCTV snapshot request skipped: check Wi-Fi and API settings.");
    return;
  }
  while (base.endsWith("/")) base.remove(base.length() - 1);
  String url = base + "/devices/" + scan_policy::urlEncode(network_camera_config::kDeviceId).c_str() +
               "/cctv/" + scan_policy::urlEncode(CEKRIR_CCTV_ID).c_str() + "/capture";
  WiFiClient plain;
  WiFiClientSecure secure;
  HTTPClient http;
  if (tls) secure.setCACert(network_camera_config::kApiRootCa);
  if (tls ? http.begin(secure, url) : http.begin(plain, url)) {
    http.setConnectTimeout(5000);
    http.setTimeout(10000);
    http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
    if (strlen(network_camera_config::kDeviceKey))
      http.addHeader("X-Device-Key", network_camera_config::kDeviceKey);
    int status = http.POST("");
    Serial.printf("CCTV snapshot request HTTP %d\n", status);
    if (status == 202 && http.getSize() >= 0 && http.getSize() <= 2048)
      Serial.println(http.getString());
    http.end();
  } else Serial.println("Could not start CCTV snapshot request.");
}

void requestCctvCapture(void*) {
  sendCctvRequest();
  vTaskDelete(nullptr);
}

void uploadFrame() {
  if (!frame) return;
  if (frame->len > 512 * 1024) {
    Serial.println("JPEG exceeds backend limit of 512 KiB; adjust resolution or quality.");
    releaseFrame();
    return;
  }
  String base = network_camera_config::kApiBaseUrl;
  bool tls = base.startsWith("https://");
  if (WiFi.status() != WL_CONNECTED || (!tls && (!base.startsWith("http://") ||
      !network_camera_config::kAllowPlainHttp)) ||
      (tls && (!strlen(network_camera_config::kApiRootCa) || time(nullptr) < 1700000000)) ||
      String(network_camera_config::kDeviceId) == "CHANGE_ME" ||
      !strlen(network_camera_config::kDeviceId)) {
    Serial.println("Cannot upload: check Wi-Fi, device ID, API URL and TLS settings.");
    releaseFrame();
    return;
  }
  while (base.endsWith("/")) base.remove(base.length() - 1);
  String url = base + "/devices/" + scan_policy::urlEncode(network_camera_config::kDeviceId).c_str() + "/frames";
  if (strlen(network_camera_config::kCourier))
    url += String("?courier=") + scan_policy::urlEncode(network_camera_config::kCourier).c_str();
  WiFiClient plain;
  WiFiClientSecure secure;
  HTTPClient http;
  secure.setCACert(network_camera_config::kApiRootCa);
  bool started = tls ? http.begin(secure, url) : http.begin(plain, url);
  if (started) {
    http.setConnectTimeout(5000);
    http.setTimeout(15000);
    http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
    http.addHeader("Content-Type", "image/jpeg");
    if (strlen(network_camera_config::kDeviceKey))
      http.addHeader("X-Device-Key", network_camera_config::kDeviceKey);
    int status = http.POST(frame->buf, frame->len);
    Serial.printf("Frame upload HTTP %d\n", status);
    if (status == 200 && http.getSize() >= 0 && http.getSize() <= 2048)
      Serial.println(http.getString());
    http.end();
  } else Serial.println("Could not start HTTP request.");
  releaseFrame();
}
}  // namespace

void setup() {
  Serial.begin(115200);
  pinMode(kTriggerPin, OUTPUT);
  digitalWrite(kTriggerPin, LOW);
  pinMode(kEchoPin, INPUT);
  pinMode(kBuzzerPin, OUTPUT);
  digitalWrite(kBuzzerPin, LOW);
  setLight(0);
  delay(1500);
  Serial.println("Network camera: 25-30 cm detection.");
  cameraReady = startCamera();
  lightState = -1;
  setLight(0);
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(network_camera_config::kWifiSsid, network_camera_config::kWifiPassword);
  if (String(network_camera_config::kApiBaseUrl).startsWith("https://"))
    configTime(0, 0, "pool.ntp.org", "time.cloudflare.com");
  Serial.println("Ready. Connecting to Wi-Fi.");
}

void loop() {
  uint32_t now = millis();
  if (sequence.active()) {
    if (sequence.finishIfDue(now)) {
      setBuzzer(false);
      setLight(0);
      uploadFrame();
    } else {
      setLight(sequence.green(now) ? 2 : sequence.red(now) ? 1 : 3);
      setBuzzer(sequence.beep(now));
    }
    delay(5);
    return;
  }
  if (WiFi.status() != WL_CONNECTED && now - lastWifiAttempt >= 15000) {
    lastWifiAttempt = now;
    WiFi.reconnect();
    Serial.println("Reconnecting to Wi-Fi.");
  }
  if (now - lastSample >= kSampleIntervalMs) {
    lastSample = now;
    float distance = distanceCm();
    if (proximity.update(distance)) {
      Serial.printf("Object detected at %.1f cm. Capturing picture.\n", distance);
      sequence.start(millis());
      setLight(1);
      setBuzzer(true);
      if (strlen(CEKRIR_CCTV_ID) &&
          xTaskCreate(requestCctvCapture, "cctv-snapshot", 8192, nullptr, 1, nullptr) != pdPASS)
        Serial.println("Could not start CCTV snapshot request task.");
      // Discard the queued frame so the picture is taken after detection.
      if (cameraReady) {
        camera_fb_t* previous = esp_camera_fb_get();
        if (previous) esp_camera_fb_return(previous);
        frame = esp_camera_fb_get();
      }
      if (frame && (frame->format != PIXFORMAT_JPEG || !frame->buf || !frame->len)) releaseFrame();
      if (!frame) Serial.println("ERROR: Camera capture failed or unavailable.");
      else Serial.printf("Captured %u x %u JPEG (%u bytes).\n", static_cast<unsigned>(frame->width),
                         static_cast<unsigned>(frame->height), static_cast<unsigned>(frame->len));
    } else if (now - lastDistanceLog >= kDistanceLogIntervalMs) {
      lastDistanceLog = now;
      if (distance > 0) Serial.printf("Distance: %.1f cm\n", distance);
      else Serial.println("Distance: no echo");
    }
  }
  delay(5);
}
