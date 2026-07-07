---
name: graph-api-reference
description: Microsoft-Graph-Muster für dieses Projekt — Entra-SSO/Token-Validierung, To Do/Planner-Tasks, Mail-Kontext, Pagination, 429-Backoff, minimale Scopes. Laden bei Graph-/Entra-Integrationsarbeit.
---

# Microsoft Graph — Projekt-Referenz

## Auth (Entra ID)
- **Registrierung (Ist-Stand + Checkliste):** `docs/Entra-App-Setup.md`. **NAA** ist der primäre Weg.
- Add-in: Token via **MSAL.js + NAA** (`acquireTokenSilent` → Fallback `acquireTokenPopup`).
- Backend **validiert** das Token (Issuer, Audience = eigene App-ID, Signatur via JWKS, `exp`).
- Für Graph-Aufrufe ggf. **On-Behalf-Of**-Flow gegen die nötigen Scopes tauschen.
- Scopes **so eng wie möglich**. Tasks: `Tasks.ReadWrite`; Planner: `Group.ReadWrite.All` oder
  delegiert je nach Modell; Mail-Kontext meist schon über `mailbox.item` abgedeckt.

## Endpunkte (Auswahl)
- **Microsoft To Do:** `GET/POST /me/todo/lists`, `/me/todo/lists/{id}/tasks`.
- **Planner:** `POST /planner/tasks` (Body: `planId`, `bucketId`, `title`, `assignments`).
- **Mail (falls nötig):** `GET /me/messages`, `/me/mailFolders`.

## Robustheit
- **Pagination:** Folge `@odata.nextLink`, bis es fehlt.
- **Throttling (429):** `Retry-After`-Header respektieren, exponentielles Backoff.
- **Idempotenz:** beim Task-Anlegen Doppelanlage vermeiden (Client-Key/Dedupe).

## Sicherheit
- Tokens **nie** loggen oder im Klartext ablegen. Secrets aus Key Vault.
- Nur die Daten anfordern, die der Schritt braucht (Datenminimierung, DSGVO).

> Bei Detailfragen die offizielle Doku prüfen (Graph ändert sich) statt Annahmen zu treffen.
