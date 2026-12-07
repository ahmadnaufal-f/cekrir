# Device onboarding, push notifications, and tracking

Run the backend migrations before using these features. On the VM, after updating the repository and `apps/backend/.env`, rebuild the existing services from `apps/backend`:

```bash
docker compose --env-file .env up --build -d --force-recreate
```

## ESP32

1. Configure the frontend's `VITE_API_BASE_URL` as `https://api.cekrir.bakuretsumagic.my.id/api/v1` before building the Android app, then log in as an admin. The response includes `location_id` and `esp_device_id`. A default location is created if needed; the ESP ID is null until a device is explicitly assigned. The Android app restores the encrypted session across launches and refreshes access tokens as needed until sign-out or refresh-token expiration.
2. Assign the device to the location using `PUT /api/v1/locations/{location_id}/esp/{device_id}`. To issue an ESP key, call `POST /api/v1/locations/{location_id}/esp/credentials` with the admin's bearer token. The response contains the device ID and its key. The key is shown only once. Issuing another key invalidates the previous one.
3. Enter the 2.4 GHz Wi-Fi name and password, API URL, courier, and the PEM root certificate for the API's HTTPS certificate in the frontend generator. The Wi-Fi details and key are used locally to generate `config.h`; keep that file private. Put it at `apps/esp32/include/config.h` on the computer building the firmware.
4. From `apps/esp32`, build and upload using PlatformIO. Replace `COM10` with the board's port:

   ```bash
   "$USERPROFILE/.platformio/penv/Scripts/platformio.exe" run -d . -e esp32_s3_cam_onboarded -t upload --upload-port COM10
   ```

   In Windows Command Prompt, use `%USERPROFILE%` instead of `$USERPROFILE`. The board profile is for the common dual-USB ESP32-S3 CAM; verify the pin map for the actual board. This command replaces its firmware.

5. After upload, the board can run from a power adapter. It connects to Wi-Fi and periodically sends JPEG frames to `POST /api/v1/devices/{device_id}/frames?courier=jne`, using `X-Device-Key`. The API validates the key and checks frames for a barcode. `onboarding_complete` changes after the first authenticated request. The generated firmware is periodic; it does not yet use the proximity sensor.

This is a configuration file for an existing PlatformIO project, not a browser-built binary. A trusted root certificate is necessary for HTTPS verification, and the ESP needs a working clock via network time. Rotation requires rebuilding and uploading the new configuration. The older shared ingestion key routes remain available for legacy devices; that key does not identify an individual device.

## CCTV

Set `CEKRIR_CCTV_ENCRYPTION_KEY` in `apps/backend/.env` to a Fernet key. Generate one once using the backend Python environment:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Store and back up the key securely. Changing or losing it makes previously saved camera credentials unreadable. Cekrir's camera form sends the ONVIF IP address as an `rtsp://` URL, with `admin` and the ONVIF password as separate fields. The API also accepts `rtmp://` and `rtmps://` URLs. Keep credentials out of the URL. The backend encrypts the URL and credentials and returns only camera metadata.

For delivery photos, configure `TUYA_API_KEY` and `TUYA_API_ENDPOINT` on the backend. The key must have access to the assigned cameras. Set `TUYA_LOCATION_DEVICES` to a JSON object keyed by Cekrir location ID. Each value lists the Tuya devices authorized for that location. A device ID can belong to one location.

```dotenv
TUYA_LOCATION_DEVICES={"00000000-0000-0000-0000-000000000001":["example-front-camera","example-side-camera"]}
```

In Tuya, open the camera's settings and copy the **Virtual ID** under **Device Information**. Enter it as **ID perangkat Tuya** when registering or editing the camera in Cekrir. In **Perangkat → Kamera**, tap **Jadikan kamera pengiriman**. The location can save multiple cameras and select one. New scans for that location use the selected camera. Changing the selection takes effect on subsequent scans.

See [Tuya's device ID instructions](https://developer.tuya.com/en/miniapp/faq/panel#how-can-i-get-the-device-id-deviceid).

The optional `TUYA_CCTV_DEVICE_ID` keeps legacy single-camera deployments working when `TUYA_LOCATION_DEVICES` is empty. Once location assignments are configured, a scan queues a photo only when its location has an authorized delivery camera selected. Run the backend migrations before using location assignments.

## Firebase notifications

1. Create a Firebase project and enable Cloud Messaging. Add the Android app using its actual application ID. Place the resulting `google-services.json` at `apps/frontend/android/app/google-services.json`; it is ignored by Git. Rebuild the Android app after running `pnpm --filter @cekrir/frontend exec cap sync android`. A real Firebase project and Android device are needed to test delivery.
2. Place the Firebase Admin service-account JSON at the repository root on the VM as `cekrir-app-firebase-adminsdk-fbsvc-5b49c57c93.json`. This file is ignored by Git, so copy it to the VM separately; do not commit it. The backend Compose file mounts it read-only and configures the API. From `apps/backend`, after building the API image, run:

   ```bash
   # Restrict the file to its owner and the API container's group.
   API_GID=$(sudo docker compose run --rm --no-deps --entrypoint id api -g)
   sudo chgrp "$API_GID" ../../cekrir-app-firebase-adminsdk-fbsvc-5b49c57c93.json
   chmod 640 ../../cekrir-app-firebase-adminsdk-fbsvc-5b49c57c93.json
   sudo docker compose up -d --force-recreate api
   ```

   The API container user must be able to traverse the host directories and read the file. If the file is missing, Compose fails instead of creating a directory in its place. The JSON must be in place before starting the API, including one-off API containers used for migrations.

3. After login, the Android app requests push permission and sends its FCM token and location ID to `POST /api/v1/notifications/fcm`. The server allows registration only for the location's admin or members. A user can register multiple devices and a device may be associated with multiple locations. Remove registrations on logout using `POST /api/v1/notifications/fcm/unregister` with the token, or `DELETE /api/v1/notifications/fcm/{device_id}`.
4. When a package arrives from a location-mapped camera or ESP, the backend attempts to send FCM to active, verified users who still belong to that location. Delivery is best effort and requires Firebase credentials; there is no retry queue. Email and frontend notifications remain separate channels. The existing in-app list and WebSocket are not yet location-scoped.

For a direct staging connectivity check, set `CEKRIR_ENVIRONMENT=staging` and `CEKRIR_FIREBASE_CREDENTIALS_FILE` on the backend, then restart it. Sign in as the device owner, register the real FCM token with **Notifications → Register FCM token**, and use its returned `device_id` as `fcmDeviceId` in **Send FCM test notification**. The request targets only a device registered to the signed-in user. HTTP 200 means Firebase accepted the message; it does not prove device receipt. Put the Android app in the background and check the notification tray. The current app ignores the `fcm.test` event in the foreground; this test does not create a package or exercise the complete package-arrival flow.

Platform admins can use **Notifications → List registered FCM devices** to list device IDs, owners and associated locations. The list does not expose FCM tokens or indicate whether a device is currently online. A test notification still requires signing in as that device's owner.

The native push bridge currently supports Android. Browser and iOS push registration require additional platform setup and implementation. The live frontend currently remembers the installation token only in memory, so after a restart it cannot reliably detach the old registration on logout until it receives that token again. A token already owned by a different user is rejected; remove the old registration before switching accounts on the same device.

## BinderByte

Set `CEKRIR_BINDERBYTE_API_KEY` in the backend `.env` and recreate the API container. Call `POST /api/v1/tracking/binderbyte` with an access token and, for example:

```json
{ "resi_number": "YOUR_TRACKING_NUMBER", "courier": "jne" }
```

For couriers requiring it, include `phone_last_five` as a five-digit string. The endpoint returns BinderByte's summary, detail and history and makes a live provider request, which can use your provider quota. It returns 503 if BinderByte is unavailable or the key is missing. It does not perform screenshot recognition.
