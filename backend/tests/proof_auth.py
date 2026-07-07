"""Funktionaler Nachweis der Token-Validierung (graph/Token-Contract.md Sec.2).

Erzeugt ein EIGENES RSA-Test-Schluesselpaar (KEINE echten Secrets), signiert
selbst Test-Tokens und injiziert einen TokenValidator, dessen Signaturpruefung
gegen den Test-Public-Key laeuft. Damit durchlaufen alle Pflichtpruefungen
(Signatur/Issuer/Audience/Expiry/Scope/Version/alg) REAL -- ohne Netz, ohne
echtes Entra-Token.

Nachweis-Endpunkt: /tasks -> isoliert die Auth-Schicht. Der LLM-Aufruf der
Engine (``engine.tasks.llm_complete``) wird gemockt, damit der Endpunkt ohne
ANTHROPIC_API_KEY antwortet und nur die Auth-/Routing-Schicht geprueft wird.

Aufruf:  python backend/tests/proof_auth.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import jwt  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import engine.tasks as etasks  # noqa: E402
from backend.app import create_app  # noqa: E402
from backend.auth import (InvalidTokenError, MissingScopeError,  # noqa: E402
                          TokenValidator)
from backend.config import PILOT_TENANT_ID, Settings  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    status = "OK  " if cond else "FAIL"
    if not cond:
        FAILS.append(name)
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


APP_ID = "00000000-aaaa-bbbb-cccc-111122223333"   # FIKTIVE Test-App-ID (kein echtes Secret)
ISSUER = f"https://login.microsoftonline.com/{PILOT_TENANT_ID}/v2.0"

# Test-Schluesselpaar (nur fuer diesen Nachweis erzeugt).
_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_pub = _priv.public_key()
_other_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_token(*, aud=APP_ID, iss=ISSUER, scp="access_as_user", ver="2.0",
               alg="RS256", key=_priv, exp_delta=600, nbf_delta=-60,
               kid="test-key-1"):
    now = int(time.time())
    claims = {"aud": aud, "iss": iss, "scp": scp, "ver": ver,
              "iat": now, "nbf": now + nbf_delta, "exp": now + exp_delta,
              "oid": "test-oid", "tid": PILOT_TENANT_ID}
    signing = "secret" if alg == "HS256" else key
    return jwt.encode(claims, signing, algorithm=alg, headers={"kid": kid})


def fake_llm_tasks(cfg, system, user_msg, max_tokens=700, timeout=90):
    """LLM-frei: liefert eine vertragskonforme, leere Aufgabenliste.

    Fuer den Auth-Nachweis zaehlt nur, dass der Engine-Pfad OHNE echten Key
    sauber 200/``status==ok`` liefert; die Extraktionsqualitaet wird separat in
    proof_endpoints.py geprueft.
    """
    return json.dumps({"tasks": []})


def make_validator():
    # Resolver liefert immer den Test-Public-Key -> Signaturpruefung ist echt.
    return TokenValidator(
        issuer=ISSUER, audiences=[APP_ID, f"api://{APP_ID}"],
        jwks_url="https://unused.example/keys",
        required_scope="access_as_user", token_version="2.0", leeway=120,
        signing_key_resolver=lambda token: _pub)


def unit_checks():
    print("== Unit: TokenValidator.validate ==")
    v = make_validator()

    claims = v.validate(make_token())
    check("gueltiges Token -> claims", claims.get("oid") == "test-oid")

    try:
        v.validate(make_token(aud="falsche-app")); ok = False
    except InvalidTokenError:
        ok = True
    check("falsche Audience -> InvalidTokenError", ok)

    try:
        v.validate(make_token(iss="https://evil.example/v2.0")); ok = False
    except InvalidTokenError:
        ok = True
    check("falscher Issuer -> InvalidTokenError", ok)

    try:
        v.validate(make_token(key=_other_priv)); ok = False
    except InvalidTokenError:
        ok = True
    check("falsche Signatur -> InvalidTokenError", ok)

    try:
        v.validate(make_token(alg="HS256")); ok = False
    except InvalidTokenError:
        ok = True
    check("alg=HS256 (non-RS256) hart abgelehnt", ok)

    try:
        # exp deutlich ausserhalb des 120s-Leeway-Fensters.
        v.validate(make_token(exp_delta=-300, nbf_delta=-600)); ok = False
    except InvalidTokenError:
        ok = True
    check("abgelaufenes Token -> InvalidTokenError", ok)

    try:
        v.validate(make_token(ver="1.0")); ok = False
    except InvalidTokenError:
        ok = True
    check("ver!=2.0 -> InvalidTokenError", ok)

    try:
        v.validate(make_token(scp="openid profile")); ok = False
    except MissingScopeError:
        ok = True
    check("fehlender Scope -> MissingScopeError", ok)

    # Audience als App-ID-URI ebenfalls gueltig (Sec.2.1 #3).
    claims = v.validate(make_token(aud=f"api://{APP_ID}"))
    check("aud=api://<id> akzeptiert", claims.get("oid") == "test-oid")


def http_checks():
    print("== HTTP: Auth-Middleware ueber /tasks (LLM gemockt) ==")
    # Engine-LLM mocken -> /tasks antwortet ohne ANTHROPIC_API_KEY; geprueft wird
    # NUR die Auth-/Routing-Schicht (Token-Validierung davor).
    etasks.llm_complete = fake_llm_tasks
    settings = Settings(backend_app_id=APP_ID, region="germanywestcentral")
    app = create_app(settings=settings, validator=make_validator())
    client = TestClient(app)
    payload = {"mail": {"von": "a@b.de", "betreff": "x", "body": "y"}}

    r = client.get("/health")
    check("/health ohne Token -> 200 (ausgenommen)", r.status_code == 200)

    r = client.post("/tasks", json=payload)
    check("kein Token -> 401", r.status_code == 401, str(r.status_code))
    check("401 code=missing_token",
          r.json().get("error", {}).get("code") == "missing_token")

    r = client.post("/tasks", json=payload,
                    headers={"Authorization": f"Bearer {make_token()}"})
    check("gueltiges Token -> 200", r.status_code == 200, str(r.status_code))
    check("200 liefert status=ok", r.json().get("status") == "ok",
          r.json().get("status"))

    r = client.post("/tasks", json=payload, headers={
        "Authorization": f"Bearer {make_token(scp='openid')}"})
    check("fehlender Scope -> 403", r.status_code == 403, str(r.status_code))
    check("403 code=insufficient_scope",
          r.json().get("error", {}).get("code") == "insufficient_scope")

    r = client.post("/tasks", json=payload, headers={
        "Authorization": f"Bearer {make_token(key=_other_priv)}"})
    check("falsche Signatur -> 401", r.status_code == 401, str(r.status_code))
    check("401 code=invalid_token",
          r.json().get("error", {}).get("code") == "invalid_token")

    r = client.post("/tasks", json=payload, headers={
        "Authorization": f"Bearer {make_token(alg='HS256')}"})
    check("alg=HS256 -> 401", r.status_code == 401, str(r.status_code))

    print("== HTTP: fail-closed wenn BACKEND_APP_ID fehlt ==")
    app2 = create_app(settings=Settings(backend_app_id="", region="x"),
                      validator=None)
    client2 = TestClient(app2)
    r = client2.post("/tasks", json=payload,
                     headers={"Authorization": f"Bearer {make_token()}"})
    check("ohne BACKEND_APP_ID -> 401 fail-closed", r.status_code == 401,
          str(r.status_code))
    check("401 code=auth_not_configured",
          r.json().get("error", {}).get("code") == "auth_not_configured")


def main():
    unit_checks()
    http_checks()
    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE AUTH-CHECKS GRUEN")


if __name__ == "__main__":
    main()
