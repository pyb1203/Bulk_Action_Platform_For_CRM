from fastapi import APIRouter

from app.api.endpoints import account_endpoints, bulk_action_endpoints

api_router = APIRouter()
api_router.include_router(account_endpoints.router)
api_router.include_router(bulk_action_endpoints.router)
