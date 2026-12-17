from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import urljoin, urlsplit

from pydantic import ValidationError

from threads_client.config import DEFAULT_THREADS_API_HOST
from threads_client.exceptions import ThreadsAPIError, ThreadsAuthenticationError, ThreadsValidationError
from threads_client.models import ThreadsPost, ThreadsPostPage
from threads_client.transport import ParamPrimitive, Transport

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


class PostPageResource(BaseResource):
    """Base resource for paginated Threads post/reply edges."""

    def _validate_cursors(self, *, after: str | None, before: str | None) -> None:
        if after is not None and not after.strip():
            raise ThreadsValidationError("after cursor cannot be empty or whitespace.")
        if before is not None and not before.strip():
            raise ThreadsValidationError("before cursor cannot be empty or whitespace.")
        if after is not None and before is not None:
            raise ThreadsValidationError("Cannot specify both after and before cursors.")

    async def _fetch_post_page(
        self,
        path: str,
        params: dict[str, ParamPrimitive],
        *,
        error_context: str,
    ) -> ThreadsPostPage:
        url = self._resolve_url(path)
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        try:
            return ThreadsPostPage.model_validate(payload)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid {error_context} response: {exc}") from exc

    async def _list_user_edge(
        self,
        *,
        edge: str,
        default_fields: tuple[str, ...],
        error_context: str,
        user_id: str | None,
        limit: int,
        after: str | None,
        before: str | None,
        since: str | int | None,
        until: str | int | None,
        fields: Sequence[str] | None,
    ) -> ThreadsPostPage:
        self._validate_cursors(after=after, before=before)
        token = self._require_access_token()
        target_uid = self._resolve_user_id(user_id)
        params: dict[str, ParamPrimitive] = {
            "fields": self._format_fields(fields, default_fields),
            "limit": limit,
            "access_token": token,
        }
        for key, value in (("after", after), ("before", before), ("since", since), ("until", until)):
            if value is not None:
                params[key] = value
        return await self._fetch_post_page(f"{target_uid}/{edge}", params, error_context=error_context)

    async def _iter_post_pages(
        self,
        fetch_page: Callable[[str | None], Awaitable[ThreadsPostPage]],
    ) -> AsyncIterator[ThreadsPost]:
        after: str | None = None
        seen_cursors: set[str] = set()
        while True:
            page = await fetch_page(after)
            if not page.data:
                break
            for item in page.data:
                yield item
            if not page.paging or not page.paging.cursors or not page.paging.cursors.after:
                break
            next_after = page.paging.cursors.after
            if next_after in seen_cursors:
                break
            seen_cursors.add(next_after)
            after = next_after
