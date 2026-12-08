# Acme Shop (mock codebase)

A small e-commerce backend used to exercise Stavvros drift detection. Eight FastAPI services and the docs that describe them.

| Service | What it does | Owner |
| --- | --- | --- |
| checkout | Cart payment and customer refund requests | Storefront |
| cart | Shopping carts | Storefront |
| payments | Charges and refunds | Payments |
| invoicing | Invoices and credit notes | Payments |
| orders | Order lifecycle | Fulfilment |
| shipping | Quotes and shipments | Fulfilment |
| auth | Login, sessions, password reset | Platform |
| notifications | Customer emails driven by events | Platform |

The docs in `docs/` were accurate when written. The code has moved on in places. Nothing here runs in production; the services are complete enough to read and parse, not to deploy.
