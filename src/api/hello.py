"""Hello endpoint module."""

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a hello world JSON response.

    Returns:
        JSONResponse: A JSON response with {"message": "Hello, World!"}
                      and status code 200.

    Raises:
        HTTPException: 500 status code if an unexpected error occurs.
    """
    try:
        return JSONResponse(
            content={"message": "Hello, World!"},
            status_code=200,
            media_type="application/json",
        )
    except Exception as e:
        logger.exception("Unexpected error in hello endpoint")
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error: {str(e)}",
        )
