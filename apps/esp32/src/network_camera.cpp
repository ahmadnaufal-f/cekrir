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
#ifndef CEKRIR_CCTV_API_BASE_URL
#define CEKRIR_CCTV_API_BASE_URL "http://192.168.0.138:8000/api/v1"
#endif
#ifndef CEKRIR_CCTV_DEVICE_ID
#define CEKRIR_CCTV_DEVICE_ID network_camera_config::kDeviceId
#endif
#ifndef CEKRIR_CCTV_DEVICE_KEY
#define CEKRIR_CCTV_DEVICE_KEY network_camera_config::kDeviceKey
#endif
#ifndef CEKRIR_CCTV_ALLOW_PLAIN_HTTP
#define CEKRIR_CCTV_ALLOW_PLAIN_HTTP true
#endif
#ifndef CEKRIR_CCTV_API_ROOT_CA
#define CEKRIR_CCTV_API_ROOT_CA network_camera_config::kApiRootCa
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
bool wifiReported = false;
SemaphoreHandle_t serialLock = nullptr;

void lockSerial() { if (serialLock) xSemaphoreTake(serialLock, portMAX_DELAY); }
void unlockSerial() { if (serialLock) xSemaphoreGive(serialLock); }

// HTTPClient's stream API copies PSRAM-backed camera data into a small send buffer.
class JpegPayloadStream : public Stream {
 public:
  JpegPayloadStream(const uint8_t* data, size_t size) : data_(data), size_(size) {}
  int available() override { return static_cast<int>(size_ - position_); }
  int read() override { return position_ < size_ ? data_[position_++] : -1; }
  int peek() override { return position_ < size_ ? data_[position_] : -1; }
  size_t write(uint8_t) override { return 0; }
  size_t readBytes(char* buffer, size_t length) override {
    const size_t remaining = size_ - position_;
    const size_t count = length < remaining ? length : remaining;
    memcpy(buffer, data_ + position_, count);
    position_ += count;
    return count;
  }
  size_t consumed() const { return position_; }

 private:
  const uint8_t* data_;
  size_t size_;
  size_t position_ = 0;
};

// Print a bounded response without buffering the entire body in RAM.
class ResponseLog : public Stream {
 public:
  int available() override { return 0; }
  int read() override { return -1; }
  int peek() override { return -1; }
  size_t write(uint8_t byte) override {
    if (printed_ < 2048) {
      Serial.write(byte);
      ++printed_;
    } else {
      truncated_ = true;
    }
    return 1;
  }
  bool truncated() const { return truncated_; }

 private:
  size_t printed_ = 0;
  bool truncated_ = false;
};

void logHttpResult(const char* label, HTTPClient& http, int status) {
  lockSerial();
  if (status < 0) {
    Serial.printf("%s HTTP error %d: %s\n", label, status,
                  HTTPClient::errorToString(status).c_str());
    unlockSerial();
    return;
  }
  Serial.printf("%s HTTP %d\n", label, status);
  if (status == 204 || http.getSize() == 0) {
    unlockSerial();
    return;
  }
  Serial.print("Response: ");
  ResponseLog output;
  const int result = http.writeToStream(&output);
  Serial.println();
  if (output.truncated()) Serial.println("Response truncated after 2048 bytes.");
  if (result < 0)
    Serial.printf("Response read error %d: %s\n", result, HTTPClient::errorToString(result).c_str());
  unlockSerial();
}

void sendPayloadToListener(camera_fb_t* image) {
  if (!image) return;
  lockSerial();
  while (Serial.available()) Serial.read();
  Serial.println("CEKRIR_PAYLOAD_READY");
  const uint32_t started = millis();
  bool requested = false;
  while (millis() - started < 1500) {
    if (Serial.available() && Serial.read() == 'p') {
      requested = true;
      break;
    }
    delay(5);
  }
  if (requested) {
    Serial.printf("CEKRIR_PAYLOAD_JPEG %u\n", static_cast<unsigned>(image->len));
    Serial.write(image->buf, image->len);
    Serial.flush();
    Serial.println("\nCEKRIR_PAYLOAD_END");
  } else {
    Serial.println("PC log listener not connected; payload.jpg was not saved.");
  }
  unlockSerial();
}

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
  String base = CEKRIR_CCTV_API_BASE_URL;
  bool tls = base.startsWith("https://");
  if (WiFi.status() != WL_CONNECTED || (!tls && (!base.startsWith("http://") ||
      !CEKRIR_CCTV_ALLOW_PLAIN_HTTP)) ||
      (tls && (!strlen(CEKRIR_CCTV_API_ROOT_CA) || time(nullptr) < 1700000000))) {
    lockSerial();
    Serial.println("CCTV snapshot request skipped: check Wi-Fi and API settings.");
    unlockSerial();
    return;
  }
  while (base.endsWith("/")) base.remove(base.length() - 1);
  String url = base + "/devices/" + scan_policy::urlEncode(CEKRIR_CCTV_DEVICE_ID).c_str() +
               "/cctv/" + scan_policy::urlEncode(CEKRIR_CCTV_ID).c_str() + "/capture";
  lockSerial();
  Serial.printf("CCTV request: POST %s\nBody: empty\nX-Device-Key: %s\n", url.c_str(),
                strlen(CEKRIR_CCTV_DEVICE_KEY) ? "configured (hidden)" : "not set");
  unlockSerial();
  WiFiClient plain;
  WiFiClientSecure secure;
  HTTPClient http;
  if (tls) secure.setCACert(CEKRIR_CCTV_API_ROOT_CA);
  if (tls ? http.begin(secure, url) : http.begin(plain, url)) {
    http.setConnectTimeout(5000);
    http.setTimeout(10000);
    http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
    if (strlen(CEKRIR_CCTV_DEVICE_KEY))
      http.addHeader("X-Device-Key", CEKRIR_CCTV_DEVICE_KEY);
    int status = http.POST("");
    logHttpResult("CCTV snapshot request", http, status);
    http.end();
  } else {
    lockSerial();
    Serial.println("Could not start CCTV snapshot request.");
    unlockSerial();
  }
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
  const char* courier = strlen(network_camera_config::kCourier) ? network_camera_config::kCourier : "spx";
  url += String("?courier=") + scan_policy::urlEncode(courier).c_str();
  Serial.printf("Image request: POST %s\nContent-Type: image/jpeg\nJPEG payload: %u bytes\nX-Device-Key: %s\n",
                url.c_str(), static_cast<unsigned>(frame->len),
                strlen(network_camera_config::kDeviceKey) ? "configured (hidden)" : "not set");
  WiFiClient plain;
  WiFiClientSecure secure;
  HTTPClient http;
  secure.setCACert(network_camera_config::kApiRootCa);
  bool started = tls ? http.begin(secure, url) : http.begin(plain, url);
  if (started) {
    // The ESP32 TLS client also uses the connection timeout as its write
    // progress timeout; allow slow links more than five seconds to recover.
    http.setConnectTimeout(30000);
    http.setTimeout(30000);
    http.setReuse(false);
    http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
    http.addHeader("Content-Type", "image/jpeg");
    if (strlen(network_camera_config::kDeviceKey))
      http.addHeader("X-Device-Key", network_camera_config::kDeviceKey);
    JpegPayloadStream payload(frame->buf, frame->len);
    const uint32_t requestStarted = millis();
    int status = http.sendRequest("POST", &payload, frame->len);
    Serial.printf("Frame request duration: %lu ms.\n", static_cast<unsigned long>(millis() - requestStarted));
    logHttpResult("Frame upload", http, status);
    if (status < 0) {
      Serial.printf("JPEG bytes read by HTTP client: %u of %u (not confirmed received).\n"
                    "Wi-Fi status: %d; signal: %d dBm; free heap: %u bytes.\n",
                    static_cast<unsigned>(payload.consumed()), static_cast<unsigned>(frame->len),
                    static_cast<int>(WiFi.status()), WiFi.RSSI(),
                    static_cast<unsigned>(ESP.getFreeHeap()));
    }
    if (status < 0 && tls) {
      char error[160] = {};
      const int tlsError = secure.lastError(error, sizeof(error));
      // This library stores the socket descriptor on successful connection and
      // does not update lastError after a write failure; only negative values
      // represent connection/handshake errors.
      if (tlsError < 0) Serial.printf("TLS connection error %d: %s\n", tlsError, error);
    }
    http.end();
  } else Serial.println("Could not start HTTP request.");
  releaseFrame();
}
}  // namespace

void setup() {
  Serial.begin(115200);
  serialLock = xSemaphoreCreateMutex();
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
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(network_camera_config::kWifiSsid, network_camera_config::kWifiPassword);
  if (String(network_camera_config::kApiBaseUrl).startsWith("https://") ||
      String(CEKRIR_CCTV_API_BASE_URL).startsWith("https://"))
    configTime(0, 0, "pool.ntp.org", "time.cloudflare.com");
  Serial.println("Ready. Connecting to Wi-Fi.");
}

void loop() {
  uint32_t now = millis();
  if (WiFi.status() == WL_CONNECTED && !wifiReported) {
    wifiReported = true;
    Serial.printf("Wi-Fi connected: SSID=%s IP=%s gateway=%s signal=%d dBm\n",
                  WiFi.SSID().c_str(), WiFi.localIP().toString().c_str(),
                  WiFi.gatewayIP().toString().c_str(), WiFi.RSSI());
  } else if (WiFi.status() != WL_CONNECTED && wifiReported) {
    wifiReported = false;
    Serial.println("Wi-Fi disconnected.");
  }
  if (sequence.active()) {
    if (sequence.finishIfDue(now)) {
      setBuzzer(false);
      setLight(0);
      sendPayloadToListener(frame);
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
