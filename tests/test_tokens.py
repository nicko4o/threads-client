from __future__ import annotations

import pytest
import respx

from threads_client import ThreadsClient
from threads_client.exceptions import ThreadsAPIError


@respx.mock
async def test_token_exchange_success(auth_base_url: str) -> None:
    respx.get(f"{auth_base_url}/access_token").respond(
        200,
        json={"access_token": "TH_LONG_LIVED_TOKEN_123", "token_type": "bearer", "expires_in": 5184000},
    )

    async with ThreadsClient(user_id="123", access_token="temp") as client:
        info = await client.tokens.exchange(short_token="TH_SHORT_TOKEN", app_secret="MY_APP_SECRET")
        assert info.access_token == "TH_LONG_LIVED_TOKEN_123"
        assert info.token_type == "bearer"
        assert info.expires_in == 5184000


@respx.mock
async def test_token_exchange_failure(auth_base_url: str) -> None:
    respx.get(f"{auth_base_url}/access_token").respond(
        400,
        json={"error": {"message": "Invalid OAuth access token", "code": 190}},
    )

    async with ThreadsClient(user_id="123", access_token="temp") as client:
        with pytest.raises(ThreadsAPIError) as exc_info:
            await client.tokens.exchange(short_token="INVALID", app_secret="SECRET")
        assert exc_info.value.code == 190


@respx.mock
async def test_token_refresh_success(auth_base_url: str) -> None:
    respx.get(f"{auth_base_url}/refresh_access_token").respond(
        200,
        json={"access_token": "TH_REFRESHED_TOKEN_999", "token_type": "bearer", "expires_in": 5184000},
    )

    async with ThreadsClient(user_id="123", access_token="OLD_TOKEN") as client:
        info = await client.tokens.refresh(long_token="OLD_TOKEN")
        assert info.access_token == "TH_REFRESHED_TOKEN_999"
        assert info.expires_in == 5184000


@respx.mock
async def test_token_exchange_logging_masks_secret(auth_base_url: str, caplog: pytest.LogCaptureFixture) -> None:
    import logging

    respx.get(f"{auth_base_url}/access_token").respond(
        400,
        json={"error": {"message": "Invalid OAuth secret", "code": 190}},
    )

    async with ThreadsClient() as client:
        with caplog.at_level(logging.ERROR), pytest.raises(ThreadsAPIError):
            await client.tokens.exchange(short_token="SUPER_SHORT_SECRET_TOKEN", app_secret="SUPER_APP_SECRET")

    assert "SUPER_SHORT_SECRET_TOKEN" not in caplog.text
    assert "SUPER_APP_SECRET" not in caplog.text


def test_token_endpoint_resolves_to_root_host(base_url: str) -> None:
    client = ThreadsClient(base_url=base_url)
    assert client.tokens._resolve_url("/access_token") == "https://graph.threads.net/access_token"
    assert client.tokens._resolve_url("/refresh_access_token") == "https://graph.threads.net/refresh_access_token"


@respx.mock
async def test_token_validation_error_hides_access_token_value(auth_base_url: str) -> None:
    leaked_token = "NEWLY_ISSUED_SECRET_TOKEN_XYZ"
    respx.get(f"{auth_base_url}/refresh_access_token").respond(
        200,
        json={"access_token": leaked_token, "expires_in": "not_an_integer"},
    )

    async with ThreadsClient() as client:
        with pytest.raises(ThreadsAPIError) as exc_info:
            await client.tokens.refresh(long_token="OLD_TOKEN")

    assert leaked_token not in str(exc_info.value)


def test_build_authorization_url() -> None:
    from urllib.parse import parse_qs, urlsplit

    url = ThreadsClient(user_id="me").tokens.build_authorization_url(
        client_id="123456",
        redirect_uri="https://example.com/callback",
        scopes=["threads_basic", "threads_content_publish"],
        state="csrf_token_abc",
    )
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert parts.scheme == "https"
    assert parts.netloc == "threads.net"
    assert parts.path == "/oauth/authorize"
    assert query == {
        "client_id": ["123456"],
        "redirect_uri": ["https://example.com/callback"],
        "scope": ["threads_basic,threads_content_publish"],
        "response_type": ["code"],
        "state": ["csrf_token_abc"],
    }


def test_build_authorization_url_validation_errors() -> None:
    from threads_client.exceptions import ThreadsValidationError
    from threads_client.resources import TokensResource

    with pytest.raises(ThreadsValidationError, match="client_id"):
        TokensResource.build_authorization_url(
            client_id="  ",
            redirect_uri="https://example.com/cb",
            scopes=["threads_basic"],
        )
    with pytest.raises(ThreadsValidationError, match="Invalid redirect_uri"):
        TokensResource.build_authorization_url(
            client_id="123",
            redirect_uri="not-a-url",
            scopes=["threads_basic"],
        )
    with pytest.raises(ThreadsValidationError, match="not a str"):
        TokensResource.build_authorization_url(
            client_id="123",
            redirect_uri="https://example.com/cb",
            scopes="threads_basic",
        )
    with pytest.raises(ThreadsValidationError, match="at least one non-empty scope"):
        TokensResource.build_authorization_url(
            client_id="123",
            redirect_uri="https://example.com/cb",
            scopes=["  "],
        )
    with pytest.raises(ThreadsValidationError, match="state"):
        TokensResource.build_authorization_url(
            client_id="123",
            redirect_uri="https://example.com/cb",
            scopes=["threads_basic"],
            state="  ",
        )


@respx.mock
async def test_exchange_code_success(auth_base_url: str) -> None:
    from urllib.parse import parse_qs

    route = respx.post(f"{auth_base_url}/oauth/access_token").respond(
        200,
        json={"access_token": "TH_SHORT_LIVED_999", "user_id": 987654321},
    )

    async with ThreadsClient() as client:
        info = await client.tokens.exchange_code(
            client_id="app_123",
            client_secret="app_secret_xyz",
            redirect_uri="https://example.com/callback",
            code="auth_code_abc",
        )

    assert info.access_token == "TH_SHORT_LIVED_999"
    assert info.user_id == "987654321"
    assert "TH_SHORT_LIVED_999" not in repr(info)
    form = parse_qs(route.calls[0].request.content.decode())
    assert form["grant_type"] == ["authorization_code"]
    assert form["client_id"] == ["app_123"]
    assert form["client_secret"] == ["app_secret_xyz"]
    assert form["redirect_uri"] == ["https://example.com/callback"]
    assert form["code"] == ["auth_code_abc"]


@respx.mock
async def test_exchange_code_masks_secrets_and_hides_token_on_error(
    auth_base_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    respx.post(f"{auth_base_url}/oauth/access_token").respond(
        400,
        json={"error": {"message": "Bad code MY_AUTH_CODE_SECRET for MY_APP_SECRET_999", "code": 100}},
    )

    async with ThreadsClient() as client:
        with caplog.at_level(logging.ERROR), pytest.raises(ThreadsAPIError) as exc_info:
            await client.tokens.exchange_code(
                client_id="app_123",
                client_secret="MY_APP_SECRET_999",
                redirect_uri="https://example.com/callback",
                code="MY_AUTH_CODE_SECRET",
            )

    assert "MY_APP_SECRET_999" not in caplog.text
    assert "MY_AUTH_CODE_SECRET" not in caplog.text
    assert "MY_APP_SECRET_999" not in str(exc_info.value)
    assert "MY_AUTH_CODE_SECRET" not in str(exc_info.value)


@respx.mock
async def test_exchange_code_malformed_response_hides_token(auth_base_url: str) -> None:
    leaked = "SHORT_TOKEN_SHOULD_NOT_LEAK"
    respx.post(f"{auth_base_url}/oauth/access_token").respond(
        200,
        json={"access_token": leaked, "user_id": True},
    )

    async with ThreadsClient() as client:
        with pytest.raises(ThreadsAPIError) as exc_info:
            await client.tokens.exchange_code(
                client_id="app_123",
                client_secret="sec",
                redirect_uri="https://example.com/cb",
                code="code_1",
            )

    assert leaked not in str(exc_info.value)


@respx.mock
async def test_debug_token_with_client_and_explicit_access_token(base_url: str) -> None:
    route = respx.get(f"{base_url}/debug_token").respond(
        200,
        json={
            "data": {
                "app_id": 111222333,
                "type": "USER",
                "application": "MyThreadsApp",
                "data_access_expires_at": 1750000000,
                "expires_at": 1740000000,
                "is_valid": True,
                "issued_at": 1735000000,
                "scopes": ["threads_basic", "threads_content_publish"],
                "granular_scopes": [{"scope": "threads_basic", "target_ids": ["42"]}],
                "user_id": 999888,
            }
        },
    )

    async with ThreadsClient(access_token="CLIENT_TOKEN_1") as client:
        info = await client.tokens.debug("INPUT_TOKEN_TO_CHECK")
        assert info.is_valid is True
        assert info.app_id == "111222333"
        assert info.user_id == "999888"
        assert info.scopes == ["threads_basic", "threads_content_publish"]
        assert info.granular_scopes is not None
        assert info.granular_scopes[0].target_ids == ["42"]
        assert route.calls[0].request.url.params["access_token"] == "CLIENT_TOKEN_1"

        await client.tokens.debug("INPUT_TOKEN_TO_CHECK", access_token="APP_ID|APP_SECRET")
        assert route.calls[1].request.url.params["access_token"] == "APP_ID|APP_SECRET"


@respx.mock
async def test_debug_token_errors_and_secret_masking(base_url: str, caplog: pytest.LogCaptureFixture) -> None:
    import logging

    from threads_client.exceptions import ThreadsAuthenticationError, ThreadsValidationError

    async with ThreadsClient() as client:
        with pytest.raises(ThreadsAuthenticationError, match="Access token is required"):
            await client.tokens.debug("SOME_INPUT_TOKEN")
        with pytest.raises(ThreadsValidationError, match="input_token"):
            await client.tokens.debug("   ", access_token="APP|SEC")
        with pytest.raises(ThreadsValidationError, match="access_token"):
            await client.tokens.debug("SOME_INPUT_TOKEN", access_token="   ")

    respx.get(f"{base_url}/debug_token").respond(
        400,
        json={"error": {"message": "Invalid input token SECRET_INPUT_123", "code": 190}},
    )
    async with ThreadsClient() as client:
        with caplog.at_level(logging.ERROR), pytest.raises(ThreadsAPIError) as exc_info:
            await client.tokens.debug("SECRET_INPUT_123", access_token="SECRET_APP_TOKEN_456")

    assert "SECRET_INPUT_123" not in caplog.text
    assert "SECRET_APP_TOKEN_456" not in caplog.text
    assert "SECRET_INPUT_123" not in str(exc_info.value)
    assert "SECRET_APP_TOKEN_456" not in str(exc_info.value)

    respx.get(f"{base_url}/debug_token").respond(
        200,
        json={"data": "invalid", "echo": "CHECK_ME_SECRET_999"},
    )
    async with ThreadsClient(access_token="TOK_SECRET_888") as client:
        with pytest.raises(ThreadsAPIError, match="Invalid debug token response") as exc_info:
            await client.tokens.debug("CHECK_ME_SECRET_999")
    assert "CHECK_ME_SECRET_999" not in str(exc_info.value)
    assert "TOK_SECRET_888" not in str(exc_info.value)


async def test_exchange_code_validation_errors() -> None:
    from threads_client.exceptions import ThreadsValidationError

    async with ThreadsClient() as client:
        with pytest.raises(ThreadsValidationError, match="client_id"):
            await client.tokens.exchange_code(
                client_id="  ",
                client_secret="sec",
                redirect_uri="https://example.com/cb",
                code="code_1",
            )
        with pytest.raises(ThreadsValidationError, match="client_secret"):
            await client.tokens.exchange_code(
                client_id="app_1",
                client_secret="  ",
                redirect_uri="https://example.com/cb",
                code="code_1",
            )
        with pytest.raises(ThreadsValidationError, match="Invalid redirect_uri"):
            await client.tokens.exchange_code(
                client_id="app_1",
                client_secret="sec",
                redirect_uri="not-a-url",
                code="code_1",
            )
        with pytest.raises(ThreadsValidationError, match="code"):
            await client.tokens.exchange_code(
                client_id="app_1",
                client_secret="sec",
                redirect_uri="https://example.com/cb",
                code="   ",
            )
