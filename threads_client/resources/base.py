from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import urljoin, urlsplit

from threads_client.config import DEFAULT_THREADS_API_HOST
from threads_client.exceptions import ThreadsAuthenticationError, ThreadsValidationError
from threads_client.transport import Transport

_FORBIDDEN_SEGMENT_CHARS: Final[frozenset[str]] = frozenset({"/", "\\", "?", "#", ":"})


@dataclass
class ClientContext:
    """Shared state container for credentials and base configuration (Single Source of Truth)."""

    user_id: str = "me"
    access_token: str | None = field(default=None, repr=False)
    base_url: str = DEFAULT_THREADS_API_HOST


class BaseResource:
    """Base class for domain resources with URL routing and authentication validation."""

    def __init__(
        self,
        transport: Transport,
        context: ClientContext | None = None,
        *,
        base_url: str = DEFAULT_THREADS_API_HOST,
        access_token: str | None = None,
        user_id: str = "me",
    ) -> None:
        self._transport = transport
        self._context = context or ClientContext(
            user_id=user_id,
            access_token=access_token,
            base_url=base_url,
        )

    def _resolve_url(self, path: str) -> str:
        if "://" in path or path.startswith("//"):
            raise ThreadsValidationError(f"Absolute URLs are not permitted as endpoint paths: {path!r}")
        base = self._context.base_url if self._context.base_url.endswith("/") else f"{self._context.base_url}/"
        resolved = urljoin(base, path)
        base_parts = urlsplit(base)
        resolved_parts = urlsplit(resolved)
        if resolved_parts.scheme != base_parts.scheme or resolved_parts.netloc != base_parts.netloc:
            raise ThreadsValidationError(f"Endpoint path escaped configured base host: {path!r}")
        return resolved

    def _validate_path_segment(self, value: str, field_name: str) -> str:
        if not value or any(ch.isspace() for ch in value):
            raise ThreadsValidationError(f"Invalid {field_name}: must be a non-empty identifier without whitespace.")
        if value == "." or ".." in value or any(ch in _FORBIDDEN_SEGMENT_CHARS for ch in value):
            raise ThreadsValidationError(f"Invalid {field_name}: contains forbidden path characters.")
        return value

    def _require_access_token(self) -> str:
        if not self._context.access_token:
            raise ThreadsAuthenticationError("Access token is required for this operation.")
        return self._context.access_token

    def _get_extra_secrets(self) -> list[str]:
        return [self._context.access_token] if self._context.access_token else []

    def _format_fields(self, fields: Sequence[str] | None, default: tuple[str, ...]) -> str:
        if isinstance(fields, str):
            raise ThreadsValidationError("fields must be a sequence of field names, not a str.")
        selected = default if fields is None else fields
        cleaned = [f.strip() for f in selected if f and f.strip()]
        if not cleaned:
            raise ThreadsValidationError("fields must contain at least one non-empty field name.")
        return ",".join(cleaned)

    def _resolve_user_id(self, user_id: str | None) -> str:
        target = self._user_id if user_id is None else user_id
        return self._validate_path_segment(target, "user_id")

    @property
    def _user_id(self) -> str:
        return self._context.user_id
