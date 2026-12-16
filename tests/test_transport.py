from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_mock
import respx

from threads_client.exceptions import ThreadsAPIError, ThreadsRateLimitError
from threads_client.transport.client import Transport


@pytest.fixture
async def transport() -> AsyncIterator[Transport]:
    async with httpx.AsyncClient() as client:
        yield Transport(client)


@respx.mock
async def test_transport_post_with_query_params(transport: Transport) -> None:
    test_url = "https://graph.threads.net/v1.0/test_endpoint"
    route = respx.post(test_url).respond(200, json={"id": "success_1"})

    resp = await transport.request(
        "POST",
        test_url,
        data={"body_key": "body_val"},
        params={"param_key": "param_val"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"id": "success_1"}

    assert route.called
    last_req = route.calls.last.request
    assert "param_key=param_val" in str(last_req.url)
    assert b"body_key=body_val" in last_req.content


@respx.mock
async def test_transport_all_verbs(transport: Transport) -> None:
    base_url = "https://graph.threads.net/v1.0"
    get_route = respx.get(f"{base_url}/get_test").respond(200, json={"ok": True})
    post_route = respx.post(f"{base_url}/post_test").respond(200, json={"posted": True})
    delete_route = respx.delete(f"{base_url}/del_test").respond(200, json={"deleted": True})

    r_get = await transport.request("GET", f"{base_url}/get_test", params={"q": "1"})
    assert r_get.status_code == 200
    assert "q=1" in str(get_route.calls.last.request.url)

    r_post = await transport.request("POST", f"{base_url}/post_test", data={"k": "v"})
    assert r_post.status_code == 200
    assert b"k=v" in post_route.calls.last.request.content

    r_del = await transport.request("DELETE", f"{base_url}/del_test", params={"force": "true"})
    assert r_del.status_code == 200
    assert "force=true" in str(delete_route.calls.last.request.url)


async def test_transport_unsupported_method(transport: Transport) -> None:
    with pytest.raises(ValueError, match="Unsupported HTTP method"):
        await transport.request("PUT", "https://graph.threads.net/v1.0/test")  # type: ignore[arg-type]


@respx.mock
async def test_transport_transient_retry(transport: Transport, mocker: pytest_mock.MockerFixture) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/flaky"
    route = respx.get(test_url)
    route.side_effect = [
        httpx.Response(500, request=httpx.Request("GET", test_url)),
        httpx.Response(200, json={"recovered": True}, request=httpx.Request("GET", test_url)),
    ]

    resp = await transport.request("GET", test_url, max_retries=3)
    assert resp.status_code == 200
    assert resp.json() == {"recovered": True}
    assert route.call_count == 2
    mock_sleep.assert_called_once()
    wait_arg = mock_sleep.call_args.args[0]
    assert 1.0 <= wait_arg <= 1.25


@respx.mock
async def test_transport_media_delay_retry_backoff(transport: Transport, mocker: pytest_mock.MockerFixture) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/media_retry"
    route = respx.post(test_url)
    route.side_effect = [
        httpx.Response(
            400,
            json={"error": {"message": "Carousel child not ready", "code": 100, "error_subcode": 4279004}},
            request=httpx.Request("POST", test_url),
        ),
        httpx.Response(200, json={"id": "cnt_ok"}, request=httpx.Request("POST", test_url)),
    ]

    resp = await transport.request("POST", test_url, max_retries=3)
    assert resp.status_code == 200
    assert resp.json() == {"id": "cnt_ok"}
    assert route.call_count == 2
    mock_sleep.assert_called_once_with(3.0)  # calc_media_not_ready_backoff(0) = 3s


@respx.mock
async def test_transport_network_error_retry(transport: Transport, mocker: pytest_mock.MockerFixture) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/network_flaky"
    route = respx.get(test_url)
    route.side_effect = [
        httpx.ConnectError("Connection reset", request=httpx.Request("GET", test_url)),
        httpx.Response(200, json={"recovered": True}, request=httpx.Request("GET", test_url)),
    ]

    resp = await transport.request("GET", test_url, max_retries=3)
    assert resp.status_code == 200
    assert resp.json() == {"recovered": True}
    assert route.call_count == 2
    mock_sleep.assert_called_once()
    wait_arg = mock_sleep.call_args.args[0]
    assert 1.0 <= wait_arg <= 1.25


@respx.mock
async def test_transport_non_transient_fail_fast(transport: Transport, mocker: pytest_mock.MockerFixture) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/bad_param"
    route = respx.get(test_url).respond(
        400,
        json={"error": {"message": "Invalid parameter", "code": 100, "is_transient": False}},
    )

    with pytest.raises(ThreadsAPIError) as exc_info:
        await transport.request("GET", test_url, max_retries=3)
    assert exc_info.value.code == 100
    assert route.call_count == 1
    mock_sleep.assert_not_called()


@respx.mock
async def test_transport_exhausted_retries(transport: Transport, mocker: pytest_mock.MockerFixture) -> None:
    mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/down"
    respx.get(test_url).respond(503)

    with pytest.raises(ThreadsAPIError) as exc_info:
        await transport.request("GET", test_url, max_retries=2)
    assert exc_info.value.status_code == 503


@respx.mock
async def test_transport_gateway_error_retry_and_fallback(
    transport: Transport, mocker: pytest_mock.MockerFixture
) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/gateway"
    route = respx.get(test_url)
    route.side_effect = [
        httpx.Response(502, text="<html>502 Bad Gateway</html>", request=httpx.Request("GET", test_url)),
        httpx.Response(200, json={"recovered": True}, request=httpx.Request("GET", test_url)),
    ]

    resp = await transport.request("GET", test_url, max_retries=3)
    assert resp.status_code == 200
    assert resp.json() == {"recovered": True}
    assert route.call_count == 2
    mock_sleep.assert_called_once()
    wait_arg = mock_sleep.call_args.args[0]
    assert 1.0 <= wait_arg <= 1.25


@respx.mock
async def test_transport_retry_after_respected(transport: Transport, mocker: pytest_mock.MockerFixture) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/rate_limited"
    route = respx.get(test_url)
    route.side_effect = [
        httpx.Response(
            429,
            headers={"Retry-After": "7"},
            json={"error": {"message": "Rate limited"}},
            request=httpx.Request("GET", test_url),
        ),
        httpx.Response(200, json={"ok": True}, request=httpx.Request("GET", test_url)),
    ]

    resp = await transport.request("GET", test_url, max_retries=3)
    assert resp.status_code == 200
    mock_sleep.assert_called_once_with(7.0)


@respx.mock
async def test_transport_retry_after_exceeds_cap_fails_fast(mocker: pytest_mock.MockerFixture) -> None:
    mock_sleep = mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/rate_limited_long"
    route = respx.get(test_url).respond(
        429,
        headers={"Retry-After": "3600"},
        json={"error": {"message": "Rate limited for an hour"}},
    )

    async with httpx.AsyncClient() as client:
        transport = Transport(client, max_retry_after=60.0)
        with pytest.raises(ThreadsRateLimitError) as exc_info:
            await transport.request("GET", test_url, max_retries=3)

    assert exc_info.value.retry_after == 3600.0
    assert route.call_count == 1
    mock_sleep.assert_not_called()


@respx.mock
async def test_transport_network_error_masks_secrets_in_exception(
    transport: Transport, mocker: pytest_mock.MockerFixture
) -> None:
    mocker.patch("asyncio.sleep")
    test_url = "https://graph.threads.net/v1.0/net_leak"
    respx.get(test_url).side_effect = httpx.ConnectError(
        "Failed connecting with secret MY_SUPER_SECRET_TOKEN",
        request=httpx.Request("GET", test_url),
    )

    with pytest.raises(ThreadsAPIError) as exc_info:
        await transport.request("GET", test_url, max_retries=1, extra_secrets=["MY_SUPER_SECRET_TOKEN"])

    assert "MY_SUPER_SECRET_TOKEN" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


@respx.mock
async def test_transport_request_json_handles_non_json_200(transport: Transport) -> None:
    test_url = "https://graph.threads.net/v1.0/bad_json_200"
    respx.get(test_url).respond(200, text="<html>Unexpected HTML</html>")

    with pytest.raises(ThreadsAPIError, match="Invalid JSON response"):
        await transport.request_json("GET", test_url)


@respx.mock
async def test_transport_request_json_handles_non_dict_payload(transport: Transport) -> None:
    test_url = "https://graph.threads.net/v1.0/list_json_200"
    respx.get(test_url).respond(200, json=["not", "an", "object"])

    with pytest.raises(ThreadsAPIError, match="Unexpected non-object JSON response"):
        await transport.request_json("GET", test_url)
