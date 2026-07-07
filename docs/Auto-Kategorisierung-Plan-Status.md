# Auto-Kategorisierung (Auto-Set + Auto-Change) — Plan & Status

> ## ⛔ CLIENT-PFAD OBSOLET (Befund 2026-07-03, Vermerk Gesamtreview 2026-07-07)
> Der hier beschriebene **LaunchEvents-Weg funktioniert nicht**: das Event `OnNewMessageReceived`
> **existiert in Office.js nicht** (nur Compose-/Send-Events). Manifest-/Webpack-Einträge wurden am
> 2026-07-03 wieder entfernt; `src/eventCategorizeRuntime.ts` + `src/eventhandler.html` wurden am
> 2026-07-07 (T14) geloescht (in der Git-Historie erhalten). **Der Auto-Weg ist server-seitig** →
> `Auto-Kategorisierung-ServerSide-Status.md` + `graph/Subscription-Runbook.md`.
> **Weiterhin kanonisch gültig** aus diesem Doc: Kategorien-Tabelle, Mapping- und Übergangsregeln
> (gespiegelt in `engine/mailcategory.py`, Paritäts-Wächter `tests/test_mailcategory_parity.py`)
> sowie die manuelle Kategorisierung B über den Task-Pane-Button (LIVE).

> 🔒 **Sperre aktiv (bis EU-Engine-A/B-Gate):** Abnahme NUR mit **synthetischen/anonymisierten**
> Testmails. **Keine echten Kundenmails.** Diese Sperre bleibt sichtbar und wird hier NICHT aufgehoben.

Ereignisbasierte, KI-gestützte Kategorisierung eingehender Mails mit **deutschen Outlook-Kategorien**
(Auto-Set bei Eingang) und automatischer **Umkategorisierung nach Bearbeitung** (Auto-Change).
Läuft als **LaunchEvents-Add-in** NEBEN der bestehenden Task-Pane (die Task-Pane läuft nur beim Öffnen
und kann das nicht leisten).

Stand: gebaut + headless bewiesen, was ohne Outlook/M365/Deploy beweisbar ist. Alles mit
Deploy-/M365-/Graph-/Compliance-Bedarf ist **vorbereitet + dokumentiert**, aber **nicht scharf geschaltet**.

## KOORDINATOR-INTEGRATION erledigt (2026-07-02)
- ✅ **Webpack-Event-Entry** (`webpack.config.js`: zweiter Entry `eventhandler` → `eventCategorizeRuntime.ts`, `output.filename='[name].js'`) + **`src/eventhandler.html`** (laedt Office.js + Bundle). Build erzeugt `dist/eventhandler.js` + `dist/eventhandler.html`.
- ✅ **Unified-JSON-Manifest** (`manifest.template.json`): `EventRuntime` (code.page=eventhandler.html, script=eventhandler.js) + `autoRunEvents` (`newMessageReceived`→onNewMessageReceived; `messageSending`→onMessageSend, sendMode=softBlock). JSON syntaktisch/strukturell geprueft.
- ✅ **XML-Manifest bewusst UNVERAENDERT** (task-pane-only): LaunchEvents im XML wuerden ein verschachteltes `VersionOverridesV1_1` mit voller Command-Surface-Duplizierung erfordern (Bruch-Risiko) UND ein side-geloadetes XML feuert LaunchEvents ohnehin nicht. Events laufen ueber das Unified-JSON (zentrale M365-Bereitstellung). XML per `office-addin-manifest validate` als gueltig bestaetigt.
- ✅ **Deployt** auf den EU-Static-Host (eventhandler.html/js HTTP 200, manifest.json mit EventRuntime), `Cache-Control: no-cache`. Typecheck + alle 6 Proof-Suites gruen.

**Zum SCHARFSCHALTEN verbleibt (User/Admin/Compliance):**
1. **Zentrale M365-Bereitstellung des Unified-Manifests** (`manifest.json`) im M365-Admin-Center — `OnNewMessageReceived` feuert NUR zentral bereitgestellt, nicht per Sideload.
2. **Graph-Scope `Mail.ReadWrite` + Admin-Consent** — nur fuer den Auto-Change der URSPRUNGS-Mail (Punkt 3 unten). Auto-Set bei Eingang laeuft ohne Graph-Scope (Office.js `item.categories`).
3. 🔒 **A/B-Gate + synthetische Mails** — Auto-Kategorisierung verarbeitet echte Eingangsmails durch die KI: bis EU-Engine-A/B-Gate nur Test-Postfaecher/synthetische Mails.

## Was gebaut & bewiesen ist (Code + Proof)
- **Reine Logik:** `addin/src/eventCategorize.ts` (Office-/DOM-/Netz-frei → headless testbar).
  - 9 deutsche Master-Kategorien mit Outlook-Preset-Farben (Office.js `PresetN` **und** Graph `presetN`).
  - **Mapping** `mapCategorizeToCategory()`: `/categorize`-Ergebnis → **genau eine** deutsche Kategorie
    (deterministische Präzedenz).
  - **Übergangsregeln** `nextCategoryAfterSend()` / `followUpTransition()` (rein, testbar).
  - **Idempotenz/Nicht-Überschreiben:** `computeMasterCategoriesToCreate()`,
    `computeCategoriesToAdd()`, `computeTransition()` — fassen **manuelle** Nutzer-Kategorien nie an.
- **Office.js-Runtime:** `addin/src/eventCategorizeRuntime.ts` — LaunchEvent-Handler
  `onNewMessageReceived` (Funktion A) und `onMessageSend` (Funktion B), defensiv per
  `isSetSupported('Mailbox','1.8')` gegated, registriert via `Office.actions.associate`.
- **Proof:** `addin/test/proof_eventcategorize.cjs` (in `npm run proof` verdrahtet). **Alle grün.**
  `npm run typecheck` grün; bestehende Proofs (addin/crmtasks/taskgraph/assign/manifest) bleiben grün.

### Deutsche Master-Kategorien & Farben (kanonisch)
| Key | Anzeigename (mit KI-Präfix) | Farbe | Office.js | Graph |
|---|---|---|---|---|
| ZU_BEANTWORTEN | KI · Zu beantworten | orange | Preset1 | preset1 |
| BESPRECHUNG | KI · Besprechung | rot | Preset0 | preset0 |
| ZUR_KENNTNIS | KI · Zur Kenntnis | blau | Preset7 | preset7 |
| BENACHRICHTIGUNG | KI · Benachrichtigung | türkis | Preset5 | preset5 |
| INTERNE_INFO | KI · Interne Info | violett | Preset8 | preset8 |
| WARTE_AUF_ANTWORT | KI · Warte auf Antwort | gelb | Preset3 | preset3 |
| MARKETING | KI · Marketing | grün | Preset4 | preset4 |
| ERLEDIGT | KI · Erledigt | dunkelgrün | Preset19 | preset19 |
| NACHFASSEN | KI · Nachfassen | hellblau | Preset10 (Steel) | preset10 |

## KI-Kennzeichnung (EU AI Act, Art. 50)
KI-gesetzte Kategorien tragen den **sichtbaren Präfix `KI · `** (Konstante `KI_KATEGORIE_PREFIX`).
Damit sind sie (1) für Nutzer klar als KI-gesetzt erkennbar und (2) technisch von manuellen
Kategorien unterscheidbar → **manuelle Kategorien werden nie überschrieben/entfernt**. Der Präfix wird
nicht versteckt. (Kein Verschleiern.)

## Mapping-Präzedenz (Funktion A, eingehend)
1. `kategorie=spam` → **Marketing**
2. Meeting-Label (termin/meeting/besprechung/einladung/kalender/call/zoom) → **Besprechung**
3. Intern-Label (intern/kollege/team-intern) → **Interne Info**
4. `antwort_noetig=true` → **Zu beantworten**
5. Benachrichtigungs-Label (no-reply/automatisch/system/tracking/…) → **Benachrichtigung**
6. sonst → **Zur Kenntnis**

## Übergänge (Funktion B, nach Bearbeitung)
- Antwort gesendet, **keine** Rückantwort erwartet → **Erledigt**
- Antwort gesendet, Rückantwort erwartet → **Warte auf Antwort**
- (Zeitbasiert/Runbook, nicht Event) „Warte auf Antwort" überfällig → **Nachfassen**

`computeTransition()` entfernt **nur** die alte KI-Kategorie und setzt die neue; manuelle Kategorien bleiben.

---

## Offen: Koordinator-Merge / Deploy / M365 / Compliance-gated

### 1. Manifest-Runtime-Einträge (Koordinator-Merge — geteilte Hot-Files)
Die geteilten `manifest.template.json` / `.xml` wurden bewusst **nicht** umgebaut. Folgende
**additiven** Einträge sind zum Merge vorbereitet. LaunchEvents brauchen eine **Event-Runtime-Seite**
(HTML + JS-Bundle); Ziel-Clients defensiv (siehe Kompatibilität).

**Unified JSON** — im `extensions[0]`-Objekt ergänzen (`autoRunEvents` + Runtime mit `code.page`
für die Event-Runtime, z. B. `https://__ADDIN_HOST__/eventhandler.html`):
```jsonc
"runtimes": [
  {
    "id": "EventRuntime",
    "type": "general",
    "code": { "page": "https://__ADDIN_HOST__/eventhandler.html", "script": "https://__ADDIN_HOST__/eventhandler.js" },
    "lifetime": "short",
    "actions": [
      { "id": "onNewMessageReceived", "type": "executeFunction" },
      { "id": "onMessageSend",        "type": "executeFunction" }
    ]
  }
],
"autoRunEvents": [
  {
    "requirements": { "capabilities": [{ "name": "Mailbox", "minVersion": "1.8" }] },
    "events": [
      { "type": "newMessageReceived", "actionId": "onNewMessageReceived" }
    ]
  }
],
"launchEvents": [
  { "type": "messageSending", "actionId": "onMessageSend", "sendMode": { "type": "softBlock" } }
]
```
> Hinweis: `onMessageSend` (Smart Alerts) ist ein **Send-Mode-Event** — der Handler ruft immer
> `event.completed({ allowEvent: true })` (**No-Auto-Send:** Versand wird nie blockiert/verändert).
> `newMessageReceived` benötigt **zentrale Bereitstellung** (kein Sideload) und Exchange Online.

**XML (VersionOverrides V1.1)** — Runtimes + `LaunchEvent`/`Event`-ExtensionPoints ergänzen
(referenziert dieselbe `eventhandler.html`). Exakter Block wird beim Merge aus dem JSON abgeleitet.

### 2. Webpack-Event-Runtime-Bundle (Koordinator — `webpack.config.js` ist Hot-File)
`addin/webpack.config.js` braucht einen **zweiten Entry** `eventhandler` →
`eventCategorizeRuntime.ts` + eine minimale `eventhandler.html`, die `Office.js` lädt und das
Bundle einbindet. Nicht selbst umgebaut (geteilte Datei). TODO für Koordinator/addin-Lead.

### 3. Graph für Auto-Change der **Ursprungs**-Mail (neuer Scope — nur DOKUMENTIERT)
`onMessageSend` feuert auf dem **ausgehenden** Compose-Item. Die Kategorie der **eingegangenen
Original-Mail** ändern geht nur über **Microsoft Graph** (`conversationId` → Nachricht →
`PATCH /me/messages/{id}` `categories`). Dafür nötig:
- **Neuer Graph-Scope `Mail.ReadWrite`** (bisher nicht angefordert) — **nur dokumentiert**, nicht
  in Entra/preAuth geändert.
- Der Runtime-Hook `configureOriginalCategoryUpdater()` ist als Injektionspunkt vorbereitet; ohne
  konfigurierten Updater wird der Übergang nur **berechnet**, nicht geschrieben.

### 4. Client-Kompatibilität (defensiv)
- **Categories-API** (`item.categories` / `masterCategories`) = **Mailbox 1.8** → per
  `isSetSupported('Mailbox','1.8')` gegated; ältere Clients: **No-Op** statt Fehler.
- **`OnNewMessageReceived`**: New Outlook Windows + **Outlook on the web** sicher; **Classic Windows**
  clientabhängig; **Mac** eingeschränkt. **Mobile:** außer Scope.
- **`OnMessageSend`/Smart Alerts**: Web + New Outlook; Classic/Mac clientabhängig.
- Erfordert **zentrale M365-Bereitstellung** (Admin-Center) — kein reines Sideload.
- Detailtabelle: siehe `docs/Add-in-Kompatibilitaet.md`.

### 5. Abnahme (funktionaler Live-Nachweis) — 🔒 nur synthetische Mails
1. Add-in zentral bereitstellen (Test-Tenant), Event-Runtime aktiv.
2. **Synthetische** Testmail (aus `tests/fixtures/testmails.md`) ins Test-Postfach → prüfen:
   `KI · …`-Kategorie automatisch gesetzt, manuelle Kategorien unangetastet.
3. Auf die Testmail antworten → prüfen: Kategorie wechselt (`KI · Erledigt` bzw.
   `KI · Warte auf Antwort`), Versand nie blockiert.
