from fastapi import APIRouter

from app.api.v1 import agent, audit, auth, documents, health, investigations, jobs, monitoring, oversight, reporting, transactions

api_router = APIRouter(prefix="/api/v1")
for module in (health, auth, jobs, audit, investigations, transactions, monitoring, oversight, documents, agent, reporting):
    api_router.include_router(module.router)
