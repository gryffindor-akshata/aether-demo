"""Hello endpoint module."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a Hello, World! message.

    Returns:
        JSONResponse: JSON response with message "Hello, World!"
        HTTP 200 status code
        Content-Type: application/json
    """
    return JSONResponse(
        content={"message": "Hello, World!"},
        status_code=200,
    )
