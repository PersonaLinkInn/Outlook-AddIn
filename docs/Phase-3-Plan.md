# ✅ Phase-3-Plan — KI-CRM light (4-Augen), Aufgaben aus Mails → To Do/Planner

**Rolle:** Project-Coordinator · **Stand:** 2026-06-30 · **Status:** geplant, Dispatch in Wellen
**Voraussetzung:** Phase 2 finalisiert (Add-in-MVP 4-Augen, `/draft|/summary|/categorize`; `/tasks` als Stub).
**Gate (DoD, Projektplan Phase 3):** Reale Mail → KI-Aufgabenvorschlag → menschliche Bestätigung →
**bestätigter Task im echten Microsoft To Do/Planner** (4-Augen). Kein Auto-Anlegen.

---

## 1. Flow & Funktions-Mapping (MailMaestro Action-Items → 4-Augen-CRM)
| MailMaestro | Phase-3-Umsetzung | Vertrag |
|---|---|---|
| Action-Items aus Mail erkennen | `POST /tasks` (Backend, `extract_tasks`) → Aufgabenvorschläge | titel/faelligkeit/quelle, **keine Personen-Zuweisung** |
| Aufgabe anlegen | **client-seitig** im Add-in via Graph (Token A, `Tasks.ReadWrite`) | Token-Contract §3.2: kein Backend-OBO/Secret |
| Zuweisen | **manuell** durch den Menschen (Liste/Plan wählen); KI-Zuweisung **später** | BetrVG §87 entschärft |

**Zwei Verarbeitungsorte (bewusst getrennt):** **Extraktion = Backend/Engine** (LLM, gegroundet);
**Anlage = Add-in client-seitig** (Graph direkt). Backend ruft KEIN Graph → bleibt secret-frei.

**Invariante (No-Auto-Create, analog zu Phase-2 No-Auto-Send):** Kein Graph-`POST` (To Do/Planner)
ohne vorherige sichtbare, menschliche Bestätigung. Vorschlag **sichtbar als KI gekennzeichnet** (EU AI Act).

## 2. Architektur-Ziel Phase 3
```
engine/  tasks.py: extract_tasks() volle Logik (LLM, gegroundet, KEIN Personen-Vorschlag)
backend/ /tasks (Phase 1) routet bereits auf extract_tasks → keine/minimale Änderung
addin/   src/ (graph-integrator): taskGraph.ts — To Do/Planner-Anlage via Graph (Token A), Idempotenz/429
         src/ (addin-developer):  CRM-Vorschlags-UI: Vorschläge + KI-Badge → 4-Augen-Bestätigung →
                                  manuelle Liste/Zuweis-Auswahl → Anlage; No-Auto-Create-Invariante
tests/   extract_tasks-Logik, No-Auto-Create, Contract-Drift, Graph-Create-Mock, Client-Matrix-Update
```

## 3. Skills (Gap-Analyse)
**Vorhanden:** graph-api-reference (To Do/Planner-Endpunkte, Pagination, 429, Idempotenz, Scopes),
vier-augen-review, addin-4augen-ui, officejs-addin, backend-api-design, dsgvo-compliance, session-coordination,
addin-backend-auth, azure-hosting-eu.
**Neu angelegt (2026-06-30, dieser Plan):**
- `crm-task-4augen` — der CRM-spezifische 4-Augen-Flow: Extraktion→Vorschlag→Bestätigung→client-seitige
  Graph-Anlage; No-Auto-Create-Invariante; Idempotenz/Dedupe; **To Do bevorzugt vor Planner** (Scope);
  **manuelle Zuweisung jetzt / KI-Vorschlag später**; BetrVG-§87-Hinweis.

---

## 4. Workstreams & Aufgaben-Verteilung (datei-disjunkt, auch in `addin/src/`)

### WS3-1 · `extract_tasks` volle Logik — **engine-extractor** (Revier: `engine/`)
- `extract_tasks(cfg, sender, subject, body)` von Stub → echte LLM-Extraktion: erkennt Aufgaben,
  liefert `titel` (Pflicht), `faelligkeit` (ISO o. null), `quelle` (Textbeleg, Pflicht). **`zuweisung_vorschlag`
  bleibt `null`** (manuelle Zuweisung im MVP; KI-Vorschlag = spätere Ausbaustufe — als Kommentar markieren).
- Gegroundet/Guardrail: **keine erfundenen Aufgaben** (nichts erkannt → leere Liste). `ki_generiert:true`.
  Stabilen Vertrag + Abwärtskompatibilität (`status` darf von „stub" auf „ok" wechseln) wahren.
- **Skills:** backend-api-design, dsgvo-compliance, session-coordination. **DoD:** reale Beispielmails →
  plausible Aufgaben (Nachweis); Mail ohne Aufgabe → leere Liste. Live braucht `ANTHROPIC_API_KEY` (sonst Dry-Run).

### WS3-2 · To Do/Planner-Anlage via Graph — **graph-integrator** (Revier: `addin/src/graphClient.ts` + neue `addin/src/taskGraph.ts`)
- Client-seitige Task-Anlage mit **Token A** (`Tasks.ReadWrite`): To-Do-Liste(n) lesen (`/me/todo/lists`),
  Task anlegen (`POST /me/todo/lists/{id}/tasks`, title/dueDateTime). **Planner nur optional** (`Group.ReadWrite.All`
  ist breiter → standardmäßig To Do). **Idempotenz/Dedupe** (Client-Key gegen Doppelanlage), 429-Backoff, Pagination.
- **Manuelle Zuweisung:** API nimmt eine vom Menschen gewählte Liste/(später Zuweisung) entgegen; **kein**
  automatisches Zuweisen. Token nie loggen.
- **Skills:** graph-api-reference, crm-task-4augen, dsgvo-compliance, session-coordination.
- **Grenzen:** NUR Graph-/Auth-Helfer in `addin/src/` (graphClient.ts, taskGraph.ts). KEIN UI/Manifest/Build/`auth.ts`.
- **DoD:** Task-Anlage real nachgewiesen (gegen Test-Tenant ODER dokumentierter Nachweis mit Mock + echtem Request-Shape); Idempotenz belegt.

### WS3-3 · CRM-Vorschlags-UI + 4-Augen — **addin-developer** (Revier: `addin/` außer graph-/auth-Helfer)
- Pane ruft `POST /tasks` (über Backend), zeigt Aufgabenvorschläge **mit KI-Badge**; jede Aufgabe editierbar
  (Titel/Fälligkeit); **explizite Bestätigung pro Aufgabe** + **manuelle Auswahl der To-Do-Liste**; erst dann
  Aufruf von `taskGraph` (WS3-2) zur Anlage. **No-Auto-Create-Invariante** technisch erzwingen (analog Phase-2-Gate).
- Bestätigung protokollieren (wer/wann/Ziel-Liste; kein Mail-Klartext, nur Hash/Referenz).
- **Skills:** crm-task-4augen, addin-4augen-ui, officejs-addin, vier-augen-review, session-coordination.
- **DoD (im echten Outlook):** Mail → Vorschläge → bestätigen → Task erscheint in To Do. Nachweis = User-Schritt
  (Spike-A-Stil); headless: Invariante + Rendering + Request-Shape.

### WS3-4 · Tests — **qa-verifier** (Revier: `tests/`)
- `extract_tasks`-Logik (Mock-LLM; Aufgabe erkannt / keine Aufgabe → leer), No-Auto-Create-Invariante,
  Contract-Drift (engine ↔ backend ↔ addin Task-Schema), Graph-Create-Mock (Request-Shape, Idempotenz),
  Client-Matrix-Update (Task-Anlage-Pfad). **Skills:** vier-augen-review, session-coordination. **DoD:** real grün, Ausgabe mitliefern.

### WS3-5 · Compliance-Gate — **security-compliance-guard** (read-only)
- 4-Augen für Tasks **nicht umgehbar** (kein Graph-POST ohne Bestätigung), **kein Auto-Zuweisen**, KI-Kennzeichnung,
  **Least-Privilege-Scopes** (To Do statt Planner, kein OBO/Secret), Datenminimierung (kein Mail-Klartext im Log),
  **BetrVG §87** als sichtbare Auflage, Secrets/toter Code, Regression (pytest/proof). **Gate vor „Phase 3 fertig".**

---

## 5. Reihenfolge & Abhängigkeiten
1. **Wave 1 (parallel):** WS3-1 (engine extract_tasks) + WS3-2 (Graph-Anlage-Helfer) — disjunkt (`engine/` vs `addin/src/`-Graph).
2. **Wave 2:** WS3-3 (CRM-UI) — konsumiert `/tasks` + `taskGraph`.
3. **Wave 3:** WS3-4 (Tests), WS3-5 (Gate, Abschluss).

## 6. Recht & Pre-Pilot (sichtbar halten)
- **BetrVG §87** (Leistungs-/Verhaltensüberwachung bei Aufgabenverteilung): bei **manueller** Zuweisung entschärft,
  **wird scharf, sobald KI-Zuweisungsvorschläge folgen** → mit Pilotfirma/Betriebsrat klären, bevor diese Ausbaustufe kommt.
- **Pre-Pilot-Blocker (unverändert geparkt):** EU-residente Engine (US-Anthropic), realer Azure-Deploy → `BACKEND_APP_ID`,
  zentrale M365-Bereitstellung (Classic/Mac), HTTPS-Dev-Backend, Audit-Log-Persistenz.
- **Planner-Scope** `Group.ReadWrite.All` nur ziehen, wenn Planner wirklich gebraucht — sonst To Do (Least-Privilege).

## 7. Risiken (Phase-3-spezifisch)
| Risiko | Gegenmaßnahme |
|---|---|
| Doppelanlage von Tasks (Retry/Doppelklick) | Idempotenz/Client-Key in WS3-2 |
| Reflex zu Planner → breiter Scope `Group.ReadWrite.All` | To Do als Default; Planner nur bewusst |
| KI „erfindet" Aufgaben | Guardrail: nichts erkannt → leere Liste (WS3-1) |
| 4-Augen für Tasks umgehbar | WS3-5 prüft No-Auto-Create-Invariante |
| BetrVG §87 unterschätzt | manuelle Zuweisung jetzt; KI-Zuweisung erst nach rechtlicher Klärung |
