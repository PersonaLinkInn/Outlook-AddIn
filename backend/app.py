"""FastAPI-ASGI-App (WS-2) -- exponiert engine/ ueber HTTP.

Endpunkte: POST /draft /summary /categorize /tasks, GET /health.
- pydantic-Schemas spiegeln WS-1 (backend.schemas).
- Token-Validierung nach graph/Token-Contract.md Sec.2 (backend.auth) als
  Middleware; /health ist ausgenommen.
- Strukturierte Fehler {error:{code,message}}; 429 der Engine wird sauber
  durchgereicht; Timeouts gesetzt.
- KEINE Mail-Inhalte, KEINE Token/Claims in Logs (nur Korrelations-ID).

Die fertige App liegt in ``app``; WS-3 hostet sie via uvicorn ODER als Azure
Function/Container (Hosting-Wrapper NICHT in diesem Revier).
"""
from __future__ import annotations

import json
import logging
import os
import socket
import urllib.error
import uuid

from fastapi import BackgroundTasks, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from starlette.middleware.base import BaseHTTPMiddleware

from engine import (analyze_and_draft, analyze_style, categorize_mail,
                    extract_tasks, summarize_thread)

from .notifications import (accept_notifications, build_validation_response,
                            process_all, serialize_notification)

from .auth import (InvalidTokenError, MissingScopeError, TokenValidator,
                   build_validator)
from .config import Settings, in_cloud_runtime, load_settings
from .errors import ApiError, error_response
from .knowledge import load_knowledge
from .schemas import (CategorizeRequest, CategorizeResponse, DraftRequest,
                      DraftResponse, HealthResponse, Mode, StyleProfileRequest,
                      StyleProfileResponse, StyleSettingsRequest,
                      StyleSettingsResponse, SummaryRequest, SummaryResponse,
                      TasksRequest, TasksResponse)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("backend")

# /notifications ist bewusst von der Entra-Bearer-Pruefung ausgenommen: Microsoft
# Graph ruft den Webhook OHNE unser Backend-Token auf. Die Authentizitaet sichert
# stattdessen der clientState-Vergleich (Secret aus Key Vault) in notifications.py.
EXEMPT_PATHS = {"/health", "/", "/docs", "/openapi.json", "/redoc", "/notifications"}


# --------------------------------------------------------------------------- #
# Engine-Aufruf mit Fehler-/Timeout-/429-Mapping (kein Mail-Inhalt ins Log)
# --------------------------------------------------------------------------- #
def call_engine(correlation_id: str, fn, *args, **kwargs):
    """Ruft eine Engine-Funktion und uebersetzt Fehler in ApiError.

    429 der Engine wird sauber als 429 (mit Retry-After) durchgereicht.
    """
    try:
        return fn(*args, **kwargs)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            log.warning("Engine 429 (rate limited) cid=%s", correlation_id)
            raise ApiError(429, "rate_limited",
                           "Upstream-Ratenlimit erreicht, bitte spaeter erneut "
                           "versuchen.", headers={"Retry-After": "30"})
        log.warning("Engine HTTP-Fehler %s cid=%s", e.code, correlation_id)
        raise ApiError(502, "engine_upstream_error",
                       "Fehler beim KI-Anbieter.") from e
    except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
        log.warning("Engine Timeout/Netzfehler cid=%s", correlation_id)
        raise ApiError(504, "engine_timeout",
                       "Zeitueberschreitung beim KI-Anbieter.") from e
    except json.JSONDecodeError as e:
        log.warning("Engine lieferte kein gueltiges JSON cid=%s", correlation_id)
        raise ApiError(502, "engine_bad_response",
                       "KI-Antwort konnte nicht verarbeitet werden.") from e
    except RuntimeError as e:
        # z. B. fehlende Provider-Konfiguration -- generische Meldung nach aussen.
        # NUR den Exception-TYP loggen (kein voller Text): RuntimeError-Meldungen
        # der Engine koennten Konfigurationsdetails tragen -- konsistent zum
        # sonstigen Muster (type(exc).__name__). (Security-Fix 2026-08-25)
        log.warning("Engine Konfigurationsfehler cid=%s: %s",
                    correlation_id, type(e).__name__)
        raise ApiError(502, "engine_unavailable",
                       "KI-Dienst ist nicht verfuegbar oder nicht konfiguriert.") from e
    except Exception as e:
        # EU-Pfad (azure_ai_inference laeuft ueber das openai-SDK): dessen
        # Exceptions tragen einen ``status_code`` bzw. sind Timeout-/Connection-
        # Fehler -- duck-typed mappen (kein Hard-Import des SDK noetig), damit
        # 429/Timeout auf dem EU-Provider dieselbe saubere Antwort liefern wie
        # der urllib-Anthropic-Pfad. Alles Unbekannte unveraendert weiterreichen.
        status = getattr(e, "status_code", None)
        if status == 429:
            log.warning("Engine 429 (rate limited, SDK-Pfad) cid=%s", correlation_id)
            raise ApiError(429, "rate_limited",
                           "Upstream-Ratenlimit erreicht, bitte spaeter erneut "
                           "versuchen.", headers={"Retry-After": "30"}) from e
        if isinstance(status, int) and status >= 400:
            log.warning("Engine HTTP-Fehler %s (SDK-Pfad) cid=%s", status, correlation_id)
            raise ApiError(502, "engine_upstream_error",
                           "Fehler beim KI-Anbieter.") from e
        if e.__class__.__name__ in ("APITimeoutError", "APIConnectionError"):
            log.warning("Engine Timeout/Netzfehler (SDK-Pfad) cid=%s", correlation_id)
            raise ApiError(504, "engine_timeout",
                           "Zeitueberschreitung beim KI-Anbieter.") from e
        raise


def user_settings_key(request: Request) -> str:
    """Nutzer-Schluessel fuer die server-seitige Settings-Ablage.

    Primaer der ``oid``-Claim (stabile, mandantenweite Objekt-ID) aus dem
    validierten Token, Fallback ``sub``. Laeuft der lokale Dev-Bypass
    (AUTH_DISABLED -> keine Claims), gibt es keinen OID -> stabiler Fallback
    ``local-dev``. Claims werden NIE geloggt (DSGVO-Datenminimierung).
    """
    claims = getattr(request.state, "claims", None) or {}
    uid = (str(claims.get("oid") or claims.get("sub") or "")).strip()
    return uid or "local-dev"


# --------------------------------------------------------------------------- #
# App-Factory
# --------------------------------------------------------------------------- #
def create_app(settings: Settings | None = None,
               validator: TokenValidator | None = None) -> FastAPI:
    """Baut die ASGI-App. ``validator`` kann fuer Tests injiziert werden
    (echte Validierungslogik gegen einen Test-JWKS, ohne echte Secrets)."""
    settings = settings or load_settings()
    if validator is None:
        validator = build_validator(settings)

    cfg = settings.engine_cfg()
    knowledge = load_knowledge(settings.knowledge_path)

    # API-Selbstbeschreibung nur lokal: im Cloud-Betrieb sind /docs, /redoc und
    # /openapi.json abgeschaltet -- die Function ist anonymous erreichbar und
    # wuerde sonst ihr komplettes Schema oeffentlich machen. Cloud-Erkennung
    # hostingunabhaengig (Security-Fix): auch Container/K8s, nicht nur App Service.
    in_cloud = in_cloud_runtime()
    # in_azure = NUR echtes Azure App Service/Functions (WEBSITE_SITE_NAME). Steuert
    # die Azure-Storage-ABHAENGIGEN Features (Notification-Queue, Settings-Store) --
    # bewusst NICHT hostingunabhaengig gemacht, damit ein Container ohne Storage
    # beim Start nicht diese Ressourcen erwartet.
    in_azure = bool(os.environ.get("WEBSITE_SITE_NAME"))
    app = FastAPI(title="EmailAssistant Backend (WS-2)", version="1.0.0",
                  docs_url=None if in_cloud else "/docs",
                  redoc_url=None if in_cloud else "/redoc",
                  openapi_url=None if in_cloud else "/openapi.json")
    app.state.settings = settings
    app.state.validator = validator
    app.state.cfg = cfg
    app.state.knowledge = knowledge
    # Leere Wissensbasis im Cloud-Betrieb LAUT machen (T13): /draft groundet
    # dann ohne KB -- Guardrail 1 (Zeitzusagen NUR aus der KB) laeuft ins Leere.
    if in_cloud and not knowledge:
        log.error("WISSENSBASIS ist LEER (KNOWLEDGE_PATH=%s) -- /draft laeuft "
                  "ohne Faktenquelle. KNOWLEDGE_PATH-App-Setting setzen oder "
                  "wissensbasis.txt mitdeployen.", settings.knowledge_path)

    def current_engine_cfg() -> dict:
        """Engine-cfg mit Selbstheilung (T13): schlug die Key-Vault-Aufloesung
        beim Start transient fehl (leerer Key), wird sie pro Request erneut
        versucht -- die Resolver cachen nur ERFOLGE. Gilt fuer alle Provider mit
        laufzeit-aufgeloestem Key (Anthropic, Bedrock)."""
        c = app.state.cfg
        provider = c.get("ai_provider")
        key_missing = (
            (provider == "anthropic" and not c.get("anthropic_api_key"))
            or (provider == "bedrock" and not c.get("bedrock_api_key"))
        )
        if key_missing:
            c = settings.engine_cfg()
            app.state.cfg = c
        return c
    # Server-seitige Auto-Kategorisierung: die Triage-Funktion + eine Graph-Client-
    # Factory. Tests injizieren einen Fake ueber app.state.graph_client_factory und
    # treiben so die ganze Pipeline durch die Route. Default None -> die Route macht
    # NUR Handshake + clientState-Pruefung + 202 (Verarbeitung Deploy/Consent-gated).
    app.state.categorize_fn = categorize_mail
    app.state.graph_client_factory = None
    if settings.notifications_processing_enabled:
        def _default_graph_factory():
            from .graph_client import AppOnlyGraphClient
            return AppOnlyGraphClient()
        app.state.graph_client_factory = _default_graph_factory

    # T9a: In Azure quittiert der Webhook 202 SOFORT und reicht validierte Items
    # per Storage-Queue an den Worker (function_app.notifications_worker) weiter.
    # Lokal/Tests bleibt der BackgroundTasks-Pfad mit injizierten Fakes.
    # Fail-closed: ist das Feature in Azure scharf, MUSS der Queue-Transport
    # stehen -- der BackgroundTasks-Pfad wuerde dort die 202-Antwort verzoegern
    # (Graph-Timeout -> Retry -> Drossel), s. Gesamtreview 2026-07-07.
    app.state.notification_enqueue = None
    if settings.notifications_processing_enabled and in_azure:
        from .queue_client import build_notification_enqueue
        app.state.notification_enqueue = build_notification_enqueue()

    # L2-Grundlage: server-seitige Ablage der EIGENEN Schreibstil-Einstellungen
    # (Stilprofil + Signatur) des angemeldeten Nutzers, damit der spaeter gated
    # Worker Entwuerfe im Stil des Nutzers erzeugen kann. Lokal/Tests: In-Memory-
    # Fake (kein Azure noetig, von Tests ueberschreibbar). In Azure: Table Storage.
    # Fail-tolerant: scheitert der Azure-Store-Aufbau (RuntimeError), bootet die
    # App weiter mit In-Memory + LAUTEM Log -- die /settings-Route bleibt nutzbar,
    # ohne den restlichen Service (draft/summary/...) mitzureissen.
    from .settings_store import InMemorySettingsStore
    if in_azure:
        try:
            from .settings_store import build_settings_store
            app.state.settings_store = build_settings_store()
        except RuntimeError as e:
            log.error("Settings-Store (Table Storage) nicht verfuegbar (%s) -- "
                      "Fallback auf In-Memory; Schreibstil-Sync nicht persistent.",
                      type(e).__name__)
            app.state.settings_store = InMemorySettingsStore()
    else:
        app.state.settings_store = InMemorySettingsStore()

    if settings.auth_disabled:
        log.warning("AUTH_DISABLED aktiv -- Token-Validierung umgangen. "
                    "NUR fuer lokale Entwicklung/Nachweis zulaessig, NIEMALS "
                    "in EU-Produktion.")
    elif validator is None:
        log.warning("Backend-Audience nicht gesetzt (BACKEND_AUDIENCE/BACKEND_APP_ID) "
                    "-- geschuetzte Endpunkte antworten mit 401 (fail-closed). "
                    "WS-3 liefert die Audience nach.")

    # --- Auth-Middleware (zuerst registriert -> innerhalb von CORS) -------- #
    async def auth_dispatch(request: Request, call_next):
        cid = (request.headers.get("X-Correlation-ID")
               or uuid.uuid4().hex)
        request.state.correlation_id = cid
        request.state.claims = None

        path = request.url.path
        if request.method == "OPTIONS" or path in EXEMPT_PATHS:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = cid
            return response

        if not settings.auth_disabled:
            if validator is None:
                return error_response(401, "auth_not_configured",
                                      "Backend-Authentifizierung ist nicht "
                                      "konfiguriert (BACKEND_AUDIENCE/BACKEND_APP_ID "
                                      "fehlt).", cid)
            authz = request.headers.get("Authorization", "")
            if not authz.lower().startswith("bearer "):
                return error_response(401, "missing_token",
                                      "Authorization: Bearer <token> erforderlich.",
                                      cid, headers={"WWW-Authenticate": "Bearer"})
            token = authz[7:].strip()
            try:
                # Claims bewusst NICHT loggen (DSGVO-Datenminimierung).
                request.state.claims = validator.validate(token)
            except MissingScopeError:
                return error_response(403, "insufficient_scope",
                                      "Erforderlicher Scope 'access_as_user' fehlt.",
                                      cid)
            except InvalidTokenError:
                return error_response(401, "invalid_token",
                                      "Token ungueltig oder abgelaufen.", cid,
                                      headers={"WWW-Authenticate": "Bearer"})

        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=auth_dispatch)
    # --- CORS (zuletzt registriert -> aeusserste Schicht, Preflight zuerst) - #
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["POST", "GET", "PUT", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
        # Das Add-in liest die Korrelations-ID aus der Antwort -- ohne
        # expose_headers blockiert der Browser den Zugriff cross-origin.
        expose_headers=["X-Correlation-ID"],
        allow_credentials=False,
        max_age=600,            # Preflight-Antwort 10 min cachebar (weniger OPTIONS)
    )

    # --- Exception-Handler: einheitliche {error:{code,message}} ----------- #
    @app.exception_handler(ApiError)
    async def _api_error_handler(request: Request, exc: ApiError):
        cid = getattr(request.state, "correlation_id", None)
        return error_response(exc.status_code, exc.code, exc.message, cid,
                              headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError):
        cid = getattr(request.state, "correlation_id", None)
        # Nur loc+msg, NIE den eingegebenen Wert (koennte Mail-Inhalt sein).
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        msg = first.get("msg", "ungueltige Eingabe")
        return error_response(422, "invalid_request",
                              f"{loc}: {msg}".strip(": "), cid)

    @app.exception_handler(Exception)
    async def _unexpected_handler(request: Request, exc: Exception):
        cid = getattr(request.state, "correlation_id", None)
        log.error("Unerwarteter Fehler cid=%s typ=%s", cid, type(exc).__name__)
        return error_response(500, "internal_error",
                              "Interner Fehler.", cid)

    # --- Endpunkte -------------------------------------------------------- #
    @app.get("/health", response_model=HealthResponse)
    def health():
        kb = app.state.knowledge
        return {"status": "ok", "region": settings.region,
                "wissensbasis": f"ok ({len(kb)} Zeichen)" if kb else "LEER"}

    @app.post("/draft", response_model=DraftResponse)
    def draft(req: DraftRequest, request: Request):
        cid = request.state.correlation_id
        if req.options.mode == Mode.improve and not (req.nutzer_text or "").strip():
            raise ApiError(422, "missing_nutzer_text",
                           "mode=improve erfordert nutzer_text.")
        return call_engine(
            cid, analyze_and_draft, current_engine_cfg(), app.state.knowledge,
            req.mail.von, req.mail.betreff, req.mail.body,
            ton=req.options.ton.value, laenge=req.options.laenge.value,
            sprache=req.options.sprache, varianten=req.options.varianten,
            mode=req.options.mode.value, nutzer_text=req.nutzer_text or "",
            stil_profil=req.stil_profil or "",
            signatur_vorhanden=req.signatur_vorhanden)

    @app.post("/summary", response_model=SummaryResponse)
    def summary(req: SummaryRequest, request: Request):
        cid = request.state.correlation_id
        thread = [m.model_dump() for m in req.thread]
        return call_engine(cid, summarize_thread, current_engine_cfg(), thread,
                           app.state.knowledge, req.sprache)

    @app.post("/categorize", response_model=CategorizeResponse)
    def categorize(req: CategorizeRequest, request: Request):
        cid = request.state.correlation_id
        return call_engine(cid, categorize_mail, current_engine_cfg(),
                           req.mail.von, req.mail.betreff, req.mail.body,
                           req.sprache)

    @app.post("/notifications")
    async def notifications(request: Request, background: BackgroundTasks):
        """Webhook fuer Microsoft Graph Change Notifications (Auto-Kategorisierung).

        - Validierungs-Handshake: ``?validationToken=...`` -> 200 text/plain (Echo).
        - clientState-Pruefung + 202-Sofortquittung; Verarbeitung asynchron.
        KEIN Mail-Inhalt, KEIN Token, KEIN clientState wird geloggt.
        """
        cid = request.state.correlation_id
        # 1. Handshake (Graph verifiziert die Subscription beim Anlegen/Renewal).
        vt = build_validation_response(dict(request.query_params))
        if vt is not None:
            return PlainTextResponse(vt, status_code=200,
                                     headers={"X-Correlation-ID": cid})
        # 2. Notification-Envelope lesen (nur Metadaten).
        raw = await request.body()
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            payload = {}
        # Nur Objekt-Envelopes verarbeiten: ein Nicht-Dict (z. B. JSON-Liste)
        # liefe unten auf .get() in einen 500 statt der 202-Quittung.
        if not isinstance(payload, dict):
            payload = {}
        # 3. clientState pruefen + auf changeType 'created' filtern.
        expected = settings.resolve_notification_client_state()
        valid = accept_notifications(payload, expected)
        # 4. Verarbeitung ENTKOPPELT (nur wenn scharfgeschaltet):
        #    bevorzugt via Storage-Queue (Azure, T9a -- 202 geht sofort raus),
        #    sonst lokal/Tests via BackgroundTasks mit injizierter Graph-Factory.
        factory = app.state.graph_client_factory
        enqueue = app.state.notification_enqueue
        if valid and enqueue is not None:
            for it in valid:
                enqueue(serialize_notification(it))
        elif valid and factory is not None:
            graph = factory()
            background.add_task(process_all, valid, graph,
                                app.state.categorize_fn, current_engine_cfg())
        # 5. Immer sofort 202 (Graph erwartet schnelle Quittung).
        return Response(status_code=202, headers={"X-Correlation-ID": cid})

    @app.post("/tasks", response_model=TasksResponse)
    def tasks(req: TasksRequest, request: Request):
        cid = request.state.correlation_id
        return call_engine(cid, extract_tasks, current_engine_cfg(),
                           req.mail.von, req.mail.betreff, req.mail.body)

    @app.post("/style-profile", response_model=StyleProfileResponse)
    def style_profile(req: StyleProfileRequest, request: Request):
        """Erzeugt ein Schreibstil-Profil aus GESENDETEN Mails des Nutzers.

        Bekommt NUR bereits client-seitig anonymisierte Textproben (DSGVO).
        Wie /draft: das Profil wirkt spaeter reine Formulierung, nie als Fakten.
        KEIN Mail-Inhalt wird geloggt (nur die Anzahl der Proben).
        """
        cid = request.state.correlation_id
        log.info("style-profile: %d Proben cid=%s", len(req.samples), cid)
        return call_engine(cid, analyze_style, current_engine_cfg(),
                           req.samples, req.sprache)

    # --- Schreibstil-Einstellungen (L2-Grundlage, gate-frei) -------------- #
    # GET/PUT speichern/lesen NUR die eigenen App-Settings des angemeldeten
    # Nutzers (Token B, OID-Schluessel) -- kein Kunden-Mailinhalt. Bewusst NICHT
    # in EXEMPT_PATHS: die Auth-Middleware schuetzt beide wie /draft & Co.
    def _settings_error(cid: str, exc: Exception) -> ApiError:
        # Store-Fehler generisch nach aussen (nie Secret/Claims/Werte im Log).
        log.warning("Settings-Store-Fehler cid=%s typ=%s", cid, type(exc).__name__)
        return ApiError(502, "settings_unavailable",
                        "Einstellungen sind derzeit nicht verfuegbar.")

    @app.get("/settings", response_model=StyleSettingsResponse)
    def get_settings(request: Request):
        cid = request.state.correlation_id
        try:
            data = app.state.settings_store.get(user_settings_key(request))
        except Exception as e:  # noqa: BLE001 -- generisch mappen, nichts leaken
            raise _settings_error(cid, e) from e
        return {"stil_profil": data.get("stil_profil", ""),
                "signatur": data.get("signatur", "")}

    @app.put("/settings", response_model=StyleSettingsResponse)
    def put_settings(req: StyleSettingsRequest, request: Request):
        cid = request.state.correlation_id
        key = user_settings_key(request)
        try:
            app.state.settings_store.put(key, req.stil_profil, req.signatur)
            data = app.state.settings_store.get(key)
        except Exception as e:  # noqa: BLE001 -- generisch mappen, nichts leaken
            raise _settings_error(cid, e) from e
        return {"stil_profil": data.get("stil_profil", ""),
                "signatur": data.get("signatur", "")}

    return app


# Modul-Level-App fuer Hosting (uvicorn backend.app:app / Azure Functions-Wrapper).
app = create_app()
