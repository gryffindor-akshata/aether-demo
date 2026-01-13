"""Hello endpoint module.

Provides a simple GET /hello endpoint that returns a greeting message.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a hello world greeting.

    Returns:
        JSONResponse: JSON response with message field containing "Hello, World!"
    """
    return JSONResponse(
        content={"message": "Hello, World!"},
        status_code=200,
        media_type="application/json"
    )
