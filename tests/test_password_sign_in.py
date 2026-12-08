import hashlib
import json

import pytest
import typer

from raksa.client import EstateAppError
from raksa.commands import meters as meters_cmd
from raksa.password_sign_in import handshake_request, sign_in_with_password


class _FakeConnection:
    def __init__(self, incoming: list[dict]) -> None:
        self.incoming = list(incoming)
        self.sent: list[dict] = []

    def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    def recv(self) -> str:
        return json.dumps(self.incoming.pop(0))

    def close(self) -> None:
        pass


def test_password_login_sends_a_digest_and_returns_the_token():
    connection = _FakeConnection([
        {"msg": "connected", "session": "s"},
        {"msg": "result", "id": "1", "result": {"id": "user", "token": "fresh-token"}},
    ])

    token = sign_in_with_password(
        email="user@example.com",
        password="secret",
        base_url="https://app.estateapp.com",
        connection=connection,
    )

    login = connection.sent[1]
    assert token == "fresh-token"
    assert login["method"] == "login"
    assert "secret" not in json.dumps(login)
    assert login["params"][0]["password"] == {
        "digest": hashlib.sha256(b"secret").hexdigest(),
        "algorithm": "sha-256",
    }


def test_password_login_answers_a_ping():
    connection = _FakeConnection([
        {"msg": "connected", "session": "s"},
        {"msg": "ping"},
        {"msg": "result", "id": "1", "result": {"token": "fresh-token"}},
    ])

    sign_in_with_password(
        email="user@example.com",
        password="secret",
        base_url="https://app.estateapp.com",
        connection=connection,
    )

    assert {"msg": "pong"} in connection.sent


def test_password_login_reports_the_server_reason():
    connection = _FakeConnection([
        {"msg": "connected", "session": "s"},
        {"msg": "result", "id": "1", "error": {"error": 403, "reason": "2fa-required"}},
    ])

    with pytest.raises(EstateAppError, match="2fa-required"):
        sign_in_with_password(
            email="user@example.com",
            password="secret",
            base_url="https://app.estateapp.com",
            connection=connection,
        )


def test_login_handshake_sends_the_two_factor_cookie(monkeypatch):
    monkeypatch.setenv("RAKSA_EA_2FA_TRUST", "trust-token")

    request = handshake_request(host="app.estateapp.com")

    assert "Cookie: ea_2fa_trust=trust-token\r\n" in request


def test_login_handshake_omits_the_cookie_when_unset(monkeypatch):
    monkeypatch.delenv("RAKSA_EA_2FA_TRUST", raising=False)

    request = handshake_request(host="app.estateapp.com")

    assert "Cookie:" not in request


def test_meters_sign_in_uses_the_password_when_it_is_set(monkeypatch):
    monkeypatch.setattr(meters_cmd, "load_dotenv", lambda **_kwargs: None)
    monkeypatch.setenv("RAKSA_EA_EMAIL", "user@example.com")
    monkeypatch.setenv("RAKSA_EA_PASSWORD", "secret")
    monkeypatch.setenv("RAKSA_TOKEN", "stored-token")
    monkeypatch.setattr(
        meters_cmd,
        "sign_in_with_password",
        lambda **kwargs: kwargs["email"] and "fresh-token",
    )

    client = meters_cmd._get_client()

    assert client._token == "fresh-token"


def test_meters_sign_in_keeps_the_stored_token_when_the_password_is_unset(monkeypatch):
    monkeypatch.setattr(meters_cmd, "load_dotenv", lambda **_kwargs: None)
    monkeypatch.delenv("RAKSA_EA_EMAIL", raising=False)
    monkeypatch.delenv("RAKSA_EA_PASSWORD", raising=False)
    monkeypatch.setenv("RAKSA_TOKEN", "stored-token")

    def fail(**_kwargs):
        raise AssertionError("password login")

    monkeypatch.setattr(meters_cmd, "sign_in_with_password", fail)

    client = meters_cmd._get_client()

    assert client._token == "stored-token"


def test_meters_sign_in_fails_when_only_one_password_field_is_set(monkeypatch):
    monkeypatch.setattr(meters_cmd, "load_dotenv", lambda **_kwargs: None)
    monkeypatch.setenv("RAKSA_EA_EMAIL", "user@example.com")
    monkeypatch.delenv("RAKSA_EA_PASSWORD", raising=False)
    monkeypatch.setenv("RAKSA_TOKEN", "stored-token")

    with pytest.raises(typer.Exit):
        meters_cmd._get_client()
