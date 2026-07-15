# ▶ SESSION-HANDOFF — hier weiterarbeiten

**Stand:** 2026-07-07 · **Rolle:** Project-Coordinator · **Pilot-Integration LÄUFT (zentral bereitgestellt)**
*Diese Datei zuerst lesen. Sie überlebt `/compact` und Session-Wechsel.*

## 🟢 STAND 2026-07-15 (2) — EU-Qualitäts-Gate BESTANDEN + Guardrails gehärtet + L2-Settings-Sync

**A/B-Scoring erledigt (User, menschliches 4-Augen).** Ablauf: (1) erstes Scoring des 01.07.-Laufs fand
**3/10 Hard-Gate-Verstöße** (die automatische Vorprüfung hatte 0/10 gemeldet → belegt, dass das Scoring
nötig war). Ursache gegen die KB analysiert: erfundene/zu feste Zeit-/Preiszusagen (mail_01/06/09).
(2) **Guardrails gehärtet** (`engine/draft.py`, DREI→VIER Regeln): keine Zeitangabe ausserhalb der KB /
Kundendauer nicht als Fakt bestätigen (Regel 1); keine festeren Zusagen als die KB, Hedging verbatim
(Regel 3, neu). (3) **Frischlauf** (gehärteter Prompt + Stilblock, EU-only) → menschliches Scoring →
**EU 59,6/60, Hard-Gate 0/10, Kernkriterien 4,0/4,0/4,0 → EU ABSOLUT BESTANDEN.** Doku:
`tests/spike_b/AB-RESULT-TEMPLATE.md` (ausgefüllt). **Offen vor Sperre-Aufhebung:** Ratifizierung
(Guard/DSB) + DSFA (E2) — die Datenschutz-Riegel bleiben separat. Nachweis: pytest 220/2 (neuer
Guardrail-Test), Absolut-Gate aus `score_rubric.py --absolute`.

**L2-Grundlage (gate-frei, supervidiert, 2 Subagents):** Backend `/settings` (GET/PUT, Token B, keyed per
OID) + `settings_store.py` (Azure Table Storage lazy, In-Memory-Fake für Tests) + Add-in Write-through
(`syncSettingsToBackend`, best-effort nach jedem Stil-/Signatur-persist). Vertrag `stil_profil`/`signatur`
3-seitig getestet. Grundlage für L2 „Entwurf liegt bereit" (HalloPetra-Parität). Nachweis: pytest 219/2 →
mit Guardrail-Test 220/2, addin 12/12 Suiten. Default-sicher, nicht live (Table-Storage nur in Azure).

## 🟢 STAND 2026-07-15 — A/B-Gate reframed: Absolut-Gate statt „EU ≥ Anthropic"

**Frage des Nutzers:** Ist das A/B-Scoring noch nötig, wo der Stil aus alten Mails kommt? **Antwort:** Ja —
aber das Gate war falsch geframt. Die Rubrik misst zu ~2/60 Ton/Stil (das deckt das Stilprofil), der Rest ist
Substanz/Safety (Grounding, Halluzination, **erfundene Zusagen/Preise/Fristen** = Hard-Gate). Das eigentliche
Risiko bleibt und wird mit L2 (Hintergrund-Drafting) sogar wichtiger.
**Umgesetzt:** `score_rubric.compute_absolute_decision` + `--absolute` — bewertet NUR den EU-Challenger gegen
feste Schwellen (A Mittel≥44/60, B Hard-Gate=0 k.o., C jedes Kernkriterium≥3,0), **kein Anthropic-Vergleich**
(US darf eh nie Produktion sein). `run_ab.py` lädt jetzt ein synthetisches **Stilprofil** (trifft den
Produktions-Prompt) + `--challenger-only`/`SPIKE_B_CHALLENGER_ONLY` (EU-only, kein Anthropic-Key). Gegen den
historischen Lauf fällt das Absolut-Gate korrekt durch — **wegen des Hard-Gates, nicht wegen Anthropic**.
**Status:** Reframing + Schwellen sind **VORSCHLAG, ratifizierungspflichtig (Guard/DSFA)** —
`docs/EU-Engine-Gate-Entscheidung.md` Nachtrag; T1 in der Pilot-Restliste aktualisiert. Nachweis: pytest
**200/2** (7 neue Absolut-Gate-Tests), Mock-A/B EU-only grün. Vergleichsmodus bleibt erhalten.

## 🟢 STAND 2026-07-08 — Persistenz · kürzere Zusammenfassung · Direkt-Antwortfenster (3 Goals, supervidiert)

Goal-Prompt: `docs/GOAL-PROMPT-Settings-Summary-DirectReply.md`. Supervidiert; disjunkte Arbeit an
Subagents delegiert (Engine-Zusammenfassung; Compliance-Verdikt), Hot-File `taskpane.ts` als Single-Writer.

**Goal 1 — Einstellungen sitzungsübergreifend (gehärtet):** neuer gemeinsamer `addin/src/roamingStore.ts`
(RoamingSettings + localStorage) mit **saveAsync-Retry** — ein still fehlgeschlagenes Speichern (Einstellung
nächste Sitzung weg) wird jetzt erkannt und 1× erneut versucht. `styleProfile.ts` + `signature.ts` laufen
darüber (API unverändert). Nachweis: neu `proof_roamingstore.cjs` (Retry-Fall + Fallback-Schichten).

**Goal 2 — Zusammenfassung kürzer/stichpunktartig + sauberer/schneller:** Engine `summary.py`
`max_tokens 900→450`, Prompt auf **Stichpunkte zuerst** (kernpunkte 3–5, je ~≤8 Wörter; zusammenfassung
max. 1–2 Sätze). Frontend: der fragile **Auto-Summary-Klick-Polling**-Inline-Skript wurde entfernt und durch
einen **direkten einmaligen Aufruf** `autoSummarizeOnce()` in `taskpane.ts` ersetzt (deterministisch, kein
Doppel-Trigger). Render zeigt Stichpunkte (`summary-points`) vor dem knappen Lead. (Engine-Teil via Subagent.)

**Goal 3 — Antwort-Entwurf öffnet DIREKT das Outlook-Antwortfenster (statt Add-in-Vorschau):**
`onCreateDraft` generiert (inkl. Signatur) und öffnet den Entwurf sofort im Outlook-Antwortfenster — **kein
Vorschau-/Editor-Panel mehr**. Der frühere zweistufige Flow (erzeugen → freigeben&einfügen), der Editor,
„Verbessern" und `btnApprove` sind entfernt; das Vorschau-Panel `panelResult` ist raus.
- **🔒 Vier-Augen bleibt gewahrt** (Compliance-Verdikt „Freigabe mit Auflagen", `security-compliance-guard`,
  via Subagent): Das Öffnen läuft AUSSCHLIESSLICH über das **ReleaseGate** (`setPending→approve→insert`),
  `gate.insert` ist der einzige Schreibpfad; `displayReplyForm` **öffnet nur** und **sendet nie** (kein
  Sende-API im Add-in). Öffnen wird **protokolliert** (hash-only Audit, sichtbar). KI-Kennzeichnung bleibt als
  sichtbarer **Hinweis** (`draftHint`) statt Vorschau-Badge. Leerer Entwurf öffnet nichts. Doppel-Signatur:
  Hinweis in den Einstellungen (Outlook-Auto-Antwortsignatur deaktivieren). **Trade-off dokumentiert:** die
  finale Freigabe = der Send-Klick des Nutzers in Outlook (vom Add-in nicht beobachtet). Spec `addin-4augen-ui`
  nachgezogen.
- **Nachweis:** pytest **193/2**, addin **11/11 Suiten** (neu `proof_roamingstore.cjs`; `proof_addin.cjs` +
  `proof_taskpane_ui.cjs` an den Direkt-Flow angepasst — B: direktes Öffnen via Gate + Audit + KI-Hinweis;
  C: Leer-Entwurf öffnet nichts; F: Stichpunkte-first; N: Signatur im geöffneten Antwortfenster), Prod-Build sauber.
- **Live nach Redeploy** (Backend summary + Frontend).

## 🟢 STAND 2026-07-07 (5) — KI-Entwurf übernimmt IMMER Signatur + Formatierung

**Neu (Nutzer-Wunsch):** Der KI-Entwurf trägt jetzt immer die bestehende **Signatur** und behält die
**Formatierung** bei.
- **Signatur-Setting** (⚙ → „Signatur"): roamt mit dem Postfach (`signature.ts`, RoamingSettings +
  localStorage). Wird **verbatim an jeden Entwurf angehängt** (`appendSignature`) und unter der
  Vier-Augen-Freigabe mitgeprüft (Signatur ist Teil des freigegebenen Textes → ReleaseGate-Hash deckt sie).
- **Kein Doppel-Abschluss:** Ist eine Signatur gesetzt, sendet das Add-in `signatur_vorhanden=true` an
  `/draft`; die Engine erzeugt dann KEINE eigene Grußformel/Signatur (`engine/draft.py::_signatur_hinweis`)
  — der reale Abschluss kommt allein aus der hinterlegten Signatur.
- **Verbessern-Pfad sauber:** vor „Verbessern" wird die Signatur abgetrennt (`stripSignature`), die KI
  überarbeitet nur den Rumpf, danach wird die Signatur wieder angehängt (nie umformuliert).
- **Auto-Vorschlag:** „Aus gesendeten E-Mails erstellen" (T15) füllt zusätzlich einen Signatur-Vorschlag
  aus den ROH-Mails (`extractSignatureFromSent`, client-seitig, vor Anonymisierung, nie versendet).
- **Formatierung:** zitiertes Original behält Outlooks Formatierung (unveränderter displayReplyForm-Pfad);
  Signatur-Zeilen bleiben erhalten. Der finale Look ist im echten Outlook-Klick zu bestätigen (User-Schritt).
- **Verträge:** `DraftRequest.signatur_vorhanden` (Python bool ↔ TS optional, Contract-Test deckt es).
- **Nachweis:** pytest **192/2** (2 neue Draft-Tests), addin **10/10 Suiten** (neu `proof_signature.cjs`:
  Store/Extraktion/append/strip/Payload), UI-Proof Sektion **N1–N7** (Signatur angehängt + Flag + Reset),
  Prod-Build sauber. **Live nach Redeploy** (Backend + Frontend).

## 🟢 STAND 2026-07-07 (4) — DEV LIVE + Schreibstil-Auto-Analyse (T15) gebaut

**Dev-Redeploy ausgeführt & verifiziert:** Backend published (Function App listet jetzt
`http_app_func` + `notifications_worker`), `/api/health` → `region=germanywestcentral` +
`wissensbasis: ok (1849 Zeichen)`, `/api/docs` → 404 (in Azure aus), Webhook-Handshake echot.
Frontend auf den EU-Static-Host hochgeladen (no-cache). **Alle Härtungen + Schreibstil-Backend live.**

**NEU T15 — Button „Aus gesendeten E-Mails erstellen" (Einstellungen ⚙):**
Erzeugt das Schreibstil-Profil automatisch aus den zuletzt gesendeten Mails.
- **Fluss:** `acquireMailReadToken()` (Scope `Mail.Read`, inkrementelle Zustimmung) → Graph
  `listSentMailSamples` (`/me/mailFolders/sentitems/messages`, Prefer text) → **Client-Anonymisierung**
  `styleAnalysis.buildStyleSamples` (E-Mail/URL/Telefon + Empfänger-/Absendernamen → Platzhalter) →
  `callStyleProfile` → Backend `/style-profile` → `engine/style.py::analyze_style` (EU-Engine) → Profil
  in den Editor (kein Auto-Speichern; Nutzer klickt „Übernehmen").
- **DSGVO:** Anonymisierung greift technisch VOR jedem Versand; Backend/Engine sehen nie Rohmails;
  Prompt erzwingt zusätzlich Anonymität im Output; gespeichert wird nur das Profil. Damit innerhalb der
  „nur synthetische/anonymisierte Mails"-Sperre.
- **Neu:** `engine/style.py`, `backend` `/style-profile` + `StyleProfileRequest/Response`,
  `addin/src/styleAnalysis.ts`, `auth.acquireMailReadToken`, `graphClient.listSentMailSamples`,
  `backendClient.callStyleProfile`, UI-Button + Handler.
- **Nachweis:** pytest **190/2** (neu `test_engine_style.py` 7 + Endpoint-Tests 4 + Contract-Paar),
  addin `npm run proof` **9/9 Suiten** (neu `proof_styleanalysis.cjs`: Anonymisierung end-to-end +
  Payload), UI-Proof grün (Hook `btnGenerateStyle`), Prod-Build sauber, Dev-Deploy live.
- **🔒 Offen extern (E11):** delegierter Scope **`Mail.Read`** in der Add-in-Entra-App `79230494-…`
  freigeben + Admin-Consent. Fehlt er, meldet der Button einen klaren Hinweis (manueller Weg bleibt).

## 🟢 STAND 2026-07-07 (3) — CODE-PAKET Pilot-Härtung ABGESCHLOSSEN (Git: 6 Commits, alles grün)

**Projekt ist jetzt ein Git-Repo** (T12, Branch `main`, lokale Identity, `.gitignore` für
node_modules/dist/.deploy/pycache; Erstcommit = Ist-Stand + 5 Folge-Commits je Slice).

**Erledigt (Nachweis: pytest 177/2 · 8/8 addin-Proof-Suiten · 7/7 Backend-Proofs · UI-Proof · bicep build · PS-Parse):**
- **T9a — Graph-Webhook-Contract repariert:** `/notifications` quittiert 202 sofort; validierte Items
  gehen in Azure per **Storage-Queue** `emailassist-notifications` (neu `backend/queue_client.py`,
  Base64-Policy, ConnString ODER MI) an den neuen **`notifications_worker`** (queue_trigger in
  `function_app.py`; Fehler → Functions-Retry/Poison). Lokal/Tests unverändert BackgroundTasks.
  Fail-closed: Feature scharf in Azure ohne Queue → Startfehler. clientState wandert NICHT in die Queue.
- **T9b — Lost-Update-Race geschlossen:** `get_message` liefert `@odata.etag`; Kategorien-PATCH mit
  `If-Match`; bei 412 frisch lesen → neu mergen → EIN Retry. Manuelle Kategorien werden nie überschrieben.
- **T3 — Audit-Persistenz:** neu `addin/src/auditPersist.ts` (localStorage, hash-only, Kappung 200);
  beide Gates nehmen initialLog+onLogChanged; Historie überlebt Reload, Freigaben/Bestätigungen NIE
  (Invarianten unverändert, `proof_auditpersist.cjs` neu in der Default-Kette). Schließt Ph2-#3/Ph3-#2.
- **T13 — Backend-Minors:** 429-Backoff 1×2s statt 70s; `LLM_TIMEOUT` wirksam (cfg.timeout);
  KV-Resolver cachen nur Erfolge + `current_engine_cfg()`-Selbstheilung; `/health` zeigt
  `wissensbasis`; Deploy-KB-Fallback (`build_deploy.ps1` staged `wissensbasis.txt` — **PILOT: echte KB!**);
  anthropic-SDK aus engine/requirements raus.
- **T14** tote `eventCategorizeRuntime.ts`/`eventhandler.html` gelöscht · **T4** verifiziert (Prod-dist
  ohne Dev-Override) · **T5** Key via `--file` statt Prozessargument · **T7** `bicepparam
  aiProvider='azure_ai_inference'` (Drift zu real deployt geschlossen).

**⚠️ Live erst nach Redeploy:** Backend-Fixes (inkl. T9a/b, Guards, Schreibstil-Backend) laufen erst
nach `build_deploy.ps1` → `func publish` auf der Function App; Frontend (Schreibstil-UI) nach
ADDIN_HOST-Build + `$web`-Upload. **T9-Scharfschalten bleibt E2/E4-gated** (+ Renewal-Timer offen).
**Nächste Schritte:** `docs/Pilot-Restliste.md` (T1/E1-Scoring = Mensch, dann Dev-Redeploy gemeinsam).

## 🟢 STAND 2026-07-07 (2) — SCHREIBSTIL-PROFIL für KI-Antworten (NEU, proof-grün)

**Feature (Konzept aus dem Gmail-Guide „E-Mail-Automatisierung mit Claude", auf das Add-in übertragen):**
Ein persönliches **Stilprofil** (Anrede-Muster, Aufbau, Abschluss/Grußformel/Signatur, Tonalität,
situative Varianten) wird als Einstellung gepflegt und bei JEDER `/draft`-Anfrage (reply + improve)
mitgesendet. Die Engine hängt es als **reine Formulierungs-Schicht UNTERHALB der Guardrails** ein —
Vorrangklausel + Prompt-Injection-Abwehr: Profil ist KEINE Faktenquelle, kann Regeln/WISSENSBASIS
nicht überstimmen; Profil-Anrede (Du/Sie) schlägt die Standard-Sie-Form.
- **Engine:** `engine/draft.py::_stil_block` + `stil_profil`-Param (rückwärtskompatibel, Kappung 6000).
- **Backend:** `DraftRequest.stil_profil` (optional, max_length 6000) → durchgereicht in `/draft`.
- **Add-in:** neu `src/styleProfile.ts` (RoamingSettings + localStorage-Fallback, Kappung 4000,
  headless testbar); Settings-Overlay-Sektion „Schreibstil der KI-Antworten" (Textarea +
  Übernehmen/Zurücksetzen + Status); taskpane.ts sendet `stil_profil` bei Erzeugen UND Verbessern.
- **Analyse-Weg (manuell):** `docs/Schreibstil-Analyse-Prompt.md` — Stilprofil aus echten,
  **vorher anonymisierten** Mail-Paaren erzeugen (Anonymisierung ist Pflichtregel im Prompt).
  Automatisierte Postfach-Analyse via Graph bewusst NICHT gebaut → Pilot-Restliste **T15** (Scope/Consent/DSGVO).
- **Nachweis:** pytest (5 neue Draft-Tests: Prompt-Einbau+Vorrang, improve-Pfad, Kappung,
  Whitespace-Ignore, Default ohne Profil), Contract-Test 3-seitig grün (Feld beidseitig ergänzt),
  neu `addin/test/proof_styleprofile.cjs` (in `npm run proof`-Kette), `tests/proof_taskpane_ui.cjs`
  Sektion M (Einstellung→Payload reply/improve, Reset→Feld fehlt).
- **Invarianten unverändert:** 4-Augen/No-Auto-Send, KI-Badges, Guardrails, EU-Gate-Sperre.

## 🟢 STAND 2026-07-07 (GESAMTREVIEW — Ist-Stand verifiziert, Fehler gefixt, Planung konsolidiert)

**Kanonische Pilot-Restliste (NEU, die EINE Wahrheit): `docs/Pilot-Restliste.md`** ·
Goal-Prompt für Folge-Sessions: `docs/GOAL-PROMPT-Gesamtreview.md`.

**Verifiziert grün:** pytest **163/2**, addin `tsc` 0 + `npm run proof` komplett grün, 6/6 Backend-Proofs,
Manifest-GUID `ff38b235-…` konsistent über alle 4 Manifest-Dateien. Invarianten (No-Auto-Send/-Create/
-Assign, KI-Badges, Token-/Body-Log-Hygiene, Parität mailcategory.py↔eventCategorize.ts) halten im Code stand.

**Gefixt in diesem Review (Nachweis grün):**
1. **QA-Drift behoben:** `tests/proof_taskpane_ui.cjs` prüfte noch das ENTFERNTE 2-Schritt-UI
   (btnInsert existiert seit dem Ein-Klick-Redesign 2026-07-02 nicht mehr) → auf Ein-Klick umgebaut
   (+ neue L1b-Prüfung: JEDER `$('…')`-Hook aus taskpane.ts existiert im HTML). `proof_theme_views_jsdom.cjs`
   prüfte die ENTFERNTE 4-Views/Theme-Architektur → nach `tests/_obsolete/` (Begründungs-Header).
   ⚠️ Frühere Behauptung „jsdom 60/60 grün" galt seit dem Redesign nicht mehr.
2. **Backend-Härtung** (Code-Review-Funde; live erst nach Redeploy): Fail-closed-Guards gegen
   `AUTH_DISABLED`/fehlenden `AI_PROVIDER` im Cloud-Betrieb (`config.py`, Indikator `WEBSITE_SITE_NAME`),
   429/Timeout-Mapping für den EU-openai-SDK-Pfad in `call_engine` (`app.py` — vorher lief das
   Add-in-Backoff auf dem EU-Pfad nie), `/docs`+`/redoc`+`/openapi.json` in Azure aus,
   `/notifications` tolerant gegen Nicht-Dict-JSON, Graph: 409-tolerante Master-Kategorie-Anlage +
   `Prefer: outlook.body-content-type="text"` bei get_message, toter Import raus.
3. **Planung konsolidiert:** Desktop-Tafel `../PROJEKT-KOORDINATION.md` ⛔-gebannert (steuerte noch den
   obsoleten Graph-Transport!), Client-Event-Teil von `Auto-Kategorisierung-Plan-Status.md` als obsolet
   markiert, GUID-Altverweise `7d3e2f1a-…` korrigiert, `Projekt-Statusbericht.md` mit Überholt-Vermerk.

**Offen bleibende MAJOR-Funde (bewusst NICHT gefixt — größerer Umbau, Feature ist default-AUS):**
- `/notifications`-Verarbeitung via Starlette-BackgroundTasks läuft unter Azure Functions **VOR** der
  202-Antwort → Graph-Timeout/Retry/Drossel. Vor Scharfschalten: **Storage-Queue-Entkopplung** (T9a).
- Kategorien-PATCH ohne `If-Match`/ETag → Lost-Update-Race kann manuelle Kategorien überschreiben (T9b).

**Korrekturen am Aktenstand:** (A) `/draft`-Smoke gegen das deployte Backend ist seit 2026-07-02 real
erbracht (`Fix-Failed-to-fetch-und-Funktionsabnahme.md`) — der ältere „NOCH OFFEN (A)"-Abschnitt unten
ist überholt. Spike-B-„Anthropic-Interim"-Entscheidung ist durch den EU-Cutover überholt (EU-Mistral ist
die aktive Dev-Engine; Anthropic nur Fallback). IaC-Drift: `env/*.bicepparam` sagt noch `anthropic` (T7).
Phase-0-DoD (Pilotfirma+KPIs+DSFA-Start) ist entgegen „Phase 0 ABGESCHLOSSEN" nie belegt worden (E2/E8).
Projekt hat **kein Git-Repo** (nur OneDrive) → T12.

---

## 🟢 STAND 2026-07-03 (Konsolidierung)

**Live & bestätigt:**
- **Dev-server-freies EU-Hosting:** Add-in läuft vom Static-Host `emailassistdevwebetadaf.z1.web.core.windows.net`
  (GWC), Backend `emailassist-dev-func-etadaf` (GWC). **Zentral bereitgestellt** via M365-Admin-Center →
  Integrierte Apps → App type **„Teams app"** → **Unified-Manifest `.zip`** (nicht XML!). Kanonische
  **GUID `ff38b235-7328-4ed1-b327-373c6b42a48b`** (XML+JSON angeglichen). Berechtigung im Unified-Manifest:
  `MailboxItem.ReadWrite.User` (Äquiv. ReadWriteItem). Paket-Bau: manifest.json + assets/icon-color.png +
  assets/icon-outline.png (Forward-Slash-Pfade, Outline 32×32 transparent). Ribbon-Icons = absolute URLs (`url`, nicht `file`).
- **„Failed to fetch" KOMPLETT behoben** (4 gestapelte Ursachen) → `docs/Fix-Failed-to-fetch-und-Funktionsabnahme.md`:
  (1) DefinePlugin-`typeof process`-Bug in backendConfig.ts/authConfig.ts (jetzt DIREKT `process.env.X`),
  (2) NAA-Redirect fehlte → `brk-multihub://<host>` + `brk-9199bf20-…://<host>` in Add-in-Entra-App `79230494`,
  (3) **`openai` fehlte in `backend/requirements.txt`** (jetzt drin, Backend neu deployt),
  (4) präventiv Warm-up (`/health`) + Retry (Netzwerk/5xx) in backendClient.ts. KI-Verbindung (EU-Mistral) läuft.
- **UI:** Ein-Klick-Freigabe — Entwurf „Freigeben & in Antwort einfügen", CRM „Bestätigen & in To Do anlegen";
  **Fälligkeit = Datums-Picker**. No-Auto-Send/No-Auto-Create technisch erzwungen (fourEyes.ts/crmConfirm.ts).
  PL-Branding (Icon/Name „PL-EmailAssistant"). Cache-Fix: `Cache-Control: no-cache` auf Host-Assets.
- **Kategorisierung B (manuell, LIVE):** „Kategorisieren" legt die 9 deutschen `KI · …`-Kategorien idempotent an
  und setzt die passende auf die AKTUELLE Mail (manuelle Kategorien bleiben). Logik: `addin/src/eventCategorize.ts`.

**WICHTIGER Befund:** `OnNewMessageReceived` **existiert nicht** (offizielle MS-Event-Liste geprüft — es gibt KEIN
Client-Event für „Mail im Posteingang empfangen", nur Compose/Send-Events). → **Auto-Kategorisierung eingehender
Mails ist NICHT per Client-Add-in möglich.** Totes Event aus Manifest/Webpack entfernt. Auto-Weg = server-seitig (Goal A).

**Als Goals vorbereitet (Agenten, Code+Proof grün, gated):**
- **Auto-Kategorisierung server-seitig (A)** — GEBAUT + proof-grün (Webhook `POST /notifications`, `engine/mailcategory.py`
  [Python-Spiegel von eventCategorize.ts + Paritäts-Wächter], `backend/notifications.py`, `backend/graph_client.py`,
  `graph/subscriptions.py`). **Processing per Default AUS** (`NOTIFICATIONS_PROCESSING_ENABLED=False`). pytest 163/2.
  Gated (User/Admin/Recht): **DSFA/DSGVO** → **Admin-Consent** (Mail.Read, Mail.ReadWrite, MailboxSettings.ReadWrite) +
  Application Access Policy → Key-Vault-clientState → **Deploy** (func publish) → **Subscription** (Test-Postfach) + Gate-Flag an →
  Renewal-Timer in function_app.py registrieren. `docs/Auto-Kategorisierung-ServerSide-Status.md` + `graph/Subscription-Runbook.md`.
- **Aufgaben-Zuweisung via Planner** — `assignConfirm.ts`/`plannerAssign.ts`/`assignRender.ts`, No-Auto-Assign erzwungen.
  `docs/Aufgaben-Zuweisung-Plan-Status.md`. **BetrVG §87 + DSGVO-Gate** vorgeschaltet.

**🔒 Offene Gates (verbindlich):**
- **EU-Engine-A/B-Gate** (EU ≥ Baseline) — bis bestätigt+dokumentiert: **nur synthetische/anonymisierte Mails**.
- **BetrVG §87** (Betriebsrat) vor Aufgaben-Zuweisung; **DSFA/DSGVO/AVV** vor server-seitiger Auto-Kategorisierung (A).
- **Admin-Consent** für neue Graph-Scopes (Planner: GroupMember.Read.All; A: Mail.Read/ReadWrite, MailboxSettings.ReadWrite).
- Zentrale Bereitstellung nur an **Test-Gruppe**, bis A/B + DSFA stehen.

**Infra-Notiz:** Obsidian-Vault-Sync (Repo → `C:\Users\miche\Obsidian\EmailAssistant`, geplante Aufgabe alle 5 Min).

---

## Ziel (North Star)
Outlook-**Add-in**: KI-Antworten **nach 4-Augen-Prinzip** + **CRM-light** (To Do/Planner via Graph),
**EU-gehostet**, **pilot-first**. Spikes = billige Go/No-Go-Proben, NICHT das Produkt.

---

## Spike A — SSO/Add-in · **Gate GRÜN ✅ (2026-06-30)**
**Fertig:**
- `addin/` gebaut: `manifest.xml` (gültiger GUID `7d3e2f1a-0001-4001-8001-0a1b2c3d4e5f`), `manifest.json`,
  MSAL/NAA (`src/auth.ts`), `src/graphClient.ts` (GET /me, /me/todo/lists), Task-Pane.
- Entra-App: Client `79230494-f888-4252-8576-baf6e7445ce6`, Tenant `d04b30c6-8122-4f1b-b1a7-588420b2be02`,
  SPA-Redirects `brk-multihub://localhost:3000` + `https://localhost:3000/dialog.html`, 7 delegierte
  Scopes (User.Read, Tasks.ReadWrite, OIDC) + Admin-Consent. Details: `docs/Entra-App-Setup.md`.
- Dev-Cert vertrauenswürdig (office-addin-dev-certs), Dev-Server `https://localhost:3000`.
- **Sideload in Outlook Web erfolgreich** (org-weit „Entire organization", Status OK).

**GATE BESTANDEN (2026-06-30):** Graph-Test in Outlook Web (Web-Client `outlook.cloud.microsoft`)
ausgeführt → NAA-Token geholt → **echte JSON-Antwort** aus `/me` (User `schneider@personalinkinnovations.com`,
ID `2e6121f3-f03c-40d9-8491-6e41a752a2f9`) **und** `/me/todo/lists` (Liste „Aufgaben", defaultList).
Funktionaler Nachweis erbracht.

**Behobener Blocker (Bug, nicht Setup):** `webpack.config.js` hatte `chunks: ['taskpane']`, aber der
Entry war unbenannt (Chunk `main`) → HtmlWebpackPlugin injizierte **kein** `taskpane.js` in die HTML →
`Office.onReady` lief nie → Button reagierte nicht (Console: „Office.js has not fully loaded").
**Fix:** Entry benannt (`entry: { taskpane: './src/taskpane.ts' }`). Dev-Server neu gestartet → grün.
*Kosmetik (kein Blocker): `assets/icon-80.png` liefert 403 → Icon rendert nicht; Pfad/Casing prüfen.*

## Spike B — Engine-Qualität · **ABGESCHLOSSEN (2026-06-30): Anthropic als Interim-Engine**
**Entscheidung (User, 2026-06-30):** Spike B als EU-vs-Baseline-Vergleich **nicht weiterverfolgt**.
**Claude (Anthropic) wird Interim-Engine** — Qualität bestätigt (Baseline durchgängig 54–60/60 in den
A/B-Läufen, gegroundet, keine Hard-Gate-Verstöße). EU-Engine-Vergleich (Mistral) ausgesetzt.

**⚠️ OFFENER COMPLIANCE-PUNKT (geparkt, nicht gelöst):** Der Standard-Anthropic-Pfad
(`api.anthropic.com`) ist **US-gehostet** → **EU-Datenresidenz für Mail-Inhalte ist damit NICHT erfüllt**.
Das widerspricht dem North Star („EU-gehostet") und der DSGVO-Checkliste. **Vor Produktiv-/Pilotbetrieb
mit echten Kundenmails muss eine EU-residente Engine her** — Optionen: Anthropic-EU-Pfad, AWS Bedrock
(EU-Region), oder Mistral-Large-3 (DataZone, bereits konfiguriert) nachholen. Bis dahin: nur mit
anonymisierten/synthetischen Daten arbeiten.

**Infrastruktur bleibt erhalten** (reaktivierbar): EU-Engine `Mistral-Large-3` (Azure AI Foundry,
DataZone Germany West Central) ist deployt; `engine/llm.py` hat den `azure_ai_inference`-Zweig;
A/B-Harness (`tests/spike_b/`) lauffähig. System-Prompt in `engine/draft.py` wurde 2026-06-30 um drei
Regeln gehärtet (keine erfundenen Zeitzusagen; KB-Richtpreise bei Preisfrage nennen; Dringlichkeit
hervorheben) — Wirkung in Baseline-Läufen bestätigt, für EU mangels Auth noch ungetestet.

---

## Phase-0-Status: ABGESCHLOSSEN (2026-06-30)
- **Spike A (SSO/Graph):** ✅ grün — funktionaler Nachweis (`/me` + `/me/todo/lists`).
- **Spike B (Engine):** ✅ abgeschlossen — Anthropic als Interim-Engine, EU-Residenz geparkt (s.o.).

## Phase-1-Status: ✅ ABGESCHLOSSEN & DEPLOY-FEST (2026-06-30)
Alle 6 Workstreams + WS-6-Auflagen erledigt; funktionaler Nachweis durchgängig (pytest 88/2, Proofs grün).
**Vor Pilot offen (extern, bewusst geparkt):** (1) `ANTHROPIC_API_KEY` → Live-/draft-Nachweis;
(2) realer Azure-Deploy (`az`/`bicep` installieren → `BACKEND_APP_ID`); (3) EU-residente Engine scharf
schalten (US-Anthropic-Blocker). Detail-Historie der Phase-1-Dispatches unten.

## Phase-2-Status: ✅ FINALISIERT (Entwicklungs-Gate, 2026-06-30)
Alle 6 Workstreams (WS2-1…WS2-5) durch; Gate = Freigabe mit Auflagen; Auflagen #1 (manifest.json GUID)
und #2 (KI-Badge-Fallback) geschlossen (proof 31→35 Checks grün, pytest 105/2, Manifest valide).
**4-Augen technisch erzwungen** (einziger Schreibpfad hinter Release-Gate, inhaltsgebundener Hash),
KI-Kennzeichnung, Token-Trennung B/A, CORS, Datenminimierung — alles mit funktionalem Nachweis.
**Offen als reiner User-Schritt:** echter Outlook-Klick je Client (Runbook `tests/Phase-2-Client-Matrix.md`,
braucht M365-Konto + HTTPS-Dev-Backend) — kann nur der Nutzer abnehmen (Spike-A-Stil).
**Pre-Pilot-Blocker (sichtbar geparkt):** EU-residente Engine (US-Anthropic), realer Azure-Deploy →
`BACKEND_APP_ID`, HTTPS-Dev-Backend, zentrale M365-Bereitstellung (Classic/Mac), Audit-Log-Persistenz (#3).
**Nächste Phase:** Phase 3 — KI-CRM light (Aufgaben aus Mails → To Do/Planner via Graph, 4-Augen).
Dispatch-Historie unten.

## Phase-3-Status: ✅ FINALISIERT (Entwicklungs-Gate, 2026-06-30)
Alle Workstreams (WS3-1…WS3-5) + Auflagen-Fix #1 durch; Gate = Freigabe mit Auflagen (kein Blocker/Major).
**No-Auto-Create technisch erzwungen** (createTodoTask nur hinter Bestätigungs-Gate, inhaltsgebundener Hash),
kein Auto-Assign, gegroundete Extraktion (nie Datum raten, leer bei nichts erkannt), Least-Privilege
(`Tasks.ReadWrite`, kein Planner-Scope/OBO/Secret), KI-Kennzeichnung, hash-only-Audit. Nachweis durchgängig:
pytest 134/2, addin `npm run proof` (3 Suiten: proof_addin+proof_crmtasks+proof_taskgraph), backend proofs exit 0.
**Offen als reiner User-Schritt:** echter Outlook-Klick (reale Task-Anlage in To Do je Client).
**Pre-Pilot-Blocker (geparkt):** EU-Engine, Azure-Deploy/`BACKEND_APP_ID`, **BetrVG §87-Klärung vor KI-Personen-
Zuweisung**, zentrale M365-Bereitstellung, Audit-Log-Persistenz (#2/Phase-2-#3).
**Kern-Roadmap Phase 1–3 abgeschlossen.** Dispatch-Historie unten.

## 🚀 EU-Deploy (dev) LIVE + End-to-End nachgewiesen (2026-06-30)
**Erster echter End-to-End-Lauf in Outlook bestätigt:** Add-in → Token B → EU-Backend (Azure Functions,
Germany West Central) → Key Vault (Managed Identity) → Engine → gegroundeter `/draft`-Entwurf. Funktioniert.
**Deployte Ressourcen (dev, RG `rg-emailassist-dev`):**
- Function App **`emailassist-dev-func-etadaf`** (Flex Consumption, Python 3.11, GWC), Host `…azurewebsites.net`.
- Key Vault **`emailassistdevkvetadafrr`**, Secret `llm-api-key` (interim Anthropic), via Managed Identity gezogen.
- Backend-Entra-App **`BACKEND_APP_ID = 7a7936e4-a82c-4798-9cf4-47c81b0cc3dd`** (Audience `api://…`, Scope
  `access_as_user`, v2-Token, Add-in `79230494-…` preAuth). `BACKEND_AUDIENCE` als App-Setting gesetzt.
- **Plattform-CORS** um `https://localhost:3000` ergänzt (`az functionapp cors add`) — Preflight grün.
- Add-in: `addin/src/backendConfig.ts` + `authConfig.ts` zeigen jetzt per Default auf das reale Backend/App-ID
  (Test-Wiring — für Prod/Pilot env/global-getrieben machen, nicht den Dev-Default committen).

**Deploy-Naht-Fixes (am Backend, nur in der Runtime sichtbar — alle behoben):** Functions-ASGI-Hülle
(`function_app.py`/`host.json`) ergänzt; Flat-Deploy-Importbruch via Staging-Layout (`backend/.deploy/`,
`backend`+`engine` als echte Pakete) behoben; Route-Doppel-Slash `api//{*route}` → `api/{*route}`;
Sprach-Erkennung via `--python`/`local.settings.json`.

### Cleanup-Backlog (offen, vor Pilot abarbeiten)
- **mojibake `.ps1`** (`register-backend-entra-app.ps1`, `set-keyvault-secret.ps1`, `build_deploy.ps1`):
  UTF-8/cp1252-Encoding fixen (ASCII/BOM) → Pilot-Deploy ohne Handstände. (azure-platform/engine-extractor)
- **`local.settings.json` ins Staging** (`build_deploy.ps1`) → `func publish` ohne `--python`.
- **`/health` region = `local-dev`** statt `germanywestcentral` → Region-App-Setting verdrahten (kosmetisch).
- **Add-in-Config env/global-getrieben** statt Dev-Default-Hardcode (für Prod/Pilot sauber trennen).
- **Guard-Review** der `function_app.py`-Hülle (ANONYMOUS, Shims, Route) vor Pilot.
- CORS Doppel-Header trat NICHT auf (Plattform-CORS reicht).

### ⚠️ Standing Pre-Pilot-Blocker (UNVERÄNDERT — sichtbar halten)
- **EU-residente Engine:** Das Backend ist EU-gehostet, ABER der LLM-Call geht weiter an **api.anthropic.com (US)**.
  Der EU-Deploy macht die Daten NICHT EU-resident, solange die Engine US-Anthropic ist → **nur synthetische/
  anonymisierte Mails**, bis Mistral-DataZone/Anthropic-EU/Bedrock-EU scharf ist. DAS ist der eigentliche Pilot-Blocker.
- Zentrale M365-Bereitstellung (Classic/Mac); BetrVG §87 vor KI-Personen-Zuweisung; DSFA/Pen-Test; Audit-Log-Persistenz.

**Nächste sinnvolle Schritte:** EU-Engine scharf schalten (löst den Kern-Blocker), Cleanup-Backlog,
dann Phase 4 (Härtung/Pilot-KPIs).

## Front-End Seiten+Theme-Status: ✅ FINALISIERT (2026-07-01)
WT-1/WT-2/WT-3 durch; **WT-3-Gate = Freigabe mit Auflagen** (kein Blocker/Major), DoD bestätigt: 27 Hooks
integer/in jedem View, taskpane.ts unverändert, 4-Augen/No-Auto-Send technisch erzwungen, KI-Kennzeichnung
nicht geschwächt, Theme/DSGVO/Secrets sauber. **Alle 3 Agenten selbst-verifiziert** (Shell frei): proof 5 Suiten
+ jsdom 60/60 + pytest 134/2 grün. **2 Minor-Auflagen — beide ✅ GESCHLOSSEN (2026-07-01, Lead-Fix + verifiziert):** (#1) categorize trägt jetzt
den erzwungenen KI-Badge (`taskpane.ts:273` `buildKiBadge(true,true)+buildCategoryBadge(…)`) → KI-Kennzeichnung
lückenlos; (#2) Light `--text-3` `#8a8886`→`#6e6c6a` (≈4.9:1, WCAG-AA, weiter heller als `--text-2`). Nachweis:
tsc/build/proof + jsdom + pytest 134/2 alle grün. **Offen als User-Schritt:** echter Outlook-Klick (System-Modus-Live-Kontrast
mit realen Outlook-Farben + Live-OfficeThemeChanged). **Stehende Pre-Pilot-Blocker unberührt:** EU-Engine.

## 🇪🇺 EU-Engine-Cutover-Status: Wave 1+2 FERTIG, Gate PASS — Sperre gilt weiter bis realer A/B+Deploy (2026-07-01)
**Plan:** `docs/EU-Engine-Plan.md`. **Skill:** `eu-engine-cutover`. **Gate-Urteil:** `docs/EU-Engine-Gate-Entscheidung.md`
(neu, security-compliance-guard, read-only) — **alle 6 Prüfpunkte PASS**, Wave 1 freigegeben, keine Nacharbeit nötig.

**WT-1 engine-extractor (`engine/`+`backend/`) ✅ FERTIG:** `engine/llm.py::call_azure_ai_inference`
produktionsreif (Entra-Token bevorzugt via `get_bearer_token_provider`, Key-Fallback NUR bei fehlender Credential
oder 401/403; 429-Backoff; Timeout; `_clean_auth_error`/`_http_status_of` geben nie Body/Header/Secrets zurück).
`backend/config.py::resolve_azure_ai_key()` (Key-Vault→Env-Precedence, analog `resolve_llm_key()`). Anthropic-
Fallback erhalten, kein Hardcode. **Echter Live-Call gegen Foundry verifiziert:** Entra-Token real ausgestellt,
Foundry antwortete HTTP 401 (Rolle fehlt noch — erwarteter Stolperstein, sauber abgefangen, kein Secret geleakt).
pytest 142/2, Proof-Skripte `backend/tests/proof_azure_ai_inference_auth.py` (6/6) + `proof_resolve_azure_ai_key.py` (5/5) grün.

**WT-2 azure-platform (`infra/`) ✅ FERTIG:** App-Settings `AI_PROVIDER`(Default weiterhin `anthropic`)/
`AZURE_AI_BASE_URL`/`AZURE_AI_DEPLOYMENT` in Bicep; `bicep build` + `az deployment group what-if` gegen die echte
RG `rg-emailassist-dev` real grün. **Real verifiziert (`az resource show`/`az role assignment list`):** Foundry-
Ressource `personalink-resource` liegt in separater RG `EServiceSchmidt` (nicht in `rg-emailassist-dev`);
Function-App-MI hat AKTUELL KEINE Rolle dort → Stolperstein #1 bestätigt, nicht nur vermutet. Runbook-Schritt
„Provider auf EU umschalten" mit echter principalId + Rollen-IDs dokumentiert. `Datenfluss-AVV.md` auf
EU-resident aktualisiert (AVV-Kette Azure→Mistral als Sub-Subverarbeiter, Sperre-Logik präzisiert).

**WT-3 qa-verifier (`tests/`) ✅ FERTIG:** A/B-Harness (`run_ab.py`) bestätigt: testet bereits den AKTUELLEN
gehärteten Prompt direkt (`engine.draft.analyze_and_draft`), kein veralteter Snapshot. Neuer Headless-Mock-Modus
(`--mock`) lief 20/20 OK ohne Keys. `score_rubric.py::compute_decision()`/`--decision-only` berechnet die
3-Bedingungen-„EU≥Baseline"-Entscheidung automatisch — gegen die echten historischen Zahlen (57.6 vs. 54.0,
1 Hard-Gate) verifiziert: korrekt „EU < BASELINE (durchgefallen)". `AB-RESULT-TEMPLATE.md` neu für den realen
Lauf. `test_provider_switch.py` neu (Env→Provider-Dispatch gemockt bewiesen). pytest 142/2.

**WT-4 guard ✅ PASS:** alle 6 Prüfpunkte (kein US-Call im EU-Modus, AVV-Konsistenz, Decision-Logik korrekt,
keine Klartext-Secrets, Entra-bevorzugt/Key-nur-Fallback, Sperre nirgends fälschlich als gefallen dargestellt)
selbst im Code nachgeprüft (nicht nur Statusnotizen geglaubt). Urteil: `docs/EU-Engine-Gate-Entscheidung.md`.

**Verträge eingehalten:** Provider-Switch nur über App-Settings, Anthropic-Fallback erhalten, Entra bevorzugt,
kein Hardcode, keine Secrets im Klartext.

**REAL AUSGEFÜHRT (2026-07-01, mit Nutzer-Freigabe „grünes Licht für die Azure-Änderung für diesen Testfall"):**
1. ✅ **Foundry-Rollenzuweisung gesetzt** — Function-App-MI (`7d78b6c4-…`) hat **„Cognitive Services User"**
   **exakt auf der Foundry-Ressource** `personalink-resource` (Scope `…/EServiceSchmidt/…/accounts/personalink-resource`,
   KEIN RG-weiter Grant). Angelegt via **Authorization-REST-API** (`az rest PUT …/roleAssignments/{guid}`),
   weil `az role assignment create/list --scope <resource-id>` in dieser CLI (v2.87) auf Ressourcen-Scope
   fälschlich `MissingSubscription` wirft (RG-Scope + `az resource show` gehen; reiner CLI-Bug). Per REST verifiziert.
2. ✅ **Provider-Switch gesetzt** (App-Settings, keine Secrets): `AI_PROVIDER=azure_ai_inference`,
   `AZURE_AI_BASE_URL=https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/`,
   `AZURE_AI_DEPLOYMENT=Mistral-Large-3`. Anthropic-Fallback über `AI_PROVIDER=anthropic` erhalten.
3. ✅ **Backend redeployt** (`build_deploy.ps1` → `func azure functionapp publish emailassist-dev-func-etadaf`),
   damit der Code-Fix (s. u.) auf der laufenden App ist. Post-Deploy `/api/health` → **200, region=germanywestcentral** (EU-resident).
4. 🔴→✅ **Auth-Scope-Bug gefunden & gefixt (`engine/llm.py`):** Der Foundry-`services.ai.azure.com`-Endpoint
   verlangt Token-Audience **`https://ai.azure.com`** — der alte Code forderte `https://cognitiveservices.azure.com`
   und der Endpoint wies das mit **HTTP 401 „audience is incorrect"** ab (empirisch: cognitiveservices→401,
   ai.azure.com→200). Neu: `_azure_ai_scope(base_url)` leitet die Audience aus dem Host ab (Foundry→ai.azure.com,
   klassisch openai.azure.com→cognitiveservices), Env-Override `AZURE_AI_TOKEN_SCOPE`. **Ohne diesen Fix wäre
   `/draft` trotz Rolle+Switch mit 401 gescheitert** — klassischer „build OK ≠ funktioniert"-Fall.
   pytest **142/2 grün**; Proof `proof_azure_ai_inference_auth.py` **Case 7 (echter Foundry-Call) jetzt GRÜN „Hi."**
   (vorher 401) — realer End-to-End-Nachweis des EU-Pfads durch den echten `call_azure_ai_inference`-Code.
   Zusatz-Beleg: direkter synthetischer Grounding-Prompt an Mistral-Large-3 → korrekter, gegroundeter dt. Entwurf, EU-resident.

**NOCH OFFEN — echt interaktive User-Aktion, technisch nicht headless machbar:**
- **A) `/draft`-Smoke gegen das deployte Backend:** braucht ein **Token B** (Audience `api://7a7936e4-…`,
  Scope `access_as_user`). Headless nicht beschaffbar (`AADSTS65001 consent_required` für Azure CLI) →
  einmalig `az login --scope "api://7a7936e4-a82c-4798-9cf4-47c81b0cc3dd/.default"`, dann POST `/api/draft`.
  Der EU-Mistral-Pfad selbst ist bereits real bewiesen (Punkt 4), es fehlt nur die Backend-Auth-Hülle.
- **B) Realer A/B-Lauf: DURCHGEFÜHRT am 2026-07-01** (`ANTHROPIC_API_KEY` vom Nutzer bereitgestellt,
  nur als Prozess-Env, nicht persistiert; Azure via Entra/az login + Scope-Fix). Beide Provider gegen die
  10 **synthetischen** `test_mails.json` (Sperre gewahrt), gehärteter `analyze_and_draft`-Prompt.
  Ergebnis: `tests/spike_b/results/ab_results_1782940750.json`. EU-Mistral 10/10 OK, Baseline 9/10
  (mail_02 = transienter Anthropic-`HTTP 520`, kein EU-Problem).
  **Objektive Hard-Gate-Vorprüfung (KI-Assistenz, NICHT das 4-Augen-Score):** EU 0/10 Verstöße,
  Baseline 0/9 — die frühere mail_10-Regression (erfundene Heute-Zusage) ist mit dem gehärteten Prompt
  **geschlossen**; mail_09 („verbindlich zusagen?") wird korrekt verweigert. → Bedingung 2 (Hard-Gate
  EU ≤ Baseline) objektiv erfüllt.
  **NOCH OFFEN: menschliches 4-Augen-Scoring** (`python tests/spike_b/score_rubric.py`, 7 Kriterien 0/2/4)
  → liefert Bedingung 1 (Mittelwert) + 3 (Kernkriterien) und damit die finale Gate-Entscheidung.
  Scores dürfen NICHT von der KI erfunden werden (Vier-Augen-Prinzip).
**Früherer A/B (vor Härtung):** EU 54.0 vs. Baseline 57.6, 1 Hard-Gate → knapp durch; Re-Run mit gehärtetem
Prompt aussichtsreich, Ergebnis weiterhin offen — **NUR der reale Lauf zählt für das Gate.**
**Fallback bei EU<Baseline:** Anthropic-EU / Bedrock-EU (separater Pfad, App-Settings hält offen).
**🔒 Sperre „nur synthetische/anonymisierte Mails" gilt unverändert weiter** — trotz Cutover-Infrastruktur.
Sie fällt erst, wenn (B) „EU ≥ Baseline" bestätigt UND das hier dokumentiert ist. Cutover-Technik steht; das
**Qualitäts-Gate** ist der verbleibende inhaltliche Riegel.
**→ NÄCHSTER SCHRITT:** User führt (A) einmaligen interaktiven Login + `/draft`-Smoke und (B) den A/B-Lauf aus.

## Front-End Seiten+Theme-Status: IN ARBEIT (Dispatch 2026-07-01)
Kickoff/Plan `docs/Frontend-Theme-Plan.md`, neues Skill `addin-theme-views`. Ziel: Views/Seiten +
Theme-Switch Dark/Light/System (System = `Office.context.officeTheme` + `OfficeThemeChanged`, Fallback
prefers-color-scheme). **Kritisch:** alle 27 taskpane.ts-Hooks bleiben im DOM (Views per CSS ein/ausblenden).
**Subagent-Shells freigeschaltet** (settings.local.json) → Agenten verifizieren selbst.
**WT-1 addin-developer:** ✅ FERTIG (selbst-verifiziert, Shell frei). taskpane.html: `data-theme`-Token, 4 Views
(Assistent/Einstellungen/Diagnose/Über, CSS show/hide), Nav+Zahnrad→Einstellungen; Theme-Switch Dark/Light/System
(System=officeTheme+OfficeThemeChanged, Fallback prefers-color-scheme; roaming+localStorage `emailassistant.theme`).
**taskpane.ts unangetastet** (3 additive Inline-Skripte). Alle 27 Hooks im DOM (proof). `is-approved`-Toggle drin.
Neu `test/proof_theme_views.cjs`. tsc/build/proof (5 Suiten) grün. DEV-Guard erhalten.
- **Bedarf an Lead (offen):** KI-Badge bei „Kategorisieren" braucht 1 Zeile in `taskpane.ts` (onCategorize) →
  Compliance-Defense-in-Depth, vom Nutzer zu entscheiden.
**WT-2 qa-verifier:** ✅ FERTIG (selbst-verifiziert). Neu `tests/proof_theme_views_jsdom.cjs` (jsdom als
devDependency) — lädt echtes `src/taskpane.html`, **60/60 Checks grün**: 27 Hooks in JEDEM View erreichbar
(Knoten-Identität stabil), View-Switch, Theme-Switch data-theme, officeTheme-Mapping, OfficeThemeChanged-Live,
Fallback, Persistenz. addin proof grün, pytest 134/2. Keine Bugs.
**WT-3 guard:** ⏳ GESTARTET — Abschluss-Gate (Hook-Integrität, Compliance, Theme/DSGVO, WCAG-Kontrast in 3 Modi,
Secrets, eigener proof/pytest-Lauf; Bewertung categorize-KI-Badge). Verdikt folgt. **Vorlauf:** UI-Redesign (single .app, Fluent, Light/Dark, Branding) + QA-Audit (alle
~20 Controls, keine Major-Bugs, neue `tests/proof_taskpane_ui.cjs`) bereits abgeschlossen & Lead-verifiziert.

## Add-in-Hosting-Status: ✅ DEPLOYT & LIVE-VERIFIZIERT (2026-06-30)
Static-Host **`emailassistdevwebetadaf.z1.web.core.windows.net`** (GWC, $web) live; `addin/dist` keyless
hochgeladen; `taskpane.html` lädt über HTTPS vom Host (Browser-Check grün). CORS (Plattform) um den Host-Origin
ergänzt; Manifest valide (`office-addin-manifest validate` = „valid") + zentral via M365-Admin hochgeladen
(Propagierung läuft, Stunden). **Deploy-Fix:** `manifest.template.xml` hatte zwei `--` in XML-Kommentaren
(ungültig) → vom Validator aufgedeckt, im Template behoben, regeneriert + neu validiert (grün). End-to-End live
bestätigt (Backend+Auth+CORS) über Dev-Pfad. **Zielzustand „ohne npm start" greift nach M365-Propagierung bzw.
direktem `manifest.xml`-Sideload.** Detail s. `docs/Projekt-Statusbericht.md`.

## Add-in-Hosting-Status: ✅ FINALISIERT (Implementierung, 2026-06-30)
Alle WS-A/B/C + WS-F durch; **WS-F-Gate = Freigabe mit Auflagen** (kein Blocker/Major), alle 6 DoD-Punkte
bestanden (EU-Region GWC, Storage keyless/TLS1.2/kein public, secrets-frei, Manifest/GUID-Konsistenz,
Dev-Override im Prod-dist gestrippt, host-agnostischer Auth-Redirect). Build/tsc/proof/bicep vom Lead grün
verifiziert. **Offen = reine User-Deploy-Aktionen** (Runbook „Schritt 8"): Static-Host deployen → Static-Website
aktivieren → `ADDIN_HOST` auslesen → mit `ADDIN_HOST`+Backend-Env bauen → keyless `$web`-Upload → CORS-Origin +
**Entra-SPA-Redirect** `https://<ADDIN_HOST>/dialog.html` → zentrale M365-Bereitstellung / Re-Sideload.
**Stehende Blocker unberührt:** EU-residente Engine (US-Anthropic = eigentlicher Pilot-Blocker).

## Add-in-Hosting-Status: IN ARBEIT (Dispatch 2026-06-30)
Kickoff `docs/Addin-Hosting-Kickoff.md`, Plan `docs/Addin-Hosting-Plan.md`, neues Skill `addin-hosting`.
Ziel: Add-in-Frontend dauerhaft EU-resident (Storage Static Website, GWC) hosten → kein `npm start` mehr nötig.
Prinzip: Host an EINER Stelle (`ADDIN_HOST`), Manifest-Templates `__ADDIN_HOST__`, kein Hardcode.
**Wave 1 (parallel, Hintergrund):**
- **WS-A azure-platform** (`infra/`): ✅ FERTIG. Neues `modules/staticsite.bicep` (StorageV2 GWC, keyless,
  `allowSharedKeyAccess/allowBlobPublicAccess:false`, Naming `…web${suffix6}`) + Param `frontendDeployerObjectId` +
  Modul-Aufruf in `main.bicep` + Outputs (`staticSiteWebEndpoint`) + Rolle „Storage Blob Data Contributor" +
  `env/*.bicepparam`. Runbook „Schritt 8 — Frontend-Hosting": Aktivieren→Endpoint→keyless Upload→CORS (App-Setting
  + `az functionapp cors add`)→Entra-Redirect-Verweis. **`bicep build` exit 0 (vom Lead verifiziert)**, nur die
  3 bekannten Vorwarnungen. Realer Deploy = User-Aktion. `ADDIN_HOST` steht erst nach Deploy fest.
- **WS-B addin-developer** (`addin/` außer auth): ✅ FERTIG. `manifest.template.xml/json` (Host-Felder
  `__ADDIN_HOST__`) + `scripts/build-manifest.cjs` (Substitution aus env `ADDIN_HOST`, Default `localhost:3000`,
  vor build/start) + manifest.xml zusätzlich nach `dist/`; DEV-OVERRIDE hinter EJS-`isDev`-Guard (im Prod-Build
  weg); `public/privacy.html`+`tos.html`-Stubs; neu `test/proof_manifest.cjs` (in Default-Proof-Kette).
  **Lead-verifiziert:** tsc 0, build 0, proof 0; `dist/manifest.xml` vorhanden; Prod-`dist/taskpane.html` ohne
  Override; GUID `7d3e2f1a-…` unverändert (2 Treffer); 16 localhost-Default-Treffer, 0 Rest-Platzhalter.
- **Wave 1 komplett (WS-A/WS-B/WS-C) — alle vom Lead grün nachgewiesen (Subagent-Shells gesperrt).**
- **WS-C graph-integrator** (`auth.ts`): ✅ FERTIG. `getDialogRedirectUri()` = `window.location.origin/dialog.html`
  (host-agnostisch, kein Config-Wert nötig — Dev/Prod automatisch korrekt); beide Vorkommen umgestellt,
  `testGraph`/`getBackendToken` intakt. tsc --noEmit exit 0 (vom Lead verifiziert). **→ Entra (User-Aktion):**
  SPA-Redirects BEIDE registrieren — `https://localhost:3000/dialog.html` (da) + `https://<ADDIN_HOST>/dialog.html` (neu).
**Wave 2:** WS-F Compliance-Gate (EU-Region, HTTPS/TLS, kein Secret, Manifest-Konsistenz, Dev-Override prod-frei).
**User-Aktion nach Wave 1:** Static-Host deployen → ADDIN_HOST setzen → bauen+hochladen → CORS+Entra-Redirect →
zentral bereitstellen/re-sideload. **Stehende Blocker unberührt:** EU-Engine (US-Anthropic), M365-Admin-Bereitstellung.

## Cleanup-Backlog-Status: ✅ FINALISIERT (2026-06-30)
Alle WC-1…WC-4 durch; **WC-4-Gate = Freigabe mit Auflagen** (kein Blocker/Major), gescopter DoD 100% grün:
3 `.ps1` parsen fehlerfrei in PS 5.1 (objektiver Parse-Check) & ASCII-only; `local.settings.json` secret-frei
& in `.funcignore` → `func publish` ohne `--python`; `REGION` konsistent (Bicep `value:location` ↔ config liest
`REGION`) → `/health`=`germanywestcentral`; Add-in-Config sauber getrennt (kein Test-Hardcode im Repo, Prod-Werte
nur als DEV-Override in `taskpane.html`); `function_app.py`-Hülle plausibel. Nachweis: pytest 134/2, 6 Backend-Proofs
exit 0, `npm run proof` 109/0 (inkl. proof_taskgraph in der Default-Kette — schließt zugleich Phase-3-Fund #1).
**Neue Pre-Prod-Minors (in den Pre-Pilot-Backlog, NICHT Cleanup-Blocker):**
- *taskpane.html DEV-OVERRIDE-Precedence:* Global löst vor Build-Env auf → vor Prod-Build dev-only bedingen
  bzw. Inline-Block strippen, sonst spräche der Prod-Build mit dem Dev-Backend. (addin-developer)
- *set-keyvault-secret.ps1 `--value`:* Secret als Prozess-Argument kurz sichtbar; optional `--file`. (azure-platform)

## Cleanup-Backlog-Status: IN ARBEIT (Dispatch 2026-06-30)
Kickoff `docs/Cleanup-Backlog-Kickoff.md`, Plan `docs/Cleanup-Backlog-Plan.md`, neues Skill `windows-ps-deploy`.
Schließt die Deploy-Hygiene-Lücken für einen reibungslosen Pilot-Deploy. **EU-Residenz-Blocker bewusst NICHT
Teil dieser Sitzung.** **Wave 1 (parallel, Hintergrund):**
- **WC-1 azure-platform** (`infra/`): ✅ FERTIG. Beide `.ps1` (register/set-keyvault) ASCII-only (Em-Dash→`-`),
  Parse-Check PS 5.1 = 0 Fehler. `REGION`-App-Setting in `functionapp.bicep` (`value: location` → echte EU-Region);
  bicep build exit 0. `Read-Host -AsSecureString` erhalten. **→ WC-2: `config.py` Env `REGION` (Default local-dev) lesen.**
- **WC-2 engine-extractor** (`backend/`): ✅ FERTIG. `build_deploy.ps1` ASCII (Parse 0 Fehler) + secret-freie
  `local.settings.json` ins Staging (in `.funcignore`, kein Upload) → publish ohne `--python`; `config.py` liest
  `REGION` (Fallback `SERVICE_REGION`, Default local-dev) → `/health` = `germanywestcentral`. Neu `proof_region.py`.
  pytest 134/2, alle 6 Backend-Proofs grün. **Reconciliation REGION (WC-1↔WC-2): deckungsgleich.**
- **Wave 1 komplett (WC-1/WC-2/WC-3a/WC-3b).**
- **WC-3a addin-developer** (`backendConfig.ts`+`taskpane.html`): ✅ FERTIG. Default zurück auf `localhost:8000`;
  Dev-Override = synchrone Global-Injektion in `taskpane.html` (beide Globals `__EMAILASSISTANT_BACKEND_URL__`
  + `__EMAILASSISTANT_BACKEND_APP_ID__`), läuft vor dem deferred Bundle → Reihenfolge garantiert. tsc/build/proof
  grün. Ohne Override lokal, mit Override → EU-Backend (Outlook-Test bleibt funktionsfähig).
- **WC-3b graph-integrator** (`authConfig.ts`): ✅ FERTIG. Hardcode `7a7936e4-…` → `PLACEHOLDER_BACKEND_APP_ID`;
  Auflösung Global→Env→Platzhalter unverändert. Belegt: ohne Override `isBackendAppConfigured()=false`; mit
  Global `__EMAILASSISTANT_BACKEND_APP_ID__` → reale ID + Scope, true. tsc grün. Kein Test-Hardcode mehr im Repo.
**Wave 2:** WC-4 Guard-Review (Functions-Hülle, Encoding-Fixes, Secrets-Hygiene, Config-Trennung), Abschluss.
Abstimmpunkt: Env-Var `REGION` (WC-1 setzt ↔ WC-2 liest) — Name fix.

## Phase-3-Status: IN ARBEIT (Dispatch 2026-06-30)
Plan: `docs/Phase-3-Plan.md`. 1 neues Skill: `crm-task-4augen`. Aufgaben aus Mails → To Do/Planner, 4-Augen,
**kein Auto-Anlegen**. Zwei Verarbeitungsorte: Extraktion = Backend/Engine (`/tasks`→`extract_tasks`),
Anlage = Add-in client-seitig via Graph (Token A, `Tasks.ReadWrite`, KEIN Backend-OBO). **Zuweisung im MVP
manuell** (KI-Personen-Vorschlag später; BetrVG §87 dann scharf). Revier in `addin/src/`: Graph-Helfer
(graphClient.ts/taskGraph.ts) = graph-integrator, UI = addin-developer.
**Wave 1 (parallel, Hintergrund):**
- **WS3-1 engine-extractor** (`engine/`): ✅ FERTIG. `extract_tasks` Stub→echte LLM-Logik: `titel` (Pflicht),
  `faelligkeit` (nur gültiges ISO, nie geraten — Regex+`date.fromisoformat`), `quelle` (Pflicht), `MAX_TASKS=10`;
  **Guardrails in Prompt UND Code**: nichts erkannt→leere Liste, nicht-JSON→leer; `zuweisung_vorschlag` **hart null**;
  `status="stub"`→`"ok"`, `ki_generiert:true`. Neu `engine/_ws3_1_proof.py`. **Dry-Run 13/13 grün** (Live braucht
  `ANTHROPIC_API_KEY`). Backend `/tasks` **ohne Änderung kompatibel** (TasksResponse akzeptiert status/null).
  Finales Task-Schema = `backend/schemas.py` TaskItem (deckungsgleich).
  - **⚠️ Follow-up (Lead-geroutet):** 5 Tests koppelten an den alten Stub als LLM-freien Pfad → jetzt rot
    (echter LLM-Pfad, ohne Key 502). **Kein Engine-Bug.** Fix gehört zu **WS3-4** (mocken/`fake_llm_tasks`):
    `tests/test_engine_tasks.py::test_stub_contract_shape` + `::test_stub_signature_stable_accepts_source_args`,
    `tests/test_backend_endpoints.py::test_tasks_stub`, `tests/test_backend_auth.py::test_http_valid_token_200`
    + `::test_auth_disabled_bypass_allows_request`. **Dazu** dieselbe Stub-Kopplung in `backend/tests/proof_auth.py`
    + `proof_endpoints.py` (backend-Revier → kleine engine-extractor-Scheibe).
- **WS3-2 graph-integrator** (`addin/src/graphClient.ts` + neue `taskGraph.ts`): ✅ FERTIG. `taskGraph.ts`
  (To-Do-Anlage via Graph/Token A: `listTodoLists`, `createTodoTask`, `createSessionStore`, `computeClientKey`;
  Planner als inaktive Option), `graphClient.ts` gehärtet (429-Retry-After-Backoff, Pagination, GraphError;
  Spike-A-Lesepfad unverändert). **Idempotenz 2-schichtig** (In-Flight + persistenter Store), **kein Auto-Assign**.
  tsc grün, 39 Mock-Proofs grün, Regression grün. Live-Call offen (Test-Tenant-Token). Neu `addin/test/proof_taskgraph.cjs`.
**Wave 2 (parallel, Hintergrund):**
- **WS3-2b graph-integrator** (`addin/src/auth.ts`): ✅ FERTIG. `export async function acquireGraphToken(): Promise<string>`
  (Token A, Scope `Tasks.ReadWrite`, gleiche NAA-Fallback-Kette wie Graph-Pfad; getrennt von Token B). tsc grün,
  `testGraph`/`getBackendToken`/Lesepfad unberührt. End-to-End erst via WS3-3 nachweisbar.
- **WS3-3 addin-developer** (`addin/` UI + backendClient.ts): ✅ FERTIG. `callTasks()` in backendClient.ts;
  neu `crmConfirm.ts` (`TaskConfirmationGate` = No-Auto-Create-Gate, inhaltsgebundener Hash inkl. listId,
  Listenwechsel widerruft), `crmRender.ts` (KI-Badge je Vorschlag, editierbar, Listen-Dropdown ohne Auto-Default);
  taskpane.ts/html CRM-Abschnitt „Aufgaben aus Mail". **Manuelle Listenwahl Pflicht, kein Auto-Assign**,
  hash-only-Audit, Idempotenz via `createSessionStore()`. typecheck/build grün, `npm run proof` grün (beide Suiten;
  neue Checks 1a–4d). Neu `addin/test/proof_crmtasks.cjs`. Echter Outlook-Klick = User-Schritt (offen).

**Wave 3 (parallel, Hintergrund):**
- **WS3-4 qa-verifier** (`tests/`): ✅ FERTIG. 5 stub-gekoppelte Tests an LLM-Pfad angepasst (gemockt, status=="ok");
  neu `tests/test_engine_extract_tasks.py` (29 Fälle: Aufgabe erkannt/leer, Datum nie geraten inkl. `2026-02-30`,
  zuweisung_vorschlag immer null, MAX_TASKS, nicht-JSON→leer); Contract-Check um TaskItem erweitert (3-seitig
  engine↔backend↔addin, kein Drift). **pytest 134 passed/2 skipped (0 failed)**, addin `npm run proof` 72 PASS +
  `proof_taskgraph` 37 PASS. Keine Produktivcode-Bugs.
  - *minor (addin-developer):* `addin/package.json` proof-Script bindet `proof_taskgraph.cjs` nicht in den Default-Lauf ein.
- **Folge-Scheibe engine-extractor** (`backend/tests/proof_auth.py` + `proof_endpoints.py`): ✅ FERTIG.
  `/tasks`-LLM (`engine.tasks.llm_complete`) gemockt nach bestehendem Muster, `status=="ok"`; proof_endpoints
  prüft zusätzlich Grounding-Guardrail + erkannte Aufgabe (titel/quelle gesetzt, faelligkeit/zuweisung null).
  Beide Skripte grün (exit 0) ohne Key. Nur `backend/tests/`, kein Produktivcode.
- **WS3-5 security-compliance-guard**: ✅ FERTIG. **Verdikt: FREIGABE MIT AUFLAGEN** (kein Blocker/Major).
  Eigene Läufe: pytest 134/2, addin proof + proof_taskgraph + backend proofs grün. Bestätigt: **No-Auto-Create
  technisch nicht umgehbar** (`createTodoTask` nur via `crmGate.create`, inhaltsgebundener Hash inkl. listId,
  Editier-/Listenwechsel widerruft, manuelle Listenwahl Pflicht), **kein Auto-Assign** (`zuweisung_vorschlag`
  hart null, Planner ohne assignments), **Least-Privilege** (`LOGIN_SCOPES` ohne `Group.ReadWrite.All`, kein
  OBO/Secret, Token A/B getrennt), KI-Badge erzwungen, hash-only-Audit, gegroundete Extraktion (ISO-Validierung).
  **Funde (beide minor):**
  - **#1** `addin/package.json:9`: `proof_taskgraph.cjs` nicht im Default-`npm run proof`. → **Fix gestartet (addin-developer).**
  - **#2** `crmConfirm.ts`: Audit-Log in-memory (= Phase-2-#3). **Pre-Pilot-Productionization** (kein Gate-Blocker).

### Phase-3-Auflagen-Fix #1 — addin-developer, Revier `addin/package.json`, ⏳ GESTARTET (2026-06-30)
proof_taskgraph in die Default-proof-Kette aufnehmen (Graph-Idempotenz/kein-Auto-Assign/429 als Default-Gate). DoD: alle drei Suiten grün im `npm run proof`.

## Phase-2-Status: IN ARBEIT (Dispatch 2026-06-30)
Plan: `docs/Phase-2-Plan.md`. 2 neue Skills: `addin-backend-auth`, `addin-4augen-ui`. Add-in MVP nach
4-Augen-Prinzip gegen die Phase-1-Endpunkte; kein Auto-Versand. Revier-Abgrenzung in `addin/`:
`auth.ts` = graph-integrator, Rest (UI/Manifest/Build) = addin-developer.
**Wave 1 (parallel, Hintergrund):**
- **WS2-2 graph-integrator** (`addin/src/auth.ts`): ✅ FERTIG. `getBackendToken()` (Token B) nach
  Token-Contract §1.2 (silent→popup/dialog.html), Graph-Token-A-Pfad unverändert. Neu `authConfig.ts`
  (`BACKEND_SCOPE`, `BACKEND_APP_ID`-Platzhalter, `isBackendAppConfigured()`; überschreibbar via Global/Env/Datei).
  tsc + Webpack-Build grün. Solange Platzhalter: `getBackendToken()` wirft klaren Error → UI gatet via
  `isBackendAppConfigured()`. Offen: `BACKEND_APP_ID` von WS-3, Dialog-Redirect in Entra.
- **WS2-3 engine-extractor** (`backend/`): ✅ FERTIG. CORS verifiziert+gehärtet: `CORS_ALLOWED_ORIGINS`
  (Env-Allowlist, Default Dev `https://localhost:3000`), Methoden POST/GET/OPTIONS, Header
  `Authorization/Content-Type/X-Correlation-ID`, `expose_headers=[X-Correlation-ID]`, `max_age=600`,
  Wildcard-`*`-Guard (verworfen+geloggt), `allow_credentials=False`. Proof grün (`backend/tests/proof_cors.py`:
  Preflight+Cross-Origin /health+/draft, fremder Origin abgelehnt). pytest unverändert 88/2.
**Wave 2:**
- **WS2-1 addin-developer** (`addin/`): ✅ FERTIG. Neu `fourEyes.ts` (Release-Gate = No-Auto-Send-Invariante,
  inhaltsgebundener Hash, jede Editor-Änderung widerruft Freigabe), `backendClient.ts` (/draft,/summary,/categorize;
  Dev-Pfad ohne Token / scharf mit Bearer; auth lazy), `backendConfig.ts`, `render.ts` (KI-Badge, XSS-Escaping);
  geändert taskpane.ts/html (4-Augen-UI: Regler Ton/Länge/Sprache/Varianten, Editor, Freigabe, Audit-Log),
  manifest.json/xml (Button „KI-Antwort" Lese-+Verfassen-Surface, `ReadWriteItem`), webpack DefinePlugin.
  **Nachweis:** `npm run proof` 28 Checks grün, typecheck+build grün, manifest.xml validiert (Web/New/Classic/Mac).
  Freigabe-Protokoll speichert nur Inhalts-Hash (kein Mail-Klartext), Token nie geloggt. `auth.ts`/`authConfig.ts`
  unangetastet. **Offen = Outlook-User-Klick** (Spike-A-Stil) + lokales Dev-Backend per HTTPS (Mixed-Content).

**Wave 3:**
- **WS2-4 qa-verifier** (`tests/`): ✅ FERTIG. Unabhängig verifiziert: typecheck/build grün, `npm run proof`
  **31/31**, pytest **105 passed/2 skipped**. Neu `tests/test_contract_addin_backend.py` (17 passed) →
  **kein Drift** Backend↔Add-in (schemas.py ↔ backendClient.ts: Felder, Enums ton/laenge/mode, Options,
  varianten 1..3, ki_generiert, Pfade). Neu `tests/Phase-2-Client-Matrix.md` (Runbook Web/New/Classic/Mac,
  Floor Mac, HTTPS-Dev-Backend/Mixed-Content dokumentiert). Keine Produktivcode-Bugs.
- **WS2-5 security-compliance-guard**: ✅ FERTIG. **Verdikt: FREIGABE MIT AUFLAGEN.** Eigene Läufe:
  `npm run proof` 31/31, pytest 105/2, kein Drift, keine Secrets. Bestätigt: **4-Augen technisch nicht
  umgehbar** (`fourEyes.ts:117 insert()` einziger Schreib-Trigger, inhaltsgebundener Hash, Editor-Änderung
  widerruft Freigabe), KI-Kennzeichnung, Token-Trennung B/A, Datenminimierung (nur Hash, kein Mail-Klartext),
  Manifest `ReadWriteItem` least-privilege.
  **Funde (alle minor, keine Sicherheits-Blocker):**
  - **#1** `addin/manifest.json:5`: `id` kein gültiger GUID → blockiert Unified-JSON-Deployment (Web/New).
    → **Fix gestartet (addin-developer).**
  - **#2** `render.ts`/`taskpane.ts`: KI-Badge nur bei `ki_generiert===true`, kein Fallback (EU-AI-Act-Defense).
    → **Fix gestartet.**
  - **#3** `fourEyes.ts`: Audit-Log nur in-memory → für produktiven Haftungsschutz hash-only persistieren.
    **Pre-Pilot-Productionization** (nicht in dieser Scheibe; vom Lead vermerkt).

### Phase-2-Auflagen-Fix (#1+#2) — addin-developer, Revier `addin/`, ⏳ GESTARTET (2026-06-30)
#1 gültiger GUID in manifest.json (konsistent zu manifest.xml). #2 KI-Badge für generierte Ausgaben
immer anzeigen (unabhängig vom Flag). DoD: proof bleibt grün (+Check für #2), typecheck/build grün.

## Phase-1-Status: IN ARBEIT (Dispatch 2026-06-30)
Plan: `docs/Phase-1-Plan.md`. 2 neue Skills angelegt: `backend-api-design`, `azure-hosting-eu`.
**Wave 1 (parallel, im Hintergrund gestartet):**
- **WS-1 engine-extractor** (`engine/`): draft reply+improve + Optionen (ton/laenge/sprache/varianten),
  `summarize_thread`, `categorize_mail`, `extract_tasks`-Stub, `ki_generiert`-Flag. Live-Nachweis braucht ANTHROPIC_API_KEY.
- **WS-3 azure-platform** (`infra/`): Bicep-IaC (Functions/Container EU + Key Vault + Managed Identity),
  Backend-Entra-App, Datenfluss-Doku, Deploy-Runbook. Reales Deploy = User-Aktion (az login; Azure CLI nicht installiert).
- **WS-4 graph-integrator** (`graph/`): ✅ FERTIG — `graph/Token-Contract.md`. Kernentscheidungen:
  - **Zwei Audiences:** Add-in behält Graph-Token (direkte Graph-Calls); Backend bekommt SEPARATES Token,
    Audience = neue Backend-Entra-App, Scope `api://<backend>/access_as_user`. Der heutige `auth.ts`-Token
    (Audience Graph) darf vom Backend NICHT akzeptiert werden.
  - **Validierung:** JWT via JWKS (OpenID-Discovery Pilot-Tenant), Issuer gepinnt `d04b30c6-…/v2.0`,
    Audience=Backend-App, RS256, ver=2.0, `scp` enthält `access_as_user`. PyJWT-Stub liegt im Vertrag.
  - **OBO: NEIN für Phase 1** (`/draft|/summary|/categorize` rufen kein Graph; CRM-Tasks laufen client-seitig
    im Add-in mit bestehendem Graph-Token). Kein Backend-Secret nötig.
  - **→ WS-3 muss liefern:** `BACKEND_APP_ID`, App-ID-URI, Discovery-URL (ersetzt Platzhalter im Vertrag);
    Backend-App registrieren mit `requestedAccessTokenVersion=2`, Scope `access_as_user`, Add-in-App
    `79230494-…` als `preAuthorizedApplication`, kein Client-Secret.
  - **→ WS-2 muss umsetzen:** Validierungs-Middleware exakt nach §2 (401 ungültig, 403 fehlender Scope,
    JWKS cachen, kein Token-Logging). Offen: Dialog-Redirect `https://localhost:3000/dialog.html` in Entra.
- **WS-1 engine-extractor** (`engine/`): ✅ FERTIG. `draft.py` (reply/improve + Optionen, Varianten,
  `ki_generiert`, abwärtskompatibel), neu `summary.py`/`categorize.py`/`tasks.py`(Stub)/`_util.py`,
  `__init__.py` exportiert alle vier, Demo `engine/_ws1_demo.py`. DRY-RUN-Nachweis grün (8 Checks);
  Live-Nachweis braucht `ANTHROPIC_API_KEY` (nicht gesetzt). Schemas an WS-2 übergeben (s. backend-api-design).
- **WS-3 azure-platform** (`infra/`): ✅ FERTIG. 14 Dateien in `infra/`: Bicep (`main.bicep` + Module
  monitoring/keyvault/storage/functionapp/roles) für **Function App Flex Consumption (Python 3.11) in
  Germany West Central** + Key Vault (RBAC-only, Soft-Delete/Purge-Protection) + App Insights + Managed
  Identity; `env/dev|pilot.bicepparam`; Skripte `register-backend-entra-app.ps1`, `set-keyvault-secret.ps1`
  (keyless, verborgene Eingabe, Rotation ohne Redeploy); `Deploy-Runbook.md`, `Datenfluss-AVV.md`,
  `Backend-Entra-App.md`. Storage keyless (`allowSharedKeyAccess=false`). **Kein Klartext-Secret, EU-resident.**
  Realer Deploy = User-Aktion (az/bicep nicht installiert; Runbook weist Schritte aus).
  - **Reconciliation WS-3↔WS-4 (Lead, 2026-06-30): vollständig deckungsgleich** (Audience `api://<id>`,
    Scope `access_as_user`, Issuer v2.0 Single-Tenant, Add-in `79230494-…` vorautorisiert, kein OBO/Secret).
    Keine Nacharbeit. **→ WS-6 prüfen:** setzt `register-backend-entra-app.ps1` `requestedAccessTokenVersion=2`?

**Wave 2:**
- **WS-2 Backend-Service** (engine-extractor, `backend/`): ✅ FERTIG. FastAPI-App `backend.app:app`
  (`create_app`), Endpunkte `/draft /summary /categorize /tasks /health`; `schemas.py` (pydantic spiegelt WS-1),
  `auth.py` (`TokenValidator` nach Token-Contract §2, RS256, Issuer gepinnt, Audience=`BACKEND_APP_ID`,
  JWKS gecacht, `signing_key_resolver` injizierbar), `config.py`/`knowledge.py`/`errors.py`,
  `backend/requirements.txt`, Proof-Skripte `backend/tests/proof_endpoints.py`+`proof_auth.py`.
  **Nachweis real grün:** uvicorn-Start, `/health` 200, alle Endpunkte + Auth (200/401/403 mit Test-JWKS).
  Fail-closed `401` wenn `BACKEND_APP_ID` fehlt. Offen: Live-Entwurf braucht `ANTHROPIC_API_KEY`;
  scharfe Auth braucht `BACKEND_APP_ID` von WS-3. Engine unverändert (abwärtskompatibel).
- **WS-5 Tests** (qa-verifier, `tests/`): ✅ FERTIG. pytest-Suite unter `tests/` (conftest mit Test-JWKS/
  Token-Factory, test_engine_* , test_backend_endpoints, test_backend_auth, test_integration_draft,
  requirements.txt). **Real grün: 88 passed, 2 skipped** (Live ohne Key), **keine Produktivcode-Bugs**.
  Lauf: `python -m pip install -r tests/requirements.txt && python -m pytest tests/ -v`. Grounding+Guardrails
  im Prompt belegt; Abwärtskompatibilität (run_ab.py) getestet.
- **WS-6 Compliance-Gate** (security-compliance-guard): ✅ FERTIG. **Verdikt: FREIGABE MIT AUFLAGEN.**
  Eigener pytest-Lauf verifiziert (88 passed/2 skipped gegen echten Code), alle 6 Prüfpunkte bestanden:
  KI-Kennzeichnung in allen 4 Outputs, Secrets sauber (kein Klartext), Token-Validierung vertragskonform
  inkl. `requestedAccessTokenVersion=2` (register-Skript:67), EU-Residenz konsistent dokumentiert,
  Abwärtskompatibilität (run_ab.py) ok, kein toter Code.
  **Funde (vor erstem EU-Deploy zu schließen, NICHT Phase-1-blockierend):**
  - **#1 major** `backend/config.py`: kein Key-Vault-Lesecode — liest Key direkt aus Env, Infra erwartet
    Managed-Identity→Vault. Deploy → leerer Key → /draft fehlschlägt. → **Fix gestartet (engine-extractor).**
  - **#2 major** `infra/.../functionapp.bicep` vs `backend/config.py`: Env-Var-Mismatch (`BACKEND_AUDIENCE`
    vs `BACKEND_APP_ID`, `AZURE_TENANT_ID` vs `TENANT_ID`) → nach Deploy fail-closed 401. → **Fix gestartet.**
  - **#3 minor** `infra/.../keyvault.bicep`: KV public-network — vor Produktion härten (azure-platform, Pre-Prod).
  - **#4 minor** `backend/auth.py`: explizite `tid`-Allowlist erst vor Multi-Tenant nötig (Single-Tenant ok).
  - **#5 minor** Doku-Platzhalter — ✅ erledigt (Lead, `Spike-B-Engine-EU.md`).

### Auflagen-Fix (#1+#2) — engine-extractor, Revier `backend/`, ✅ FERTIG (2026-06-30)
Geändert: `backend/config.py` (Kern), `requirements.txt` (azure-identity/keyvault-secrets als Deploy-Deps),
`app.py` (Hinweistexte). #1: `resolve_llm_key()` mit Precedence Key Vault (lazy import + Managed Identity)
→ Fallback Env `ANTHROPIC_API_KEY`, gecacht, Secret nie geloggt. #2: Audience akzeptiert `BACKEND_AUDIENCE`
UND `BACKEND_APP_ID` (beide → `[GUID, api://GUID]`), Tenant `AZURE_TENANT_ID`/`TENANT_ID`, Issuer
`EXPECTED_ISSUER` o. abgeleitet. **Nachweis:** beide Proofs grün, pytest 88/2 unverändert, Lazy-Import
verifiziert (kein Azure-SDK lokal → Backend läuft). `tests/` unberührt. Deploy-fest.
*Optional vor realem Deploy: Delta-Re-Review durch security-compliance-guard (kleine additive Änderung, Proofs grün).*

## Nächste Schritte (Phase 1)
> **Detailplan:** `docs/Phase-1-Plan.md` (MailMaestro-orientiert, 6 Workstreams an Agents verteilt,
> 2 neue Skills `backend-api-design` + `azure-hosting-eu`).
1. **Engine herauslösen + EU-Backend** (`backend/`): `POST /draft|/summary|/categorize|/tasks`, Key Vault, EU-Hosting.
2. **EU-Engine vor Pilot scharf schalten** (Compliance-Blocker, s. ⚠️ oben): Mistral-DataZone reaktivieren
   ODER Anthropic-EU/Bedrock-EU einrichten, bevor echte Kundenmails verarbeitet werden.
3. **4-Augen-UI** im Add-in: Entwurf (als KI gekennzeichnet) → menschliche Freigabe → erst dann Versand.

*Hinweis: frühere Spike-B-Rubrik-Auswertung (Lauf 1782388396) ergab EU 54.0 vs. Baseline 57.6 mit 1
EU-Hard-Gate; Prompt danach gehärtet. Historie nur als Referenz, da Spike B nun ausgesetzt ist.*

## Schlüsseldateien (read first)
- `CLAUDE.md` — Anker · `docs/Projektplan-Addin-Pivot.md` — Roadmap/Begründung
- `docs/Add-in-Kompatibilitaet.md` — Ziel-Clients (Web/New/Classic/Mac; Mobile zurückgestellt)
- `docs/Entra-App-Setup.md` — Auth/IDs/NAA · `docs/Spike-B-Engine-EU.md` — Engine-Config + Rubrik + Runbook
- `tests/fixtures/testmails.md` — A/B-Daten + Answer-Key · `addin/README.md` — Sideload-Anleitung

## Regeln & offene externe Punkte
- Agent Teams aktiv (`.claude/settings.json`). Reviere, **committer-only**, **funktionaler Nachweis**
  statt „build OK" (Skill `session-coordination`). 4-Augen + KI-Kennzeichnung, EU-Residenz, keine Keys im Repo.
- **Extern offen:** M365-Admin-Zugang für zentrale Bereitstellung (Classic/Mac, Phase 2);
  optional gpt-5.x-EU-Quota-Antrag für breiteren A/B-Vergleich.
