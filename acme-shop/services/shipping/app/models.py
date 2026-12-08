from enum import Enum

from pydantic import BaseModel


class ShipmentStatus(str, Enum):
    LABELLED = "LABELLED"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    RETURNED = "RETURNED"


class QuoteRequest(BaseModel):
    cart_id: str
    postcode: str


class Quote(BaseModel):
    quote_id: str
    price_cents: int


class Shipment(BaseModel):
    shipment_id: str
    order_id: str
    status: ShipmentStatus
