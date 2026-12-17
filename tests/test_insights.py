from __future__ import annotations

import pytest
import respx

from threads_client import DEFAULT_MEDIA_INSIGHT_METRICS, DEFAULT_USER_INSIGHT_METRICS, ThreadsClient
from threads_client.exceptions import ThreadsAPIError, ThreadsAuthenticationError, ThreadsValidationError


@respx.mock
async def test_get_media_insights_default_metrics(base_url: str, user_id: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/post_123/insights").respond(
        200,
        json={
            "data": [
                {
                    "name": "views",
                    "period": "lifetime",
                    "values": [{"value": 1250}],
                    "title": "Views",
                    "description": "Number of times your post was viewed.",
                    "id": "post_123/insights/views/lifetime",
                },
                {
                    "name": "likes",
                    "period": "lifetime",
                    "values": [{"value": 88}],
                    "title": "Likes",
                },
            ]
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        metrics = await client.insights.get_media("post_123")

    assert len(metrics) == 2
    assert metrics[0].name == "views"
    assert metrics[0].value == 1250
    assert metrics[1].name == "likes"
    assert metrics[1].value == 88
    assert route.calls[0].request.url.params["metric"] == ",".join(DEFAULT_MEDIA_INSIGHT_METRICS)


@respx.mock
async def test_get_media_insights_custom_metrics(base_url: str, user_id: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/post_456/insights").respond(
        200,
        json={"data": [{"name": "shares", "period": "lifetime", "values": [{"value": 12}]}]},
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        metrics = await client.insights.get_media("post_456", metrics=["shares"])

    assert len(metrics) == 1
    assert metrics[0].value == 12
    assert route.calls[0].request.url.params["metric"] == "shares"


@respx.mock
async def test_get_user_insights_with_time_range(base_url: str, user_id: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/{user_id}/threads_insights").respond(
        200,
        json={
            "data": [
                {
                    "name": "views",
                    "period": "day",
                    "values": [
                        {"value": 100, "end_time": "2026-12-15T08:00:00+0000"},
                        {"value": 240, "end_time": "2026-12-16T08:00:00+0000"},
                    ],
                },
                {
                    "name": "likes",
                    "period": "day",
                    "total_value": {"value": 55},
                },
            ]
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        metrics = await client.insights.get_user(since=1700000000, until=1700086400)

    assert len(metrics) == 2
    assert metrics[0].value == 240
    assert metrics[1].value == 55
    params = route.calls[0].request.url.params
    assert params["metric"] == ",".join(DEFAULT_USER_INSIGHT_METRICS)
    assert params["since"] == "1700000000"
    assert params["until"] == "1700086400"
    assert "breakdown" not in params

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        metrics = await client.insights.get_user(since=" 2026-12-15 ", until=" 2026-12-16 ")

    assert len(metrics) == 2
    assert route.calls[1].request.url.params["since"] == "2026-12-15"
    assert route.calls[1].request.url.params["until"] == "2026-12-16"


@respx.mock
async def test_get_user_insights_follower_demographics(base_url: str, user_id: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/other_uid/threads_insights").respond(
        200,
        json={
            "data": [
                {
                    "name": "follower_demographics",
                    "period": "lifetime",
                    "total_value": {
                        "breakdowns": [
                            {
                                "dimension_keys": ["country"],
                                "results": [
                                    {"dimension_values": ["TW"], "value": 420},
                                    {"dimension_values": ["US"], "value": 180},
                                ],
                            }
                        ]
                    },
                }
            ]
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        metrics = await client.insights.get_user(
            user_id="other_uid",
            metrics=["follower_demographics"],
            breakdown="country",
        )

    assert len(metrics) == 1
    assert metrics[0].value is None
    assert metrics[0].total_value is not None
    assert metrics[0].total_value.breakdowns is not None
    assert metrics[0].total_value.breakdowns[0].results[0].dimension_values == ["TW"]
    assert metrics[0].total_value.breakdowns[0].results[0].value == 420
    params = route.calls[0].request.url.params
    assert params["metric"] == "follower_demographics"
    assert params["breakdown"] == "country"


async def test_insights_validation_fail_fast(user_id: str, access_token: str) -> None:
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="not a str"):
            await client.insights.get_media("post_1", metrics="views")
        with pytest.raises(ThreadsValidationError, match="at least one non-empty metric"):
            await client.insights.get_media("post_1", metrics=["  "])
        with pytest.raises(ThreadsValidationError, match="forbidden path characters"):
            await client.insights.get_media("../evil")
        with pytest.raises(ThreadsValidationError, match="Invalid breakdown"):
            await client.insights.get_user(
                metrics=["follower_demographics"],
                breakdown="invalid",  # type: ignore[arg-type]
            )
        with pytest.raises(ThreadsValidationError, match="follower_demographics"):
            await client.insights.get_user(metrics=["views"], breakdown="country")
        with pytest.raises(ThreadsValidationError, match="cannot be combined with since or until"):
            await client.insights.get_user(
                metrics=["follower_demographics"],
                breakdown="age",
                since=1700000000,
            )
        with pytest.raises(ThreadsValidationError, match="cannot be combined with since or until"):
            await client.insights.get_user(
                metrics=["follower_demographics"],
                breakdown="gender",
                until=1700086400,
            )
        with pytest.raises(ThreadsValidationError, match="since must be less than or equal to until"):
            await client.insights.get_user(since=2000, until=1000)
        with pytest.raises(ThreadsValidationError, match="not bool"):
            await client.insights.get_user(since=True)
        with pytest.raises(ThreadsValidationError, match="cannot be empty"):
            await client.insights.get_user(until="   ")


async def test_insights_requires_access_token() -> None:
    async with ThreadsClient() as client:
        with pytest.raises(ThreadsAuthenticationError, match="Access token is required"):
            await client.insights.get_media("post_1")
        with pytest.raises(ThreadsAuthenticationError, match="Access token is required"):
            await client.insights.get_user()


@respx.mock
async def test_insights_malformed_response_raises_api_error(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/post_bad/insights").respond(200, json={"data": "not-a-list"})
    respx.get(f"{base_url}/{user_id}/threads_insights").respond(200, json={"data": [{"missing_name": True}]})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="Invalid media insights response"):
            await client.insights.get_media("post_bad")
        with pytest.raises(ThreadsAPIError, match="Invalid user insights response"):
            await client.insights.get_user()
