from fastapi import APIRouter

from app.api.v1 import audit, auth, documents, health, investigations, jobs, monitoring, oversight, transactions

api_router = APIRouter(prefix="/api/v1")
for module in (health, auth, jobs, audit, investigations, transactions, monitoring, oversight, documents):
    api_router.include_router(module.router)
