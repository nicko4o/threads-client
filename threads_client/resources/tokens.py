from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import urlencode, urlsplit, urlunsplit

from pydantic import ValidationError

from threads_client.config import DEFAULT_THREADS_AUTH_URL
from threads_client.exceptions import ThreadsAPIError, ThreadsValidationError
from threads_client.models import ShortLivedTokenInfo, TokenDebugInfo, TokenInfo, is_valid_media_url
from threads_client.redaction import mask_text
from threads_client.resources.base import BaseResource
from threads_client.transport import QueryParamsMapping


def _require_non_empty(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ThreadsValidationError(f"{field_name} cannot be empty or whitespace.")
    return stripped


def _require_valid_url(url: str, field_name: str) -> str:
    if not is_valid_media_url(url):
        raise ThreadsValidationError(f"Invalid {field_name} (must be a valid http:// or https:// URL): {url!r}")
    return url


class TokensResource(BaseResource):
    """Resource managing OAuth authorization, token exchange, renewal, and inspection."""

    @staticmethod
    def build_authorization_url(
        *,
        client_id: str,
        redirect_uri: str,
        scopes: Sequence[str],
        state: str | None = None,
        auth_url: str = DEFAULT_THREADS_AUTH_URL,
    ) -> str:
        clean_client_id = _require_non_empty(client_id, "client_id")
        clean_redirect = _require_valid_url(redirect_uri, "redirect_uri")
        clean_auth_url = _require_valid_url(auth_url, "auth_url")
        if isinstance(scopes, str):
            raise ThreadsValidationError("scopes must be a sequence of scope names, not a str.")
        cleaned_scopes = [s.strip() for s in scopes if s and s.strip()]
        if not cleaned_scopes:
            raise ThreadsValidationError("scopes must contain at least one non-empty scope.")

        query_params: dict[str, str] = {
            "client_id": clean_client_id,
            "redirect_uri": clean_redirect,
            "scope": ",".join(cleaned_scopes),
            "response_type": "code",
        }
        if state is not None:
            query_params["state"] = _require_non_empty(state, "state")

        parts = urlsplit(clean_auth_url)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_params), ""))

    async def exchange_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> ShortLivedTokenInfo:
        clean_client_id = _require_non_empty(client_id, "client_id")
        clean_secret = _require_non_empty(client_secret, "client_secret")
        clean_redirect = _require_valid_url(redirect_uri, "redirect_uri")
        clean_code = _require_non_empty(code, "code")

        url = self._resolve_url("/oauth/access_token")
        data: dict[str, object] = {
            "client_id": clean_client_id,
            "client_secret": clean_secret,
            "grant_type": "authorization_code",
            "redirect_uri": clean_redirect,
            "code": clean_code,
        }
        payload = await self._transport.request_json(
            "POST",
            url,
            data=data,
            extra_secrets=[clean_secret, clean_code],
        )
        try:
            return ShortLivedTokenInfo.model_validate(payload)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid authorization code exchange response: {exc}") from exc

    async def exchange(self, short_token: str, app_secret: str) -> TokenInfo:
        url = self._resolve_url("/access_token")
        params: QueryParamsMapping = {
            "grant_type": "th_exchange_token",
            "client_secret": app_secret,
            "access_token": short_token,
        }
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=[short_token, app_secret],
        )
        try:
            return TokenInfo.model_validate(payload)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid token exchange response: {exc}") from exc

    async def refresh(self, long_token: str) -> TokenInfo:
        url = self._resolve_url("/refresh_access_token")
        params: QueryParamsMapping = {
            "grant_type": "th_refresh_token",
            "access_token": long_token,
        }
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=[long_token],
        )
        try:
            return TokenInfo.model_validate(payload)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid token refresh response: {exc}") from exc

    async def debug(
        self,
        input_token: str,
        *,
        access_token: str | None = None,
    ) -> TokenDebugInfo:
        clean_input = _require_non_empty(input_token, "input_token")
        auth_token = (
            self._require_access_token() if access_token is None else _require_non_empty(access_token, "access_token")
        )
        url = self._resolve_url("debug_token")
        params: QueryParamsMapping = {
            "input_token": clean_input,
            "access_token": auth_token,
        }
        secrets = [clean_input, auth_token]
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=secrets,
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            masked = mask_text(str(payload), secrets)
            raise ThreadsAPIError(f"Invalid debug token response: {masked}")
        try:
            return TokenDebugInfo.model_validate(data)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid debug token response: {exc}") from exc
