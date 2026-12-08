from fastapi import APIRouter

from ..models import Invoice

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("/{invoice_id}", response_model=Invoice)
async def get_invoice(invoice_id: str):
    ...
