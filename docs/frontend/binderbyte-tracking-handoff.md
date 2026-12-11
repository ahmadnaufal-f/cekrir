# Frontend handoff: BinderByte package tracking

## Goal

Connect the package detail tracker to Cekrir's backend tracking endpoint. The backend holds the BinderByte API key and calls the provider. The frontend must not call BinderByte directly or receive the key.

This is a frontend implementation handoff; the tracker has not yet been connected by this document. Confirm that the target backend has `CEKRIR_BINDERBYTE_API_KEY` configured and has been restarted or its container recreated before live testing.

## Current frontend

- `/shipments` and `/shipments/:id` route to `apps/frontend/src/features/ShipmentView.vue`. It loads a saved shipment through `services.shipments.find` and its admin refresh button calls `shipments.refresh(id)`, which uses the separate `/shipments/{id}/refresh` endpoint and returns a `Shipment`. That operation is not the BinderByte lookup described here.
- The routed view uses `ApiServices` in `apps/frontend/src/features/api/contracts.ts`, the authenticated client in `features/api/client.ts`, and its mock in `features/api/mock.ts`. The client base already includes `/api/v1`; follow its existing authorized request and error handling patterns.
- `Shipment.courier` can be null, especially for camera detections. The view's delivery card currently marks tracking as `ready` unconditionally; do not infer a successful BinderByte lookup from that value.
- `screens/DeliveryDetailScreen.vue` and `services/contracts.ts` represent a separate delivery service path. Its live `deliveries.detail` is currently unavailable in `services/live.ts`, and the screen is not registered in `router.ts`. Avoid wiring only that screen and assuming the routed shipment tracker is complete.

## Backend contract

`POST /api/v1/tracking/binderbyte` requires `Authorization: Bearer <access token>` and `shipments:read`. Send JSON:

```json
{
  "resi_number": "SPXID123456789",
  "courier": "spx"
}
```

`resi_number` is required, 3–64 ASCII letters, digits or hyphens; the backend trims it and converts it to uppercase. `courier` is optional and defaults to `spx` only when omitted; when provided it is trimmed, lowercased, and must be 2–32 lowercase letters, digits, underscores or hyphens. Optional `phone_last_five` must be a string of exactly five digits; omit it when not needed. Keeping it as a string preserves leading zeroes. Supply the saved courier when known. If it is unknown, ask the user to choose one rather than silently treating an unknown carrier as SPX.

An HTTP 200 response has this shape (values below are illustrative):

```json
{
  "summary": { "awb": "SPXID123456789", "courier": "Shopee Express", "service": "Standard", "status": "ON PROCESS" },
  "detail": { "origin": "Jakarta", "destination": "Bandung", "shipper": "Sender", "receiver": "Recipient" },
  "history": [{ "date": "2026-12-01 10:00:00", "desc": "Package received", "location": "Jakarta" }]
}
```

The backend guarantees `summary` is an object and `history` is an array; it supplies `{}` when provider detail is missing or empty. Individual fields, formats and event contents come from the provider and are not validated by the backend. Handle missing, null, empty or unexpected values defensively, including empty history; do not assume a timezone for provider date strings. The response is the unwrapped tracking data, not a `Shipment` and not a BinderByte `{status, data}` envelope.

| Result | Frontend behavior |
| --- | --- |
| 200 | Show available summary, sender/recipient, origin/destination and history; show an empty-history state when appropriate. |
| 401 | Use the existing session-expiry or token-refresh flow. |
| 403 | Show that the account lacks permission. |
| 422 | Show validation feedback for the relevant request field; FastAPI returns a `detail` array. |
| 503 | Show tracking unavailable with a manual retry. The detail may be `BinderByte is not configured` or `BinderByte tracking is unavailable`; the latter combines provider, network and invalid provider-response failures. Do not claim a tracking number is invalid based on 503. |
| Network error / timeout | Preserve package details and show a retryable tracking error. |

The lookup does not create or update a shipment, persist its result, or update the shipment's status/history. Conversely, `/shipments/{id}/refresh` is a separate provider-backed mutation and must not be assumed to use BinderByte. The lookup accepts a tracking number rather than a shipment ID: its permission check is `shipments:read`, not a shipment ownership check. Treat returned sender and recipient information as sensitive; avoid logging or persisting it unnecessarily.

## Implementation guidance

1. Add typed lookup input and a defensive response type or mapper in `types/api.ts` and the `ApiServices` contract. Add an authenticated method in `features/api/client.ts` using `/tracking/binderbyte` and the existing authorized request helper. Update `features/api/mock.ts` with representative success, empty and failure data so mock mode remains usable.
2. In the routed shipment detail, add an explicit user-initiated tracking action using the selected shipment's tracking number and courier. Collect the optional phone digits only when needed. Each successful provider lookup can consume quota or balance; do not automatically call it for every list item, poll, or trigger duplicate requests on re-renders.
3. Keep lookup data and state separate from the saved `Shipment`. Render loading, success, empty history, error and retry without hiding the saved package or its photo. Prevent duplicate submissions and discard stale responses when the selected shipment, user, or view changes. Do not overwrite saved shipment status with an unverified provider status mapping.
4. Map available provider fields to the existing tracking presentation as appropriate (`summary.service`, `summary.status`, `detail.shipper`, `detail.receiver`, `detail.origin`, `detail.destination`, and history `date`/`desc`/`location`). Preserve unknown statuses as display text and handle malformed events without crashing.
5. Keep phone digits and tracking details out of URLs, logs and persistent client storage. Use existing accessible status/error patterns and Indonesian UI copy.

## Acceptance and verification

- A signed-in user can request tracking for a saved shipment with a known courier and see the returned details and history; a shipment without a courier prompts for one.
- Optional five-digit phone input retains leading zeroes; invalid input is rejected before sending and backend 422 errors remain understandable.
- Loading, empty history, 401/403, 503, network failure and retry work without losing the saved shipment. Switching shipments during a lookup cannot show one shipment's result on another.
- Mock mode covers the new operation. Add focused client tests for bearer-authenticated request, payload and error handling, and view tests for display, retry and stale responses. Verify both the existing refresh flow and list view remain functional.
- For manual testing, use the **10 Backend BinderByte** Bruno folder in `apps/backend/cekrir`; choose a real courier and tracking number. The **Provider not configured** case is only for a test backend without a key. The deployed VM needs its own configured key; a local `.env` does not configure it.

Reference: [backend API](../../apps/backend/API.md), [tracking router](../../apps/backend/src/cekrir/routers/shipments.py), [provider implementation](../../apps/backend/src/cekrir/services/binderbyte.py), and [request validation](../../apps/backend/src/cekrir/validation/tracking.py).
