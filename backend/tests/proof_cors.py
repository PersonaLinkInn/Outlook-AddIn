"""Funktionaler Nachweis (WS2-3): CORS fuer den Add-in-Origin.

Faehrt reale Requests durch den FastAPI-Stack (Starlette TestClient), inkl. der
CORSMiddleware, und prueft:
  1. Preflight (OPTIONS) gegen /health UND /draft vom Origin https://localhost:3000
     -> 200/204 mit Access-Control-Allow-Origin/-Methods/-Headers (Authorization!).
  2. Echter Cross-Origin-Call (GET /health, POST /draft) vom Add-in-Origin
     -> Antwort traegt Access-Control-Allow-Origin == Add-in-Origin.
  3. expose_headers: X-Correlation-ID ist cross-origin lesbar.
  4. Fremder Origin -> KEIN Access-Control-Allow-Origin (keine Wildcard).
  5. Prod-EU-Origin per Env (CORS_ALLOWED_ORIGINS) konfigurierbar -> erlaubt.
  6. Wildcard '*' in der Env wird verworfen (DSGVO/Sicherheit).

Auth wird per AUTH_DISABLED umgangen; Preflight ist ohnehin auth-exempt. Der
LLM-Call wird gepatcht, damit /draft ohne ANTHROPIC_API_KEY real durchlaeuft.

Aufruf:  python backend/tests/proof_cors.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

os.environ["AUTH_DISABLED"] = "true"
os.environ.setdefault("SERVICE_REGION", "germanywestcentral")

from fastapi.testclient import TestClient  # noqa: E402

import engine.draft as edraft              # noqa: E402
from backend.app import create_app         # noqa: E402
from backend.config import load_settings   # noqa: E402

ADDIN_ORIGIN = "https://localhost:3000"
FOREIGN_ORIGIN = "https://evil.example.com"
PROD_ORIGIN = "https://addin.contoso-eu.de"

FAILS = []


def check(name, cond, detail=""):
    status = "OK  " if cond else "FAIL"
    if not cond:
        FAILS.append(name)
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


def fake_llm_draft(cfg, system, user_msg, max_tokens=1200, timeout=90):
    return json.dumps({
        "kategorie": "erstanfrage", "dringlichkeit": "normal",
        "antwort_noetig": True, "zusammenfassung": ["x"],
        "varianten": [{"betreff": "Betreff", "antwort": "Antwort"}]})


def _aco(resp):
    """Access-Control-Allow-Origin (case-insensitive über httpx-Header)."""
    return resp.headers.get("access-control-allow-origin")


def main():
    edraft.llm_complete = fake_llm_draft
    app = create_app()
    client = TestClient(app)

    print("== 1. Preflight (OPTIONS) /health vom Add-in-Origin ==")
    r = client.options("/health", headers={
        "Origin": ADDIN_ORIGIN,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization,content-type"})
    check("preflight /health 200/204", r.status_code in (200, 204), str(r.status_code))
    check("preflight /health ACAO==add-in", _aco(r) == ADDIN_ORIGIN, _aco(r))
    allow_methods = (r.headers.get("access-control-allow-methods") or "").upper()
    check("preflight /health erlaubt GET", "GET" in allow_methods, allow_methods)
    allow_headers = (r.headers.get("access-control-allow-headers") or "").lower()
    check("preflight /health erlaubt Authorization",
          "authorization" in allow_headers, allow_headers)

    print("== 2. Preflight (OPTIONS) /draft vom Add-in-Origin (POST) ==")
    r = client.options("/draft", headers={
        "Origin": ADDIN_ORIGIN,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type"})
    check("preflight /draft 200/204", r.status_code in (200, 204), str(r.status_code))
    check("preflight /draft ACAO==add-in", _aco(r) == ADDIN_ORIGIN, _aco(r))
    am = (r.headers.get("access-control-allow-methods") or "").upper()
    check("preflight /draft erlaubt POST", "POST" in am, am)
    ah = (r.headers.get("access-control-allow-headers") or "").lower()
    check("preflight /draft erlaubt Authorization+Content-Type",
          "authorization" in ah and "content-type" in ah, ah)

    print("== 3. Echter Cross-Origin GET /health ==")
    r = client.get("/health", headers={"Origin": ADDIN_ORIGIN})
    check("GET /health 200", r.status_code == 200, str(r.status_code))
    check("GET /health ACAO==add-in", _aco(r) == ADDIN_ORIGIN, _aco(r))
    expose = (r.headers.get("access-control-expose-headers") or "").lower()
    check("expose-headers enthaelt X-Correlation-ID",
          "x-correlation-id" in expose, expose)
    check("X-Correlation-ID tatsaechlich gesetzt",
          bool(r.headers.get("x-correlation-id")))

    print("== 4. Echter Cross-Origin POST /draft ==")
    r = client.post("/draft", headers={"Origin": ADDIN_ORIGIN}, json={
        "mail": {"von": "a@b.de", "betreff": "Test", "body": "Hallo"},
        "options": {"mode": "reply"}})
    check("POST /draft 200", r.status_code == 200, str(r.status_code))
    check("POST /draft ACAO==add-in", _aco(r) == ADDIN_ORIGIN, _aco(r))
    check("POST /draft ki_generiert=true", r.json().get("ki_generiert") is True)

    print("== 5. Fremder Origin -> KEINE CORS-Freigabe (keine Wildcard) ==")
    r = client.get("/health", headers={"Origin": FOREIGN_ORIGIN})
    check("fremder Origin: kein ACAO", _aco(r) is None, str(_aco(r)))
    r = client.options("/draft", headers={
        "Origin": FOREIGN_ORIGIN,
        "Access-Control-Request-Method": "POST"})
    check("fremder Origin Preflight: ACAO != Origin", _aco(r) != FOREIGN_ORIGIN,
          str(_aco(r)))

    print("== 6. Prod-EU-Origin per Env konfigurierbar ==")
    os.environ["CORS_ALLOWED_ORIGINS"] = f"{ADDIN_ORIGIN},{PROD_ORIGIN}"
    try:
        app2 = create_app(settings=load_settings())
        c2 = TestClient(app2)
        r = c2.get("/health", headers={"Origin": PROD_ORIGIN})
        check("Prod-Origin erlaubt (ACAO==prod)", _aco(r) == PROD_ORIGIN, _aco(r))
        r = c2.get("/health", headers={"Origin": ADDIN_ORIGIN})
        check("Dev-Origin weiterhin erlaubt", _aco(r) == ADDIN_ORIGIN, _aco(r))
    finally:
        del os.environ["CORS_ALLOWED_ORIGINS"]

    print("== 7. Wildcard '*' in Env wird verworfen (DSGVO/Sicherheit) ==")
    os.environ["CORS_ALLOWED_ORIGINS"] = f"*,{ADDIN_ORIGIN}"
    try:
        s = load_settings()
        check("'*' nicht in cors_origins", "*" not in s.cors_origins,
              str(s.cors_origins))
        check("Add-in-Origin bleibt erhalten", ADDIN_ORIGIN in s.cors_origins,
              str(s.cors_origins))
        app3 = create_app(settings=s)
        c3 = TestClient(app3)
        r = c3.get("/health", headers={"Origin": FOREIGN_ORIGIN})
        check("trotz '*'-Versuch: fremder Origin abgelehnt", _aco(r) is None,
              str(_aco(r)))
    finally:
        del os.environ["CORS_ALLOWED_ORIGINS"]

    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE CORS-CHECKS GRUEN")


if __name__ == "__main__":
    main()
