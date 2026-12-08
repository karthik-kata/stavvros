---
title: Invoicing API reference
kind: api
owner: Priya
owner_role: Tech lead
team: Payments
services: [invoicing]
---

# Invoicing API

## Endpoints
| Method | Path | Status | Response fields |
| --- | --- | --- | --- |
| GET | /invoices/{invoice_id} | 200 | invoice_id, order_id, total_cents, tax_cents |
