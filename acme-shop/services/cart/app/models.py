from pydantic import BaseModel


class CartItem(BaseModel):
    sku: str
    quantity: int


class Cart(BaseModel):
    cart_id: str
    items: list[CartItem]
    total_cents: int
