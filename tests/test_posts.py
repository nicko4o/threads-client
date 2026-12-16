from __future__ import annotations

import logging

import httpx
import pytest
import pytest_mock
import respx

from threads_client import ThreadsClient
from threads_client.exceptions import (
    ThreadsAPIError,
    ThreadsMediaProcessingError,
    ThreadsTimeoutError,
    ThreadsValidationError,
)
from threads_client.models import CarouselMediaItem, ThreadsPaging, ThreadsPost


def _req_body(call_index: int = 0) -> str:
    body = respx.calls[call_index].request.content
    if isinstance(body, bytes):
        return body.decode("utf-8")
    return str(body or "")


@respx.mock
async def test_create_text_post(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_text_1"})
    respx.get(f"{base_url}/cnt_text_1").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_text_100"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create(text="Hello Threads!")
        assert result.post_id == "post_text_100"
        assert result.container_id == "cnt_text_1"

    body = _req_body(0)
    assert "media_type=TEXT" in body
    assert "text=Hello+Threads%21" in body or "text=Hello Threads!" in body.replace("+", " ")
    assert f"access_token={access_token}" in body


@respx.mock
async def test_create_image_post(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_img_1"})
    respx.get(f"{base_url}/cnt_img_1").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_img_200"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create(
            text="Baseball photo",
            image_url="https://example.com/photo.jpg",
            topic_tag="MLB",
        )
        assert result.post_id == "post_img_200"

    body = _req_body(0)
    assert "media_type=IMAGE" in body
    assert "image_url=https%3A%2F%2Fexample.com%2Fphoto.jpg" in body or "image_url=https://example.com/photo.jpg" in (
        body
    )
    assert "topic_tag=MLB" in body


@respx.mock
async def test_create_video_post(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_vid_1"})
    respx.get(f"{base_url}/cnt_vid_1").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_vid_300"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create(
            text="Highlight clip",
            video_url="https://example.com/video.mp4",
        )
        assert result.post_id == "post_vid_300"

    body = _req_body(0)
    assert "media_type=VIDEO" in body
    assert "video_url=https%3A%2F%2Fexample.com%2Fvideo.mp4" in body or "video_url=https://example.com/video.mp4" in (
        body
    )


@respx.mock
async def test_create_carousel_post(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").side_effect = [
        httpx.Response(200, json={"id": "cnt_item_1"}),
        httpx.Response(200, json={"id": "cnt_item_2"}),
        httpx.Response(200, json={"id": "cnt_carousel_parent"}),
    ]
    respx.get(f"{base_url}/cnt_item_1").respond(200, json={"status": "FINISHED"})
    respx.get(f"{base_url}/cnt_item_2").respond(200, json={"status": "FINISHED"})
    respx.get(f"{base_url}/cnt_carousel_parent").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_carousel_400"})

    items = [
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/item1.png"),
        CarouselMediaItem(media_type="VIDEO", url="https://example.com/item2.mp4"),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create_carousel(
            text="Double highlight",
            items=items,
            topic_tag="Baseball",
        )
        assert result.post_id == "post_carousel_400"
        assert result.container_id == "cnt_carousel_parent"


async def test_create_carousel_validation(user_id: str, access_token: str) -> None:
    single = [CarouselMediaItem(media_type="IMAGE", url="https://example.com/1.png")]
    too_many = [CarouselMediaItem(media_type="IMAGE", url=f"https://example.com/{i}.png") for i in range(21)]
    valid_two = [
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/1.png"),
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/2.png"),
    ]
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="between 2 and 20"):
            await client.posts.create_carousel(text="Empty", items=[])
        with pytest.raises(ThreadsValidationError, match="between 2 and 20"):
            await client.posts.create_carousel(text="Single", items=single)
        with pytest.raises(ThreadsValidationError, match="between 2 and 20"):
            await client.posts.create_carousel(text="Too many", items=too_many)
        with pytest.raises(ThreadsValidationError, match="concurrency_limit"):
            await client.posts.create_carousel(text="Bad limit", items=valid_two, concurrency_limit=0)


@respx.mock
async def test_polling_error_raises_media_processing_error(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_fail"})
    respx.get(f"{base_url}/cnt_fail").respond(
        200, json={"status": "ERROR", "error_message": "Media format unsupported"}
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsMediaProcessingError, match="Media format unsupported"):
            await client.posts.create(text="Fail test", image_url="https://example.com/bad.png")


@respx.mock
async def test_polling_timeout_raises_threads_timeout(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_slow"})
    respx.get(f"{base_url}/cnt_slow").respond(200, json={"status": "IN_PROGRESS"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsTimeoutError, match=r"did not finish processing"):
            await client.posts.create(text="Timeout test", image_url="https://example.com/slow.png")


@respx.mock
async def test_publish_retry_on_media_not_ready_4279009(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_retry_media"})
    respx.get(f"{base_url}/cnt_retry_media").respond(200, json={"status": "FINISHED"})

    route_publish = respx.post(f"{base_url}/{user_id}/threads_publish")
    route_publish.side_effect = [
        httpx.Response(
            400,
            json={
                "error": {
                    "message": "The requested resource does not exist",
                    "code": 24,
                    "error_subcode": 4279009,
                }
            },
        ),
        httpx.Response(200, json={"id": "post_retry_media_ok"}),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create(text="Media retry", image_url="https://example.com/img.png")
        assert result.post_id == "post_retry_media_ok"

    assert mock_sleep.call_count >= 1


@respx.mock
async def test_transient_500_retry_success(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    route_create = respx.post(f"{base_url}/{user_id}/threads")
    route_create.side_effect = [
        httpx.Response(500, json={"error": {"message": "Internal Server Error"}}),
        httpx.Response(200, json={"id": "cnt_transient_ok"}),
    ]
    respx.get(f"{base_url}/cnt_transient_ok").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_transient_500_ok"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create(text="Transient 500 test")
        assert result.post_id == "post_transient_500_ok"

    assert mock_sleep.call_count >= 1


@respx.mock
async def test_delete_post(base_url: str, user_id: str, access_token: str) -> None:
    respx.delete(f"{base_url}/post_del_123").respond(200, json={"success": True})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        success = await client.posts.delete(post_id="post_del_123")
        assert success is True


@respx.mock
async def test_list_posts(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/{user_id}/threads").respond(
        200,
        json={
            "data": [
                {"id": "post_1", "text": "Post 1", "timestamp": "2026-09-04T00:00:00+0000", "media_type": "TEXT_POST"},
                {"id": "post_2", "text": "Post 2", "timestamp": "2026-09-04T01:00:00+0000", "media_type": "IMAGE"},
            ],
            "paging": {"cursors": {"after": "next_cursor"}},
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        page = await client.posts.list()
        assert len(page.data) == 2
        assert page.data[0].id == "post_1"
        assert page.data[1].media_type == "IMAGE"


@respx.mock
async def test_iter_posts_pagination(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/{user_id}/threads").side_effect = [
        httpx.Response(
            200,
            json={
                "data": [{"id": "post_page1_1", "text": "First"}],
                "paging": {"cursors": {"after": "cur_p1"}, "next": f"{base_url}/{user_id}/threads?after=cur_p1"},
            },
        ),
        httpx.Response(
            200,
            json={
                "data": [{"id": "post_page2_1", "text": "Second"}],
                "paging": {"cursors": {"after": "cur_p2"}},
            },
        ),
        httpx.Response(200, json={"data": []}),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        posts = [p async for p in client.posts.iter_posts(limit=1)]
        assert len(posts) == 2
        assert posts[0].id == "post_page1_1"
        assert posts[1].id == "post_page2_1"


@respx.mock
async def test_polling_expired_raises_media_processing_error(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_expired"})
    respx.get(f"{base_url}/cnt_expired").respond(200, json={"status": "EXPIRED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsMediaProcessingError, match=r"expired before processing completed"):
            await client.posts.create(text="Expired test", image_url="https://example.com/img.png")


async def test_create_post_both_image_and_video_raises_validation_error(user_id: str, access_token: str) -> None:
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match=r"both image_url and video_url"):
            await client.posts.create(
                text="Conflict",
                image_url="https://example.com/a.jpg",
                video_url="https://example.com/b.mp4",
            )


@respx.mock
async def test_log_masking_does_not_leak_access_token(
    base_url: str, user_id: str, access_token: str, caplog: pytest.LogCaptureFixture
) -> None:
    respx.post(f"{base_url}/{user_id}/threads").respond(400, json={"error": {"message": "Invalid parameter provided"}})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with caplog.at_level(logging.ERROR), pytest.raises(ThreadsAPIError):
            await client.posts.create(text="Masking test")

    assert access_token not in caplog.text


@respx.mock
async def test_list_posts_typed_paging(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/{user_id}/threads").respond(
        200,
        json={
            "data": [
                {"id": "post_1", "text": "Post 1"},
            ],
            "paging": {
                "cursors": {"before": "cursor_prev", "after": "cursor_next"},
                "next": "https://graph.threads.net/v1.0/me/threads?after=cursor_next",
                "custom_meta_field": "future_field_val",
            },
        },
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        page = await client.posts.list()
        assert isinstance(page.paging, ThreadsPaging)
        assert page.paging.cursors is not None
        assert page.paging.cursors.before == "cursor_prev"
        assert page.paging.cursors.after == "cursor_next"
        assert page.paging.next == "https://graph.threads.net/v1.0/me/threads?after=cursor_next"
        assert page.paging.previous is None
        assert getattr(page.paging, "custom_meta_field", None) == "future_field_val"


@respx.mock
async def test_polling_immediate_finished_no_sleep(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    respx.get(f"{base_url}/cnt_fast_1").respond(200, json={"status": "FINISHED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.poll_container_status("cnt_fast_1")
        assert status.status == "FINISHED"

    mock_sleep.assert_not_called()


@respx.mock
async def test_polling_retry_sleeps_until_finished(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    respx.get(f"{base_url}/cnt_pending_1").side_effect = [
        httpx.Response(200, json={"status": "IN_PROGRESS"}),
        httpx.Response(200, json={"status": "FINISHED"}),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.poll_container_status("cnt_pending_1")
        assert status.status == "FINISHED"

    assert mock_sleep.call_count == 1


@respx.mock
async def test_get_container_status_finished(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_finished").respond(200, json={"id": "cnt_finished", "status": "FINISHED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.get_container_status("cnt_finished")
        assert status.id == "cnt_finished"
        assert status.status == "FINISHED"
        assert status.error_message is None


@respx.mock
async def test_get_container_status_in_progress(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_progress").respond(200, json={"id": "cnt_progress", "status": "IN_PROGRESS"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.get_container_status("cnt_progress")
        assert status.status == "IN_PROGRESS"


@respx.mock
async def test_get_container_status_published(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_pub").respond(200, json={"id": "cnt_pub", "status": "PUBLISHED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.get_container_status("cnt_pub")
        assert status.status == "PUBLISHED"


@respx.mock
async def test_get_container_status_error_with_message(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_err").respond(
        200, json={"id": "cnt_err", "status": "ERROR", "error_message": "Media upload failed"}
    )

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.get_container_status("cnt_err")
        assert status.id == "cnt_err"
        assert status.status == "ERROR"
        assert status.error_message == "Media upload failed"


@respx.mock
async def test_get_container_status_expired(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_exp").respond(200, json={"id": "cnt_exp", "status": "EXPIRED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.get_container_status("cnt_exp")
        assert status.status == "EXPIRED"


@respx.mock
async def test_get_container_status_fallback_id(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_no_id").respond(200, json={"status": "FINISHED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.get_container_status("cnt_no_id")
        assert status.id == "cnt_no_id"
        assert status.status == "FINISHED"


@respx.mock
async def test_get_container_status_missing_status_raises(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_empty").respond(200, json={})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="No status returned"):
            await client.posts.get_container_status("cnt_empty")


@respx.mock
async def test_get_container_status_unexpected_status_raises(base_url: str, user_id: str, access_token: str) -> None:
    respx.get(f"{base_url}/cnt_invalid").respond(200, json={"status": "UNKNOWN_VAL"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="Unexpected container status"):
            await client.posts.get_container_status("cnt_invalid")


@respx.mock
async def test_create_carousel_retry_on_child_not_ready_4279004(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").side_effect = [
        httpx.Response(200, json={"id": "cnt_child_1"}),
        httpx.Response(200, json={"id": "cnt_child_2"}),
        httpx.Response(
            400,
            json={
                "error": {
                    "message": "Carousel child container not ready",
                    "code": 100,
                    "error_subcode": 4279004,
                    "is_transient": False,
                }
            },
        ),
        httpx.Response(200, json={"id": "cnt_carousel_parent"}),
    ]
    respx.get(f"{base_url}/cnt_child_1").respond(200, json={"status": "FINISHED"})
    respx.get(f"{base_url}/cnt_child_2").respond(200, json={"status": "FINISHED"})
    respx.get(f"{base_url}/cnt_carousel_parent").respond(200, json={"status": "FINISHED"})
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_carousel_4279004_ok"})

    items = [
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/item1.png"),
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/item2.png"),
    ]
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create_carousel(text="Carousel 4279004 test", items=items)
        assert result.post_id == "post_carousel_4279004_ok"
        assert result.container_id == "cnt_carousel_parent"

    assert mock_sleep.call_count >= 1


@respx.mock
async def test_poll_container_status_resilience_on_transient_error(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    route_status = respx.get(f"{base_url}/cnt_flaky_poll")
    route_status.side_effect = [
        httpx.Response(502, text="<html>502 Bad Gateway</html>"),
        httpx.Response(200, json={"id": "cnt_flaky_poll", "status": "FINISHED"}),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.poll_container_status("cnt_flaky_poll")
        assert status.status == "FINISHED"

    assert mock_sleep.call_count >= 1


@respx.mock
async def test_iter_posts_terminates_on_stagnant_cursor(base_url: str, user_id: str, access_token: str) -> None:
    route_list = respx.get(f"{base_url}/{user_id}/threads")
    route_list.side_effect = [
        httpx.Response(
            200,
            json={
                "data": [{"id": "post_1", "text": "First page"}],
                "paging": {"cursors": {"after": "SAME_CURSOR_TOKEN"}},
            },
        ),
        httpx.Response(
            200,
            json={
                "data": [{"id": "post_1", "text": "Same data"}],
                "paging": {"cursors": {"after": "SAME_CURSOR_TOKEN"}},
            },
        ),
    ]

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        posts: list[ThreadsPost] = []
        async for p in client.posts.iter_posts():
            posts.append(p)

    # Must terminate after discovering the stagnant cursor on page 2, preventing infinite loop
    assert len(posts) == 2


@respx.mock
async def test_poll_container_status_published_returns_immediately(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    respx.get(f"{base_url}/cnt_already_pub").respond(200, json={"id": "cnt_already_pub", "status": "PUBLISHED"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        status = await client.posts.poll_container_status("cnt_already_pub")
        assert status.status == "PUBLISHED"

    mock_sleep.assert_not_called()


async def test_poll_container_status_invalid_params_fail_fast(user_id: str, access_token: str) -> None:
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="max_attempts"):
            await client.posts.poll_container_status("cnt_1", max_attempts=0)
        with pytest.raises(ThreadsValidationError, match="delay"):
            await client.posts.poll_container_status("cnt_1", delay=-1)


async def test_media_url_validation(user_id: str, access_token: str) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="Invalid media URL"):
        CarouselMediaItem(media_type="IMAGE", url="relative/path.png")

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="Invalid image_url"):
            await client.posts.create(text="Bad image", image_url="ftp://example.com/a.jpg")
        with pytest.raises(ThreadsValidationError, match="Invalid video_url"):
            await client.posts.create(text="Bad video", video_url="not-a-url")


async def test_ssrf_and_path_traversal_blocked(user_id: str, access_token: str) -> None:
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="forbidden path characters"):
            await client.posts.get_container_status("https://evil.example/steal")
        with pytest.raises(ThreadsValidationError, match="forbidden path characters"):
            await client.posts.delete("../other_post")
        with pytest.raises(ThreadsValidationError, match="forbidden path characters"):
            await client.posts.delete(".")
        with pytest.raises(ThreadsValidationError, match="Absolute URLs are not permitted"):
            client.posts._resolve_url("https://evil.example/steal")


@respx.mock
async def test_create_fails_fast_on_invalid_poll_params_without_http(
    base_url: str, user_id: str, access_token: str
) -> None:
    route = respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "should_not_be_created"})
    items = [
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/1.png"),
        CarouselMediaItem(media_type="IMAGE", url="https://example.com/2.png"),
    ]
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="max_attempts"):
            await client.posts.create(text="Bad poll", poll_max_attempts=0)
        with pytest.raises(ThreadsValidationError, match="delay"):
            await client.posts.create_carousel(text="Bad poll", items=items, poll_delay=-1)

    assert not route.called


@respx.mock
async def test_create_carousel_throttles_child_polling_concurrency(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    import asyncio

    from threads_client.models import ContainerStatus

    respx.post(f"{base_url}/{user_id}/threads").side_effect = [
        httpx.Response(200, json={"id": f"cnt_child_{i}"}) for i in range(4)
    ] + [httpx.Response(200, json={"id": "cnt_parent"})]
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_throttled"})

    active = 0
    max_active = 0

    async def _tracked_poll(
        container_id: str,
        *,
        max_attempts: int = 30,
        delay: float = 5.0,
    ) -> ContainerStatus:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return ContainerStatus(id=container_id, status="FINISHED")

    items = [CarouselMediaItem(media_type="IMAGE", url=f"https://example.com/{i}.png") for i in range(4)]
    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        mocker.patch.object(client.posts, "poll_container_status", side_effect=_tracked_poll)
        result = await client.posts.create_carousel(text="Throttled", items=items, concurrency_limit=2)
        assert result.post_id == "post_throttled"

    assert max_active <= 2


@respx.mock
async def test_create_post_custom_poll_options(
    base_url: str, user_id: str, access_token: str, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    respx.post(f"{base_url}/{user_id}/threads").respond(200, json={"id": "cnt_custom"})
    respx.get(f"{base_url}/cnt_custom").side_effect = [
        httpx.Response(200, json={"status": "IN_PROGRESS"}),
        httpx.Response(200, json={"status": "FINISHED"}),
    ]
    respx.post(f"{base_url}/{user_id}/threads_publish").respond(200, json={"id": "post_custom"})

    async with ThreadsClient(user_id=user_id, access_token=access_token) as client:
        result = await client.posts.create(text="Custom poll", poll_max_attempts=5, poll_delay=0.5)
        assert result.post_id == "post_custom"

    mock_sleep.assert_called_once_with(0.5)
