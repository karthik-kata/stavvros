---
title: Shipping API reference
kind: api
owner: Marcus
owner_role: Tech lead
team: Fulfilment
services: [shipping]
---

# Shipping API

## Endpoints
| Method | Path | Status | Response fields |
| --- | --- | --- | --- |
| POST | /v2/quotes | 201 | quote_id, price_cents |
| GET | /shipments/{shipment_id} | 200 | shipment_id, order_id, status |

## Shipment statuses
Shipment statuses: `LABELLED`, `IN_TRANSIT`, `DELIVERED`, `LOST`.
