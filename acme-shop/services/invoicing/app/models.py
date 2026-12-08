from pydantic import BaseModel


class Invoice(BaseModel):
    invoice_id: str
    order_id: str
    total_cents: int
    vat_cents: int
