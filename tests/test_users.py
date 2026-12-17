from __future__ import annotations

import pytest
import respx

from threads_client import ALL_PUBLISHING_LIMIT_FIELDS, ThreadsClient
from threads_client.exceptions import ThreadsAPIError, ThreadsAuthenticationError, ThreadsValidationError


@respx.mock
async def test_get_me_and_custom_fields(base_url: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/me").respond(
        200,
        json={
            "id": "123456789",
            "username": "nick_dev",
            "name": "Nick",
            "threads_profile_picture_url": "https://example.com/avatar.jpg",
            "threads_biography": "Building Python SDKs",
            "is_verified": True,
        },
    )

    async with ThreadsClient(access_token=access_token) as client:
        user = await client.users.get_me()
        assert user.id == "123456789"
        assert user.username == "nick_dev"
        assert user.is_verified is True

        await client.users.get_me(fields=("id", "username"))

    assert route.calls[1].request.url.params["fields"] == "id,username"


@respx.mock
async def test_get_user_by_id(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/{user_id}").respond(200, json={"id": user_id, "username": "target_user"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        user = await client.users.get()
        assert user.id == user_id
        assert user.username == "target_user"


@respx.mock
async def test_get_publishing_limit(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/{user_id}/threads_publishing_limit").respond(
        200,
        json={
            "data": [
                {
                    "quota_usage": 12,
                    "config": {"quota_total": 250, "quota_duration": 86400},
                    "reply_quota_usage": 34,
                    "reply_config": {"quota_total": 1000, "quota_duration": 86400},
                }
            ]
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        limit = await client.users.get_publishing_limit()
        assert limit.quota_usage == 12
        assert limit.config is not None
        assert limit.config.quota_total == 250
        assert limit.reply_quota_usage == 34
        assert limit.reply_config is not None
        assert limit.reply_config.quota_total == 1000


@respx.mock
async def test_get_publishing_limit_with_custom_fields(base_url: str, user_id: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/{user_id}/threads_publishing_limit").respond(
        200,
        json={
            "data": [
                {
                    "quota_usage": 5,
                    "config": {"quota_total": 250, "quota_duration": 86400},
                    "reply_quota_usage": 10,
                    "reply_config": {"quota_total": 1000, "quota_duration": 86400},
                    "delete_quota_usage": 2,
                    "delete_config": {"quota_total": 100, "quota_duration": 86400},
                    "location_search_quota_usage": 3,
                    "location_search_config": {"quota_total": 500, "quota_duration": 86400},
                }
            ]
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        limit = await client.users.get_publishing_limit(fields=ALL_PUBLISHING_LIMIT_FIELDS)

    assert limit.delete_quota_usage == 2
    assert limit.delete_config is not None
    assert limit.delete_config.quota_total == 100
    assert limit.location_search_quota_usage == 3
    assert limit.location_search_config is not None
    assert limit.location_search_config.quota_total == 500
    assert "delete_quota_usage" in route.calls[0].request.url.params["fields"]
    assert "location_search_quota_usage" in route.calls[0].request.url.params["fields"]


@respx.mock
async def test_users_error_and_validation_handling(base_url: str, user_id: str, access_token: str) -> None:
    async with ThreadsClient() as unauth_client:
        with pytest.raises(ThreadsAuthenticationError, match="Access token is required"):
            await unauth_client.users.get_me()

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="forbidden path characters"):
            await client.users.get("../evil")
        with pytest.raises(ThreadsValidationError, match="Invalid user_id"):
            await client.users.get("")
        with pytest.raises(ThreadsValidationError, match="Invalid user_id"):
            await client.users.get_publishing_limit("")
        with pytest.raises(ThreadsValidationError, match="at least one non-empty field"):
            await client.users.get_me(fields=["   "])
        with pytest.raises(ThreadsValidationError, match="not a str"):
            await client.users.get_me(fields="id,username")

    respx.get(f"{base_url}/me").respond(200, json={"username": "missing_id"})
    respx.get(f"{base_url}/{user_id}/threads_publishing_limit").respond(200, json={"data": []})
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="Invalid user profile response"):
            await client.users.get_me()
        with pytest.raises(ThreadsAPIError, match="Invalid publishing limit response"):
            await client.users.get_publishing_limit()
