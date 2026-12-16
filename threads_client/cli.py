from __future__ import annotations

import asyncio
import contextlib
import os
import sys
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from threads_client.client import ThreadsClient
from threads_client.config import (
    ENV_FILE_PERMISSIONS,
    ENV_VAR_ACCESS_TOKEN,
    ENV_VAR_APP_SECRET,
    ENV_VAR_SHORT_TOKEN,
)
from threads_client.exceptions import ThreadsAPIError
from threads_client.models import TokenInfo

try:
    import typer
except ImportError:
    typer = None  # type: ignore[assignment]


def _match_env_line(line: str, key: str) -> tuple[str, str] | None:
    stripped = line.strip()
    for prefix in (f"{key}=", f"export {key}="):
        if stripped.startswith(prefix):
            return prefix, stripped[len(prefix) :].strip("\"'")
    return None


def _update_env_var(env_path: Path, key: str, value: str) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True) if env_path.exists() else []
    replaced = False
    for i, line in enumerate(lines):
        matched = _match_env_line(line, key)
        if matched is not None:
            lines[i] = f"{matched[0]}{value}\n"
            replaced = True
            break
    if not replaced:
        lines.append(f"{key}={value}\n")

    parent_dir = env_path.parent
    parent_dir.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=parent_dir, delete=False, encoding="utf-8") as tf:
            tf.write("".join(lines))
            temp_name = tf.name
        os.chmod(temp_name, ENV_FILE_PERMISSIONS)
        os.replace(temp_name, env_path)
    except BaseException:
        if temp_name is not None:
            with contextlib.suppress(OSError):
                os.unlink(temp_name)
        raise


def _read_env_var(env_path: Path, key: str) -> str | None:
    if not env_path.exists():
        return None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        matched = _match_env_line(line, key)
        if matched is not None:
            return matched[1]
    return None


def _execute_token_action(
    env_file: Path,
    action_label: str,
    operation: Callable[[], Awaitable[TokenInfo]],
) -> None:
    async def _run() -> None:
        info = await operation()
        _update_env_var(env_file, ENV_VAR_ACCESS_TOKEN, info.access_token)
        typer.secho(
            f"Token {action_label} successfully! Expires in: {info.expires_in}s. Written to {env_file}",
            fg=typer.colors.GREEN,
        )

    try:
        asyncio.run(_run())
    except ThreadsAPIError as err:
        typer.secho(f"Error: {err.message}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from None


def _build_app() -> typer.Typer:
    cli_app = typer.Typer(help="Meta Threads API Client CLI")
    token_app = typer.Typer(help="Token exchange and renewal commands")
    cli_app.add_typer(token_app, name="token")

    @token_app.command("refresh")
    def refresh_token_cmd(
        env_file: Annotated[Path, typer.Option(help="Path to .env file")] = Path(".env"),
        token: Annotated[
            str | None,
            typer.Option(envvar=ENV_VAR_ACCESS_TOKEN, help="Access token to refresh"),
        ] = None,
    ) -> None:
        """Refresh an existing long-lived token (extends 60 days)."""
        current_token = token or _read_env_var(env_file, ENV_VAR_ACCESS_TOKEN)
        if not current_token:
            typer.secho("Error: No access token provided or found in environment/.env", fg=typer.colors.RED)
            raise typer.Exit(code=1)

        async def _refresh() -> TokenInfo:
            async with ThreadsClient(access_token=current_token) as client:
                return await client.tokens.refresh(current_token)

        _execute_token_action(env_file, "refreshed", _refresh)

    @token_app.command("exchange")
    def exchange_token_cmd(
        short_token: Annotated[
            str,
            typer.Option(envvar=ENV_VAR_SHORT_TOKEN, help="Short-lived user access token"),
        ],
        app_secret: Annotated[
            str,
            typer.Option(envvar=ENV_VAR_APP_SECRET, help="Meta App Secret"),
        ],
        env_file: Annotated[Path, typer.Option(help="Path to .env file")] = Path(".env"),
    ) -> None:
        """Exchange short-lived OAuth token for 60-day long-lived token."""

        async def _exchange() -> TokenInfo:
            async with ThreadsClient() as client:
                return await client.tokens.exchange(short_token=short_token, app_secret=app_secret)

        _execute_token_action(env_file, "exchanged", _exchange)

    return cli_app


app: typer.Typer | None = _build_app() if typer is not None else None


def main() -> None:
    if app is None:
        sys.stderr.write("Error: CLI dependencies are not installed. Install with: pip install 'threads-client[cli]'\n")
        raise SystemExit(1)
    app()


if __name__ == "__main__":
    main()
