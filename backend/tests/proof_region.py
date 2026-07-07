"""Proof (WC-2): /health gibt die echte Region aus der Env-Var REGION zurueck.

Abgleich mit WC-1: Bicep setzt das App-Setting REGION (z. B. germanywestcentral);
config.load_settings() liest REGION (Vorrang) -> SERVICE_REGION (Bestand) ->
Default "local-dev". Dieser Proof faehrt /health real durch den ASGI-Stack und
prueft alle drei Faelle. Kein Netz, kein Secret, kein Azure-Login noetig.

Lauf:  python backend/tests/proof_region.py
"""
import os
import sys

# Repo-Root in den Pfad (damit "backend"/"engine" als Pakete importierbar sind).
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

# /health ist auth-frei; AUTH_DISABLED haelt den Rest des Stacks ruhig.
os.environ["AUTH_DISABLED"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app import create_app  # noqa: E402
from backend.config import load_settings  # noqa: E402

_fails = []


def check(name, cond, got):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name}  (got: {got!r})")
    if not cond:
        _fails.append(name)


def health_region(env):
    """Setzt die Region-relevanten Env-Vars exakt auf `env` und liest /health."""
    for key in ("REGION", "SERVICE_REGION"):
        os.environ.pop(key, None)
    for k, v in env.items():
        os.environ[k] = v
    # load_settings() bei jedem Lauf neu -> frische Env-Aufloesung.
    app = create_app(settings=load_settings())
    r = TestClient(app).get("/health")
    return r.status_code, r.json()


def main():
    print("== WC-2: /health Region aus Env REGION (Abgleich WC-1) ==")

    code, body = health_region({"REGION": "germanywestcentral"})
    check("REGION gesetzt -> 200", code == 200, code)
    check("REGION=germanywestcentral -> /health region",
          body.get("region") == "germanywestcentral", body.get("region"))
    check("/health status ok", body.get("status") == "ok", body.get("status"))

    code, body = health_region({})
    check("ohne Env -> Default local-dev",
          body.get("region") == "local-dev", body.get("region"))

    # Bestand: SERVICE_REGION wird weiter als Fallback akzeptiert.
    code, body = health_region({"SERVICE_REGION": "germanywestcentral"})
    check("SERVICE_REGION (Bestand) -> Fallback greift",
          body.get("region") == "germanywestcentral", body.get("region"))

    # Precedence: REGION schlaegt SERVICE_REGION.
    code, body = health_region({"REGION": "germanywestcentral",
                                "SERVICE_REGION": "altregion"})
    check("REGION hat Vorrang vor SERVICE_REGION",
          body.get("region") == "germanywestcentral", body.get("region"))

    print()
    if _fails:
        print(f"FEHLER: {len(_fails)} Check(s) rot: {', '.join(_fails)}")
        sys.exit(1)
    print("Alle Region-Checks gruen.")
    sys.exit(0)


if __name__ == "__main__":
    main()
