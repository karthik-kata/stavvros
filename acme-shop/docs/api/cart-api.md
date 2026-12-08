---
title: Cart API reference
kind: api
owner: Alex
owner_role: Tech lead
team: Storefront
services: [cart]
---

# Cart API

## Endpoints
| Method | Path | Status | Response fields |
| --- | --- | --- | --- |
| GET | /cart/{cart_id} | 200 | cart_id, items, total_cents |
| POST | /cart/{cart_id}/items | 200 | cart_id, items, total_cents |
