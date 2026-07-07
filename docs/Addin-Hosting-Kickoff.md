# 🌐 Add-in dauerhaft hosten — Kickoff (Goal-Prompt)

**Stand:** 2026-06-30 · Als `/goal` gesetzt. Detailplan: `docs/Addin-Hosting-Plan.md`.

> Startet die Hosting-Sitzung: Add-in-Frontend dauerhaft EU-resident (Storage Static Website, GWC) hosten,
> sodass kein `npm start` mehr nötig ist. EU-Residenz-Engine-Blocker ist NICHT Teil dieser Sitzung.

```
Plane und finalisiere das dauerhafte EU-Hosting des Add-in-Frontends (Storage Static Website, Germany West
Central) — Pilot-grade. Lies ZUERST den kanonischen Stand: docs/SESSION-HANDOFF.md (EU-Deploy + Cleanup),
infra/Deploy-Runbook.md, infra/bicep/main.bicep + modules/storage.bicep, addin/manifest.xml + manifest.json,
addin/webpack.config.js, addin/src/{backendConfig,authConfig,auth}.ts, addin/src/taskpane.html und die Skills
azure-hosting-eu + officejs-addin + windows-ps-deploy + dsgvo-compliance.

Kontext: Das Add-in läuft heute nur vom lokalen Dev-Server (npm start, https://localhost:3000) — ohne laufenden
Dev-Server nicht erreichbar. ALLE Add-in-URLs (Manifest SourceLocation/Icons, MSAL-Redirect) zeigen auf
localhost:3000; es gibt KEIN Frontend-Hosting in der Infra. Das Frontend liefert nur statische HTML/JS/Icons
(KEINE Mail-Inhalte/PII). Entscheidung (mit Nutzer geklärt): Azure Storage Static Website ($web) in GWC, eigenes
dediziertes Konto, Pilot-grade.

Ziel: Die gebauten statischen Dateien (addin/dist: taskpane.html, taskpane.js, dialog.html, assets, manifest.json)
dauerhaft EU-resident (GWC) hosten und Add-in/Manifest/Auth/CORS darauf umstellen — danach KEIN npm start mehr
nötig, und der Pilot ist vorbereitet. Gate (DoD): Outlook lädt die Task-Pane vom Static-Host (nicht localhost),
„KI-Entwurf erstellen" läuft End-to-End gegen das EU-Backend, Auth-Popup nutzt den gehosteten dialog.html-Redirect.
KEIN „build OK" ohne funktionalen Nachweis.

Tragendes Prinzip (kein Hardcode, wie beim Cleanup): den Add-in-Host an EINER Stelle konfigurierbar machen
(env ADDIN_HOST); Manifeste aus Templates mit Platzhalter __ADDIN_HOST__ beim Build substituieren; MSAL-Redirect
(auth.ts) host-getrieben (env/global, Muster wie backendConfig.ts). Prod-Build sauber: den DEV-TEST-OVERRIDE in
taskpane.html dev-only bedingen / im Prod-Build nicht ausliefern, stattdessen BACKEND_URL/BACKEND_APP_ID über
DefinePlugin backen (schließt Cleanup-Fund #1).

Erstelle docs/Addin-Hosting-Plan.md, suche nach nötigen, noch nicht vorhandenen Skills und lege sie an, und
verteile dann klare, revier-disjunkte Aufgaben an die passenden Agents:
- azure-platform (infra/): neues modules/staticsite.bicep (StorageV2 GWC, httpsOnly/TLS1.2, keyless,
  allowBlobPublicAccess=false; Static-Website-$web; Naming-Konvention wie main.bicep; Rolle „Storage Blob Data
  Contributor" für Deployer), in main.bicep + env/*.bicepparam einbinden; Deploy-Runbook erweitern (Static-Website
  aktivieren als Data-Plane-Schritt, Web-Endpoint auslesen, keyless upload-batch, CORS-Origin).
- addin-developer (addin/ außer auth.ts/authConfig.ts): manifest.xml + manifest.json zu Templates mit __ADDIN_HOST__
  (GUID 7d3e2f1a-… unverändert), Substitutions-/Build-Skript, manifest.xml nach dist/ kopieren; Prod-Override-
  Sauberkeit in taskpane.html; addin/public/privacy.html + tos.html als Stubs.
- graph-integrator (auth.ts/authConfig.ts): MSAL-Redirect host-konfigurierbar (Dev localhost / Prod ADDIN_HOST).
- engine-extractor (backend/): CORS_ALLOWED_ORIGINS um den Static-Host-Origin ergänzen; Runbook-CORS-Schritt.
- security-compliance-guard: Gate (EU-Region GWC, HTTPS/TLS1.2, kein Secret, Manifest-Konsistenz/kein localhost,
  Dev-Override im Prod-Build entfernt, privacy/tos auflösbar).

Dispatch in Wellen nach Abhängigkeiten (Henne-Ei: der echte Web-Endpoint ist erst nach dem Storage-Deploy bekannt
→ IaC/Config gegen ADDIN_HOST bauen, Wert nach User-Deploy einsetzen). Funktionaler Nachweis statt „build OK":
tsc/build/proof grün, pytest 134/2, /taskpane.html lädt über HTTPS vom Host, Region-Beleg germanywestcentral.
Halte die stehenden Blocker sichtbar: EU-residente Engine (US-Anthropic = eigentlicher Pilot-Blocker, eigene
Sitzung), zentrale M365-Bereitstellung (M365-Admin nötig). Ziel ist die effektive Finalisierung des dauerhaften
Add-in-Hostings.
```
