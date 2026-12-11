# Midtrans QRIS sandbox requests

This folder contains Bruno requests sent directly to the Midtrans Sandbox Core API. They simulate QRIS payments for development and testing. The examples below illustrate responses based on Midtrans documentation; they are not captured responses from this collection. Fields and values can vary by transaction and sandbox account.

The sandbox API base URL is `https://api.sandbox.midtrans.com`. Use your sandbox server key as the HTTP Basic Auth username and leave the password empty. Store the key in Bruno's local secret storage and keep it out of Git. See [Midtrans API authorization](https://docs.midtrans.com/reference/authorization-headers).

## 1. Create a transaction

**Bruno request:** `create transaction.yml`

**Endpoint:** `POST /v2/charge`

```json
{
  "payment_type": "qris",
  "transaction_details": {
    "order_id": "TEST-ORDER-001",
    "gross_amount": 10000
  }
}
```

Set a unique `order_id` for each new transaction. `gross_amount` is the amount in Indonesian rupiah. Copy the returned `order_id`, `transaction_id`, and the `actions` URL named `generate-qr-code` for the following requests.

Example response for a pending QRIS transaction:

```json
{
  "status_code": "201",
  "status_message": "QRIS transaction is created",
  "transaction_id": "<transaction-id>",
  "order_id": "TEST-ORDER-001",
  "gross_amount": "10000.00",
  "currency": "IDR",
  "payment_type": "qris",
  "transaction_status": "pending",
  "actions": [
    {
      "name": "generate-qr-code",
      "method": "GET",
      "url": "https://api.sandbox.midtrans.com/v2/qris/<transaction-id>/qr-code"
    }
  ]
}
```

The HTTP response confirms that the charge was created. The `transaction_status` of `pending` means the payment is awaiting completion. [Midtrans QRIS reference](https://docs.midtrans.com/reference/qris)

## 2. Get the QR image

**Bruno request:** `get qr.yml`

**Endpoint:** `GET /v2/qris/{transaction_id}/qr-code`

Replace the hard-coded transaction ID in the request URL with the `generate-qr-code` URL returned by the create request. The successful response is a **PNG image**, rather than a JSON object. Open or save the image from Bruno to inspect it. [Midtrans QRIS reference](https://docs.midtrans.com/reference/qris)

## 3. Simulate a sandbox payment

Open the [Midtrans QRIS sandbox simulator](https://simulator.sandbox.midtrans.com/v2/qris/index) to simulate payment of the sandbox transaction. Copy the QR image URL from the create response into the simulator, then follow its payment steps. Use a newly created pending transaction and check its status afterwards.

Midtrans also documents a [newer QRIS simulator](https://simulator.sandbox.midtrans.com/openapi/qris/index) for newer sandbox configurations. Use the simulator appropriate for your sandbox account. Sandbox transactions must only be paid with the simulator, not a real payment app. [Midtrans sandbox testing guide](https://docs.midtrans.com/docs/testing-payment-on-sandbox)

## 4. Get transaction status

**Bruno request:** `get active transaction.yml`

**Endpoint:** `GET /v2/{order_id}/status`

Replace `TEST-ORDER-001` in the request URL with the current order ID. Midtrans also accepts a transaction ID. This request looks up a specific transaction; it does not list all active transactions.

Example status response:

```json
{
  "status_code": "200",
  "status_message": "Success, transaction is found",
  "transaction_id": "<transaction-id>",
  "order_id": "TEST-ORDER-001",
  "gross_amount": "10000.00",
  "currency": "IDR",
  "payment_type": "qris",
  "transaction_status": "settlement"
}
```

Before payment the status can be `pending`; after a successful simulated payment it can become `settlement`. Check `transaction_status` for the payment outcome. [Midtrans status API guide](https://docs.midtrans.com/docs/get-status-api-requests)

## 5. Cancel a pending transaction

**Bruno request:** `cancel transaction.yml`

**Endpoint:** `POST /v2/{order_id}/cancel`

Replace `TEST-ORDER-001` with the ID of the pending transaction to cancel. Use a separate pending transaction when testing cancellation after simulating a successful payment.

Illustrative successful response:

```json
{
  "status_code": "200",
  "status_message": "Success, transaction is canceled",
  "transaction_id": "<transaction-id>",
  "order_id": "TEST-ORDER-001",
  "payment_type": "qris",
  "transaction_status": "cancel",
  "gross_amount": "10000.00"
}
```

If the transaction is already settled or otherwise cannot be cancelled, Midtrans returns an error instead. [Midtrans cancel transaction reference](https://docs.midtrans.com/reference/cancel-transaction)
