"""Hello endpoint for Aether API.

Provides a simple GET /hello endpoint that returns a greeting message.
"""

import logging
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a hello world greeting.

    Returns:
        JSONResponse with message "Hello, World!" and HTTP 200 status.

    Raises:
        HTTPException: If an unexpected error occurs during request processing.
    """
    try:
        return JSONResponse(
            content={"message": "Hello, World!"},
            status_code=200,
        )
    except Exception as e:
        logger.error(f"Error in hello endpoint: {e}")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred",
        )
