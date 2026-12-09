# Installation orders and payment

Installation orders store the address, price, owner and status in one table.
The address is encrypted with a key derived from the backend JWT secret. Create
an order with `POST /api/v1/locations/{location_id}/installation/orders`, then
start QRIS payment with `POST /api/v1/locations/{location_id}/installation/orders/{order_id}/payment`.
The payment record references the order. Configure the Midtrans notification URL
as documented in [the Midtrans guide](midtrans-qris-guide.md); a verified settlement
updates the order to paid. Paid means payment received, not installation completed.

Migration `20261210_0023` moves existing price and address snapshots into their
orders and drops `installation_quotes`. Unordered historical quotes are preserved
as expired orders. Existing payment links and order IDs are unchanged. The migration
cannot be automatically downgraded; retain a database backup before deployment.

For compatibility with the existing frontend, `POST .../installation/quotes`
creates or reuses a pending order and returns the order ID as the quote ID. Sending
that ID to `POST .../installation/orders` starts its payment and returns Midtrans's
QR image URL as `checkout_url`. The compatibility response does not add a quote
table. Configure and test Midtrans in the target environment before enabling checkout.
