# graph/ — Microsoft Graph & Entra

**Revier:** `graph-integrator` · **lädt Skills:** graph-api-reference, dsgvo-compliance, session-coordination

Microsoft-365-Anbindung: Auth + Aufgaben-Sync.

## Inhalt (Soll)
- **Entra-SSO:** Add-in holt Token via `Office.auth.getAccessToken`; Backend validiert
  (Issuer/Audience/Signatur), ggf. On-Behalf-Of für Graph-Scopes.
- **CRM-light:** Aufgaben als Microsoft **To Do / Planner**-Tasks anlegen & zuweisen.
- Robustheit: `@odata.nextLink`-Pagination, 429-Backoff, minimale Scopes.

## DoD
Realer Graph-Call nachgewiesen (Task erscheint im echten Planner/To Do). Tokens nie geloggt.
Freigabe durch `security-compliance-guard`.
