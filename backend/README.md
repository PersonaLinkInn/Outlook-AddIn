# backend/ — EU-Service (WS-2, FastAPI)

**Revier:** `engine-extractor` (Logik) + `azure-platform` (Deploy/Secrets) · **Skills:** backend-api-design, dsgvo-compliance, session-coordination

HTTP-Service, der den `engine/`-Kern exponiert. ASGI-App: **`backend.app:app`**.
WS-3 (azure-platform) hostet sie wahlweise via uvicorn ODER als Azure
Function/Container — der Hosting-Wrapper ist **nicht** Teil dieses Reviers.

## Endpunkte
| Methode | Pfad | Eingang | Ausgang (Engine-dict) | Auth |
|---|---|---|---|---|
| POST | `/draft` | `{mail{von,betreff,body}, options{ton,laenge,sprache,varianten,mode}, nutzer_text?}` | `analyze_and_draft(...)` | ja |
| POST | `/summary` | `{thread[], sprache?}` | `summarize_thread(...)` | ja |
| POST | `/categorize` | `{mail{von,betreff,body}, sprache?}` | `categorize_mail(...)` | ja |
| POST | `/tasks` | `{mail{von,betreff,body}}` | `extract_tasks(...)` (Stub) | ja |
| GET | `/health` | — | `{status:"ok", region}` | **nein** |

**Options-Defaults:** `ton=sachlich`, `laenge=mittel`, `sprache=de`, `varianten=1`, `mode=reply`.
Enums werden validiert (`ton ∈ {sachlich,freundlich,knapp,förmlich}`, `laenge ∈ {kurz,mittel,lang}`,
`mode ∈ {reply,improve}`, `varianten ∈ 1..3`). Ungültige Eingabe → `422 {error:{code:"invalid_request"}}`.
`mode=improve` erfordert `nutzer_text` (sonst `422 missing_nutzer_text`).

## Querschnitt
- **KI-Kennzeichnung:** jede generierte Nutzlast trägt `ki_generiert:true` (EU AI Act) — kommt aus der Engine.
- **Strukturierte Fehler:** immer `{error:{code,message,correlation_id?}}`. Nie Stacktraces/Token/Mail-Inhalt.
- **429-Durchreichung:** Engine-Ratenlimit → `429 rate_limited` + `Retry-After`. Timeout → `504 engine_timeout`.
- **Datenminimierung:** keine Mail-Inhalte und **keine Token/Claims** in Logs — nur `X-Correlation-ID`.
- **CORS:** Add-in-Origin aus `CORS_ALLOWED_ORIGINS` (Default `https://localhost:3000`).

## Token-Validierung (graph/Token-Contract.md §2)
Middleware validiert das Entra-Token (Token B, Audience = Backend-App):
Signatur **RS256** via JWKS (gecacht, Key-Rotation-tolerant), Issuer gepinnt (Pilot-Tenant),
Audience = `BACKEND_APP_ID` **oder** `api://<BACKEND_APP_ID>`, `exp/nbf` mit 120 s Leeway,
`scp` enthält `access_as_user`, `ver=2.0`. **401** bei ungültig, **403** bei fehlendem Scope.
`/health` ausgenommen. `alg:none`/non-RS256 werden hart abgelehnt. Kein OBO, kein Backend-Secret (Phase 1).

## Konfiguration (Env — keine Secrets im Code)
| Variable | Default | Zweck |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | LLM-Key (Live-Betrieb; später Key Vault via WS-3) |
| `AI_PROVIDER` | `anthropic` | Engine-Provider |
| `LLM_MODEL` | `claude-sonnet-4-6` | Modell |
| `KNOWLEDGE_PATH` | `tests/spike_b/wissensbasis_sample.txt` | Wissensbasis-Quelle |
| `BACKEND_APP_ID` | — | **WS-3 liefert nach.** Audience der Backend-Entra-App. Fehlt er → geschützte Endpunkte `401 auth_not_configured` (fail-closed) |
| `TENANT_ID` | Pilot-Tenant | Issuer/JWKS-Tenant |
| `REGION` | `local-dev` | Region in `/health` (Infra/Bicep-WC-1 setzt `REGION=germanywestcentral`). Bestand `SERVICE_REGION` wird als Fallback weiter akzeptiert. |
| `CORS_ALLOWED_ORIGINS` | `https://localhost:3000` | erlaubte Origins (kommasepariert) |
| `LLM_TIMEOUT` | `90` | Sekunden je LLM-Call |
| `AUTH_DISABLED` | `false` | **Nur lokaler Dev-Bypass.** Niemals in EU-Produktion. |

## Lokal starten
```bash
pip install -r backend/requirements.txt
# Live-Betrieb: ANTHROPIC_API_KEY + BACKEND_APP_ID setzen
python -m uvicorn backend.app:app --port 8000
curl http://127.0.0.1:8000/health
```

## Azure-Functions-Deploy (Hülle + Staging-Layout)

Das Backend ist eine reine FastAPI-ASGI-App. Für den Deploy auf die **Flex-Consumption-
Function-App** (`emailassist-dev-func-etadaf`, Python 3.11, Germany West Central) liegt eine
**additive** Azure-Functions-Hülle (Python v2-Programmiermodell) bei — der lokale uvicorn-Pfad
(`backend.app:app`) bleibt unverändert.

> **Wichtig (gegenüber dem ersten Versuch geändert):** Es wird **nicht mehr aus `backend/`**
> deployt. `build_deploy.ps1` erzeugt ein **Staging** (`backend/.deploy/`) mit dem exakten
> wwwroot-Layout; `func ... publish` läuft **aus dem Staging**. Grund: Publish aus `backend/`
> legte die Backend-Module **flach ins wwwroot-Root** — `backend/app.py` nutzt aber
> paket-relative Importe (`from .config import …`), die flach im Root brechen
> („attempted relative import with no known parent package") → Function-Indexing-Fehler →
> Host-Restart-Loop (kein Python-Traceback, HTTP 503). Im Staging bleiben `backend/` **und**
> `engine/` echte **Paket-Unterordner** → Importe lösen durchgängig auf. **Kein sys.modules-
> Paketkontext-Shim mehr** (der hielt in der echten Runtime nicht).

### Staging-Layout (`backend/.deploy/`, von `build_deploy.ps1` erzeugt)
```
.deploy/
  function_app.py        Entry-Point (Root):  from backend.app import app
  host.json
  requirements.txt
  .funcignore
  backend/   __init__.py app.py auth.py config.py errors.py knowledge.py schemas.py   (echtes Paket)
  engine/    __init__.py draft.py summary.py categorize.py tasks.py llm.py rag.py _util.py  (vendored)
```

| Datei | Zweck |
|---|---|
| `function_app.py` | Entry-Point (im Staging-**Root**). Exponiert `backend.app:app` via `func.AsgiFunctionApp(..., http_auth_level=ANONYMOUS)`, Catch-all-Route `/{*route}`. **ANONYMOUS bewusst:** die App validiert Entra-Tokens selbst (`auth.py`); kein zusätzlicher Functions-Key. Enthält nur noch den `_StripRoutePrefix`-ASGI-Shim (s. u.) — **kein** Paketkontext-Shim mehr. |
| `host.json` | Functions v2.0, Extension-Bundle [4.*, 5.0.0). **Kein** abweichendes `routePrefix` → Default `api`. |
| `build_deploy.ps1` | Staging-Build: legt `backend/.deploy/` neu an, kopiert Root-Dateien + `backend/`-Paket (nur Module) + vendortes `engine/` (aus `../engine`). Build-Artefakt, gitignored. |
| `.funcignore` | Wird ins Staging-Root kopiert; schließt nur Laufzeit-Müll aus (`__pycache__`, `*.pyc/pyo`, `.python_packages/`, `local.settings.json`). **Weder `backend/` noch `engine/`** — beide müssen als Pakete mit. |
| `local.settings.json` | **Von `build_deploy.ps1` ins Staging-Root erzeugt** (`{"IsEncrypted":false,"Values":{"FUNCTIONS_WORKER_RUNTIME":"python","AzureWebJobsStorage":""}}`, **keine Secrets**). Damit erkennt `func ... publish` Python **lokal** → **kein `--python`-Flag nötig**. `.funcignore` hält die Datei vom Upload fern (landet **nicht** im wwwroot). |

### Routen-Pfad (entscheidend, empirisch verifiziert)
Die azure-functions-ASGI-Bridge reicht den **vollen** Pfad inkl. `/api` durch (sie strippt nicht).
FastAPI kennt aber nur `/health`, `/draft` … → ohne Gegenmaßnahme liefe `/api/health` in einen
**404**. Der `_StripRoutePrefix`-Shim in `function_app.py` entfernt den `/api`-Prefix, bevor FastAPI
ihn sieht. Ergebnis (lokal durch die echte Bridge bewiesen):

| Externe URL | FastAPI-Route | Status |
|---|---|---|
| `https://<host>/api/health` | `/health` | **200** (= Runbook-Smoke-Test, Schritt 6) |
| `https://<host>/api/draft` | `/draft` | 200 bzw. 401 ohne Token |

→ **Smoke-URL bleibt `https://<host>/api/health`** — das Deploy-Runbook braucht **keine** Änderung.
(Alternative ohne Shim wäre `routePrefix:""` + Smoke `…/health` ohne `/api`; bewusst nicht gewählt.)

### engine-Packaging (Entscheidung)
`backend/app.py` importiert das Geschwister-Paket `engine/`. **Gewählt: Vendoring** — `build_deploy.ps1`
kopiert `../engine` → `.deploy/engine/` (statt `-e ../engine`, bei `func publish` unzuverlässig). Eine
Kopie, **keine** Logik-Duplikation; Quelle der Wahrheit bleibt `../engine`. Das Staging (`.deploy/`) ist
gitignored und wird vor jedem Deploy frisch erzeugt.

### Deploy-Reihenfolge (User-Aktion, echtes Azure-Login nötig)
```powershell
# 1) Staging bauen — Working Directory = backend/ (kein Azure-Login nötig):
cd "…/Outlook-Add-In EmailAssistant/backend"
./build_deploy.ps1
#    -> erzeugt backend/.deploy/ (function_app.py, host.json, requirements.txt, .funcignore,
#       backend/ als Paket, engine/ als vendored Paket)

# 2) AUS DEM STAGING deployen (Func Core Tools v4):
#    build_deploy.ps1 hat local.settings.json (FUNCTIONS_WORKER_RUNTIME=python) ins
#    Staging-Root gelegt -> die Sprache wird lokal erkannt, KEIN --python noetig.
cd ".deploy"
func azure functionapp publish "emailassist-dev-func-etadaf"

# 3) Smoke-Test:
curl "https://<functionAppHostName>/api/health"     # -> {"status":"ok","region":"germanywestcentral"}
```
**Working Directory beim Publish = `backend/.deploy/`** (nicht mehr `backend/`). Voraussetzung:
Azure CLI + Func Core Tools v4 + Login (s. `infra/Deploy-Runbook.md`). Die App-Settings
(`KEY_VAULT_URI`, `LLM_KEY_SECRET_NAME`, `BACKEND_AUDIENCE`, `TENANT_ID`, `CORS_ALLOWED_ORIGINS`,
`REGION`) setzt die Infra (WC-1/Bicep `REGION=germanywestcentral` → `/health`); der LLM-Key kommt **nur** aus dem Key Vault (Managed Identity).
`azure-functions` ist in `requirements.txt`; der Anthropic-Default-Pfad nutzt reines urllib (kein SDK nötig).

## Funktionaler Nachweis (ohne echte Secrets)
```bash
python backend/tests/proof_endpoints.py     # Routing/Schema/Engine/Fehler — LLM gemockt
python backend/tests/proof_auth.py          # Token-Validierung — Test-JWKS/RSA, kein echtes Secret
python backend/tests/proof_function_app.py  # Functions-Hülle: AsgiFunctionApp + /api-Prefix-Routing
python backend/tests/proof_deploy_layout.py # ECHTES Deploy-Layout: baut .deploy/ und importiert es
                                            # in einem Prozess mit sys.path = NUR Staging-Root (wwwroot-
                                            # Sicht) -> fängt flache Import-Brüche VOR dem Deploy.
```
Alle Skripte sind grün. `proof_function_app.py`/`proof_deploy_layout.py` brauchen `azure-functions`
(sonst sauberer SKIP). **Offen für Live-Nachweis:** echter
`ANTHROPIC_API_KEY` (gegroundeter Live-Entwurf) und realer `BACKEND_APP_ID` von WS-3.

## Offene Abhängigkeiten zu WS-3 (azure-platform)
- `BACKEND_APP_ID` (GUID der Backend-Entra-App) + App-ID-URI — ersetzt Platzhalter, aktiviert Auth.
- Discovery-/JWKS-URL ist aus `TENANT_ID` abgeleitet (Pilot fix); bei Multi-Tenant umstellbar (§6 des Contracts).
- `ANTHROPIC_API_KEY` (interim) bzw. EU-Engine-Key → **Azure Key Vault**, als Env injiziert.

## DoD
`POST /draft` liefert für eine Testmail einen gegroundeten Entwurf (Struktur korrekt,
Guardrails im Prompt); EU-resident (Hosting WS-3); Secret aus Key Vault (WS-3); Token validiert.
