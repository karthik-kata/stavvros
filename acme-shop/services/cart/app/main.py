from fastapi import FastAPI

from .routers import cart

app = FastAPI(title="cart")
app.include_router(cart.router)


@app.get("/healthz")
async def healthz():
    return {"ok": True}
