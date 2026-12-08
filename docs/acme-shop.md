# acme-shop: the mock codebase

A pretend online store's backend, written to give Stavvros something realistic to scan. The services are complete enough to parse, not to run (no database, queue or real HTTP clients behind them).

## Services (`acme-shop/services/<name>/app/`)

Four teams, each with a tech lead (the service owner, who reviews fixes) and one developer per service.

| Team · lead | Service · developer | Key files |
| --- | --- | --- |
| Storefront · Alex | checkout · Maya | `clients/payments_client.py`, `clients/orders_client.py`, `clients/cart_client.py`, `routers/checkout.py` |
| Storefront · Alex | cart · Noah | `clients/shipping_client.py` (calls shipping), `routers/cart.py` |
| Payments · Priya | payments · Ravi | `config.py` (refund constants), `models.py`, `routers/refunds.py`, `routers/charges.py`, `orders_lookup.py` |
| Payments · Priya | invoicing · Mei | `consumers.py` (`@subscribe`), `clients/orders_client.py`, `routers/invoicing.py` |
| Fulfilment · Marcus | orders · Jordan | `config.py` (list limits), `models.py` (`OrderStatus`), `routers/orders.py` |
| Fulfilment · Marcus | shipping · Aisha | `models.py` (`ShipmentStatus`), `routers/shipping.py` |
| Platform · Lena | auth · Sam | `config.py`, `routers/auth.py` (incl. `/impersonate`), `security.py` |
| Platform · Lena | notifications · Omar | `bus.py` (`@subscribe`), `consumers.py` |

## People (`people` in `stavvros.json`)

Elena (VP), the four leads, the eight developers above, and David (product manager, owns the refunds PRD).

## Docs (`acme-shop/docs/`)

| Doc | Kind · owner | Covers |
| --- | --- | --- |
| `prd/refunds-self-service.md` | prd · David | payments, checkout, notifications |
| `api/payments-api.md` | api · Priya | payments |
| `api/invoicing-api.md` | api · Priya | invoicing |
| `api/orders-api.md` | api · Marcus | orders |
| `api/shipping-api.md` | api · Marcus | shipping |
| `api/cart-api.md` | api · Alex | cart |
| `architecture/notifications.md` | architecture · Lena | notifications |
| `policies/auth-security.md` | policy · Lena | auth |

## Planted drifts (23)

| # | Title (as produced by the mock) | Severity | Engine | Where |
| --- | --- | --- | --- | --- |
| 1 | Broken call: POST /v1/refunds does not exist | critical | AST | `checkout/.../payments_client.py` vs payments routes |
| 2 | Login rate limit: 5 per minute → 10 per minute | high | AST+LLM | `auth-security.md` vs `LOGIN_RATE_LIMIT_PER_MINUTE` |
| 3 | Partial refunds: enabled → disabled | high | AST+LLM | PRD vs `PARTIAL_REFUNDS_ENABLED` |
| 4 | Refund window: 30 days → 14 days | high | AST+LLM | PRD vs `REFUND_WINDOW_DAYS` |
| 5 | RefundAccepted fields: estimated_completion → eta_seconds | high | AST | PRD table vs `RefundAccepted` |
| 6 | Route renamed: /cancel → /void | high | AST | `orders-api.md` vs `routers/orders.py` |
| 7 | Undocumented route: POST /auth/impersonate | high | AST+LLM | no doc; policy requires listing |
| 8 | Order list limit: 50 → 100 | medium | AST+LLM | `orders-api.md` vs `Query(le=ORDER_LIST_MAX_LIMIT)` |
| 9 | OrderStatus: CANCELLED → VOIDED, REFUNDED | medium | AST | `orders-api.md` vs `OrderStatus` |
| 10 | Email never sent: refund_received | medium | AST | `notifications.md` vs `consumers.py` |
| 11 | Undocumented route: POST /checkout/orders/{order_id}/pay | low | AST+LLM | checkout has no doc |
| 12 | Undocumented route: POST /checkout/orders/{order_id}/refund | low | AST+LLM | checkout has no doc |
| 13 | Request missing currency: POST /v1/charges | critical | AST | `payments_client.charge` vs `ChargeRequest` |
| 14 | Response has no payment_status: GET /orders/{order_id} | high | AST | `routers/checkout.py` `pay` (through `OrdersClient.get`) vs `Order` |
| 15 | Event is missing customer_email: payments.refund.completed | high | AST | `consumers.py` vs `publish` in `refunds.py` |
| 16 | Deprecated call: GET /v1/charges/{charge_id} | medium | AST | `payments_client.get_charge` vs `deprecated=True` |
| 17 | Nothing publishes orders.order.shipped | medium | AST | `consumers.py`; orders never publishes it |
| 18 | Broken call: POST /v1/quotes does not exist | critical | AST | `cart/.../shipping_client.py` vs shipping routes |
| 19 | Status code: 200 → 201 | high | AST | `cart-api.md` vs `routers/cart.py` |
| 20 | Event is missing amount_cents: payments.refund.completed | high | AST | `invoicing/.../consumers.py` vs `publish` in `refunds.py` |
| 21 | Invoice fields: tax_cents → vat_cents | high | AST | `invoicing-api.md` vs `Invoice` |
| 22 | ShipmentStatus: LOST → RETURNED | medium | AST | `shipping-api.md` vs `ShipmentStatus` |
| 23 | Undocumented route: POST /shipments/{shipment_id}/reroute | low | AST+LLM | not in `shipping-api.md` |

`payments_client.py` also takes its base URL from `os.getenv`, to exercise that resolution.

Claims that are true and should be verified, not flagged (26 total), include the $500 refund cap, the 12-character password minimum, the 30-minute session timeout, the 60-minute reset link, the required `Idempotency-Key` header, "only unshipped orders can be cancelled", and "notifications never calls other services".

## Changing scenarios

Edit the service code or docs, then update `drift-service/tests/test_detection.py` (it asserts these titles and `len(findings) == 23`) and this table. If the running service already took its `pristine/` snapshot, delete `drift-service/.stavvros-data/repos/acme-shop/pristine/` so Reset uses your new version.
