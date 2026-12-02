# Installation checkout foundation

The installation quote and order tables are preparation for the frontend checkout.
They do not enable checkout or take payments. Keep
`VITE_INSTALLATION_CHECKOUT_ENABLED` disabled.

Migration `20261203_0015` creates separate records from the existing payment
drafts. A quote holds a price and product snapshot, an expiration, and a field
reserved for an encrypted address. An order is bound to the quote's location and
requesting admin. The database prevents duplicate quote use, duplicate
idempotency keys within an admin and location, duplicate provider references,
and more than one pending or paid-but-unfulfilled order per location.

The address validator normalizes input and rejects client-provided pricing. The
quote and order creation routes validate requests and always return 503 for an
authorized location owner; they do not create records or contact a provider.
The owner-authorized current-order and single-order GET routes are available
after migration. Since no provider is integrated, checkout URLs are always null.
The ciphertext column alone does not encrypt
data: implement authenticated encryption and key management before storing any
addresses. Do not insert real customer data into these tables yet.

Before enabling checkout, implement installation eligibility checks,
server-side pricing and serviceability, quote creation and expiration, safe
order creation and recovery, the payment provider and verified callbacks,
reconciliation, and durable fulfillment. Enforce payment state transitions in
the service; the database checks do not establish payment authenticity. Define
address access, retention and deletion procedures, and test provider retries and
concurrent requests against PostgreSQL and the provider sandbox. Publish the API
contract and apply the migration only as part of a reviewed deployment.
