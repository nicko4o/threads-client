from __future__ import annotations

import pytest
import respx

from threads_client import ThreadsClient
from threads_client.models import ShortLivedTokenInfo, TokenInfo


def test_client_removed_legacy_aliases() -> None:
    client = ThreadsClient(user_id="123", access_token="SECRET_TOKEN_XYZ")
    assert not hasattr(client, "post")
    assert not hasattr(client, "post_carousel")
    assert not hasattr(client, "delete_post")


def test_secret_repr_redaction() -> None:
    secret = "SUPER_SECRET_ACCESS_TOKEN_999"
    client = ThreadsClient(user_id="123", access_token=secret)
    assert secret not in repr(client._context)

    info = TokenInfo(access_token=secret, expires_in=3600)
    assert secret not in repr(info)
    assert info.access_token == secret

    short_info = ShortLivedTokenInfo(access_token=secret, user_id="123")
    assert secret not in repr(short_info)
    assert short_info.access_token == secret


@respx.mock
async def test_client_without_token_raises_authentication_error() -> None:
    from threads_client.exceptions import ThreadsAuthenticationError

    async with ThreadsClient() as client:
        with pytest.raises(ThreadsAuthenticationError, match=r"Access token is required"):
            await client.posts.create(text="No token test")


@respx.mock
async def test_client_without_token_allows_tokens_exchange(auth_base_url: str) -> None:
    respx.get(f"{auth_base_url}/access_token").respond(
        200,
        json={"access_token": "NEW_TOKEN", "token_type": "bearer", "expires_in": 5184000},
    )
    async with ThreadsClient() as client:
        info = await client.tokens.exchange(short_token="SHORT", app_secret="SECRET")
        assert info.access_token == "NEW_TOKEN"


@respx.mock
async def test_client_token_dynamic_mutation_ssot(base_url: str) -> None:
    respx.post(f"{base_url}/me/threads").respond(200, json={"id": "cnt_dynamic_1"})
    respx.get(f"{base_url}/cnt_dynamic_1").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/me/threads_publish").respond(200, json={"id": "post_dynamic_100"})

    async with ThreadsClient() as client:
        assert client.access_token is None
        client.access_token = "DYNAMIC_TOKEN_123"
        assert client.posts._require_access_token() == "DYNAMIC_TOKEN_123"
        assert client.replies._require_access_token() == "DYNAMIC_TOKEN_123"
        assert client.insights._require_access_token() == "DYNAMIC_TOKEN_123"
        assert client.locations._require_access_token() == "DYNAMIC_TOKEN_123"
        assert client.users._require_access_token() == "DYNAMIC_TOKEN_123"

        client.user_id = "me"
        assert client.posts._user_id == "me"
        assert client.replies._user_id == "me"
        assert client.insights._user_id == "me"
        assert client.locations._user_id == "me"
        assert client.users._user_id == "me"

        result = await client.posts.create(text="Dynamic token test")
        assert result.post_id == "post_dynamic_100"


def test_package_version() -> None:
    import threads_client

    assert threads_client.__version__ == "0.5.0"
