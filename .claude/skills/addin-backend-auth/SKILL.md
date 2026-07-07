---
name: addin-backend-auth
description: Add-in-seitige Auth — NAA/MSAL Dual-Token (Graph-Token A vs. Backend-Token B), Dialog-Fallback, BACKEND_SCOPE-Konfig, isSetSupported-Gating, Token nie loggen. Laden bei Arbeit an addin/src/auth.* und Backend-Calls.
---

# Add-in Backend-Auth — Dual-Token (NAA/MSAL)

Verbindliche Referenz für die Token-Beschaffung im Add-in. Quelle der Wahrheit: `graph/Token-Contract.md`.

## Zwei Tokens, zwei Audiences (NICHT verwechseln)
- **Token A → Microsoft Graph** (`scopes: ['User.Read','Tasks.ReadWrite',…]`): bleibt im Add-in für direkte
  Graph-Calls (To Do/Planner). **Bestehend** (`addin/src/auth.ts`, `graphClient.ts`) — unverändert lassen.
- **Token B → Backend-API** (`scopes: ['api://<BACKEND_APP_ID>/access_as_user']`): **wird an das Backend
  gesendet**. NEU. Ein Token hat **genau eine** Audience — der Graph-Token darf NIE ans Backend.

## getBackendToken() — Muster
```ts
const BACKEND_SCOPE = `api://${BACKEND_APP_ID}/access_as_user`; // BACKEND_APP_ID aus Konfig (WS-3)
const req = { scopes: [BACKEND_SCOPE] };
try {
  return (await pca.acquireTokenSilent(req)).accessToken;        // NAA, transparent
} catch (e) {
  if (!(e instanceof InteractionRequiredAuthError)) throw e;
  return (await pca.acquireTokenPopup({                          // Pflicht-Fallback
    ...req, redirectUri: 'https://localhost:3000/dialog.html',
  })).accessToken;
}
```
- Dieselbe `pca`-Instanz wie für Token A; MSAL trennt per Scope/Resource im Cache.
- **Transport:** nur HTTPS, `Authorization: Bearer <Token B>`. Token NIE in URL/Query/Log/Storage.

## Fallback-Kette (Pflicht laut CLAUDE.md)
1. NAA `acquireTokenSilent`.
2. `acquireTokenPopup` / MSAL-Dialog auf `dialog.html` (Redirect muss in Entra als SPA registriert sein — offen).
3. Optional `Office.auth.getAccessToken` nur, wenn die Manifest-`WebApplicationInfo`-App = Backend-App
   (sonst Audience-Mismatch).

## Konfiguration & Dev
- `BACKEND_APP_ID` / `BACKEND_SCOPE` als Konfig, kein Hardcode des Tokens. Platzhalter bis WS-3 die
  Backend-App registriert; **Dev** testet gegen ein lokal mit `AUTH_DISABLED=true` gestartetes Backend.
- Defensiv gegen Requirement Sets (`Office.context.requirements.isSetSupported('Mailbox','1.x')`), Floor = Mac.

## Leitplanken
- Client-ID/Tenant-ID sind **keine** Secrets (dürfen im Repo). **Tokens schon** — nie loggen/persistieren.
- Bricht Token A nicht: der bestehende Graph-Pfad bleibt funktionsfähig.
- Revier-Abgrenzung: Auth lebt in `addin/src/auth.*` (graph-integrator); UI/Manifest/Build = addin-developer.
