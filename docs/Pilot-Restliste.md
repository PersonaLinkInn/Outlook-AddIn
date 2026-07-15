# ✅ Pilot-Restliste (KANONISCH) — was bis zum finalen Pilot-Rollout noch offen ist

**Stand: 2026-07-07 abends (nach Code-Paket)** · Dedupliziert aus ALLEN Status-/Plan-Docs + Code-Review.
Diese Liste ist die EINE Wahrheit; Blocker-Abschnitte in älteren Docs gelten als überholt.
Reihenfolge-Empfehlung: **T1/E1 → E2/E4 → T2 → T8 (Pilot-Deploy)**; T9/T10 nur falls im Pilot-Scope.

> ✅ **Code-Paket 2026-07-07 ERLEDIGT (alle Nachweise grün, Git `main`):**
> **T3** (Audit-Persistenz hash-only), **T4** (verifiziert: Prod-dist ohne Dev-Override),
> **T5** (Secret via `--file` statt Prozessargument), **T7** (IaC-Drift `aiProvider` geschlossen),
> **T9a** (Webhook-202 via Storage-Queue entkoppelt + Worker), **T9b** (If-Match/ETag +
> 412-Retry-Merge), **T12** (Git-Repo initialisiert, saubere Commit-Historie),
> **T13** (alle Backend-Minors), **T14** (tote Event-Dateien gelöscht).
> Offen bleiben unten nur noch: T1/T2 (Mensch), T6, T8, T9-Scharfschalten (E-gated),
> T10 (E-gated), T11, T15 + alle E-Punkte. Deploy nötig, damit T9a/b/T13 live greifen (→ T8/Dev-Redeploy).

---

## A) Technisch — im Projekt erledigbar

| # | Punkt | Typ | Quelle/Detail |
|---|---|---|---|
| T1 | **EU-Qualitäts-Gate schließen** — REFRAMED 2026-07-15 auf **Absolut-Gate** (Schwellen statt Anthropic-Vergleich, `score_rubric.py --absolute`): das strikte „EU ≥ Anthropic" war das falsche Maß (Anthropic/US darf nie Produktion sein; Stilprofil deckt die Ton-Dimension). Neuer Ablauf: **frischen A/B-Lauf auf dem AKTUELLEN Prompt** (mit Stilblock) — `SPIKE_B_CHALLENGER_ONLY=1 python tests/spike_b/run_ab.py` (EU-only, kein Anthropic-Key) → menschliches Scoring `score_rubric.py` → Absolut-Gate (A Mittel≥44, B Hard-Gate=0, C Kern≥3,0) → `AB-RESULT-TEMPLATE.md`. **Schwellen + Reframing ratifizierungspflichtig (Guard/DSFA)**, s. `EU-Engine-Gate-Entscheidung.md` Nachtrag. Erst danach fällt die „nur synthetische Mails"-Sperre. | Blocker | EU-Engine-Gate-Entscheidung, SESSION-HANDOFF |
| T2 | **UI-Abnahme im echten Outlook** (User-Klick, je Client Web/New/Classic/Mac): 4-Augen-Klickstrecke, KI-Badges, To-Do-Anlage nur nach Bestätigung+Listenwahl. Runbook: `tests/Phase-2-Client-Matrix.md` (Hinweis: Matrix beschreibt noch das alte 2-Schritt-UI — bei Abnahme an Ein-Klick denken). | Blocker | Fix-Failed-to-fetch, Phase-2/3 |
| T3 | **Audit-/Freigabe-Protokoll persistieren** (hash-only): heute in-memory in `fourEyes.ts`/`crmConfirm.ts` — geht bei Pane-Reload verloren. | Pre-Pilot | Phase-2-Fund #3 / Phase-3-Fund #2 |
| T4 | **Prod-Build-Hygiene:** DEV-OVERRIDE-Global in `taskpane.html` gewinnt über Build-Env → vor Pilot-Build strippen/bedingen (EJS-Guard existiert, Präzedenz prüfen). | Pre-Pilot | Cleanup-Minors |
| T5 | `set-keyvault-secret.ps1`: Secret nicht als Prozess-Argument (`--value` → `--file`). | Pre-Pilot | Cleanup-Minors |
| T6 | **Key Vault public-network härten** (WS-6-Fund #3). | Pre-Pilot | SESSION-HANDOFF WS-6 |
| T7 | **IaC-Drift schließen:** `aiProvider` in `infra/bicep/env/*.bicepparam` steht noch auf `anthropic`, real deployt ist `azure_ai_inference` → nach T1 angleichen. | Pre-Pilot | Deploy-Runbook |
| T8 | **Pilot-Umgebung deployen** (`rg-emailassist-pilot`, `env/pilot.bicepparam`, Runbook 1–6+8) — bisher existiert nur dev. Backend-Redeploy nimmt auch die Review-Fixes vom 2026-07-07 mit (s. u.). | Blocker | Deploy-Runbook Schritt 7 |
| T9 | **Server-Auto-Kategorisierung scharf schalten** (falls Pilot-Scope): vorher zwingend die 2 offenen MAJOR-Funde fixen — **(a)** 202-Quittung entkoppeln (BackgroundTasks läuft unter Azure Functions VOR der Antwort → Graph-Timeout/Retry; Lösung: Storage-Queue), **(b)** Kategorien-PATCH mit `If-Match`/ETag (Lost-Update-Race gegen manuelle Kategorien). Dann: KV-Secret `notification-client-state`, App-Settings, Subscription, Renewal-Timer. **Gated durch E2+E4.** | Feature-Gate | Auto-Kat-ServerSide-Status §3, Review 2026-07-07 |
| T10 | **Aufgaben-Zuweisung (Planner) verdrahten:** `assignConfirm/plannerAssign/assignRender` sind gebaut+proof-grün, aber NICHT in `taskpane.ts` eingebunden (bewusst dormant). **Gated durch E5+E6.** | Feature-Gate | Aufgaben-Zuweisung-Plan-Status |
| T11 | **Phase 4 (Härtung/Auswertung):** Observability, Edge-Cases/Throttling, Pilot-KPI-Messung — noch nicht gestartet. | Pre-Pilot | Projektplan Phase 4 |
| T12 | **Versionskontrolle einrichten:** `Outlook-Add-In EmailAssistant/` ist KEIN Git-Repo (nur OneDrive-Sync) — vor Pilot `git init` + Erstcommit (Worktree außerhalb OneDrive erwägen). | Pre-Pilot | Review 2026-07-07 |
| T13 | Restliche MINOR-Funde Backend-Review 2026-07-07 (nicht blockierend): Key-Vault-Fehler nicht als `""` cachen (`config.py`), `LLM_TIMEOUT` durchreichen oder entfernen, 429-Backoff der Engine kürzen (Functions-Timeout), `anthropic`-Zeile aus `engine/requirements.txt`, Wissensbasis-Pfad im Deploy-Layout (`/draft` läuft sonst mit leerer KB → `KNOWLEDGE_PATH` setzen oder KB ins Staging). | Backlog | Review 2026-07-07 |
| T14 | Tote Dateien entscheiden: `addin/src/eventCategorizeRuntime.ts` + `eventhandler.html` (Client-Event existiert nicht) → löschen oder als Referenz markiert lassen. | Backlog | Review 2026-07-07 |
| T15 | **Automatisierte Stilprofil-Analyse aus dem Postfach** — ✅ GEBAUT + proof-grün (2026-07-07): Button „Aus gesendeten E-Mails erstellen" (Graph `Mail.Read` → Client-Anonymisierung → `POST /style-profile` → EU-Engine). **Offen als externer Schritt (E11):** delegierter Scope `Mail.Read` in Add-in-Entra-App `79230494-…` freigeben + Admin-Consent; ohne ihn meldet der Button einen Hinweis und der manuelle Weg greift. DSGVO gewahrt: Anonymisierung technisch vor Versand (`styleAnalysis.ts`). | Feature (E11-gated) | Schreibstil-Slice 2026-07-07 |

## B) Extern — Recht / Mensch / Fremd-Admin

| # | Punkt | Quelle |
|---|---|---|
| E1 | **Menschliches A/B-Scoring** (= T1): Scores dürfen NICHT KI-generiert sein (Vier-Augen). | SESSION-HANDOFF |
| E2 | **DSFA/DPIA abschließen** + Rechtsgrundlage Art. 6 / §26 BDSG — Pflicht vor Server-Auto-Kategorisierung und vor Pilot mit echten Mails. Ein Start ist bisher NIRGENDS dokumentiert. | Projektplan §6, ServerSide-Status §1 |
| E3 | **AVV-Kette dokumentieren:** Azure/Mistral-Foundry-EU-Zusicherung; Anthropic-Fallback hat AVV-Status „OFFEN — SCC+TIA nötig", solange er schaltbar bleibt. | Datenfluss-AVV §2 |
| E4 | **Admin-Consent Application-Scopes** für Server-Auto-Kategorisierung (Mail.Read, Mail.ReadWrite, MailboxSettings.ReadWrite) + Application Access Policy auf Pilot-Postfächer. | Subscription-Runbook §2/§4 |
| E5 | **Admin-Consent `GroupMember.Read.All`** für Planner-Zuweisung. | Aufgaben-Zuweisung |
| E6 | **BetrVG §87:** Betriebsrats-Zustimmung vor KI-Personen-Zuweisung; Mitbestimmung auch bei Auto-Kategorisierung prüfen. | Projektplan §6 |
| E7 | **Pen-Test/externes Sicherheitsreview** + TOMs → Go/No-Go Phase-4-Gate. | Projektplan Phase 4 |
| E8 | **Pilotfirma + Key-User + KPIs formal fixieren** — Phase-0-DoD, nie dokumentiert erfüllt. | Projektplan Phase 0 |
| E9 | **M365-Admin der Pilotfirma** für zentrale Bereitstellung im Pilot-Tenant (Classic/Mac). | Add-in-Kompatibilitaet |
| E10 | Zentrale Bereitstellung **auf Test-Gruppe beschränkt halten**, bis T1/E1 + E2 stehen. | SESSION-HANDOFF Gates |
| E11 | **Admin-Consent `Mail.Read`** (delegiert) für die automatische Schreibstil-Analyse (T15). Nur dieser eine Scope, nur für den Setup-Button; kein Application-Permission. | Schreibstil-Slice 2026-07-07 |

---

## C) Am 2026-07-07 bereits ERLEDIGT (Gesamtreview — Nachweis grün)

- Backend-Härtung (Deploy via T8 nötig, damit es live greift): Fail-closed-Guards `AUTH_DISABLED`/
  `AI_PROVIDER` im Cloud-Betrieb (`config.py`), 429/Timeout-Mapping für den EU-SDK-Pfad (`app.py`),
  `/docs`+`/openapi.json` in Azure abgeschaltet, `/notifications` robust gegen Nicht-Dict-JSON,
  Graph-409-Idempotenz + `Prefer: body-content-type=text` (`graph_client.py`), toter Import entfernt.
  Nachweis: pytest 163/2, 6/6 Backend-Proofs.
- QA an Ein-Klick-UI angeglichen: `tests/proof_taskpane_ui.cjs` umgebaut (grün, inkl. neuer
  L1b-Hook-Vollprüfung), obsolete `proof_theme_views_jsdom.cjs` → `tests/_obsolete/`.
- Doku-Konsolidierung: Desktop-Tafel `PROJEKT-KOORDINATION.md` als OBSOLET gebannert; Client-Event-Teil
  in `Auto-Kategorisierung-Plan-Status.md` als obsolet markiert; GUID-Altverweise (`7d3e2f1a-…`) auf
  kanonisch `ff38b235-…` korrigiert (Skill addin-hosting, proof_manifest, Statusbericht).
