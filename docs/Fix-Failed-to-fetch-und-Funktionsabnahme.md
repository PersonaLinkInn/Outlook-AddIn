# „Failed to fetch" behoben + Funktionsabnahme (2026-07-02)

Gehostetes Add-in (dev-server-frei, EU-Static-Host `emailassistdevwebetadaf.z1.web.core.windows.net`)
gegen EU-Backend `emailassist-dev-func-etadaf` (GWC). Ausgangssymptom: Auto-Zusammenfassung/`/draft`
→ „Fehler: Failed to fetch". Ursache war **kein** einzelner Bug, sondern **vier gestapelte**, die erst
nach phasengenauer Instrumentierung (`backendClient.ts`: „Auth (Token B) fehlgeschlagen: …" vs.
„Backend nicht erreichbar (URL): …") einzeln sichtbar wurden.

## Ursachen & Fixes (in Aufdeckungsreihenfolge)

| # | Ursache | Fix | Beleg |
|---|---|---|---|
| 1 | **Prod-Build fetchte gegen `https://localhost:8000`** (Dev-Default). `backendConfig.ts`/`authConfig.ts` lasen die Env als `typeof process !== 'undefined' ? process?.env?.X : …`. Bare `process` ist im Browser-Bundle nicht definiert; der webpack-DefinePlugin ersetzt **nur** den direkten Ausdruck `process.env.X`, nicht `typeof process` → Guard immer `false` → Env nie gelesen → Fallback localhost. (Auf localhost lief's nur über den Dev-Override-Global.) | Direkter Zugriff `process.env.BACKEND_URL` / `process.env.BACKEND_APP_ID` (DefinePlugin-ersetzbar), `typeof`-Guard entfernt, `try/catch` nur für den No-DefinePlugin-Fall. | Bundle: `const e="https://…azurewebsites.net/api"` an Live-Position; `localhost:8000` nur noch Default-`return`. |
| 2 | **Backend-App-ID nicht eingebacken** (gleiches `typeof process`-Muster in `authConfig.ts`) → `isBackendAppConfigured()=false` → Dev-Pfad ohne Token. | s. #1 (derselbe Fix in `authConfig.ts`). | Instrumentierung wechselte von „Backend nicht erreichbar" zu „Auth (Token B) …". |
| 3 | **NAA-Redirect fehlte für den Host.** `AADSTS700046 – Invalid Reply Address … scheme brk-9199bf20-…://`. Die Add-in-Client-App `79230494` hatte nur `brk-multihub://localhost:3000`. | SPA-Redirect-URIs ergänzt: `brk-multihub://<host>` **und** `brk-9199bf20-a13f-4107-85dc-02114787ef48://<host>` (bestehende erhalten). Propagation ~1–2 Min. | `az ad app show … spa.redirectUris`. |
| 4 | **`openai`-SDK fehlte im Deploy.** `backend/requirements.txt` (Oryx installiert NUR diese) hatte kein `openai` → `call_azure_ai_inference` → `from openai import OpenAI` scheitert → RuntimeError → app.py mappt auf „KI-Dienst nicht verfügbar oder nicht konfiguriert" (502 `engine_unavailable`). | `openai>=1.30` zu `backend/requirements.txt`, `build_deploy.ps1` → `func azure functionapp publish`. | `/health` 200 nach Deploy; Nutzer bestätigt: KI-Verbindung funktioniert. |

**Zusätzlich präventiv eingebaut** (`backendClient.ts`): Warm-up (`warmupBackend()` → anonymer
`GET /health` beim Laden, weckt Flex-Consumption aus Scale-from-zero) + transienter Retry
(Netzwerk/5xx mit Backoff, **kein** Retry bei 4xx). Proof `test/proof_addin.cjs` [3d] deckt das ab.
Static-Host-Assets mit `Cache-Control: no-cache` (verhindert WebView2-Cache-Fights).

## Verifiziert
- **Engine-Funktionen (Subagent, lokal gegen EU-Mistral, synthetisch): 8/8 PASS** — `docs/Engine-Funktionsabnahme.md`
  (draft/summary/categorize/tasks gegroundet, `ki_generiert=true`, Hard-Gate-Fallen gehalten,
  tasks-Guardrails ok).
- **Client-Logik:** `npm run typecheck` + alle Proof-Suites grün (inkl. Retry/Warm-up-Proof).
- **Backend-HTTP/CORS:** Preflight 204, Endpunkte 401 **mit** ACAO (~3 s), `/health` GWC.
- **Live End-to-End:** Nutzer bestätigt am 2026-07-02 — Zusammenfassung/Entwurf kommen aus dem
  gehosteten Add-in vom EU-Mistral über das deployte Backend.

## Offen: UI-Abnahme im Outlook-Sideload (nur mit echtem Client prüfbar)
- [ ] „KI-Antwort erzeugen" → Varianten + Kategorie-Badge; Zusammenfassung lädt automatisch oben.
- [ ] Vier-Augen: „In Antwort einfügen" bleibt bis **Freigeben** deaktiviert; Textänderung widerruft Freigabe;
      Freigabe-Protokoll erscheint. **Kein Auto-Senden.**
- [ ] „Verbessern" liefert KI-Marker.
- [ ] „Aufgaben erkennen" → Vorschläge (KI-Marker) → Anlage in Microsoft To Do erst nach
      **Bestätigung + manueller Listenwahl** (No-Auto-Create, keine Personen-Zuweisung).
- [ ] `.ki-mark` an jeder KI-Ausgabe sichtbar.
- [ ] Zahnrad/Branding (speichern/laden), Light/Dark, ~320–400 px, Tastatur/Fokus.

## Entra-Änderungen (für den Nachweis, reversibel)
- Add-in-Client-App `79230494`: SPA-Redirects `brk-multihub://<host>` + `brk-9199bf20-…://<host>` ergänzt.
- **NICHT** geändert (vom Auto-Mode-Classifier korrekt blockiert): `preAuthorizedApplications` der
  Backend-App (Azure-CLI-Token-Selbsttest) — daher wurde der authentifizierte HTTP-Test über den
  **echten** Add-in-Client (Outlook) statt CLI geführt.

## 🔒 Stehender Blocker (unverändert)
Die Sperre **„nur synthetische/anonymisierte Mails"** gilt weiter, bis das EU-Engine-**A/B-Gate**
(EU ≥ Baseline) real bestätigt UND dokumentiert ist (`docs/EU-Engine-Plan.md`,
`tests/spike_b/AB-RESULT-TEMPLATE.md`). Die technische EU-Residenz steht; das Qualitäts-Gate ist der
verbleibende Riegel vor echten Kundenmails.
