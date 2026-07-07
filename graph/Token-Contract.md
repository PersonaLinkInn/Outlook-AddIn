# Token-/Scope-Vertrag (WS-4)

**Rolle:** `graph-integrator` (beratend) · **Stand:** 2026-06-30 · **Status:** verbindlicher Vertrag für WS-2 (Backend) und WS-3 (Hosting/Entra)
**Skills:** graph-api-reference, dsgvo-compliance, session-coordination
**Grundlage:** Spike A grün (`docs/SESSION-HANDOFF.md`, `docs/Entra-App-Setup.md`), NAA/MSAL im Add-in (`addin/src/auth.ts`, `addin/src/graphClient.ts`).

> **Zweck:** Ein widerspruchsfreier Vertrag, wie das Add-in ein Token erhält, an das Backend sendet und wie das Backend es validiert — so dass WS-2 und WS-3 ohne Rückfragen umsetzen können. **Keine Secrets/Tokens im Klartext, nie loggen.**

---

## 0. Kernentscheidungen (TL;DR)

| Frage | Entscheidung |
|---|---|
| **Zwei getrennte Token-Audiences** | **Token A → Microsoft Graph** (Add-in ruft Graph direkt, bestehend). **Token B → Backend-API** (`api://<backend>/access_as_user`, NEU). Ein Token kann nur **eine** Audience haben. |
| **Was das Backend bekommt** | **Nur Token B** (Audience = Backend-Entra-App). Ein Graph-Token (Token A) darf das Backend **niemals** akzeptieren — falsche Audience. |
| **Validierungsweg Backend** | JWT-Validierung: Signatur via **JWKS** (`/.well-known/openid-configuration`), **Issuer** (Pilot-Tenant), **Audience** (= Backend-App), **`exp`/`nbf`**, **`scp` = `access_as_user`**, **RS256 only**. |
| **OBO in Phase 1?** | **NEIN.** `/draft`, `/summary`, `/categorize` rufen **kein** Graph → reine Token-**Validierung**, kein OBO, **kein Backend-Secret**. |
| **CRM-light Tasks (To Do/Planner)** | **Add-in ruft Graph direkt** mit Token A (bestehend, `Tasks.ReadWrite`). Damit **kein** Backend-OBO und **kein** Backend-Secret nötig — DSGVO-/Least-Privilege-Gewinn. OBO nur, falls server-seitige Task-Erzeugung später bewusst gewollt (Phase 2+). |
| **Token-Version** | Backend-App auf **`requestedAccessTokenVersion = 2`** → saubere v2.0-Tokens (Issuer `.../v2.0`, `aud` = Backend-Client-ID). |
| **Multi-Tenant** | **Pilot = Single-Tenant** (Issuer auf Pilot-Tenant gepinnt). Multi-Tenant baulich vorbereitet (siehe §6). |

---

## 1. Wie das Add-in ein Token bekommt und sendet

### 1.1 Zwei Tokens, beide via NAA/MSAL
Das Add-in nutzt **Nested App Authentication (NAA)** mit MSAL.js (Primärweg, vgl. `addin/src/auth.ts`). Es fordert **je nach Ziel unterschiedliche Scopes** an — daraus folgt die jeweilige Audience:

- **Token A (Graph):** `scopes: ['User.Read','Tasks.ReadWrite', ...]` → `aud` = Microsoft Graph. **Bleibt im Add-in**, für direkte Graph-Calls (To Do/Planner, vgl. `graphClient.ts`). **Bestehend, unverändert.**
- **Token B (Backend):** `scopes: ['api://<BACKEND_APP_ID>/access_as_user']` → `aud` = Backend-Entra-App. **Wird an das Backend gesendet.** **NEU** (Add-in-Anpassung durch `addin-developer`, sobald WS-3 die Backend-App registriert hat).

> **Wichtig:** Beide werden mit demselben NAA-Pattern geholt (`acquireTokenSilent` → Fallback `acquireTokenPopup` auf `https://localhost:3000/dialog.html`, vgl. `auth.ts`). MSAL trennt die Tokens per Scope/Resource im Cache.

### 1.2 Token-Beschaffung (Pseudocode, Add-in-Seite — Referenz für `addin-developer`)
```ts
// Backend-Token holen (Audience = Backend-App)
const BACKEND_SCOPE = 'api://<BACKEND_APP_ID>/access_as_user'; // von WS-3 geliefert
const req = { scopes: [BACKEND_SCOPE] };
let token: string;
try {
  token = (await pca.acquireTokenSilent(req)).accessToken;
} catch (e) {
  if (!(e instanceof InteractionRequiredAuthError)) throw e;
  token = (await pca.acquireTokenPopup({ ...req, redirectUri: 'https://localhost:3000/dialog.html' })).accessToken;
}
```

### 1.3 Transport ans Backend
- **Nur HTTPS.** Header: `Authorization: Bearer <Token B>`.
- **CORS:** Backend muss den Add-in-Origin (Dev: `https://localhost:3000`; Prod: EU-Host) erlauben.
- **Niemals** das Token loggen, in URLs/Query packen oder persistieren (DSGVO/Secrets).

### 1.4 Fallback-Kette (SSO/NAA + MSAL-Dialog, Pflicht laut CLAUDE.md)
1. NAA `acquireTokenSilent` (Broker, transparent in unterstützten Hosts).
2. `acquireTokenPopup` / MSAL-Dialog auf `dialog.html` (Redirect muss in Entra als SPA registriert sein — offen laut `Entra-App-Setup.md`).
3. Optional `Office.auth.getAccessToken` (SSO-Bootstrap) als zusätzlicher Fallback; liefert ein Token mit Audience = die im Manifest (`WebApplicationInfo`) konfigurierte App. Falls genutzt, muss diese App-ID = Backend-App sein, sonst Audience-Mismatch.

---

## 2. Wie das Backend das Token validiert (WS-2)

Reine **Validierung** (kein Graph-Call). Jeder fehlschlagende Schritt → **HTTP 401**, ohne Token-Inhalt im Log.

### 2.1 Pflicht-Prüfungen
| # | Prüfung | Sollwert |
|---|---|---|
| 1 | **Signatur** | RS256 gegen den passenden JWKS-Key (`kid`-Match). **`alg: none` und nicht-RS256 hart ablehnen.** |
| 2 | **Issuer (`iss`)** | Pilot: exakt `https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02/v2.0`. |
| 3 | **Audience (`aud`)** | = Backend-App: Application-ID-URI `api://<BACKEND_APP_ID>` **oder** die bloße Backend-Client-ID (GUID). Beides als gültig akzeptieren. |
| 4 | **Gültigkeit** | `exp` (nicht abgelaufen), `nbf`/`iat` (nicht in der Zukunft), kleine Clock-Skew-Toleranz (~120 s). |
| 5 | **Scope (`scp`)** | enthält `access_as_user` (delegiert). |
| 6 | **Version (`ver`)** | `2.0` (durch `requestedAccessTokenVersion = 2`). |
| 7 | **`tid`** | Pilot: = Pilot-Tenant. Multi-Tenant: gegen Allowlist (siehe §6). |

### 2.2 JWKS / OpenID-Discovery
- Discovery-Dokument (Pilot, Single-Tenant):
  `https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02/v2.0/.well-known/openid-configuration`
- Daraus `jwks_uri` lesen → Signaturschlüssel. **JWKS cachen** und bei unbekanntem `kid` (Key-Rotation) neu laden. Niemals Schlüssel hart kodieren.

### 2.3 Python-Validierungs-Stub (Referenz — **WS-2 setzt um, nicht WS-4**)
> Nur Pseudocode/Skizze. Keine Secrets nötig (reine Public-Key-Validierung).
```python
# pip install pyjwt[crypto]
import jwt
from jwt import PyJWKClient

TENANT_ID   = "d04b30c6-8122-4f1b-b1a7-588420b2be02"   # Pilot
BACKEND_APP = "<BACKEND_APP_ID>"                         # von WS-3 (GUID)
ISSUER      = f"https://login.microsoftonline.com/{TENANT_ID}/v2.0"
JWKS_URL    = f"https://login.microsoftonline.com/{TENANT_ID}/discovery/v2.0/keys"
ALLOWED_AUD = {BACKEND_APP, f"api://{BACKEND_APP}"}
REQUIRED_SCOPE = "access_as_user"

_jwks = PyJWKClient(JWKS_URL)  # cached, holt Key per kid

def validate(bearer_token: str) -> dict:
    signing_key = _jwks.get_signing_key_from_jwt(bearer_token).key
    claims = jwt.decode(
        bearer_token,
        signing_key,
        algorithms=["RS256"],          # nur RS256
        audience=list(ALLOWED_AUD),    # aud-Prüfung
        issuer=ISSUER,                 # iss-Prüfung
        leeway=120,                    # Clock-Skew; prüft exp/nbf/iat
        options={"require": ["exp", "nbf", "aud", "iss"]},
    )
    scopes = claims.get("scp", "").split()
    if REQUIRED_SCOPE not in scopes:
        raise PermissionError("missing scope access_as_user")
    if claims.get("ver") != "2.0":
        raise PermissionError("unexpected token version")
    return claims  # NIE loggen; nur oid/tid/sub bei Bedarf für Audit (pseudonym)
```
**Middleware-Verhalten:** fehlt/ungültig → `401`; gültig, aber Scope fehlt → `403`; Erfolg → Request mit `claims` (z. B. `oid`, `tid`, `preferred_username` nur soweit nötig) weiterreichen. **Token/Claims nicht in Logs schreiben** (DSGVO-Datenminimierung).

---

## 3. On-Behalf-Of (OBO)

### 3.1 Phase 1: KEIN OBO
`/draft`, `/summary`, `/categorize` verarbeiten den vom Add-in gelieferten Mail-Kontext + Wissensbasis und rufen **kein** Microsoft Graph. → **Nur Token-Validierung (§2).** Kein OBO, **kein Backend-Client-Secret/Zertifikat**. Das hält die Backend-App secret-frei (DSGVO/Least-Privilege, keine Key-Vault-Auth-Last für Entra).

### 3.2 CRM-light (To Do/Planner): bevorzugt client-seitig, nicht OBO
Aufgaben-Anlage läuft **im Add-in direkt gegen Graph** mit **Token A** (`Tasks.ReadWrite`, bestehend in `graphClient.ts`). Damit ist **auch für Tasks kein Backend-OBO nötig**. Das ist der empfohlene Weg für Phase 1 **und** Phase 2.

### 3.3 Wann OBO trotzdem nötig wäre (Phase 2+, nur falls bewusst gewollt)
Nur wenn das **Backend selbst** server-seitig Graph aufrufen muss (z. B. Hintergrund-/Auto-Task-Erzeugung ohne offenes Add-in):
- Flow: Backend tauscht **Token B** via OBO (`grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer`, `requested_token_use=on_behalf_of`) gegen ein **Graph-Token**.
- **Minimal nötige Graph-Scopes dafür:**
  - Microsoft **To Do**: `Tasks.ReadWrite` (delegiert).
  - **Planner-Gruppenpläne**: zusätzlich `Group.ReadWrite.All` (delegiert) — deutlich breiter, daher nur wenn Planner wirklich gebraucht wird; To-Do bevorzugen.
- **Voraussetzung:** Backend-App erhält **Client-Secret/Zertifikat → Azure Key Vault** (nie ins Repo, nie loggen) und `requestedAccessTokenVersion = 2`.
- **Entscheidung Phase 1:** wird **nicht** aktiviert. Falls je nötig, gesonderte 4-Augen-Freigabe + DSGVO-Bewertung.

---

## 4. Minimal nötige Scopes je Funktion

| Funktion | Token an Backend (Audience Backend) | Graph-Scopes (Add-in → Graph direkt) | Backend-OBO? |
|---|---|---|---|
| `POST /draft` | `access_as_user` | — | nein |
| `POST /summary` | `access_as_user` | — | nein |
| `POST /categorize` | `access_as_user` | — | nein |
| `POST /tasks` (Stub Phase 1) | `access_as_user` | — (Anlage später) | nein |
| CRM-light To-Do-Anlage (Add-in) | — | `Tasks.ReadWrite` | nein (client-seitig) |
| CRM-light Planner (optional) | — | `Tasks.ReadWrite` + `Group.ReadWrite.All` | nein (client-seitig) |
| (nur falls server-seitig, Phase 2+) | `access_as_user` | via OBO: `Tasks.ReadWrite` (+`Group.ReadWrite.All`) | **ja** (Secret→Key Vault) |

**OIDC-Scopes** (`openid`, `profile`, `email`, `offline_access`) bleiben beim Login wie bestehend. **Keine** mandantenweiten oder Authentication-Method-Scopes (Least-Privilege, vgl. `Entra-App-Setup.md`).

---

## 5. Anforderungen an WS-3 (azure-platform) — Backend-Entra-App

Damit WS-2 validieren kann, registriert **WS-3** eine **eigene Backend-Entra-App** (getrennt von der bestehenden Add-in-App `79230494-…`):

1. **Neue App-Registrierung** „EmailAssistant Backend (Pilot)", **Single-Tenant** (Pilot-Tenant `d04b30c6-…`).
2. **Application ID URI setzen:** `api://<BACKEND_APP_ID>` (Standard) — Wert an WS-4/WS-2/Add-in zurückmelden.
3. **Delegierten Scope „Expose an API" anlegen:** `access_as_user` (Admin + User consent, Anzeigename z. B. „Access EmailAssistant Backend as the signed-in user").
4. **`requestedAccessTokenVersion = 2`** im App-Manifest (saubere v2.0-Tokens).
5. **Add-in-Client vorautorisieren:** die bestehende Add-in-App `79230494-f888-4252-8576-baf6e7445ce6` als `preAuthorizedApplication` für den Scope `access_as_user` eintragen → kein zusätzlicher Consent-Prompt für Pilotnutzer.
6. **Kein Client-Secret/Zertifikat** für Phase 1 (kein OBO). Falls je OBO: Secret **ausschließlich** in Key Vault.
7. **Zurückliefern an WS-2/WS-4/Add-in:** `BACKEND_APP_ID` (GUID), Application-ID-URI, Scope-Name, Discovery-URL.

**Werte, die WS-3 als Konstante bereitstellt (Platzhalter bis Registrierung):**
```
TENANT_ID (Pilot)       = d04b30c6-8122-4f1b-b1a7-588420b2be02
BACKEND_APP_ID          = <von WS-3 nach Registrierung>
BACKEND_APP_ID_URI      = api://<BACKEND_APP_ID>
BACKEND_SCOPE           = api://<BACKEND_APP_ID>/access_as_user
ISSUER (v2.0)           = https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02/v2.0
OIDC DISCOVERY          = https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02/v2.0/.well-known/openid-configuration
```

---

## 6. Multi-Tenant (Pilot zuerst, Produkt später)

- **Pilot:** Single-Tenant. Issuer/`tid` **fest** auf Pilot-Tenant gepinnt (§2.1). Einfach und sicher.
- **Produkt (später):** Backend-App auf Multi-Tenant umstellen. Dann:
  - Issuer **nicht** auf einen Tenant pinnen, sondern Form `https://login.microsoftonline.com/{tid}/v2.0` validieren **und `tid` gegen eine Allowlist onboardeter Tenants** prüfen (kein Wildcard-Vertrauen).
  - JWKS pro Tenant über dessen Discovery-Dokument (oder das gemeinsame v2.0-Keys-Endpoint) auflösen.
  - Pro Tenant: Admin-Consent + AVV (DSGVO, §28). EU-Region beibehalten.
- **Baulich vorbereiten (WS-3):** Validierungs-Konfiguration so gestalten, dass Tenant-Pinning per Konfig auf Allowlist umschaltbar ist (kein Code-Rewrite).

---

## 7. Sicherheits-/DSGVO-Leitplanken (verbindlich)

- **Keine** Secrets/Tokens im Klartext, in Logs, in URLs oder im Repo. OBO-Secret (falls je) → **Key Vault**.
- Client-ID/Tenant-ID sind **keine** Secrets (stehen ohnehin client-seitig) — dürfen im Repo stehen.
- **Token nie loggen**; für Audit höchstens pseudonyme Claims (`oid`/`tid`) und nur soweit nötig (Datenminimierung).
- Nur **RS256**; `alg:none` ablehnen. JWKS mit Key-Rotation cachen.
- **KI-Kennzeichnung** (EU AI Act) betrifft die Engine-Outputs, nicht dieses Auth-Dokument — hier nur referenziert.

---

## 8. Definition of Done (dieser Vertrag)

- [x] Token-Beschaffung Add-in→Backend beschrieben (NAA + MSAL-Dialog-Fallback).
- [x] Validierungsweg (Audience/Issuer/JWKS/Signatur/Expiry/Scope) festgelegt + Python-Stub als Referenz.
- [x] OBO: für Phase 1 **ausgeschlossen**, Bedingungen/minimale Scopes für später dokumentiert.
- [x] Minimal-Scopes je Funktion tabelliert; Multi-Tenant-Hinweis.
- [x] Konkrete Anforderungen an WS-3 (Backend-App) und WS-2 (Validierungs-Middleware).
- [ ] **Offen extern:** WS-3 liefert `BACKEND_APP_ID` + Application-ID-URI → Platzhalter oben ersetzen. Dialog-Fallback-Redirect in Entra ergänzen (`Entra-App-Setup.md`).
