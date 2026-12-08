import httpx

CART_URL = "http://cart:8000"


class CartClient:
    def __init__(self) -> None:
        self._http = httpx.AsyncClient(base_url=CART_URL, timeout=5.0)

    async def get(self, cart_id: str) -> dict:
        resp = await self._http.get(f"/cart/{cart_id}")
        resp.raise_for_status()
        return resp.json()
