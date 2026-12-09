#pragma once
// Copy to network_camera_config.h, which is ignored by Git.
#define CEKRIR_CCTV_ID ""  // UUID of the RTSP CCTV registered at this location.
// Local backend used only for the CCTV snapshot request.
#define CEKRIR_CCTV_API_BASE_URL "http://192.168.0.138:8000/api/v1"
// If the local server has separate ESP credentials, uncomment and fill these in:
// #define CEKRIR_CCTV_DEVICE_ID "local-device-id"
// #define CEKRIR_CCTV_DEVICE_KEY "local-device-key"
// #define CEKRIR_CCTV_ALLOW_PLAIN_HTTP true
namespace network_camera_config {
constexpr char kWifiSsid[] = "CHANGE_ME";
constexpr char kWifiPassword[] = "CHANGE_ME";
// Cloud backend for the resi JPEG. Include /api/v1.
constexpr char kApiBaseUrl[] = "https://api.cekrir.bakuretsumagic.my.id/api/v1";
constexpr char kDeviceId[] = "CHANGE_ME";  // ESP UUID registered on the cloud backend.
constexpr char kDeviceKey[] = "";  // Optional for the currently public device endpoints.
constexpr char kCourier[] = "";  // Defaults to spx when empty; set another courier if needed.
constexpr bool kAllowPlainHttp = false;
constexpr char kApiRootCa[] = "";  // Root CA for the cloud HTTPS certificate.
}
