from __future__ import annotations

from pathlib import Path

import pytest
import pytest_mock
import respx
from typer.testing import CliRunner

import threads_client.cli as cli_module
from threads_client.cli import _update_env_var, app, main

runner = CliRunner()


@respx.mock
def test_cli_token_refresh(tmp_path: Path, auth_base_url: str) -> None:
    assert app is not None
    respx.get(f"{auth_base_url}/refresh_access_token").respond(
        200,
        json={"access_token": "NEW_REFRESHED_LONG_TOKEN", "token_type": "bearer", "expires_in": 5184000},
    )

    env_file = tmp_path / ".env"
    env_file.write_text("export THREADS_ACCESS_TOKEN=OLD_EXPIRED_TOKEN\nOTHER_VAR=123\n", encoding="utf-8")

    result = runner.invoke(app, ["token", "refresh", "--env-file", str(env_file)])
    assert result.exit_code == 0
    assert "Token refreshed successfully" in result.stdout

    updated_content = env_file.read_text(encoding="utf-8")
    assert "export THREADS_ACCESS_TOKEN=NEW_REFRESHED_LONG_TOKEN" in updated_content
    assert "OTHER_VAR=123" in updated_content


@respx.mock
def test_cli_token_exchange(tmp_path: Path, auth_base_url: str) -> None:
    assert app is not None
    respx.get(f"{auth_base_url}/access_token").respond(
        200,
        json={"access_token": "NEW_EXCHANGED_TOKEN", "token_type": "bearer", "expires_in": 5184000},
    )

    env_file = tmp_path / "nested" / ".env"

    result = runner.invoke(
        app,
        [
            "token",
            "exchange",
            "--short-token",
            "SHORT_123",
            "--app-secret",
            "SECRET_456",
            "--env-file",
            str(env_file),
        ],
    )
    assert result.exit_code == 0
    assert "Token exchanged successfully" in result.stdout

    updated_content = env_file.read_text(encoding="utf-8")
    assert "THREADS_ACCESS_TOKEN=NEW_EXCHANGED_TOKEN" in updated_content
    assert (env_file.stat().st_mode & 0o777) == 0o600


@respx.mock
def test_cli_handles_threads_api_error_gracefully(tmp_path: Path, auth_base_url: str) -> None:
    assert app is not None
    respx.get(f"{auth_base_url}/access_token").respond(
        400,
        json={"error": {"message": "Invalid OAuth secret", "code": 190}},
    )
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "token",
            "exchange",
            "--short-token",
            "BAD_TOKEN",
            "--app-secret",
            "BAD_SECRET",
            "--env-file",
            str(env_file),
        ],
    )
    assert result.exit_code == 1
    assert "Error: Invalid OAuth secret" in result.stdout
    assert "Traceback" not in result.stdout


def test_update_env_var_cleans_temp_file_on_failure(tmp_path: Path, mocker: pytest_mock.MockerFixture) -> None:
    env_file = tmp_path / ".env"
    mocker.patch("os.replace", side_effect=OSError("disk full"))

    with pytest.raises(OSError, match="disk full"):
        _update_env_var(env_file, "THREADS_ACCESS_TOKEN", "SECRET_TOKEN")

    assert list(tmp_path.iterdir()) == []


def test_cli_main_missing_typer_extra_prints_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli_module, "app", None)
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 1
    assert "threads-client[cli]" in capsys.readouterr().err
