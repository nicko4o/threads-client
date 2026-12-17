from __future__ import annotations

import httpx
import pytest
import respx

from threads_client import ThreadsClient
from threads_client.exceptions import ThreadsAPIError, ThreadsAuthenticationError, ThreadsValidationError


@respx.mock
async def test_list_and_iter_replies(base_url: str, access_token: str) -> None:
    respx.get(f"{base_url}/post_1/replies").side_effect = [
        httpx.Response(
            200,
            json={
                "data": [{"id": "rep_1", "text": "First reply", "is_reply": True, "replied_to": {"id": "post_1"}}],
                "paging": {"cursors": {"after": "cur_1"}},
            },
        ),
        httpx.Response(
            200,
            json={
                "data": [{"id": "rep_2", "text": "Second reply", "hide_status": "NOT_HUSHED"}],
                "paging": {"cursors": {}},
            },
        ),
    ]

    async with ThreadsClient(access_token=access_token) as client:
        replies = [r async for r in client.replies.iter_replies("post_1", reverse=True)]

    assert [r.id for r in replies] == ["rep_1", "rep_2"]
    assert replies[0].replied_to is not None
    assert replies[0].replied_to.id == "post_1"
    assert replies[1].hide_status == "NOT_HUSHED"
    assert respx.calls[0].request.url.params["reverse"] == "true"
    assert respx.calls[1].request.url.params["after"] == "cur_1"


@respx.mock
async def test_list_and_iter_conversation(base_url: str, access_token: str) -> None:
    respx.get(f"{base_url}/post_1/conversation").side_effect = [
        httpx.Response(
            200,
            json={
                "data": [{"id": "c_1", "root_post": {"id": "post_1"}}],
                "paging": {"cursors": {"after": "cur_c1"}},
            },
        ),
        httpx.Response(200, json={"data": [{"id": "c_2"}], "paging": {}}),
    ]

    async with ThreadsClient(access_token=access_token) as client:
        items = [r async for r in client.replies.iter_conversation("post_1", reverse=False)]

    assert [item.id for item in items] == ["c_1", "c_2"]
    assert items[0].root_post is not None
    assert items[0].root_post.id == "post_1"
    assert respx.calls[0].request.url.params["reverse"] == "false"


@respx.mock
async def test_list_and_iter_user_replies(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/{user_id}/replies").side_effect = [
        httpx.Response(
            200,
            json={
                "data": [{"id": "ur_1", "text": "My reply"}],
                "paging": {"cursors": {"after": "cur_u1"}},
            },
        ),
        httpx.Response(200, json={"data": [], "paging": {}}),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        items = [r async for r in client.replies.iter_user_replies(limit=10, since=1700000000, until=1700086400)]

    assert [item.id for item in items] == ["ur_1"]
    params = respx.calls[0].request.url.params
    assert params["limit"] == "10"
    assert params["since"] == "1700000000"
    assert params["until"] == "1700086400"


@respx.mock
async def test_list_and_iter_pending_replies(base_url: str, access_token: str) -> None:
    respx.get(f"{base_url}/post_9/pending_replies").side_effect = [
        httpx.Response(
            200,
            json={
                "data": [{"id": "pend_1", "text": "Waiting approval"}],
                "paging": {"cursors": {"after": "cur_p1"}},
            },
        ),
        httpx.Response(
            200,
            json={
                "data": [{"id": "pend_2"}],
                "paging": {"cursors": {"after": "cur_p1"}},
            },
        ),
    ]

    async with ThreadsClient(access_token=access_token) as client:
        items = [
            r
            async for r in client.replies.iter_pending(
                "post_9",
                approval_status="pending",
                fields=("id", "text"),
            )
        ]

    assert [item.id for item in items] == ["pend_1", "pend_2"]
    assert respx.calls[0].request.url.params["approval_status"] == "pending"
    assert respx.calls[0].request.url.params["fields"] == "id,text"


@respx.mock
async def test_reply_moderation_actions(base_url: str, access_token: str) -> None:
    respx.post(f"{base_url}/rep_10/manage_reply").respond(200, json={"success": True})
    respx.post(f"{base_url}/rep_11/manage_pending_reply").respond(200, json={"success": True})

    async with ThreadsClient(access_token=access_token) as client:
        assert await client.replies.hide("rep_10") is True
        assert await client.replies.unhide("rep_10") is True
        assert await client.replies.approve("rep_11") is True
        assert await client.replies.ignore("rep_11") is True

    bodies = [call.request.content.decode("utf-8") for call in respx.calls]
    assert "hide=true" in bodies[0]
    assert "hide=false" in bodies[1]
    assert "approve=true" in bodies[2]
    assert "approve=false" in bodies[3]


@respx.mock
async def test_replies_validation_and_error_handling(base_url: str, access_token: str) -> None:
    async with ThreadsClient() as unauth_client:
        with pytest.raises(ThreadsAuthenticationError, match="Access token is required"):
            await unauth_client.replies.list("post_1")

    async with ThreadsClient(access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="Cannot specify both after and before"):
            await client.replies.list("post_1", after="a", before="b")
        with pytest.raises(ThreadsValidationError, match="after cursor cannot be empty"):
            await client.replies.list("post_1", after="   ")
        with pytest.raises(ThreadsValidationError, match="before cursor cannot be empty"):
            await client.replies.list_user_replies(before=" ")
        with pytest.raises(ThreadsValidationError, match="forbidden path characters"):
            await client.replies.hide("../evil")
        with pytest.raises(ThreadsValidationError, match="Invalid approval_status"):
            await client.replies.list_pending("post_1", approval_status="approved")  # type: ignore[arg-type]

    respx.get(f"{base_url}/post_1/replies").respond(200, json={"data": "not-a-list"})
    async with ThreadsClient(access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="Invalid replies page response"):
            await client.replies.list("post_1")
