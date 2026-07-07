# Server-seitige Auto-Kategorisierung (Graph Change Notifications) — Status

> 🔒 **Sperre aktiv (bis EU-Engine-A/B-Gate):** Abnahme NUR gegen ein **Test-Postfach mit
> synthetischen/anonymisierten Mails**. **Keine echten Kundenmails.** Diese Sperre bleibt sichtbar
> und wird hier **nicht** aufgehoben.

Auto-Kategorisierung **eingehender** Mails mit deutschen Outlook-Kategorien, **server-seitig** über
Microsoft **Graph Change Notifications** (EU-Backend). Nötig, weil `OnNewMessageReceived` **nicht**
als zuverlässiges Client-Event existiert. Ergänzt den bestehenden client-seitigen LaunchEvents-Pfad
(`docs/Auto-Kategorisierung-Plan-Status.md`), ohne dessen Fachlogik zu duplizieren.

**Stand:** gebaut + funktional bewiesen, was ohne echtes M365/Graph/Deploy beweisbar ist. Alles mit
Deploy-/Consent-/Subscription-/Compliance-Bedarf ist **vorbereitet + dokumentiert**, **nicht scharf
geschaltet**.

---

## 1. COMPLIANCE-GATE (primär) — DSFA / DSGVO / AVV

Server-seitige Verarbeitung **aller eingehenden** Mail-Inhalte durch die KI = großer
Verarbeitungs-Footprint. **Ohne die folgende Freigabe KEIN Produktiv-Rollout auf echte Postfächer.**

### 1.1 Datenschutz-Folgenabschätzung (DSFA / Art. 35 DSGVO) — erforderlich
Eine DSFA ist durchzuführen, weil: (a) **systematische, umfangreiche** Verarbeitung (jede eingehende
Mail eines Postfachs), (b) potenziell **besondere Kategorien** personenbezogener Daten im Freitext,
(c) Einsatz eines **KI-Systems** (EU-AI-Act-Transparenzpflichten). Inhalte:
- **Verarbeitungsübersicht:** Graph liefert nur `messageId` + Metadaten (kein Inhalt in der
  Notification). Das Backend lädt Betreff/Absender/Body **transient** via Graph, reicht sie an
  `/categorize` (EU-Mistral) und **verwirft** sie danach. **Kein Mail-Inhalt wird persistiert.**
- **Risiken & Abhilfen:** Fehlkategorisierung → nur additive KI-Kategorie mit sichtbarem Präfix,
  **manuelle Kategorien werden nie überschrieben**; Fehlzustellung → Application Access Policy auf
  Pilot-Postfächer; Secret-Leak → clientState/Keys nur Key Vault; Logging-Leak → Betreff/Absender/
  Body/Token/clientState werden **nie** geloggt (nur Kategorie-Key + Statuscodes).
- **Erforderlichkeit/Verhältnismäßigkeit:** Zweck = Postfach-Triage/Sortierung; mildere Mittel
  (rein manuell) sind für den Anwendungsfall unzureichend; Datenminimierung durch Nicht-Speicherung.

### 1.2 Rechtsgrundlage (Art. 6 DSGVO)
- **Art. 6 Abs. 1 lit. f** (berechtigtes Interesse: effiziente Postfach-Organisation) als
  Arbeitsannahme, **abzuschließen** mit Interessenabwägung; alternativ **lit. b** (Vertrag), wenn
  arbeitsvertraglich/organisatorisch verankert. **Beschäftigtendaten:** ggf. **§ 26 BDSG** +
  **Betriebsrat/Mitbestimmung** beachten. → **Rechtsprüfung durch den Verantwortlichen.**

### 1.3 AVV-Kette (Art. 28 DSGVO)
- **Microsoft 365 / Graph** (Datenverarbeiter, Tenant-Region) — AVV vorhanden (M365-DPA).
- **EU-Engine (Mistral-Large-3 via Azure AI Foundry, GWC)** — AVV/Zusicherung **EU-Datenresidenz**
  erforderlich (siehe `docs/EU-Engine-Gate-Entscheidung.md`, `docs/Spike-B-Engine-EU.md`).
- **Azure (Hosting EU, GWC)** — Microsoft-DPA. Kette lückenlos dokumentieren; Unterauftragsverarbeiter
  listen.

### 1.4 Zweckbindung & Datenminimierung
- **Zweck:** ausschließlich Kategorisierung/Triage. Keine Weiterverarbeitung, kein Profiling darüber
  hinaus, **keine automatische Personen-Zuweisung**.
- **Minimierung:** kein Inhalt gespeichert (nur `categorize`); Graph-`$select` beschränkt auf
  `subject,from,body,categories,conversationId`; Application-Permissions minimal + Access Policy.

### 1.5 EU-Residenz & KI-Transparenz (EU AI Act)
- Webhook + Verarbeitung im **EU-Backend** (GWC); Graph-Daten bleiben Tenant-Region;
  clientState/Secret im **Key Vault**.
- **KI-Kennzeichnung (Art. 50):** jede KI-gesetzte Kategorie trägt den sichtbaren Präfix **`KI · `**
  (`KI_KATEGORIE_PREFIX`), nicht versteckt.

**Gate-Ergebnis:** DSFA + Rechtsgrundlage + AVV-Abschluss sind **Voraussetzung** für Produktiv-Rollout
auf echte Postfächer. Bis dahin: **nur synthetische Mails / Test-Postfach.**

---

## 2. Gebaut & funktional bewiesen (Code + Proof)

### 2.1 Kategorie-Logik (Python-Spiegel, keine Divergenz)
`engine/mailcategory.py` — **1:1-Portierung** von `addin/src/eventCategorize.ts` (Quelle der
Wahrheit): 9 deutsche Master-Kategorien mit Graph-Presets, KI-Präfix, `map_categorize_to_category`
(deterministische Präzedenz), `compute_master_categories_to_create/…_to_add`, `compute_transition`,
`next_category_after_send`, `follow_up_transition`.
→ **Paritäts-Wächter** `tests/test_mailcategory_parity.py` parst die TS-Datei und vergleicht Feld
für Feld (Divergenz = Test rot).

### 2.2 Webhook + Verarbeitungs-Pipeline
`backend/notifications.py` + Route `POST /notifications` in `backend/app.py`:
- **Validierungs-Handshake** (`validationToken`-Echo, 200 text/plain).
- **clientState-Prüfung** konstantzeitig, **fail-closed** (Secret aus Key Vault/Env), 202-Sofortquittung.
- **Pipeline** (async, testbar mit injiziertem GraphClient + Triage-Fn): `get_message` →
  `categorize_mail` → Mapping → Master-Kategorien idempotent → `PATCH categories`
  (KI-Kategorie ergänzt, **manuelle/bestehende KI-Kategorien unberührt**).
- **Route auth-exempt:** Graph sendet kein Backend-Token; Authentizität allein über clientState.

### 2.3 Graph-App-only-Client (Deploy-gated)
`backend/graph_client.py` — `AppOnlyGraphClient` (Managed Identity, Client-Credentials). Token/Body
werden **nie** geloggt. Lokal/in Tests **nie** instanziiert.

### 2.4 Subscription/Renewal-Builder
`graph/subscriptions.py` — reine Builder: `build_subscription`, `build_renewal`, `compute_expiration`
(Clamp < 3 Tage), `needs_renewal`, `inbox_resource`.

### 2.5 Proofs (alle grün)
- `backend/tests/proof_notifications.py` — Handshake, clientState-Gate, volle Pipeline, Idempotenz,
  Nicht-Überschreiben manueller Kategorien, **kein Inhalt im Ergebnis** (DSGVO). **10 Blöcke grün.**
- `tests/test_notifications.py` (17 Tests) + `tests/test_mailcategory_parity.py` (4 Tests) — in der
  pytest-Suite. **Gesamt: 163 passed, 2 skipped.**
- Bestehende Proofs bleiben grün: `proof_endpoints`, `proof_function_app`, `proof_cors`, `proof_auth`,
  `proof_region`, **`proof_deploy_layout`** (Staging enthält jetzt `notifications.py`+`graph_client.py`).

---

## 3. Vorbereitet, NICHT scharf geschaltet (User/Admin/Azure/Compliance)
1. **Admin-Consent** der Application-Scopes `Mail.Read`, `Mail.ReadWrite`, `MailboxSettings.ReadWrite`
   (Runbook §2). Keine Entra-/preAuth-Änderung durch die Entwicklung.
2. **Application Access Policy** auf Pilot-Postfächer (Runbook §4, Exchange-Online-PowerShell).
3. **Key-Vault-Secret** `notification-client-state` + App-Settings
   `NOTIFICATION_CLIENT_STATE_SECRET_NAME`, `NOTIFICATIONS_PROCESSING_ENABLED=true`.
4. **Subscription anlegen** (Runbook §3) + **Renewal-Timer** (Runbook §5) — Code vorhanden, Timer
   bewusst nicht in `function_app.py` registriert.
5. **`func publish`** des EU-Backends (USER/AZURE).
6. **DSFA/Rechtsgrundlage/AVV-Abschluss** (Abschnitt 1) durch den Verantwortlichen.
7. **Live-Abnahme** nur mit synthetischen Mails / Test-Postfach (🔒 A/B-Gate).

## 4. Invarianten-Nachweis (Kurz)
| Invariante | Umsetzung | Beleg |
|---|---|---|
| KI-Kennzeichnung `KI · ` | `mailcategory.KI_KATEGORIE_PREFIX` | parity-Test, proof §3 |
| Keine autom. Personen-Zuweisung | Pipeline setzt nur Kategorie | notifications.py |
| Manuelle Kategorien nie überschrieben | `compute_categories_to_add`/`_transition` | proof §4/§5, pytest |
| Secrets nur Key Vault/Env | `resolve_notification_client_state` | config.py |
| Token/Graph-Token/Inhalt nie geloggt | nur `key`+Statuscode geloggt | proof §10, code-Review |
| Kein Mail-Inhalt persistiert | Body transient, kein Store | notifications.py |
| clientState fail-closed | `verify_client_state` | proof §7, pytest |

## 5. Referenzen
- `graph/Subscription-Runbook.md` (Consent, Subscription, Access Policy, Renewal, Abnahme)
- `docs/Auto-Kategorisierung-Plan-Status.md` (client-seitiger LaunchEvents-Pfad)
- `engine/mailcategory.py` · `backend/notifications.py` · `backend/graph_client.py` · `graph/subscriptions.py`
- Proofs: `backend/tests/proof_notifications.py`, `tests/test_notifications.py`, `tests/test_mailcategory_parity.py`
