from fastapi import FastAPI
from app.routers.auth import router as auth_router
from app.routers.rewards import router as rewards_router
from app.routers.reminders import router as reminder_router
from app.database import Base, engine

Base.metadata.create_all(bind=engine)

app=FastAPI(title="Recall Mind")

app.include_router(auth_router)
app.include_router(rewards_router)
app.include_router(reminder_router)