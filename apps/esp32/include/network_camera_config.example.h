#pragma once
// Copy to network_camera_config.h, which is ignored by Git.
#define CEKRIR_CCTV_ID ""  // UUID of the RTSP CCTV registered at this location.
namespace network_camera_config {
constexpr char kWifiSsid[] = "CHANGE_ME";
constexpr char kWifiPassword[] = "CHANGE_ME";
// Include /api/v1. HTTP is for a trusted staging LAN only.
constexpr char kApiBaseUrl[] = "http://192.168.0.138:8000/api/v1";
constexpr char kDeviceId[] = "CHANGE_ME";  // Registered ESP UUID.
constexpr char kDeviceKey[] = "";  // Required except when staging bypass is enabled.
constexpr char kCourier[] = "";  // Optional; e.g. jne.
constexpr bool kAllowPlainHttp = true;  // Local staging LAN.
constexpr char kApiRootCa[] = "";  // Root CA for HTTPS.
}
