from __future__ import annotations

from collections.abc import Sequence

from pydantic import ValidationError

from threads_client.config import DEFAULT_PUBLISHING_LIMIT_FIELDS, DEFAULT_USER_FIELDS
from threads_client.exceptions import ThreadsAPIError
from threads_client.models import PublishingLimit, ThreadsUser
from threads_client.resources.base import BaseResource
from threads_client.transport import QueryParamsMapping


class UsersResource(BaseResource):
    """Resource managing Threads user profiles and publishing quota limits."""

    async def get(
        self,
        user_id: str | None = None,
        *,
        fields: Sequence[str] | None = None,
    ) -> ThreadsUser:
        token = self._require_access_token()
        target_uid = self._resolve_user_id(user_id)
        url = self._resolve_url(target_uid)
        params: QueryParamsMapping = {
            "fields": self._format_fields(fields, DEFAULT_USER_FIELDS),
            "access_token": token,
        }
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        try:
            return ThreadsUser.model_validate(payload)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid user profile response: {exc}") from exc

    async def get_me(self, *, fields: Sequence[str] | None = None) -> ThreadsUser:
        return await self.get(user_id="me", fields=fields)

    async def get_publishing_limit(
        self,
        user_id: str | None = None,
        *,
        fields: Sequence[str] | None = None,
    ) -> PublishingLimit:
        token = self._require_access_token()
        target_uid = self._resolve_user_id(user_id)
        url = self._resolve_url(f"{target_uid}/threads_publishing_limit")
        params: QueryParamsMapping = {
            "fields": self._format_fields(fields, DEFAULT_PUBLISHING_LIMIT_FIELDS),
            "access_token": token,
        }
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        data = payload.get("data")
        if not isinstance(data, list) or not data or not isinstance(data[0], dict):
            raise ThreadsAPIError(f"Invalid publishing limit response: {payload}")
        try:
            return PublishingLimit.model_validate(data[0])
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid publishing limit response: {exc}") from exc
