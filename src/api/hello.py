"""Hello endpoint module.

Provides a simple GET /hello endpoint that returns a greeting message.
"""

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a hello world greeting.

    Returns:
        JSONResponse: JSON response with message field containing "Hello, World!"

    Raises:
        HTTPException: 500 error if an unexpected error occurs.
    """
    try:
        return JSONResponse(
            content={"message": "Hello, World!"},
            status_code=200,
            media_type="application/json"
        )
    except Exception as e:
        logger.error("Unexpected error in /hello endpoint: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail={"error": "Internal server error", "message": str(e)}
        )
