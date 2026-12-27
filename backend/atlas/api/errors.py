"""API errors: a code and a message, never content (design rule 9)."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from atlas.logging import get_logger

log = get_logger("atlas.api")


class ErrorBody(BaseModel):
    code: str
    message: str
    # Set on duplicate_source: the source that already holds this file.
    source_id: str | None = None
    # Set when a refusal names other items, such as the relationships an edit would remove.
    keys: list[str] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        source_id: str | None = None,
        keys: list[str] | None = None,
    ) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.source_id = source_id
        self.keys = keys


def _response(
    status_code: int,
    code: str,
    message: str,
    source_id: str | None = None,
    keys: list[str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message}
    if source_id is not None:
        body["source_id"] = source_id
    if keys is not None:
        body["keys"] = keys
    return JSONResponse({"error": body}, status_code=status_code)


MAX_BODY_BYTES = 32 * 1024 * 1024
FILES_PATH = "/api/v1/files"
# On every answer (D-172). What the atlas holds is never written to a browser's cache on
# disk, never shown inside another site's page, and no address of it is told to one.
PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, error: ApiError) -> JSONResponse:
        return _response(error.status_code, error.code, error.message, error.source_id, error.keys)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, error: StarletteHTTPException) -> JSONResponse:
        codes = {404: "not_found", 405: "method_not_allowed"}
        code = codes.get(error.status_code, "http_error")
        return _response(error.status_code, code, code.replace("_", " ").capitalize() + ".")

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # Name the fields at fault but never echo what was sent: it may be transcript text.
        fields = sorted({".".join(str(part) for part in e["loc"][1:]) for e in error.errors()})
        listed = ", ".join(field for field in fields if field) or "body"
        return _response(422, "invalid_request", f"Invalid or missing fields: {listed}.")

    @app.middleware("http")
    async def contain_errors(request: Request, call_next: Any) -> Any:
        # An unhandled exception would be logged by the server with its message and
        # traceback, which can carry request content. Log its class name only.
        try:
            answer = await call_next(request)
        except Exception as error:
            log.error("api.unhandled", error=error, method=request.method)
            answer = _response(500, "internal_error", "Something went wrong.")
        for name, value in PRIVATE_HEADERS.items():
            answer.headers.setdefault(name, value)
        return answer

    @app.middleware("http")
    async def refuse_oversized(request: Request, call_next: Any) -> Any:
        # Recordings and files go straight to storage: nothing sent here is this large.
        # The phone app's files come through here, and are counted as they come (D-181).
        length = request.headers.get("content-length", "0")
        if request.url.path.startswith(f"{FILES_PATH}/"):
            return await call_next(request)
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return _response(413, "too_large", "That is too large to send.")
        return await call_next(request)
