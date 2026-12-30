import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.routers.auth import router as auth_router
from app.routers.rewards import router as rewards_router
from app.routers.reminders import router as reminder_router
from app.database import Base, engine

Base.metadata.create_all(bind=engine)

@asynccontextmanager
async def lifespan(app):
    server = None
    if os.getenv("GRPC_ENABLED", "false").lower() == "true":
        from app.grpc_service import start_grpc
        server = start_grpc()
    try:
        yield
    finally:
        if server is not None:
            server.stop(grace=5).wait()


app=FastAPI(title="Recall Mind", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "accounts-service"}

app.include_router(auth_router)
app.include_router(rewards_router)
app.include_router(reminder_router)
