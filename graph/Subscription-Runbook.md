# Runbook — Graph Change Notifications für server-seitige Auto-Kategorisierung

**Revier:** `graph-integrator` · **Skills:** graph-api-reference, dsgvo-compliance, session-coordination
**Status:** **VORBEREITET, NICHT scharf geschaltet.** Anlegen echter Subscriptions, Admin-Consent
und `func publish` sind **USER/ADMIN/AZURE-Aktionen** — dieses Runbook beschreibt sie, führt sie
**nicht** aus.

> 🔒 **Sperre aktiv (bis EU-Engine-A/B-Gate):** Abnahme NUR gegen ein **Test-Postfach mit
> synthetischen Mails**. Keine echten Kundenmails. Diese Sperre bleibt sichtbar.

---

## 0. Warum server-seitig?
`OnNewMessageReceived` existiert **nicht** als zuverlässiges Client-Event für eingehende Mail →
Auto-Kategorisierung eingehender Mails geht **nur** server-seitig über **Graph Change Notifications**.
Der Webhook + die Verarbeitung laufen im **EU-Backend** (`emailassist-dev-func-etadaf`, Germany West
Central); Graph-Daten bleiben in der Tenant-Region.

## 1. Architektur (gebaut)
```
Graph  --(POST created-Notification, clientState)-->  POST /api/notifications  (EU-Backend)
                                                        │  Handshake (validationToken echo)
                                                        │  clientState-Prüfung (Key Vault)
                                                        │  202 sofort
                                                        └─(async)─> get_message → /categorize (EU-Mistral)
                                                                    → Mapping (mailcategory) → Master-Kat.
                                                                    idempotent → PATCH categories (KI-Präfix)
```
Code:
- Webhook + Pipeline: `backend/notifications.py`, Route in `backend/app.py` (`POST /notifications`).
- Graph-App-only-Client: `backend/graph_client.py` (`AppOnlyGraphClient`, Managed Identity).
- Kategorie-Logik (Spiegel von `addin/src/eventCategorize.ts`): `engine/mailcategory.py`.
- Subscription-Builder: `graph/subscriptions.py` (rein, testbar).

## 2. Graph-Berechtigungen (Application) — **nur dokumentiert, Admin-Consent = ADMIN-Aktion**
Minimal halten:

| Permission | Typ | Wofür | Pflicht? |
|---|---|---|---|
| `Mail.Read` | Application | Nachricht laden (Betreff/Absender/Body) für /categorize | Ja |
| `Mail.ReadWrite` | Application | `categories` der Nachricht PATCHen | Ja |
| `MailboxSettings.ReadWrite` | Application | Outlook-**Masterkategorien** idempotent anlegen | Ja |

- Consent: **Admin-Consent** im Entra-Portal (Enterprise Application → Permissions → Grant admin
  consent). **Keine** Entra-App-/preAuth-Änderung durch die Entwicklung.
- **Least Privilege / Datenminimierung:** Application-Permissions gelten tenantweit → zwingend per
  **Application Access Policy** (Abschnitt 4) auf die **Pilot-Postfächer** einschränken.

## 3. Subscription anlegen (nach Consent) — **USER/ADMIN**
`notificationUrl` = `https://<function-host>/api/notifications`. `clientState` = Secret aus dem
**Key Vault** (`emailassistdevkvetadafrr`, Secret-Name z. B. `notification-client-state`) — **nie**
im Klartext ins Repo. Payload aus `graph/subscriptions.build_subscription(...)`:

```jsonc
POST https://graph.microsoft.com/v1.0/subscriptions
{
  "changeType": "created",
  "notificationUrl": "https://<host>/api/notifications",
  "lifecycleNotificationUrl": "https://<host>/api/notifications",
  "resource": "users/<PILOT_USER_ID>/mailFolders('inbox')/messages",
  "expirationDateTime": "<jetzt + ~4000 min, < 3 Tage>",
  "clientState": "<Secret aus Key Vault>"
}
```
Beim `POST` ruft Graph **synchron** den Webhook mit `?validationToken=...` auf → unser Handler
echot ihn als `text/plain`/200 zurück (`build_validation_response`). Schlägt der Handshake fehl,
legt Graph die Subscription nicht an.

**App-Settings der Function-App (Voraussetzung, ADMIN):**
```
NOTIFICATION_CLIENT_STATE_SECRET_NAME = notification-client-state   # Key-Vault-Secret-Name
NOTIFICATIONS_PROCESSING_ENABLED      = true                        # schaltet die Verarbeitung scharf
```
(Ohne `NOTIFICATIONS_PROCESSING_ENABLED=true` macht der Webhook nur Handshake + clientState + 202,
verarbeitet aber nicht — der sichere Default.)

## 4. Application Access Policy (Postfach-Einschränkung) — **ADMIN, Exchange Online PowerShell**
Schränkt die tenantweiten Application-Permissions auf eine Sicherheitsgruppe der Pilot-Postfächer ein:
```powershell
# Exchange Online PowerShell (Connect-ExchangeOnline als Admin)
New-ApplicationAccessPolicy `
  -AppId "<BACKEND_OR_MI_APP_ID>" `
  -PolicyScopeGroupId "PilotPostfaecher@<tenant>.onmicrosoft.com" `
  -AccessRight RestrictAccess `
  -Description "EmailAssistant Auto-Kategorisierung: nur Pilot-Postfaecher"

# Prüfen (muss Granted=... für Pilot, Denied für Fremdpostfach zeigen):
Test-ApplicationAccessPolicy -AppId "<APP_ID>" -Identity "pilot@<tenant>"
Test-ApplicationAccessPolicy -AppId "<APP_ID>" -Identity "fremd@<tenant>"
```

## 5. Renewal (Ablauf ~3 Tage) — Timer-Job, **vorbereitet**
Message-Subscriptions laufen nach max. ~4230 min ab. `graph/subscriptions.py` liefert:
- `needs_renewal(expiration, now)` → True bei < 12 h Restlaufzeit,
- `build_renewal()` → `PATCH /subscriptions/{id}` mit neuem `expirationDateTime`.

Ready-to-wire als Azure-Functions-**Timer-Trigger** (z. B. alle 6 h) — bewusst NICHT in
`function_app.py` registriert (kein Scharfschalten). Zum Aktivieren nach Deploy hinzufügen:
```python
# function_app.py (nur nach Freigabe hinzufügen)
@app.timer_trigger(schedule="0 0 */6 * * *", arg_name="t", run_on_startup=False)
def renew_subscriptions(t):
    from graph.subscriptions import needs_renewal, build_renewal
    # 1) GET /subscriptions  2) für jede: if needs_renewal(exp): PATCH build_renewal()
    ...
```

## 6. Abnahme (funktionaler Live-Nachweis) — 🔒 nur synthetische Mails
1. Consent erteilt, Application Access Policy auf Test-Postfach aktiv, App-Settings gesetzt, Subscription angelegt (Handshake ok).
2. **Synthetische** Testmail (`tests/fixtures/testmails.md`) ins Test-Postfach → prüfen: `KI · …`-Kategorie
   automatisch gesetzt; manuelle Kategorien unangetastet.
3. Log prüfen: **kein** Betreff/Absender/Body/Token/clientState geloggt (nur `key=…`, Statuscodes).

## 7. Was NICHT gemacht werden darf (Guardrails)
- Kein `func publish`, kein Admin-Consent, keine echte Subscription durch die Entwicklung.
- Kein Mail-Inhalt persistieren (nur `categorize`); clientState/Secret nur Key Vault.
- Keine automatische Personen-Zuweisung; keine Aufhebung der synthetisch-Mail-Sperre.
- Keine Entra-App-/preAuth-Änderung.
