# 🌐 Add-in dauerhaft hosten — Storage Static Website (GWC), Pilot-grade

**Rolle:** Project-Coordinator · **Stand:** 2026-06-30 · **Status:** geplant, Dispatch in Wellen
**Kickoff:** `docs/Addin-Hosting-Kickoff.md`. **Voraussetzung:** EU-Backend live (`SESSION-HANDOFF.md`).
**Gate (DoD):** Outlook lädt die Task-Pane vom Static-Host (nicht localhost); „KI-Entwurf erstellen" läuft
End-to-End gegen das EU-Backend; Auth-Popup nutzt den gehosteten `dialog.html`-Redirect. Kein „build OK" ohne Nachweis.

## 1. Problem & Entscheidung
Das Add-in wird nur vom Dev-Server (`npm start` → `https://localhost:3000`) ausgeliefert; ohne ihn nicht
erreichbar. Alle Add-in-URLs (Manifest SourceLocation/Icons, MSAL-Redirect) zeigen auf localhost; **kein**
Frontend-Hosting in `infra/`. Das Frontend liefert nur statische HTML/JS/Icons — **keine** Mail-Inhalte/PII.
**Entscheidung (Nutzer):** Azure **Storage Static Website ($web) in GWC**, eigenes dediziertes Konto, Pilot-grade.

## 2. Tragendes Prinzip — Single Source of Truth (kein Hardcode)
Der Add-in-Host wird an EINER Stelle konfiguriert: env **`ADDIN_HOST`**. Manifeste aus **Templates** mit
Platzhalter `__ADDIN_HOST__` beim Build substituiert; MSAL-Redirect (`auth.ts`) host-getrieben (env/global,
Muster wie `backendConfig.ts`). Dev (`localhost:3000`) vs. Pilot (Static-Host) = Ein-Wert-Schalter. Prod-Build
sauber: DEV-TEST-OVERRIDE in `taskpane.html` dev-only / nicht im Prod-Build; `BACKEND_URL`/`BACKEND_APP_ID`
über DefinePlugin backen (schließt Cleanup-Fund #1).

## 3. Skill-Gap
Vorhanden & überwiegend ausreichend: azure-hosting-eu, officejs-addin, windows-ps-deploy, addin-backend-auth,
dsgvo-compliance, vier-augen-review. **Neu (2026-06-30):**
- `addin-hosting` — Add-in-Frontend-Hosting + Manifest-Host-Konfig: die Manifest-URL-Map, das `ADDIN_HOST`-
  Substitutionsmuster (Templates/`__ADDIN_HOST__`), MSAL-Redirect + Entra-SPA-Redirect, Storage-Static-Website-
  `$web` + keyless Upload, zentrale M365-Bereitstellung, „Frontend hat keine PII".

## 4. Workstreams (revier-disjunkt)
### WS-A · Static-Hosting-Infra — **azure-platform** (`infra/`)
Neues `modules/staticsite.bicep` (StorageV2 GWC, `httpsOnly`/TLS1.2, `allowSharedKeyAccess:false`,
`allowBlobPublicAccess:false`; Naming `${namePrefix}${environmentName}web${suffix6}`); in `main.bicep` +
`env/*.bicepparam` einbinden; Rolle „Storage Blob Data Contributor" (Muster `modules/roles.bicep`); Static-Website
aktivieren als Data-Plane-Runbook-Schritt (`az storage blob service-properties update --static-website
--index-document taskpane.html --404-document taskpane.html`); Web-Endpoint-Output. + Deploy-Runbook erweitern.

### WS-B · Manifest-Templates + prod-Build — **addin-developer** (`addin/` außer auth.ts/authConfig.ts)
`manifest.xml`+`manifest.json` → Templates mit `__ADDIN_HOST__` (GUID `7d3e2f1a-…` unverändert; betroffene
Stellen s. Recherche); Substitutions-/Build-Skript; `manifest.xml` nach `dist/` kopieren (CopyPlugin tut es nicht);
DEV-OVERRIDE prod-sauber; `public/privacy.html`+`tos.html` Stubs.

### WS-C · MSAL-Redirect host-konfigurierbar — **graph-integrator** (`auth.ts`/`authConfig.ts`)
Redirect `…/dialog.html` host-getrieben (Dev localhost / Prod `ADDIN_HOST`), Muster wie `backendConfig.ts`.

### WS-D · Backend-CORS für den Host — **engine-extractor** (`backend/`)
`CORS_ALLOWED_ORIGINS` um `https://<ADDIN_HOST>` ergänzen; Plattform-CORS-Schritt im Runbook.

### WS-F · Compliance-Gate — **security-compliance-guard** (read-only)
EU-Region GWC, HTTPS/TLS1.2, kein Secret, Manifest-Konsistenz (kein localhost, GUID gleich), CORS,
Dev-Override im Prod-Build entfernt, privacy/tos auflösbar. Pilot-grade-Freigabe.

## 5. Reihenfolge (Henne-Ei: Web-Endpoint erst nach Deploy bekannt)
1. **Wave 1 (parallel):** WS-A, WS-B, WS-C, WS-D — alle gegen `ADDIN_HOST`-Platzhalter/env (file-disjunkt, auch in addin/).
2. **User-Deploy** (Runbook): Static-Host deployen → Static-Website aktivieren → echten Web-Endpoint auslesen →
   `ADDIN_HOST` setzen → prod bauen → `dist/` keyless hochladen → CORS-Origin + Entra-SPA-Redirect setzen.
3. **Wave 2:** WS-F Gate. Dann zentrale M365-Bereitstellung + einmaliges Re-Sideload für den eigenen Test.

## 6. Verification (End-to-End)
`npm start` NICHT gestartet → Outlook → Mail → „KI-Antwort": Task-Pane lädt vom Static-Host; „KI-Entwurf
erstellen" → Entwurf (Kette zum EU-Backend, CORS-Origin Host erlaubt); Auth-Popup nutzt `…/dialog.html` (Entra
registriert); `https://<ADDIN_HOST>/taskpane.html` direkt im Browser lädt (gültiges HTTPS). tsc/build/proof grün,
pytest 134/2, Region-Beleg `germanywestcentral`.

## 7. Stehende Blocker (sichtbar halten, außerhalb dieses Plans)
EU-residente Engine (US-Anthropic = eigentlicher Pilot-Blocker, eigene Sitzung); zentrale M365-Bereitstellung
braucht M365-Admin (Classic/Mac via XML-Fallback); gebrandete Domain = späterer Front-Door-Schritt.
