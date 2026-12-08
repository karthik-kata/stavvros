import httpx

SHIPPING_URL = "http://shipping:8000"


class ShippingClient:
    def __init__(self) -> None:
        self._http = httpx.AsyncClient(base_url=SHIPPING_URL, timeout=5.0)

    async def quote(self, cart_id: str, postcode: str) -> dict:
        resp = await self._http.post("/v1/quotes", json={"cart_id": cart_id, "postcode": postcode})
        resp.raise_for_status()
        return resp.json()
