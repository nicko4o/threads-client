from __future__ import annotations

import json
import math
from collections.abc import Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from threads_client.config import (
    ERROR_CODE_OAUTH_INVALID,
    ERROR_SUBCODE_CAROUSEL_CHILD_NOT_READY,
    ERROR_SUBCODE_MEDIA_NOT_READY,
    HTTP_STATUS_SERVER_ERROR,
    HTTP_STATUS_TOO_MANY_REQUESTS,
    HTTP_STATUS_UNAUTHORIZED,
    MAX_ERROR_MESSAGE_LENGTH,
    RATE_LIMIT_CODES,
    TRANSIENT_ERROR_CODES,
    TRANSIENT_MEDIA_SUBCODES,
)
from threads_client.redaction import mask_text


class ThreadsError(Exception):
    """Base exception for all threads-client errors."""


class ThreadsValidationError(ThreadsError):
    """Raised when client-side parameter validation fails."""


class ThreadsTimeoutError(ThreadsError):
    """Raised when a container processing or polling operation times out."""


class ThreadsAPIError(ThreadsError):
    """Base exception for Meta Graph API error responses."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        code: int | None = None,
        subcode: int | None = None,
        error_type: str | None = None,
        is_transient: bool = False,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.subcode = subcode
        self.error_type = error_type
        self.is_transient = is_transient
        self.retry_after = retry_after

    @property
    def is_media_not_ready(self) -> bool:
        return self.subcode == ERROR_SUBCODE_MEDIA_NOT_READY

    @property
    def is_carousel_child_not_ready(self) -> bool:
        return self.subcode == ERROR_SUBCODE_CAROUSEL_CHILD_NOT_READY

    @property
    def is_media_processing_delay(self) -> bool:
        return self.subcode is not None and self.subcode in TRANSIENT_MEDIA_SUBCODES

    @classmethod
    def from_http_error(
        cls,
        error: httpx.HTTPStatusError,
        *,
        extra_secrets: Sequence[str] = (),
    ) -> ThreadsAPIError:
        resp = error.response
        if resp is None:
            return cls(message=mask_text(str(error), extra_secrets))

        status_code = resp.status_code
        err_dict = _extract_error_dict(resp)
        raw_message = str(err_dict.get("message") or resp.text or f"HTTP error {status_code}")
        message = mask_text(raw_message, extra_secrets)
        if len(message) > MAX_ERROR_MESSAGE_LENGTH:
            message = f"{message[:MAX_ERROR_MESSAGE_LENGTH]}..."

        code = _parse_int_field(err_dict.get("code"))
        subcode = _parse_int_field(err_dict.get("error_subcode"))
        error_type = str(err_dict["type"]) if "type" in err_dict else None
        retry_after = _parse_retry_after(resp.headers)

        is_transient = _is_transient_error(status_code, code, subcode, err_dict)
        error_cls, forced_transient = _resolve_error_class(status_code, code, subcode)
        if forced_transient is not None:
            is_transient = forced_transient

        return error_cls(
            message=message,
            status_code=status_code,
            code=code,
            subcode=subcode,
            error_type=error_type,
            is_transient=is_transient,
            retry_after=retry_after,
        )


class ThreadsAuthenticationError(ThreadsAPIError):
    """Raised when authentication fails or token is expired."""


class ThreadsRateLimitError(ThreadsAPIError):
    """Raised when rate limits are exceeded."""


class ThreadsMediaProcessingError(ThreadsAPIError):
    """Raised when container processing fails or media format is unsupported."""


def _parse_int_field(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    stripped = raw.strip()
    try:
        seconds = float(stripped)
        return max(0.0, seconds) if math.isfinite(seconds) else None
    except ValueError:
        pass
    try:
        target_dt = parsedate_to_datetime(stripped)
        if target_dt.tzinfo is None:
            target_dt = target_dt.replace(tzinfo=UTC)
        return max(0.0, (target_dt - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


def _resolve_error_class(
    status_code: int,
    code: int | None,
    subcode: int | None,
) -> tuple[type[ThreadsAPIError], bool | None]:
    if subcode is not None and subcode in TRANSIENT_MEDIA_SUBCODES:
        return ThreadsMediaProcessingError, True
    if status_code == HTTP_STATUS_UNAUTHORIZED or code == ERROR_CODE_OAUTH_INVALID:
        return ThreadsAuthenticationError, None
    if status_code == HTTP_STATUS_TOO_MANY_REQUESTS or (code is not None and code in RATE_LIMIT_CODES):
        return ThreadsRateLimitError, True
    return ThreadsAPIError, None


def _extract_error_dict(resp: httpx.Response) -> dict[str, object]:
    try:
        data = resp.json()
        if isinstance(data, dict) and "error" in data and isinstance(data["error"], dict):
            return data["error"]
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, ValueError):
        # Fallback gracefully when response payload is non-JSON (e.g. HTML 502/504 gateway error)
        pass
    return {}


def _is_transient_error(
    status_code: int,
    code: int | None,
    subcode: int | None,
    err_dict: dict[str, object],
) -> bool:
    if status_code == HTTP_STATUS_TOO_MANY_REQUESTS or status_code >= HTTP_STATUS_SERVER_ERROR:
        return True
    if subcode is not None and subcode in TRANSIENT_MEDIA_SUBCODES:
        return True
    if err_dict.get("is_transient") is True:
        return True
    return code is not None and code in TRANSIENT_ERROR_CODES
