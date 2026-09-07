# Security-/Datenschutz-Review — 2026-08-26

Fokus: **Datensicherheit der Software**, speziell der Weg der **E-Mail-Daten**
(personenbezogene Daten Dritter) durch Engine, Backend und Add-in.

Methodik: 4 parallele Audits (Secrets/Config, Backend-Auth/Endpunkte,
Engine-E-Mail-Datenfluss, Add-in-Frontend). Befunde verifiziert, echte Fehler
behoben, danach funktionaler Nachweis + volle Test-Suite.

## Gesamtbild
Die Software ist **überdurchschnittlich sicher** gebaut: keine hartkodierten
Secrets (Key Vault / Env), korrekte RS256-Token-Validierung (Signatur/aud/iss/
exp/nbf, `alg:none` abgelehnt), CORS-Allowlist (kein `*`), lückenloses
XSS-Escaping im Mail-Render-Pfad, kein PII-/Token-Logging, keine Persistenz von
Mail-Inhalt. Kein kritischer Auth-Bypass, keine geleakten Geheimnisse.

Der eine **substanzielle Datensicherheits-Defekt** betraf die EU-Datenresidenz
der E-Mail-Inhalte (unten #1) — behoben.

## Behobene Befunde

| # | Schwere | Ort | Fix |
|---|---------|-----|-----|
| 1 | HOCH→KRITISCH | `backend/config.py`, `backend/app.py` | **EU-Datenresidenz.** Fail-closed-Guard hing nur an `WEBSITE_SITE_NAME` (Container/K8s umgingen ihn) und erlaubte explizites `AI_PROVIDER=anthropic` (US-`api.anthropic.com`). Neu: hostingunabhängige `in_cloud_runtime()` (App Service **+** Container Apps **+** K8s **+** `ENVIRONMENT`); im Cloud-Betrieb ist `anthropic` gesperrt, außer bewusstes `ALLOW_NON_EU_LLM=1` (nur Nicht-PII/Dev). Gleiche Erkennung schaltet `/docs`,`/redoc`,`/openapi.json` hostingunabhängig ab. |
| 2 | MITTEL | `engine/{draft,summary,categorize,tasks}.py`, `engine/_util.py` | **Prompt-Injection-Fencing.** Unvertrauenswürdiger Mail-Inhalt wird mit Markern abgegrenzt (`fence_untrusted`) + Sicherheitsanweisung im System-Prompt (`INJECTION_GUARD`); gefälschte Marker im Inhalt werden entfernt. |
| 3 | MITTEL | `backend/graph_client.py` | **OData-`$filter`-Injection** in `thread_has_ai_draft`: `'` im `conversationId` wird verdoppelt (`''`). |
| 4 | MITTEL | `backend/graph_client.py` | **Pfad-Manipulation** in Graph-URLs: alle ID-Interpolationen jetzt `urllib.parse.quote(..., safe='')` (kodiert auch `/`). |
| 5 | MITTEL | `addin/src/taskpane.html`, `addin/public/dialog.html` | **Content-Security-Policy** ergänzt. Prod: striktes `script-src` (kein `unsafe-inline`); restriktives `connect-src` (kein Daten-/Token-Abfluss an Fremd-Hosts). Dev: Inline-Ausnahme via EJS-Bedingung. |
| 6 | NIEDRIG | `backend/auth.py` | `iat` in die Pflicht-Claims aufgenommen (Doku↔Verhalten angeglichen). |
| 7 | NIEDRIG | `backend/app.py` | Engine-`RuntimeError` loggt nur noch `type(e).__name__` statt vollem Text. |
| 8 | NIEDRIG | `infra/bicep/env/dev.bicepparam` | Admin-Objekt-ID (`secretsAdminObjectId`) aus dem Repo entfernt (`''`), zur Deploy-Zeit übergeben (wie `pilot.bicepparam`). |

## Verifikation (funktionaler Nachweis)
- **Test-Suite:** `python -m pytest tests/` → **247 passed, 2 skipped**.
- **EU-Guard (6 Szenarien):** lokal → default `anthropic` ok; Container+`AUTH_DISABLED`
  → blockiert; Prod+`anthropic` → blockiert (EU-Residenz); K8s+kein Provider →
  blockiert; Opt-in → erlaubt; EU-Provider → erlaubt.
- **Injection-Fencing:** Guard im System-Prompt, Body im Fence, gefälschter
  Endmarker entfernt, Kontrakt unverändert.
- **Add-in-Build:** `webpack --mode production` **und** `--mode development` bauen
  fehlerfrei; CSP im Prod-Build strikt & ohne Dev-Override.

## Offene Empfehlungen (nicht behoben — bewusst)
- **Add-in-CSP in echtem Outlook smoke-testen** (Web/New/Classic/Mac): konnte hier
  nicht am Live-Client verifiziert werden. Falls Office.js/MSAL etwas benötigt,
  ggf. `frame-src`/`connect-src` minimal erweitern — **nie** `unsafe-inline` im
  Prod-`script-src` reaktivieren.
- **MSAL-Token-Cache** (`localStorage`→`sessionStorage`) nur, wenn NAA/Cross-Tab es
  zulässt — sonst als Restrisiko dokumentieren (mit CSP flankiert).
- **SRI** für `msal-browser.min.js` (feste Version) oder aus npm bundeln.
- **Server-seitige PII-Redaktion** (Defense-in-Depth) in `engine/style.py`
  zusätzlich zur Client-Anonymisierung.
- **Datenminimierung:** Absender an `/tasks` prüfen, ob weglassbar.

> Hinweis: `backend/.deploy/` ist ein generiertes Staging-Spiegelverzeichnis
> (gitignored) und wurde NICHT von Hand geändert — es wird beim nächsten Deploy
> aus `backend/`/`engine/` neu erzeugt.
