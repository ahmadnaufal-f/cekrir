# Forward local CCTV snapshots to the VM

The ESP asks the local backend to capture a JPEG. The local backend connects to the CCTV over RTSP, saves the image locally, and forwards it over HTTPS to the VM backend. The VM saves the image in its CCTV photo volume; the existing authenticated capture-read API can return it.

Local and VM databases can use different IDs. Configure a mapping from each **local camera ID** to its **VM location ID** and **VM camera ID**. The VM checks that the target camera is registered under that VM location before saving the image. A capture ID is kept unchanged across the local and VM copies, so repeating an identical upload is safe; reusing the ID with different bytes returns 409.

## 1. Register the camera on both backends

Register the local CCTV with its local location using its RTSP address and ONVIF credentials. Register a corresponding CCTV record under the intended owner's location on the VM. Record the local camera ID and the VM location and camera IDs. The VM does not need direct network access to the camera to accept a forwarded JPEG.

The ESP currently calls `POST /api/v1/devices/{device_id}/cctv/{local_camera_id}/capture` on the local backend. That returns `202` with a `capture_id` when the capture has been queued; it does not mean the capture or VM upload has completed. The synchronous local location capture endpoint can also forward its captured image when a mapping is configured; its `X-Capture-Id` response header identifies the image.

## 2. Configure the local backend

In the local backend's `.env`, set these values, replacing every example UUID with the appropriate real ID:

```dotenv
CEKRIR_CCTV_FORWARD_BASE_URL=https://api.example.com
CEKRIR_CCTV_FORWARD_INGEST_KEY=<the-VM-backend-CEKRIR_INGEST_API_KEY>
CEKRIR_CCTV_FORWARD_TARGETS='{"11111111-1111-4111-8111-111111111111":{"location_id":"22222222-2222-4222-8222-222222222222","camera_id":"33333333-3333-4333-8333-333333333333"}}'
```

The object key is the **local camera ID**. The two values are the **VM location ID** and **VM camera ID**, respectively. Add another object entry for each local camera that should be forwarded. The VM URL is the HTTPS origin without `/api/v1`. Keep the ingestion key private: it is a long-lived server-to-server key, not the ESP's bearer token. It grants access to ingestion routes, so the forwarding backend must be trusted.

Restart the local backend after changing the mapping. If a camera has no mapping, its capture stays local. With a mapping, the local backend attempts the upload three times. If all attempts fail, the local JPEG remains on disk and the failure is logged; there is currently no automatic retry after those attempts or after a restart.

## 3. Deploy VM storage

Deploy the updated backend and Compose file on the VM. The Compose configuration mounts the named volume `vm_cctv_photos` at `/var/lib/cekrir/cctv-photos` in the API container. Inside that volume, a forwarded snapshot is stored at:

```text
/var/lib/cekrir/cctv-photos/esp-captures/<vm-location-id>/<vm-camera-id>/<capture-id>.jpg
```

This is persistent Docker volume storage, not the container's disposable writable layer. To find its host mount point, run `docker volume inspect <actual-volume-name>` on the VM; Compose normally prefixes the volume name with the project name. Avoid deleting the volume if you need to retain the images.

This configuration changes the API's photo directory to the volume path above. If an existing VM container has photos in its previous writable layer (the default path was `/workspace/data/cctv-photos`), copy those photos into the new volume before removing or recreating that container; Docker does not move them automatically.

The VM upload is `PUT /api/v1/locations/{vm_location_id}/cctv/{vm_camera_id}/captures/{capture_id}` with a raw `image/jpeg` body and `X-Ingest-Key`. The key must match the VM's `CEKRIR_INGEST_API_KEY`. The endpoint accepts JPEG files up to 5 MiB. It stores the file by location, camera and capture IDs; it does not currently create a per-capture database row or associate the image with a shipment.

## 4. Verify

Trigger a local capture and keep its `capture_id`. Check the local backend logs for `CCTV snapshot <capture_id> uploaded to VM`. Then, using the VM location and camera IDs and a Cekrir bearer token for the location owner, request:

```http
GET /api/v1/locations/{vm_location_id}/cctv/{vm_camera_id}/captures/{capture_id}
```

The response is the JPEG. A 404 can mean the target IDs are wrong or the image has not been uploaded yet. If forwarding fails, check local-to-VM network access, the VM ingestion key, the target mapping, and the local logs. Camera credentials are only needed by the local capture backend and must not be included in the upload URL.
