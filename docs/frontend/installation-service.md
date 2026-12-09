# Installation checkout backend handoff

This handoff defines the backend work needed to connect the optional live frontend checkout for physical ESP32 and CCTV installation. The frontend integration is gated by `VITE_INSTALLATION_CHECKOUT_ENABLED=true`; keep it off in every live build until the provider, server-side payment state machine, fulfillment path, and deployed migrations are ready. The UI-only mock may show a clearly labelled demo price, but it must never submit a live order or imply that a payment was taken.

The existing payment implementation is only a payment draft. Its request accepts a client-provided reference and amount, the database only permits `status='draft'`, and there is no provider charge, callback, payment confirmation, or fulfillment. Do not reuse that endpoint or treat those records as orders, paid balances, or entitlement evidence.

## Existing authorization and eligibility context

The active application uses locations rather than a household domain. Current roles are `admin` and `member`. An admin owns locations; members are associated through `LocationMember`. Existing location management routes require the admin's `locations:manage` permission and verify ownership in the service layer. The login response's `location_id` is the oldest accessible location, which may not be the desired order target when an admin owns multiple locations. Use the explicit `location_id` in each route and resolve it server-side.

Only an authenticated, active, email-verified admin who currently owns the specified location may quote or order installation. A member, even one assigned to that location, must receive 403. Check the current database role and location ownership on every request; do not trust a role claim, location ID, or route guard from the client. A missing location or one not owned by that admin should not disclose its existence (404 is consistent with the current location service).

The current `GET /locations` metadata has `onboarding_complete`, computed from an ESP's `last_seen_at`, not merely from the ESP row. Admin login can create a default location, but an ESP must be explicitly assigned; an ESP record alone is not proof of a completed physical install. The frontend uses the location's setup state and existing CCTV metadata to suppress inappropriate offers; the backend must independently enforce eligibility. A location with any CCTV record suppresses the installation offer under the current frontend rule. Define and enforce the authoritative eligibility rule in the service, including already installed/fulfilled equipment and concurrent open work. Do not infer a new physical service entitlement solely from the existing ESP identifier.

## Proposed API contract

All routes use the existing `/api/v1` API base and bearer authentication. Responses are JSON. The following is the frontend integration contract; publish it in `apps/backend/API.md` and generated OpenAPI only when implemented.

### Create an installation quote

`POST /api/v1/locations/{location_id}/installation/quotes`

Request:

```json
{
  "address": {
    "recipient_name": "Example Recipient",
    "phone": "+628123456789",
    "street_address": "Example street 10",
    "city": "Bandung",
    "province": "West Java",
    "postal_code": "40123"
  }
}
```

All address properties are required. `recipient_name`, `city`, and `province` are 1–100 characters; `street_address` is 1–300 characters. `phone` accepts common formatting but must contain 8–15 digits after trimming/normalization. `postal_code` is exactly five digits. Trim and normalize consistently before quote persistence; reject invalid input with 422.

Response (201):

```json
{
  "id": "quote-uuid",
  "amount": 250000,
  "currency": "IDR",
  "expires_at": "2026-12-01T12:00:00Z"
}
```

`amount` is a positive integer count of whole rupiah. The server computes it from its own active catalog, serviceability rules, and location eligibility. Never accept a client price, delivery fee, discount, quote expiry, or serviceability assertion. Persist a quote snapshot with the normalized address and the pricing/catalog version used, an expiration, and a one-time/controlled consumption state. The quote must be bound to the location and admin who requested it. Do not use a quote after its expiration or after its address, location, eligibility, or pricing snapshot is no longer valid; return a conflict/expired response and require a fresh quote.

### Read the location's current installation order

`GET /api/v1/locations/{location_id}/installation/orders/current`

Return JSON `null` when the location has no unresolved order and no paid order awaiting fulfillment. Otherwise return the current order DTO below. This endpoint is the recovery path after a browser reload, uncertain network result, or lost redirect. It must be location-scoped and owner-authorized like all the routes here.

### Create or recover an order

`POST /api/v1/locations/{location_id}/installation/orders`

Require a unique client-generated `Idempotency-Key` header, using the existing visible-ASCII, 1–128 character convention. Request:

```json
{ "quote_id": "quote-uuid" }
```

Response: the order DTO below; return 201 for a new order and 200 for an identical replay/recovery. Idempotency must be durable across workers and restarts, scoped to the authenticated principal and relevant location, and protected by database uniqueness/transactional locking. An identical retry with the same quote returns the same order and must not create a second provider charge. Reuse of a key with a different quote returns 409.

Enforce at most one unresolved checkout or paid-but-not-fulfilled order per location, even when callers use different idempotency keys. If a compatible active order already exists, return it as current. If another non-expired checkout conflicts with a new quote, return 409 and preserve the active order; do not silently cancel or charge again. Expire or reconcile abandoned provider sessions according to the provider's actual status before allowing a replacement. Define the exact status/state transitions in the database and service so concurrent quote submissions cannot race into duplicate checkouts.

### Read one order

`GET /api/v1/locations/{location_id}/installation/orders/{order_id}`

Returns the same order DTO and applies the same current-owner check. Return 404 when the order does not belong to this location or is not visible to the caller.

Order DTO:

```json
{
  "id": "order-uuid",
  "amount": 250000,
  "currency": "IDR",
  "status": "pending",
  "checkout_url": "https://provider.example/checkout/session"
}
```

`status` is one of `pending`, `paid`, `failed`, or `expired`. `checkout_url` is a provider-issued HTTPS URL only while checkout is pending; after terminal state it is null. Do not expose provider secrets, signing material, raw customer data, or internal provider payloads in this DTO. An expired quote/order or other conflict should use a stable error response and the frontend's existing generic HTTP error handling; document the chosen status and safe detail before release.

## Pricing, address privacy, and quote/order persistence

The server is authoritative for service area, installation product, price, fees, promotions, tax treatment if applicable, and quote validity. Confirm the actual serviceable postal codes/regions and merchant product before enabling any offer. If price or serviceability cannot be determined, fail closed and return an actionable unavailable/validation response instead of issuing a quote. Snapshot the quoted amount, currency, product/installation type, address, pricing version, and expiry into durable records. An order must retain the quote's amount even if the catalog changes later; a stale quote needs a new quote rather than a client-side adjustment.

The recipient name, phone, and street address are personal data. Restrict reads to the authorized location owner and the backend fulfillment role/service. Encrypt sensitive address fields at rest using managed keys, avoid putting raw address/phone in logs, traces, metrics, provider metadata, URLs, or idempotency keys, and apply a documented retention/deletion policy after fulfillment or abandonment. Send the minimum fields required to the selected installation/fulfillment partner over TLS. Store a sanitized audit trail and record which staff/system actor accessed or changed fulfillment information. Define lawful processing notice/consent and retention with the product owner before collecting real addresses.

## Provider checkout and payment verification

No provider is selected or configured today. Before implementing the adapter, select a supported Indonesian merchant/payment provider and verify merchant eligibility, supported methods, fees, settlement, refunds, API behavior, webhook authentication, and sandbox behavior. Keep provider credentials on the backend only. Create a provider adapter with a durable unique merchant order/reference and the provider's idempotency mechanism. Persist the local order before or transactionally around provider creation, then recover ambiguous timeouts by querying/reconciling that same provider reference; never issue a second charge blindly because a response was lost.

The browser redirect and `checkout_url` are not proof of payment. Implement the provider's callback using its documented signature/authentication over the exact required payload bytes, plus timestamp/replay checks as supported. Confirm merchant account, local order/reference, provider transaction ID, amount, and currency against the saved order. Insert provider event IDs under a unique constraint and transition the order transactionally. Handle duplicate and out-of-order callbacks idempotently. The frontend's GET/poll/manual refresh can only display the backend's verified canonical status; it cannot mark an order paid.

Define the canonical payment state transitions and reconciliation process before accepting money. `pending` can move to `paid`, `failed`, or `expired` only on verified provider evidence or an authoritative reconciliation result. A failed or expired result cannot later grant fulfillment; if the provider supports late settlement, explicitly reconcile and handle refunds/manual review. Retain append-only callback/reconciliation event records and enough provider reference data to audit outcomes. Run scheduled reconciliation for pending/ambiguous orders and make operational alerts visible for mismatched amount, currency, merchant account, duplicate settlement, callback failures, or provider outage.

## Fulfillment and retries

Payment and physical installation are separate facts. A verified `paid` status must create a durable fulfillment job/outbox event exactly once, in the same transaction as the status transition (or through an equivalent recoverable transactional design). The job must carry the order ID, installation type, and protected address reference, and have deduplication/attempt tracking. Provider callback retries must not duplicate dispatch, appointment booking, device provisioning, or installation completion.

Define fulfillment statuses and operators/partner ownership separately from payment status. A paid order awaiting scheduling or installation remains the location's active order and blocks a duplicate checkout. Record appointment/scheduling, assigned installer, completion evidence, cancellations, and any refund flow. Retry transient partner/network failures with bounded backoff and idempotent partner request IDs; route permanent failures to an operator queue. Do not mark the ESP onboarding complete just because payment succeeded: current `onboarding_complete` means the ESP has made an authenticated frame request. Do not treat a CCTV database row or paid checkout as proof that a physical camera is installed or operational.

For order creation timeouts, the frontend should query `orders/current` and reuse the idempotency key for the exact original quote. For a pending order, redirect to the HTTPS checkout URL when present. On return, refresh the order from the API and allow manual refresh/revisit; the backend callback/reconciler remains authoritative. If the order is paid, failed, or expired, show that canonical state and do not create a fresh order automatically. A replacement checkout requires fresh eligibility and quote evaluation under backend control.

## Errors and security checks

Use existing API conventions: 401 for absent/invalid authentication; 403 for an authenticated member lacking the required admin permission; 404 for missing/non-owned location or inaccessible order; 409 for idempotency conflict, stale/consumed quote, or another active-order conflict; 422 for invalid address; and 503/502 for a provider/service outage as appropriate. Keep error details safe and stable, and never include address or provider secrets. The frontend currently maps generic HTTP errors, so no frontend code should assume a provider-specific status until this contract is versioned.

Add authorization checks to every route and provider-facing operation, database constraints for idempotency and provider references/event IDs, and audit coverage for state changes. Rate-limit quote/order creation and bound address/body sizes. Apply migrations and update OpenAPI/API docs before enabling the UI. Exercise concurrent order creation, duplicate requests, key reuse with changed quote, stale quotes, ownership changes, provider timeout after possible acceptance, invalid/duplicate/out-of-order callbacks, mismatched amount/currency/reference, reconciliation, fulfillment retry, and database recovery against real PostgreSQL plus the provider sandbox. These are implementation/release requirements; current payment draft tests do not cover them.

## Frontend and release opt-in

The active frontend's API client owns live HTTP/session behavior, and the API-compatible mock is separate. Keep the feature gated by `VITE_INSTALLATION_CHECKOUT_ENABLED=true` in live mode only after the backend contract is implemented, migrations are applied, provider credentials and callback URL are configured, serviceability/pricing are confirmed, and fulfillment operations are ready. `VITE_*` values are public configuration; never put payment credentials or secrets in frontend variables. Keep the mock's demo amount clearly identified as sample data and ensure it has no provider URL or backend side effect. Add UI tests for pending/reload/recovery and every canonical terminal status, but the frontend feature flag alone is not a safety boundary: the backend must be secure if called directly.

Before release, verify the hosted frontend uses the reachable HTTPS `/api/v1` URL, backend CORS permits that origin and the `Idempotency-Key` header, provider return/callback routes are reachable, callbacks are authenticated independently of browser tokens, and reverse proxies preserve required callback request bytes/headers. Release the feature disabled by default, deploy and verify backend/migrations/provider configuration first, then explicitly opt the intended frontend build in. Monitor order creation, pending age, callback/reconciliation failures, fulfillment backlog, and refund/manual-review cases. A frontend rollback should hide the offer; it must not discard or cancel persisted orders. Keep API recovery and operator tools available for orders already created.

### Local demo

Run `VITE_APP_MODE=mock pnpm run dev:frontend`, open `http://127.0.0.1:5173/?emptyDevices=1`, and sign in with `admin@demo.test` and `demo12345678`. The first-launch offer appears once per account and location in the same browser profile. The Devices screen keeps the order link available for the empty inventory. Enter a synthetic address, confirm the fee, and tap **Saya sudah bayar** on the demo QRIS screen. After a short check, the screen shows **Pembayaran berhasil**. The QR contains demo text, and the order is stored in memory. Reload the app to rehearse with a fresh order. Removing `emptyDevices=1` restores the configured-device fixture.
