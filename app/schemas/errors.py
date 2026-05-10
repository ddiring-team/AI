"""에러 응답 스키마 (4xx/5xx 공통)."""
from typing import Any, Literal

from pydantic import BaseModel


ErrorCode = Literal[
    "INVALID_INPUT",
    "LLM_TIMEOUT",
    "INTERNAL_ERROR",
    "LLM_API_FAILURE",
]


class ErrorResponse(BaseModel):
    error_code: ErrorCode
    message: str
    detail: dict[str, Any] | None = None
