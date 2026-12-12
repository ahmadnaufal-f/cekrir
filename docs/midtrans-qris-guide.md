# Cekrir Midtrans QRIS integration

This guide describes the Cekrir backend's QRIS API, its Bruno requests, and the temporary sandbox payment simulation. It describes the current repository code; the deployed API must be updated and its database migrated before every behavior below is available.

## Setup

Configure the backend with a Midtrans Server Key for the intended environment. For sandbox testing, add these settings to `apps/backend/.env` on the VM:

```dotenv
CEKRIR_MIDTRANS_ENVIRONMENT=sandbox
CEKRIR_MIDTRANS_SERVER_KEY=<your-sandbox-server-key>
```

The Compose API service passes these values into the backend. Use the Server Key belonging to the same Midtrans account and environment as the transaction. Keep keys and bearer tokens private and out of shared collection files. Use `production` and the production Server Key only for real payments.

After the updated code is present on the VM, build the image, apply migrations, and restart the API from `apps/backend`:

```bash
docker compose build api
docker compose run --rm api alembic upgrade head
docker compose up -d api
```

Migration `20261208_0020` copies the earlier `midtrans_transactions` records into `payment` and drops the old table. Migration `20261208_0021` adds the QR URL fields. Migration `20261208_0022` adds the provider status and sandbox simulation fields. Migrations run separately from the API startup.

## Authenticate and use Bruno

Open the `apps/backend/cekrir` collection in Bruno and select the VM environment. Run `02 Auth/01 Login`; after a successful login, its script assigns `accessToken` to the collection. Subsequent requests send `Authorization: Bearer {{accessToken}}`.

The token belongs to a Cekrir user; it is not the Midtrans Server Key. The user needs `payments:create` to create or cancel, and `payments:read` to list, check status, or fetch QR images. Transactions are scoped to their creating user and the configured Midtrans environment.

The request examples are in `09 Backend Midtrans`. Before creating a payment, set `orderId` to a new unique value in the selected environment and edit `gross_amount` in the request body. Reusing an order ID returns a conflict.

## API requests

All paths below are relative to the Cekrir backend base URL. Send a Cekrir bearer token with each request.

| Action                  | Request                                                    | Result                                                                                                                           |
| ----------------------- | ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Create QRIS transaction | `POST /api/v1/midtrans/transactions`                       | Creates a local payment and requests a QRIS charge from Midtrans.                                                                |
| List transactions       | `GET /api/v1/midtrans/transactions`                        | Returns up to 100 locally recorded transactions for the current user and environment, including non-active ones.                 |
| Refresh status          | `GET /api/v1/midtrans/transactions/{order_id}`             | Asks Midtrans for the current status and updates the local payment.                                                              |
| Get bordered QR         | `GET /api/v1/midtrans/transactions/{order_id}/qr/bordered` | Returns a PNG with the Midtrans border when available; falls back to the standard QR image if the bordered image is unavailable. |
| Get standard QR         | `GET /api/v1/midtrans/transactions/{order_id}/qr/standard` | Returns the standard PNG without the branded border.                                                                             |
| Cancel                  | `POST /api/v1/midtrans/transactions/{order_id}/cancel`     | Cancels through Midtrans. In sandbox, a confirmed cancellation also simulates local settlement, as described below.              |

The list uses locally stored statuses; it does not refresh every order from Midtrans. The Bruno list request prints pending orders and orders still `creating` separately in the Bruno Console. Use the individual status request for a fresh provider status.

### Create a transaction

```http
POST /api/v1/midtrans/transactions
Authorization: Bearer <cekrir-access-token>
Content-Type: application/json
```

```json
{
  "order_id": "example-order-001",
  "gross_amount": 10000
}
```

`gross_amount` is a positive whole number of Indonesian rupiah, up to 10,000,000. The order ID must be 1–50 letters, digits, underscores, or hyphens. The backend uses Midtrans's QRIS charge API; the response contains the local payment `id`, `order_id`, `transaction_id`, amount, statuses, environment, and optional installation order ID.

The backend stores the `generate-qr-code` and `generate-qr-code-v2` URLs returned by Midtrans when available. The bordered action can use a different identifier and host from the standard action, so do not build its URL from `transaction_id`. The QR endpoints fetch the original Midtrans PNG. For older payments without a stored standard URL, the backend can construct the standard URL from the transaction ID. An older payment may lack a saved bordered URL.

## Link an installation order

Add `installation_order_id` to the create request when paying for an existing installation order:

```json
{
  "order_id": "installation-payment-001",
  "gross_amount": 10000,
  "installation_order_id": "00000000-0000-4000-8000-000000000001"
}
```

Replace the example UUID and amount with the actual order ID and its quote amount. The order must belong to the authenticated user, be pending, and match the amount and IDR currency. An active payment already linked to the order causes a conflict. When a status refresh confirms Midtrans settlement, a linked pending installation order becomes `paid`.

Create an installation order directly from the address. Start payment with `POST /api/v1/locations/{location_id}/installation/orders/{order_id}/payment`; the server derives the amount and links the Midtrans payment. Retrieve QRIS using the returned Midtrans `order_id` and the existing QR endpoints. The installation order's `checkout_url` remains null.

Configure the Midtrans dashboard Payment Notification URL as `https://<backend-host>/api/v1/midtrans/transactions/notifications`. The backend verifies the signature and fetches the transaction status from Midtrans before recording settlement. Use the transaction status API to reconcile if a notification is missed.

With `VITE_INSTALLATION_CHECKOUT_ENABLED=true` in the frontend, the installation payment card shows the QRIS image for a pending order linked to a pending transaction in the configured Midtrans environment. Select **Saya sudah bayar** after paying to refresh the transaction and reload the installation order. The screen labels sandbox codes as test payments.

## Temporary sandbox settlement simulation

In the sandbox environment only, calling the cancel endpoint is the temporary way to test the paid flow:

1. Create a pending QRIS transaction through Cekrir.
2. Call `POST /api/v1/midtrans/transactions/{order_id}/cancel` with the same user.
3. After Midtrans confirms cancellation, Cekrir records the payment as follows:

```json
{
  "status": "settlement",
  "midtrans_status": "cancel",
  "simulated_settlement": true,
  "environment": "sandbox"
}
```

These are selected response fields, not the complete response. A linked pending installation order is marked paid for the sandbox flow. **No money is received**: Midtrans's actual status is `cancel`. A subsequent status refresh preserves the simulated local settlement when Midtrans still reports cancellation.

In production, cancellation remains `cancel` and is not treated as settlement. A real payment must be completed by the customer and confirmed by Midtrans. Alternatively, use the [Midtrans sandbox payment simulator](https://docs.midtrans.com/docs/testing-payment-on-sandbox) and then refresh the transaction status. Cekrir does not currently provide a webhook or automatic status refresh.

## Troubleshooting

- **`Midtrans server key is not configured`**: set `CEKRIR_MIDTRANS_SERVER_KEY` on the VM and recreate the API container so the setting is passed through Compose.
- **Midtrans HTTP 401**: verify that the backend uses the correct Server Key and that the key matches `sandbox` or `production`. Do not send the key in a support message.
- **Order stays `creating` or creation returns 502**: Cekrir reserves the ID before calling Midtrans. The provider outcome may be uncertain. Check the same order ID through the status request before creating a replacement; do not automatically repeat a charge.
- **QR request returns 409**: the required QR action or transaction ID is unavailable. Check the transaction status and original Midtrans charge response. A bordered image may not be available for an older payment.
- **Installation order is not payable**: check ownership, pending status, the quote amount, and whether another active payment is already linked.
- **Bruno returns 401 or 403**: log in again and check the Cekrir user's payment permissions. The access token is separate from the server's Midtrans key.
