from fastapi import FastAPI

from .routers import shipping

app = FastAPI(title="shipping")
app.include_router(shipping.router)


@app.get("/healthz")
async def healthz():
    return {"ok": True}
