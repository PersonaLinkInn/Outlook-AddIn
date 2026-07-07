"""Auth-Tests nach graph/Token-Contract.md Sec.2 (WS-4-Vertrag).

Selbst erzeugtes RSA-Test-Schluesselpaar/JWKS (KEINE echten Secrets, kein Netz).
Gueltiges Test-Token -> 200; abgelehnt bei falscher Audience/Issuer/Signatur,
alg=HS256, abgelaufen, ver!=2.0, fehlendem Scope -> 401/403; fail-closed 401 wenn
BACKEND_APP_ID fehlt.
"""
import pytest
from fastapi.testclient import TestClient

import engine.tasks as etasks
from backend.app import create_app
from backend.auth import (InvalidTokenError, MissingScopeError, TokenValidator,
                          build_validator)
from backend.config import Settings

from conftest import APP_ID, ISSUER, fake_llm_tasks, make_token

TASK_BODY = {"mail": {"von": "a@b.de", "betreff": "x", "body": "y"}}


# --------------------------------------------------------------------------- #
# Unit: TokenValidator.validate (Pflicht-Pruefungen Sec.2.1)
# --------------------------------------------------------------------------- #
def test_valid_token_returns_claims(test_validator):
    claims = test_validator.validate(make_token())
    assert claims["oid"] == "test-oid"
    assert claims["tid"]


def test_audience_app_id_uri_accepted(test_validator):
    claims = test_validator.validate(make_token(aud=f"api://{APP_ID}"))
    assert claims["oid"] == "test-oid"


def test_reject_wrong_audience(test_validator):
    with pytest.raises(InvalidTokenError):
        test_validator.validate(make_token(aud="falsche-app"))


def test_reject_wrong_issuer(test_validator):
    with pytest.raises(InvalidTokenError):
        test_validator.validate(make_token(iss="https://evil.example/v2.0"))


def test_reject_wrong_signature(test_validator, other_priv):
    with pytest.raises(InvalidTokenError):
        test_validator.validate(make_token(key=other_priv))


def test_reject_alg_hs256(test_validator):
    """alg!=RS256 (hier HS256) wird hart abgelehnt (Sec.2.1 #1)."""
    with pytest.raises(InvalidTokenError):
        test_validator.validate(make_token(alg="HS256"))


def test_reject_expired(test_validator):
    with pytest.raises(InvalidTokenError):
        test_validator.validate(make_token(exp_delta=-300, nbf_delta=-600))


def test_reject_wrong_version(test_validator):
    with pytest.raises(InvalidTokenError):
        test_validator.validate(make_token(ver="1.0"))


def test_reject_missing_scope(test_validator):
    with pytest.raises(MissingScopeError):
        test_validator.validate(make_token(scp="openid profile"))


def test_reject_empty_token(test_validator):
    with pytest.raises(InvalidTokenError):
        test_validator.validate("")


# --------------------------------------------------------------------------- #
# Konfig-Guards: build_validator / TokenValidator-Konstruktion
# --------------------------------------------------------------------------- #
def test_build_validator_none_when_unconfigured():
    """Ohne BACKEND_APP_ID gibt es keinen Validator (fail-closed in der App)."""
    assert build_validator(Settings(backend_app_id="")) is None


def test_validator_requires_audience():
    with pytest.raises(ValueError):
        TokenValidator(issuer=ISSUER, audiences=[],
                       jwks_url="https://unused.example/keys")


# --------------------------------------------------------------------------- #
# HTTP: Auth-Middleware ueber /tasks (Stub, kein LLM) -> isoliert Auth
# --------------------------------------------------------------------------- #
@pytest.fixture
def auth_client(test_validator):
    settings = Settings(backend_app_id=APP_ID, region="germanywestcentral")
    return TestClient(create_app(settings=settings, validator=test_validator))


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_exempt_from_auth(auth_client):
    assert auth_client.get("/health").status_code == 200


def test_http_valid_token_200(auth_client, monkeypatch):
    # /tasks ist seit WS3-1 ein echter LLM-Pfad -> LLM mocken, sonst 502.
    # Geprueft wird hier die Auth (gueltiges Token passiert), nicht die Engine.
    monkeypatch.setattr(etasks, "llm_complete", fake_llm_tasks)
    r = auth_client.post("/tasks", json=TASK_BODY, headers=_auth(make_token()))
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_http_no_token_401(auth_client):
    r = auth_client.post("/tasks", json=TASK_BODY)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_token"
    assert r.headers.get("WWW-Authenticate") == "Bearer"


def test_http_missing_scope_403(auth_client):
    r = auth_client.post("/tasks", json=TASK_BODY,
                         headers=_auth(make_token(scp="openid")))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "insufficient_scope"


def test_http_wrong_signature_401(auth_client, other_priv):
    r = auth_client.post("/tasks", json=TASK_BODY,
                         headers=_auth(make_token(key=other_priv)))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_token"


def test_http_alg_hs256_401(auth_client):
    r = auth_client.post("/tasks", json=TASK_BODY,
                         headers=_auth(make_token(alg="HS256")))
    assert r.status_code == 401


def test_http_wrong_version_401(auth_client):
    r = auth_client.post("/tasks", json=TASK_BODY,
                         headers=_auth(make_token(ver="1.0")))
    assert r.status_code == 401


def test_http_expired_401(auth_client):
    r = auth_client.post("/tasks", json=TASK_BODY,
                         headers=_auth(make_token(exp_delta=-300, nbf_delta=-600)))
    assert r.status_code == 401


def test_http_wrong_audience_401(auth_client):
    r = auth_client.post("/tasks", json=TASK_BODY,
                         headers=_auth(make_token(aud="falsche-app")))
    assert r.status_code == 401


# --------------------------------------------------------------------------- #
# Fail-closed: ohne BACKEND_APP_ID antworten geschuetzte Endpunkte mit 401
# --------------------------------------------------------------------------- #
def test_fail_closed_without_backend_app_id():
    app = create_app(settings=Settings(backend_app_id="", region="x"),
                     validator=None)
    client = TestClient(app)
    r = client.post("/tasks", json=TASK_BODY, headers=_auth(make_token()))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "auth_not_configured"


def test_auth_disabled_bypass_allows_request(monkeypatch):
    """AUTH_DISABLED ist der lokale Dev-Bypass (nur Entwicklung).
    /tasks ist seit WS3-1 ein echter LLM-Pfad -> LLM mocken, sonst 502."""
    monkeypatch.setattr(etasks, "llm_complete", fake_llm_tasks)
    app = create_app(settings=Settings(auth_disabled=True, region="x"))
    client = TestClient(app)
    r = client.post("/tasks", json=TASK_BODY)   # ohne Token
    assert r.status_code == 200
