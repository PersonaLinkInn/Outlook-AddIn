# Entra-App-Setup (NAA) — Ist-Stand & Checkliste

Empfohlener Weg: **Nested App Authentication (NAA)** mit MSAL.js (Microsoft-Standard seit Okt. 2024).
Dieses Dokument ist die Referenz für `graph-integrator` (Spike A).

## Ist-Stand (Pilot-Tenant, aus Azure-Portal, 2026-06-25)
| Feld | Wert | Status |
|---|---|---|
| Anzeigename | `EmailAssistant Add-in (Pilot)` | ✅ |
| Anwendungs-ID (Client) | `79230494-f888-4252-8576-baf6e7445ce6` | ✅ |
| Objekt-ID | `14693420-acc4-4c96-b5f5-bd1af89fbdc6` | ✅ |
| Verzeichnis-ID (Mandant) | `d04b30c6-8122-4f1b-b1a7-588420b2be02` | ✅ |
| Kontotyp | Nur meine Organisation (Single-Tenant) | ✅ Pilot |
| Redirect (SPA) | `brk-multihub://localhost:3000` | ✅ NAA-Broker |
| Redirect (SPA) Dialog-Fallback | `https://localhost:3000/dialog.html` | ⬜ **fehlt** |
| Zertifikat/Secret | keins | ✅ (ok für client-seitiges NAA) |
| Anwendungs-ID-URI | nicht gesetzt | ✅ bei NAA nicht nötig |

> **Hinweis Sicherheit:** Client-ID und Mandanten-ID sind **keine Secrets** (sie stehen ohnehin im
> client-seitigen MSAL-Config) → dürfen im Repo stehen. Ein etwaiges **Client-Secret/Zertifikat**
> (nur falls Backend On-Behalf-Of macht) gehört **niemals** ins Repo, sondern in **Azure Key Vault**.

## MSAL-Konfiguration (für den Add-in-Code)
- `clientId`: `79230494-f888-4252-8576-baf6e7445ce6`
- `authority`: `https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02`
- `supportsNestedAppAuth: true` + `redirectUri` gemäß offiziellem NAA-Sample setzen.

## Offene Punkte (vor Spike A erledigen)
- [ ] **Dialog-Fallback-Redirect ergänzen:** Authentication → SPA → `https://localhost:3000/dialog.html` → Speichern.
- [x] **Graph-Berechtigungen (delegiert)** hinzugefügt: `User.Read`, `Tasks.ReadWrite`, `openid`, `profile`, `email`, `offline_access` (+ `Tasks.ReadWrite.Shared`, optional).
- [x] **Admin-Consent erteilt** (2026-06-25).
- [x] ⚠️ **Aufgeräumt (Least-Privilege):** versehentliche `EmailAuthenticationMethod.*`-Scopes entfernt (2026-06-25). Liste sauber: genau 7 benötigte Scopes.
- [ ] **Entscheidung:** Graph client-seitig per NAA-Token *(einfacher, kein Secret)* **oder** server-seitig per On-Behalf-Of *(dann Secret/Zertifikat → Key Vault, `requestedAccessTokenVersion = 2`)*.

## Vollständige Checkliste (NAA) — mit Status
**A — App anlegen** ✅ erledigt (siehe Ist-Stand)
**B — Plattform & Redirects**
- [x] SPA-Plattform + `brk-multihub://localhost:3000`
- [ ] SPA + `https://localhost:3000/dialog.html`
- [ ] Prod später: `brk-multihub://<EU-Host>` + `https://<EU-Host>/dialog.html`

**C — Graph-Berechtigungen (delegiert)**
- [x] `User.Read`, `Tasks.ReadWrite`, `openid`, `profile`, `email`, `offline_access` (+ optional `Tasks.ReadWrite.Shared`)
- [x] Grant admin consent (erteilt 2026-06-25)
- [x] Entfernt: `EmailAuthenticationMethod.*` („UserAuthMethod-Email") — Liste sauber (7 Scopes)
- [ ] **NEU (T15, Schreibstil-Auto-Analyse, E11):** delegierten Scope **`Mail.Read`** hinzufügen +
  Admin-Consent erteilen. NUR für den Setup-Button „Aus gesendeten E-Mails erstellen"; der Scope wird
  im Add-in **inkrementell** (erst beim Klick) angefragt (`auth.acquireMailReadToken`). Kein
  Application-Permission, kein OBO. Ohne diesen Scope meldet der Button einen Hinweis (manueller Weg greift).
- **Guardrail:** NUR die obigen Scopes — KEINE Authentication-Method- oder mandantenweiten Scopes (Least-Privilege, DSGVO-Datenminimierung).

**D — Token/Backend (nur bei OBO)**
- [ ] Client-Secret/Zertifikat → Key Vault; `requestedAccessTokenVersion = 2`

**E — Code (MSAL + Unified-Manifest)**
- [ ] MSAL mit NAA (`acquireTokenSilent` → Fallback `acquireTokenPopup`)
- [ ] Unified-Manifest-Verdrahtung gegen NAA-Sample abgleichen

**F — Funktionaler Nachweis (Gate Spike A)**
- [ ] Token erhalten auf **Web + Classic + Mac** (zentral bereitgestellt)
- [ ] Graph-Test: `GET /me`, `GET /me/todo/lists`

## Gegen aktuelle Microsoft-Doku verifizieren
1. **Planner-Gruppenpläne** ggf. zusätzlich `Group.ReadWrite.All` (To-Do allein: `Tasks.ReadWrite`).
2. **Unified-Manifest ↔ NAA**: genaue Manifest-Felder gegen das offizielle NAA-Sample prüfen.

## Quellen
- NAA aktivieren: https://learn.microsoft.com/en-us/office/dev/add-ins/develop/enable-nested-app-authentication-in-your-add-in
- Outlook-NAA-Sample: https://learn.microsoft.com/en-us/samples/officedev/office-add-in-samples/outlook-add-in-sso-naa/
