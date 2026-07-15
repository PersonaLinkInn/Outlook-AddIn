"""Azure-Functions-Huelle (Python v2-Programmiermodell) fuer den Backend-Service.

Exponiert die fertige FastAPI-ASGI-App (``backend.app:app``) ueber eine
``AsgiFunctionApp`` als Catch-all-HTTP-Trigger. ALLE FastAPI-Routen (/health,
/draft, /summary, /categorize, /tasks) sind damit erreichbar.

DEPLOY-LAYOUT (entscheidend, der frueher gebrochene Punkt):
  Diese Datei ist der Entry-Point und liegt im WURZELVERZEICHNIS des deployten
  wwwroot. Daneben (NICHT abgeflacht) liegen ZWEI echte Pakete als Unterordner:
      wwwroot/function_app.py     <- diese Datei
      wwwroot/host.json
      wwwroot/requirements.txt
      wwwroot/backend/__init__.py , app.py, config.py, auth.py, ...
      wwwroot/engine/__init__.py  , draft.py, llm.py, rag.py, ...
  Weil ``backend/`` ein echtes Paket bleibt, loesen die paket-relativen Importe
  in ``backend/app.py`` (``from .config import ...``) und der absolute Import
  ``from engine import ...`` durchgaengig auf. KEIN sys.modules-Paketkontext-Shim
  mehr noetig (der hielt in der echten Functions-Runtime nicht). Dieses Layout
  erzeugt ``build_deploy.ps1`` reproduzierbar in ``backend/.deploy/``; publish
  erfolgt AUS dem Staging, NICHT mehr aus ``backend/``.

ROUTE-TEMPLATE (der zuletzt gebrochene Punkt, EMPIRISCH verifiziert):
  Die bequeme Auto-Registrierung ``func.AsgiFunctionApp(app=...)`` registriert
  die Catch-all-Route mit FUEHRENDEM Slash als ``/{*route}``. Mit dem
  Functions-Default-``routePrefix=api`` (host.json setzt keinen abweichenden)
  baut der Host daraus ``api`` + ``/{*route}`` = ``api//{*route}`` -> DOPPELTER
  Slash -> der Host lehnt die Route ab ("The route template separator character
  '/' cannot appear consecutively") und registriert sie NICHT -> /api/health 503.
  Deshalb registrieren wir die Catch-all EXPLIZIT mit ``route="{*route}"``
  (OHNE fuehrenden Slash). Daraus wird ``api`` + ``{*route}`` = ``api/{*route}``
  -> gueltig, Host registriert die Route.

ROUTEN-PFAD (wichtig, mit Runbook abgeglichen, EMPIRISCH verifiziert):
  Die azure-functions-ASGI-Bruecke (``AsgiMiddleware``) reicht den VOLLEN Pfad
  inkl. ``/api`` an die ASGI-App durch (sie strippt NICHT). FastAPI kennt aber
  nur ``/health``, ``/draft`` usw. -> ohne Gegenmassnahme liefe ``/api/health``
  in einen FastAPI-404. Daher entfernt der ASGI-Shim ``_StripRoutePrefix`` den
  ``/api``-Prefix, bevor FastAPI ihn sieht. Ergebnis:
      externe URL  https://<host>/api/health  ->  FastAPI ``/health``   (200)
      externe URL  https://<host>/api/draft   ->  FastAPI ``/draft``    usw.
  Das deckt sich exakt mit Schritt 6 des Deploy-Runbooks (``/api/health``),
  OHNE die FastAPI-Routen zu aendern.

AUTH-LEVEL = ANONYMOUS (bewusst):
  Die App validiert Entra-Tokens selbst (backend/auth.py, Token-Contract Sec.2).
  Eine zusaetzliche Functions-Level-Key-Auth wuerde das Add-in-Token-Modell
  brechen und gehoert NICHT hierher. /health bleibt damit oeffentlich erreichbar
  (so wie es der Smoke-Test braucht), alle anderen Routen schuetzt die
  App-eigene Middleware.
"""
import azure.functions as func

from backend.app import app as fastapi_app
from backend.notifications import NOTIFICATIONS_QUEUE_NAME

# Functions-Default-routePrefix (host.json). Eingehende Pfade tragen diesen
# Prefix; FastAPI kennt die Routen aber ohne ihn.
_ROUTE_PREFIX = "/api"


class _StripRoutePrefix:
    """ASGI-Shim: entfernt den Functions-routePrefix ('/api') aus scope['path'],
    bevor die FastAPI-App ihn sieht. Haelt die externe URL .../api/<route>
    (Runbook) erreichbar, OHNE die FastAPI-Routen zu aendern. Reicht alle
    Nicht-http/websocket-Ereignisse (z. B. lifespan) unveraendert durch."""

    def __init__(self, app, prefix: str = _ROUTE_PREFIX):
        self._app = app
        self._prefix = prefix

    async def __call__(self, scope, receive, send):
        if scope.get("type") in ("http", "websocket"):
            path = scope.get("path", "")
            if path == self._prefix:
                scope = {**scope, "path": "/"}
            elif path.startswith(self._prefix + "/"):
                scope = {**scope, "path": path[len(self._prefix):]}
        await self._app(scope, receive, send)


# Explizite Catch-all-Registrierung. Der v2-Worker entdeckt dieses 'app'-Objekt
# (func.FunctionApp). Die ASGI-Bruecke ueberspannt den _StripRoutePrefix-Shim
# (sieht weiterhin den vollen Pfad inkl. /api; der Shim entfernt ihn fuer FastAPI).
app = func.FunctionApp()
_bridge = func.AsgiMiddleware(_StripRoutePrefix(fastapi_app))


@app.route(
    route="{*route}",                       # KEIN fuehrender Slash -> 'api/{*route}', kein '//'.
    methods=[func.HttpMethod.GET, func.HttpMethod.POST, func.HttpMethod.PUT,
             func.HttpMethod.OPTIONS],       # PUT: /settings (Schreibstil-Ablage, L2).
    auth_level=func.AuthLevel.ANONYMOUS,    # App macht eigene Entra-Validierung (s. o.).
)
async def http_app_func(req: func.HttpRequest, context: func.Context) -> func.HttpResponse:
    # OPTIONS muss dabei sein: CORS-Preflight der FastAPI-CORSMiddleware muss die App erreichen.
    return await _bridge.handle_async(req, context)


# ---------------------------------------------------------------------------
# T9a: Worker der server-seitigen Auto-Kategorisierung. Der Webhook
# (/api/notifications) quittiert 202 sofort und legt validierte Items in die
# Queue; HIER laeuft danach Graph-Load -> Triage -> Kategorie-PATCH (mit
# If-Match/412-Retry, T9b). Verarbeitungsfehler werfen bewusst weiter ->
# Functions-Retry (dequeueCount) + Poison-Queue. Der Listener legt die Queue
# bei Bedarf selbst an. Lokales `func start` braucht dafuer Azurite bzw.
# AzureWebJobsStorage=UseDevelopmentStorage=true.
# ---------------------------------------------------------------------------
_worker_state: dict = {}


def _worker_settings():
    """Settings einmal pro Worker-Prozess (Key-Vault-Resolver cachen nur Erfolge)."""
    if "settings" not in _worker_state:
        from backend.config import load_settings
        _worker_state["settings"] = load_settings()
    return _worker_state["settings"]


@app.function_name(name="notifications_worker")
@app.queue_trigger(arg_name="msg", queue_name=NOTIFICATIONS_QUEUE_NAME,
                   connection="AzureWebJobsStorage")
def notifications_worker(msg: func.QueueMessage) -> None:
    from engine import categorize_mail

    from backend.graph_client import AppOnlyGraphClient
    from backend.notifications import process_queue_message

    settings = _worker_settings()
    if not settings.notifications_processing_enabled:
        # Defense-in-Depth: Feature-Gate gilt auch fuer bereits eingereihte Items.
        return
    process_queue_message(msg.get_body().decode("utf-8"),
                          AppOnlyGraphClient(), categorize_mail,
                          settings.engine_cfg())
