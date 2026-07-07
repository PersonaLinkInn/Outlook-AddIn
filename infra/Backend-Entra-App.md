# Backend-Entra-App & Token-Validierung (WS-3 ↔ WS-4)

**Revier:** `azure-platform` · **Stand:** 2026-06-30 · Abstimmung mit `graph-integrator` (WS-4) offen.

Die **Backend-API** ist eine **eigene** Entra-App-Registrierung (getrennt von der Add-in-Client-App
aus Spike A). Ihr Application-ID-URI ist die **Audience**, gegen die das Backend eingehende
Add-in-Tokens validiert.

---

## 1. Zwei getrennte Apps

| Rolle | App | Quelle |
|---|---|---|
| **Client** (Add-in, holt Token) | `EmailAssistant Add-in (Pilot)` · Client `79230494-f888-4252-8576-baf6e7445ce6` | `docs/Entra-App-Setup.md` (Spike A) |
| **API** (Backend, validiert Token) | `EmailAssistant Backend API (Pilot)` · **neu** via `scripts/register-backend-entra-app.ps1` | dieses Dokument |

---

## 2. Getroffene Annahme (>>> MIT WS-4 ZU BESTAETIGEN <<<)

Solange kein Token-Vertrag von WS-4 (graph-integrator) in `docs/` vorliegt, gilt diese Annahme:

| Feld | Annahme | App-Setting (gesetzt durch Bicep) |
|---|---|---|
| **Audience** | `api://<backend-app-id>` (Application-ID-URI) | `BACKEND_AUDIENCE` |
| **Scope (delegiert)** | `access_as_user` → Token mit Scope `api://<backend-app-id>/access_as_user` | — |
| **Issuer (v2.0)** | `https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02/v2.0` (Single-Tenant Pilot) | `EXPECTED_ISSUER` |
| **Token-Version** | v2 (`requestedAccessTokenVersion = 2`) | — |
| **PreAuthorization** | Add-in-Client `79230494-…` vorautorisiert (kein separater Consent) | — |
| **Signaturpruefung** | JWKS von `https://login.microsoftonline.com/<tenant>/discovery/v2.0/keys` | — |

> **Offene Punkte fuer WS-4:**
> 1. Bestaetigen: Audience = `api://<app-id>` ODER reine App-ID-GUID?
> 2. Scope-Name `access_as_user` ok, oder anderer Vertrag?
> 3. **On-Behalf-Of noetig?** Falls das Backend selbst Graph (To Do/Planner) ruft → OBO + Client-Secret/
>    Zertifikat → **Key Vault** (`requestedAccessTokenVersion = 2`). Aktuelle Annahme: Graph laeuft
>    client-seitig per NAA (Spike A), Backend macht **kein** OBO → **kein** Client-Secret noetig.

---

## 3. Multi-Tenant baulich vorbereitet

- Registrierungs-Skript: `-SignInAudience AzureADMultipleOrgs` schaltet Multi-Tenant.
- Token-Validierung dann gegen den `/organizations`- bzw. `/common`-Issuer + `tid`-Pruefung
  (Allowlist erlaubter Tenants). `EXPECTED_ISSUER` im Bicep entsprechend ueberschreiben.
- **Pilot bleibt zunaechst Single-Tenant** (`AzureADMyOrg`).

---

## 4. Validierung im Backend (Vertrag fuer WS-2/engine-extractor)

Das Backend (Revier `backend/`, nicht WS-3) liest die App-Settings und validiert je Request:
1. Signatur gegen JWKS (Issuer-Discovery).
2. `iss` == `EXPECTED_ISSUER`.
3. `aud` == `BACKEND_AUDIENCE`.
4. `scp` enthaelt `access_as_user`.
5. (Multi-Tenant) `tid` in Allowlist.

Hosting (WS-3) liefert nur die **Konfiguration** (App-Settings) — die Pruef-Logik gehoert in `backend/`.
