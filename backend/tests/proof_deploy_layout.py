"""Funktionaler Nachweis: das ECHTE Deploy-Layout (Staging) startet fehlerfrei.

Der frueher gebrochene Punkt: der vorige Proof importierte IM Paket
(``backend.function_app`` mit Repo-Wurzel auf sys.path) und hat dadurch den
Import-Bruch des ABGEFLACHTEN Deploys NICHT gesehen. Beim Publish aus ``backend/``
lagen die Backend-Module flach im wwwroot-Root -> ``from .config import ...``
brach ("attempted relative import with no known parent package") -> Function-
Indexing-Fehler -> Host-Restart-Loop.

Dieser Proof stellt die Functions-Runtime-Sicht nach:
  1. baut das Staging (build_deploy.ps1) -> wwwroot-Layout in backend/.deploy/,
  2. startet einen SEPARATEN Prozess, dessen sys.path NUR das Staging-Root
     enthaelt (Repo-Wurzel und backend/-Quelle sind NICHT auf dem Pfad -- genau
     so sieht es der Worker),
  3. dort: ``import function_app`` laedt fehlerfrei, ``backend`` und ``engine``
     loesen als ECHTE Pakete AUS DEM STAGING auf, die ``func.FunctionApp`` mit
     der explizit registrierten Catch-all-Route wird konstruiert, das
     Route-Template traegt KEINEN fuehrenden Slash (-> 'api/{*route}', nie das
     503-ausloesende 'api//{*route}'), und ueber den ECHTEN registrierten
     Handler liefert
        GET  /api/health           -> 200 (Runbook-Smoke)
        POST /api/draft (ohne Tok) -> 401 (fail-closed)
        OPTIONS /api/draft         -> 200 + CORS-Header (Preflight an Middleware)
     Waere irgendein Import flach gebrochen, schluege Schritt 3 mit ImportError
     fehl -- den haetten wir damit VOR dem Deploy gefangen.

Braucht ``azure-functions`` + ``fastapi`` (requirements.txt). Fehlen sie, klarer
SKIP -- nichts erfunden.

Aufruf:  python backend/tests/proof_deploy_layout.py
"""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
STAGING = BACKEND_DIR / ".deploy"


# Inner-Skript: laeuft IM Staging-Root mit isoliertem sys.path. Bewusst KEIN
# sys.path.insert auf Repo-Wurzel -- exakt die Runtime-Sicht.
_INNER = r'''
import os, sys, asyncio
from pathlib import Path

HERE = Path(__file__).resolve().parent          # = Staging-Root (wwwroot)
REPO_ROOT = Path(os.environ["PROOF_REPO_ROOT"]).resolve()
BACKEND_SRC = Path(os.environ["PROOF_BACKEND_SRC"]).resolve()

FAILS = []
def check(name, cond, detail=""):
    print(f"  [{'OK  ' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)

print("== Isolation: sys.path wie die Functions-Runtime ==")
print("  CWD            =", os.getcwd())
print("  sys.path[0]    =", sys.path[0])
norm = lambda p: os.path.normcase(os.path.normpath(str(p)))
check("sys.path[0] == Staging-Root", norm(sys.path[0]) == norm(HERE), sys.path[0])
on_path = {norm(p) for p in sys.path if p}
check("Repo-Wurzel NICHT auf sys.path", norm(REPO_ROOT) not in on_path)
check("backend/-Quelle NICHT auf sys.path", norm(BACKEND_SRC) not in on_path)

try:
    import azure.functions as func
except ImportError as e:
    print("SKIP_INNER: azure-functions nicht installiert --", e)
    sys.exit(42)

ROUTE_PREFIX = "api"          # Functions-Default (host.json setzt keinen abweichenden)

def catch_all_route(fns):
    # Sucht ueber ALLE Funktionen (seit T9a: HTTP-Catch-all + queueTrigger-Worker).
    for fn in fns:
        for b in fn.get_bindings():
            d = b.get_dict_repr()
            if d.get("type") == "httpTrigger":
                return d.get("route")
    return None

print("== Import des Entry-Points im abgeflachten-sicheren Layout ==")
from fastapi import FastAPI
import function_app as fa                      # <- bricht, falls Imports flach waeren
check("function_app importiert", True)
import backend, engine
check("backend ist ECHTES Paket aus Staging",
      norm(Path(backend.__file__).parent).startswith(norm(HERE)),
      backend.__file__)
check("engine ist ECHTES Paket aus Staging",
      norm(Path(engine.__file__).parent).startswith(norm(HERE)),
      engine.__file__)
# backend/__init__.py macht 'from .app import app' -> traegt ALLE paket-relativen
# Importe (from .config/.auth/.errors/.knowledge/.schemas) UND 'from engine import ...'.
# Dass fastapi_app eine FastAPI-Instanz ist, beweist: alle diese Importe loesten auf.
check("from backend.app import app aufgeloest (relative + engine-Importe ok)",
      isinstance(fa.fastapi_app, FastAPI))
check("app ist func.FunctionApp", isinstance(fa.app, func.FunctionApp))

fns = fa.app.get_functions()
check("genau zwei Funktionen (HTTP-Catch-all + notifications_worker, T9a)",
      len(fns) == 2, str(len(fns)))
route = catch_all_route(fns)
binding = next(b.get_dict_repr()
               for fn in fns for b in fn.get_bindings()
               if b.get_dict_repr().get("type") == "httpTrigger")
check("AuthLevel ANONYMOUS",
      str(binding.get("authLevel")).lower().endswith("anonymous"),
      str(binding.get("authLevel")))
methods = [str(m).rsplit(".", 1)[-1].upper() for m in (binding.get("methods") or [])]
check("OPTIONS-Methode registriert (CORS-Preflight)", "OPTIONS" in methods, str(methods))

print("== Route-Template-Check (haette den //-503-Bug vorab gefangen) ==")
effective = ROUTE_PREFIX.rstrip("/") + "/" + (route or "")
check("Catch-all OHNE fuehrenden Slash", not (route or "").startswith("/"), repr(route))
check("KEIN doppelter Slash im effektiven Template", "//" not in effective, effective)
check("effektives Template == api/{*route}", effective == "api/{*route}", effective)

print("== Routing durch den ECHTEN registrierten Handler (http_app_func) ==")

async def call(path, method="GET", headers=None):
    req = func.HttpRequest(method=method, url="https://host" + path,
                           headers=headers or {}, params={}, route_params={}, body=b"")
    return await fa.http_app_func(req, None)

async def run():
    r = await call("/api/health")
    body = r.get_body().decode("utf-8")
    check("GET /api/health -> 200 (Runbook-Smoke)", r.status_code == 200, str(r.status_code))
    check("health region germanywestcentral", "germanywestcentral" in body)
    r2 = await call("/api/draft", method="POST")
    check("POST /api/draft ohne Token -> 401 fail-closed", r2.status_code == 401, str(r2.status_code))
    r3 = await call("/api/draft", method="OPTIONS",
                    headers={"Origin": "https://localhost:3000",
                             "Access-Control-Request-Method": "POST",
                             "Access-Control-Request-Headers": "authorization"})
    acao = r3.headers.get("access-control-allow-origin")
    check("OPTIONS /api/draft Preflight erreicht CORS-Middleware",
          r3.status_code == 200 and acao is not None,
          f"status={r3.status_code} ACAO={acao}")

asyncio.run(run())

print()
if FAILS:
    print(f"INNER-ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
    sys.exit(1)
print("INNER-ERGEBNIS: ALLE CHECKS GRUEN (isoliertes Staging-Layout)")
sys.exit(0)
'''


def main():
    # 1) Staging frisch bauen (reproduzierbar; kein Azure-Login).
    print("== build_deploy.ps1: Staging-Layout erzeugen ==")
    build = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(BACKEND_DIR / "build_deploy.ps1")],
        capture_output=True, text=True)
    print(build.stdout.rstrip())
    if build.returncode != 0:
        print(build.stderr.rstrip())
        print("ERGEBNIS: build_deploy.ps1 fehlgeschlagen")
        sys.exit(1)

    if not (STAGING / "function_app.py").is_file():
        print("ERGEBNIS: Staging unvollstaendig (kein function_app.py im Root)")
        sys.exit(1)

    # 2) Inner-Skript IN den Staging-Root legen, damit dessen Verzeichnis
    #    (= Staging-Root) zu sys.path[0] wird -- genau die wwwroot-Sicht.
    inner_path = STAGING / "_isolated_layout_check.py"
    inner_path.write_text(textwrap.dedent(_INNER), encoding="utf-8")

    # 3) Isolierter Subprozess: KEIN PYTHONPATH (sonst koennten Repo-Pfade
    #    reinleaken). cwd = Staging-Root wie wwwroot zur Laufzeit.
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("AUTH_DISABLED", None)            # Auth NICHT umgehen -> 401 beweisen
    env["SERVICE_REGION"] = "germanywestcentral"
    env["PROOF_REPO_ROOT"] = str(REPO_ROOT)
    env["PROOF_BACKEND_SRC"] = str(BACKEND_DIR)

    print()
    proc = subprocess.run([sys.executable, str(inner_path)],
                          cwd=str(STAGING), env=env,
                          capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    if proc.stderr.strip():
        sys.stderr.write(proc.stderr)

    if proc.returncode == 42:
        print("SKIP: azure-functions nicht installiert -- Layout-Nachweis uebersprungen.")
        return
    print()
    if proc.returncode != 0:
        print("ERGEBNIS: DEPLOY-LAYOUT-NACHWEIS FEHLGESCHLAGEN")
        sys.exit(1)
    print("ERGEBNIS: DEPLOY-LAYOUT GRUEN -- isolierter Staging-Import + Routing belegt")


if __name__ == "__main__":
    main()
