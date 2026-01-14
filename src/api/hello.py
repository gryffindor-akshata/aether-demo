"""Hello endpoint module."""

import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a Hello, World! message.

    Returns:
        JSONResponse: JSON response with message "Hello, World!"
        HTTP 200 status code on success
        HTTP 500 status code on internal server error
        Content-Type: application/json
    """
    try:
        return JSONResponse(
            content={"message": "Hello, World!"},
            status_code=200,
        )
    except Exception as e:
        logger.error(f"Error in /hello endpoint: {e}", exc_info=True)
        return JSONResponse(
            content={"error": "Internal server error", "detail": str(e)},
            status_code=500,
        )
