"""API routes for Aether."""

import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a Hello World JSON response.

    Returns:
        JSONResponse: A JSON response with {"message": "Hello, World!"}
        and status code 200.
    """
    try:
        return JSONResponse(
            content={"message": "Hello, World!"},
            status_code=200,
            media_type="application/json"
        )
    except Exception as e:
        logger.error(f"Unexpected error in /hello endpoint: {e}")
        return JSONResponse(
            content={"error": "Internal server error"},
            status_code=500,
            media_type="application/json"
        )
