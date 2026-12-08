from fastapi import APIRouter

from ..models import Cart, CartItem

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("/{cart_id}", response_model=Cart)
async def get_cart(cart_id: str):
    ...


@router.post("/{cart_id}/items", status_code=201, response_model=Cart)
async def add_item(cart_id: str, item: CartItem):
    ...
