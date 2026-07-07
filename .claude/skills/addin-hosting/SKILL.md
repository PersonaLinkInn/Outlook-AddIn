---
name: addin-hosting
description: Add-in-Frontend dauerhaft hosten (Storage Static Website GWC) + Manifest-Host-Konfig — ADDIN_HOST-Substitution, Manifest-URL-Map, MSAL/Entra-Redirect, keyless Upload, zentrale M365-Bereitstellung. Laden bei Hosting-/Manifest-URL-Arbeit.
---

# Add-in-Frontend-Hosting & Manifest-Host-Konfig

Das Add-in-Frontend (statische Dateien aus `addin/dist/`) muss von einem stabilen HTTPS-Host laufen, nicht
vom Dev-Server (`npm start` → `https://localhost:3000`). **Frontend = nur statische HTML/JS/Icons, KEINE
Mail-Inhalte/PII** — Datenresidenz-Pflicht für Inhalte betrifft das Backend (GWC), nicht das Frontend.

## Single Source of Truth: `ADDIN_HOST` (kein Hardcode)
- Host an EINER Stelle konfigurieren: env **`ADDIN_HOST`** (z. B. `emailassistdevweb123.z1.web.core.windows.net`).
- Manifeste aus **Templates** mit Platzhalter `__ADDIN_HOST__`, beim Build/Deploy substituiert. Dev=localhost, Prod=Static-Host = Ein-Wert-Schalter.
- MSAL-Redirect (`auth.ts`) host-getrieben (env/global, Muster wie `backendConfig.ts`) — NICHT hardkodieren.
- Prod-Build sauber: DEV-TEST-OVERRIDE in `taskpane.html` dev-only / nicht im Prod-Build; Backend-Werte über DefinePlugin (`BACKEND_URL`/`BACKEND_APP_ID`).

## Manifest-URL-Map (was auf den Host muss)
- `manifest.xml`: `SourceLocation` (ItemRead/ItemEdit), `bt:Url Taskpane.Url` (deckt FunctionFile+Actions via resid),
  `IconUrl`/`HighResolutionIconUrl`/`bt:Image Icon.16/32/80`, `SupportUrl`, `AppDomain` (Host ohne Schema).
- `manifest.json`: `extensions[].runtimes[].code.page`, `validDomains` (Host ohne Schema), `developer.websiteUrl/privacyUrl/termsOfUseUrl`.
- **GUID/`id` (`ff38b235-7328-4ed1-b327-373c6b42a48b`, kanonisch seit 2026-07-03) NIE ändern** — sonst gilt es als anderes Add-in. Icons mit relativem Pfad bleiben unverändert.
- `manifest.xml` wird vom CopyPlugin NICHT nach `dist/` kopiert → separat behandeln.
- `privacy.html`/`tos.html` müssen als Dateien existieren (Stubs in `addin/public/`), sonst tote URLs.

## Storage Static Website ($web), GWC, keyless
- Storage-Konto in GWC, `httpsOnly`/TLS1.2, `allowSharedKeyAccess:false`, `allowBlobPublicAccess:false`
  (Static-Website-`$web`-Endpoint liefert anonym über ein separates Feature). Bicep-Modul analog `modules/storage.bicep`.
- **Static-Website aktivieren = Data-Plane** (nicht rein Bicep): `az storage blob service-properties update
  --static-website --index-document taskpane.html --404-document taskpane.html`.
- **Keyless Upload:** Deployer-Rolle „Storage Blob Data Contributor"; `az storage blob upload-batch -s addin/dist
  -d '$web' --account-name <acct> --auth-mode login`.
- Web-Endpoint erst nach Aktivierung bekannt: `az storage account show --query primaryEndpoints.web` → `ADDIN_HOST` setzen.

## Auth & CORS (sonst bricht der scharfe Pfad)
- **Entra:** neue SPA-Redirect-URI `https://<ADDIN_HOST>/dialog.html` in der Add-in-App (`79230494-…`) registrieren.
- **Backend-CORS:** `CORS_ALLOWED_ORIGINS` um `https://<ADDIN_HOST>` ergänzen; Plattform-CORS `az functionapp cors add … --allowed-origins https://<ADDIN_HOST>`.

## Bereitstellung an Nutzer
- **Zentrale M365-Bereitstellung** (M365-Admin-Center) — Pflicht für Classic Outlook + Mac (XML-Fallback). Sideload nur Dev (Web/New Outlook).
- „fertig" = im echten Outlook lädt die Task-Pane vom Host (kein `npm start`), End-to-End-Entwurf läuft.
