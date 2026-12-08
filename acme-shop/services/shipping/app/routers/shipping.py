from fastapi import APIRouter

from ..models import Quote, QuoteRequest, Shipment

router = APIRouter(tags=["shipping"])


@router.post("/v2/quotes", status_code=201, response_model=Quote)
async def create_quote(body: QuoteRequest):
    ...


@router.get("/shipments/{shipment_id}", response_model=Shipment)
async def get_shipment(shipment_id: str):
    ...


@router.post("/shipments/{shipment_id}/reroute", response_model=Shipment)
async def reroute_shipment(shipment_id: str, postcode: str):
    """Send a parcel that is already on its way to a different address."""
    ...
