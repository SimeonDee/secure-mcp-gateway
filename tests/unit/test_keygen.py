from __future__ import annotations

import pytest

from secure_mcp_gateway import cli
from secure_mcp_gateway.config import ServerSettings
from secure_mcp_gateway.keygen import ALPHABET, DEFAULT_LENGTH, generate_secret


def test_default_length_and_alphabet() -> None:
    secret = generate_secret()
    assert len(secret) == DEFAULT_LENGTH
    assert set(secret) <= set(ALPHABET)


@pytest.mark.parametrize("length", [32, 48, 64, 100])
def test_exact_length(length: int) -> None:
    assert len(generate_secret(length)) == length


def test_secrets_are_unique() -> None:
    assert len({generate_secret() for _ in range(50)}) == 50


@pytest.mark.parametrize("length", [0, 31, 1025])
def test_rejects_out_of_range_length(length: int) -> None:
    with pytest.raises(ValueError, match="between"):
        generate_secret(length)


def test_generated_secrets_pass_config_validation() -> None:
    settings = ServerSettings.from_env(
        {
            "AUTH_TYPE": "jwt",
            "JWT_ALGORITHM": "HS512",
            "JWT_SECRET": generate_secret(64),
            "MCP_API_KEY": generate_secret(32),
        }
    )
    assert settings.jwt_secret is not None


def test_cli_prints_count_secrets(capsys: pytest.CaptureFixture[str]) -> None:
    cli.make_secret(["-l", "40", "-n", "3"])
    lines = capsys.readouterr().out.split()
    assert len(lines) == 3
    assert all(len(line) == 40 for line in lines)


def test_cli_env_mode(capsys: pytest.CaptureFixture[str]) -> None:
    cli.make_secret(["--env"])
    lines = capsys.readouterr().out.splitlines()
    assert [line.split("=", 1)[0] for line in lines] == list(cli.SECRET_VARS)
    assert all(len(line.split("=", 1)[1]) == DEFAULT_LENGTH for line in lines)


@pytest.mark.parametrize("argv", [["-l", "10"], ["-n", "0"]])
def test_cli_rejects_bad_arguments(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli.make_secret(argv)
