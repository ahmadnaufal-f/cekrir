# Backend Midtrans QRIS

These requests call Cekrir, using the logged-in user's bearer token and payment permissions. Configure `CEKRIR_MIDTRANS_SERVER_KEY` privately and `CEKRIR_MIDTRANS_ENVIRONMENT=sandbox` on the backend. Run Alembic migrations before use. The backend keeps the server key private and records each order under the user who created it.

Set `orderId` in Bruno for the status, QR and cancel requests. Use a unique order ID on every creation. The list endpoint returns up to 100 locally recorded orders for the current user and environment; the individual status endpoint refreshes the status from Midtrans. QR returns PNG. Orders created directly in Midtrans are not listed here.

Creation records the order before contacting Midtrans. If the charge request times out or returns an error, its outcome can be uncertain. The order remains in `creating` state; query its status by the same order ID before taking further action. Do not create a new order until the prior outcome is known. No webhook or automatic status refresh is provided. The sandbox key and simulator are only for sandbox testing.
