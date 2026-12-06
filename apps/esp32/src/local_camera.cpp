#include <Arduino.h>
#include <esp_camera.h>

#include "camera_pins.h"
#include "detection_sequence.h"
#include "proximity_policy.h"

namespace {
constexpr int kTriggerPin = 14;
constexpr int kEchoPin = 21;
constexpr int kBuzzerPin = 47;
constexpr int kRgbLedPin = 48;
constexpr uint32_t kSampleIntervalMs = 200;
constexpr uint32_t kDistanceLogIntervalMs = 1000;
constexpr uint32_t kReceiverTimeoutMs = 10000;
DetectionSequence sequence;
ProximityPolicy proximity(25.0f, 30.0f, 35.0f);
camera_fb_t* frame = nullptr;
bool cameraReady = false;
bool buzzerOn = false;
int lightState = -1;
uint32_t lastSample = 0;
uint32_t lastDistanceLog = 0;
uint32_t frameReadyAt = 0;
uint32_t lastFrameAnnouncement = 0;
bool waitingForReceiver = false;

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
  camera.frame_size = FRAMESIZE_UXGA;  // 1600 x 1200 if supported by the sensor.
  camera.jpeg_quality = 5;  // Lower is higher quality; larger images take longer over USB.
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
  waitingForReceiver = false;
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
  Serial.println("Local USB camera: 25-30 cm detection, no Wi-Fi.");
  cameraReady = startCamera();
  lightState = -1;
  setLight(0);
  Serial.println("Ready. Run the local image receiver on the PC.");
}

void loop() {
  uint32_t now = millis();
  if (sequence.active()) {
    if (sequence.finishIfDue(now)) {
      setBuzzer(false);
      setLight(0);
      if (frame) {
        while (Serial.available()) Serial.read();
        waitingForReceiver = true;
        frameReadyAt = millis();
        lastFrameAnnouncement = frameReadyAt;
        Serial.println("CEKRIR_FRAME_READY");
      }
    } else {
      setLight(sequence.green(now) ? 2 : sequence.red(now) ? 1 : 3);
      setBuzzer(sequence.beep(now));
    }
    delay(5);
    return;
  }
  if (waitingForReceiver) {
    if (Serial.available() && Serial.read() == 'r') {
      Serial.printf("CEKRIR_JPEG %u\n", static_cast<unsigned>(frame->len));
      Serial.write(frame->buf, frame->len);
      Serial.flush();
      Serial.println("\nCEKRIR_END");
      releaseFrame();
    } else if (now - frameReadyAt >= kReceiverTimeoutMs) {
      Serial.println("No PC receiver response. Run receive_local_camera.bat before detecting; picture discarded.");
      releaseFrame();
    } else if (now - lastFrameAnnouncement >= 1000) {
      lastFrameAnnouncement = now;
      Serial.println("CEKRIR_FRAME_READY");
    }
    delay(5);
    return;
  }
  if (now - lastSample >= kSampleIntervalMs) {
    lastSample = now;
    float distance = distanceCm();
    if (proximity.update(distance)) {
      Serial.printf("Object detected at %.1f cm. Capturing picture.\n", distance);
      sequence.start(millis());
      setLight(1);
      setBuzzer(true);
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
