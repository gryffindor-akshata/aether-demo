"""Main API router for Aether endpoints."""

from fastapi import APIRouter

from src.api.hello import router as hello_router

router = APIRouter()

# Include all endpoint routers
router.include_router(hello_router)
