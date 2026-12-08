from fastapi import FastAPI

from .routers import invoicing

app = FastAPI(title="invoicing")
app.include_router(invoicing.router)


@app.get("/healthz")
async def healthz():
    return {"ok": True}
