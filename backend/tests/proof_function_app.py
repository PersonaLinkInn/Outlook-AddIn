"""Funktionaler Nachweis: Azure-Functions-Huelle (function_app.py).

Beweist OHNE Azure-Login:
  1. function_app importiert und konstruiert eine echte ``func.FunctionApp`` mit
     genau EINER explizit registrierten Catch-all-Route ueber der FastAPI-App
     (AuthLevel ANONYMOUS, Methoden GET/POST/OPTIONS).
  2. ROUTE-TEMPLATE-CHECK (genau der Check, der den 503-Bug vorab gefangen
     haette): das Catch-all-Template traegt KEINEN fuehrenden Slash und ergibt
     mit dem Functions-Default-routePrefix ``api`` das gueltige ``api/{*route}``
     -- NIE ``api//{*route}`` (doppelter Slash -> Host registriert die Route
     nicht -> /api/health 503). Die bequeme ``AsgiFunctionApp`` registrierte
     frueher ``/{*route}`` mit fuehrendem Slash und erzeugte genau dieses ``//``.
  3. Der ``_StripRoutePrefix``-Shim macht die Runbook-Smoke-URL ``/api/health``
     real erreichbar (200) ueber den ECHTEN registrierten Handler, waehrend
     geschuetzte Routen die App-eigene Auth-Middleware durchlaufen (401
     fail-closed ohne BACKEND_AUDIENCE) und ein OPTIONS-Preflight die
     CORS-Middleware erreicht (200 + Access-Control-Allow-Origin).

Braucht ``pip install azure-functions`` (Hüllen-Abhaengigkeit, requirements.txt).
Fehlt das Paket, wird der Nachweis klar als SKIP markiert -- nichts erfunden.

Aufruf:  python backend/tests/proof_function_app.py
"""
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("SERVICE_REGION", "germanywestcentral")
os.environ.pop("AUTH_DISABLED", None)   # Auth NICHT umgehen: fail-closed beweisen.

FAILS = []


# Functions-Default-routePrefix (host.json setzt keinen abweichenden -> 'api').
ROUTE_PREFIX = "api"


def check(name, cond, detail=""):
    print(f"  [{'OK  ' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)


def catch_all_route(fns):
    """Functions-Route-Template der httpTrigger-Catch-all -- robust ohne
    Index-Annahme (sucht ueber ALLE Funktionen; seit T9a gibt es zusaetzlich
    den queueTrigger-Worker)."""
    for fn in fns:
        for b in fn.get_bindings():
            d = b.get_dict_repr()
            if d.get("type") == "httpTrigger":
                return d.get("route")
    return None


def binding_of(fns, binding_type):
    """(function, binding-dict) der ersten Funktion mit dem Binding-Typ."""
    for fn in fns:
        for b in fn.get_bindings():
            d = b.get_dict_repr()
            if d.get("type") == binding_type:
                return fn, d
    return None, None


def main():
    try:
        import azure.functions as func
    except ImportError:
        print("SKIP: azure-functions nicht installiert "
              "(pip install azure-functions) -- Huellen-Nachweis uebersprungen.")
        return

    import backend.function_app as fa

    print("== Konstruktion FunctionApp (explizite Catch-all-Route) ==")
    check("app ist func.FunctionApp", isinstance(fa.app, func.FunctionApp))
    fns = fa.app.get_functions()
    check("genau zwei Funktionen (HTTP-Catch-all + notifications_worker, T9a)",
          len(fns) == 2, str(len(fns)))
    route = catch_all_route(fns)
    _, binding = binding_of(fns, "httpTrigger")
    check("HTTP-Catch-all vorhanden", binding is not None)
    check("AuthLevel ANONYMOUS",
          str(binding.get("authLevel")).lower().endswith("anonymous"),
          str(binding.get("authLevel")))
    methods = [str(m).rsplit(".", 1)[-1].upper() for m in (binding.get("methods") or [])]
    check("OPTIONS-Methode registriert (CORS-Preflight)", "OPTIONS" in methods, str(methods))

    print("== Queue-Worker (T9a: Webhook-202-Entkopplung) ==")
    _, qb = binding_of(fns, "queueTrigger")
    check("queueTrigger registriert", qb is not None)
    check("Queue-Name = emailassist-notifications",
          (qb or {}).get("queueName") == "emailassist-notifications",
          str((qb or {}).get("queueName")))
    check("Connection = AzureWebJobsStorage",
          (qb or {}).get("connection") == "AzureWebJobsStorage",
          str((qb or {}).get("connection")))

    print("== Route-Template-Check (haette den //-503-Bug vorab gefangen) ==")
    # Effektives Host-Template = routePrefix + '/' + Catch-all-Template.
    effective = ROUTE_PREFIX.rstrip("/") + "/" + (route or "")
    check("Catch-all OHNE fuehrenden Slash", not (route or "").startswith("/"), repr(route))
    check("KEIN doppelter Slash im effektiven Template", "//" not in effective, effective)
    check("effektives Template == api/{*route}", effective == "api/{*route}", effective)

    print("== Routing durch den ECHTEN registrierten Handler (http_app_func) ==")

    async def call(path, method="GET", headers=None):
        req = func.HttpRequest(method=method, url="https://host" + path,
                               headers=headers or {}, params={}, route_params={}, body=b"")
        # fa.http_app_func ist der real registrierte Catch-all-Handler (ueber
        # AsgiMiddleware + _StripRoutePrefix-Shim) -- end-to-end, nicht nachgebaut.
        resp = await fa.http_app_func(req, None)
        return resp

    async def run():
        r = await call("/api/health")
        body = r.get_body().decode("utf-8")
        check("GET /api/health -> 200 (Runbook-Smoke)", r.status_code == 200, str(r.status_code))
        check("health region germanywestcentral", "germanywestcentral" in body)
        r2 = await call("/api/draft", method="POST")
        check("POST /api/draft ohne Token -> 401 fail-closed", r2.status_code == 401, str(r2.status_code))
        r3 = await call("/health")
        check("GET /health (ohne Prefix) -> 200", r3.status_code == 200, str(r3.status_code))
        r4 = await call("/api/draft", method="OPTIONS",
                        headers={"Origin": "https://localhost:3000",
                                 "Access-Control-Request-Method": "POST",
                                 "Access-Control-Request-Headers": "authorization"})
        acao = r4.headers.get("access-control-allow-origin")
        check("OPTIONS /api/draft Preflight erreicht CORS-Middleware",
              r4.status_code == 200 and acao is not None,
              f"status={r4.status_code} ACAO={acao}")

    asyncio.run(run())

    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE HUELLEN-CHECKS GRUEN")


if __name__ == "__main__":
    main()
