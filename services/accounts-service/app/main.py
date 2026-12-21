from fastapi import FastAPI
from app.routers.auth import router as auth_router
from app.database import Base, engine

Base.metadata.create_all(bind=engine)

app=FastAPI(title="Recall Mind")

app.include_router(auth_router)

