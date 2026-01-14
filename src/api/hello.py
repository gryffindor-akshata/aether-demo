"""Hello endpoint module."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/hello")
async def hello() -> JSONResponse:
    """Return a hello world JSON response.

    Returns:
        JSONResponse: A JSON response with {"message": "Hello, World!"}
                      and status code 200.
    """
    return JSONResponse(
        content={"message": "Hello, World!"},
        status_code=200,
        media_type="application/json",
    )
