# UI-Control-Testmatrix — Task-Pane (nach UI-Redesign)

**Rolle:** qa-verifier · **Stand:** 2026-06-30 · **Prüfgegenstand:** `addin/src/taskpane.html` + `taskpane.ts` (+ render/crm/fourEyes/crmConfirm/backendClient/taskGraph/auth).

Spalten: **Control** → **Aktion** → **Erwartetes Verhalten** → **Pass-Kriterium** → **Ebene**.
Ebene-Legende:
- **AUTO-Logik** = durch bestehende Headless-Proofs gedeckt (`addin/test/proof_addin|crmtasks|taskgraph|manifest.cjs`).
- **AUTO-UI** = durch die neue Klick-Harness `tests/proof_taskpane_ui.cjs` gedeckt (echte Handler, gemockte DOM/Office/fetch).
- **OUTLOOK** = nur im echten Outlook verifizierbar (Office.js: `mailbox.item`-Lesen, `displayReplyForm`/`body.setAsync`, NAA/MSAL-Token, Graph-Anlage). Mock kann die echte Wirkung nicht belegen.

## Lauf-Befehle (Lead — Shell des qa-verifier ist gesperrt)
```bash
# 1) Logik-Module + Orchestrierung kompilieren
cd "C:/Users/miche/OneDrive/Desktop/Outlook-Add-In EmailAssistant/addin"
npx tsc --outDir dist-test

# 2) Bestehende Headless-Proofs (unveraendert, Bestand)
npm run proof          # proof_addin + proof_crmtasks + proof_taskgraph + proof_manifest

# 3) NEU: Task-Pane-Klick-Orchestrierung (diese Lieferung)
node "../tests/proof_taskpane_ui.cjs"

# 4) Backend-/Engine-Logik (unveraendert)
cd "C:/Users/miche/OneDrive/Desktop/Outlook-Add-In EmailAssistant"
python -m pytest tests/ -q
```
Erwartung: alle PASS / „RESULT: alle ... gruen" / pytest grün. Rot → mit Ausgabe an den Lead.

---

## Buttons

| Control | Aktion | Erwartetes Verhalten | Pass-Kriterium | Ebene |
|---|---|---|---|---|
| **btnCreateDraft** (KI-Entwurf) | Mail offen, Regler setzen, klicken | Liest Mail, `POST /draft` mit Regler-Optionen; Varianten + Editor + KI-Badge erscheinen; Entwurf NICHT auto-freigegeben | Payload trägt ton/laenge/sprache/varianten(number)/mode=reply; Editor=Variante 1; btnInsert bleibt disabled | AUTO-UI (B) + OUTLOOK (echtes `mailbox.item`-Lesen) |
| **btnSummary** (Zusammenfassung) | Klicken | `POST /summary`; Panel mit KI-Badge + Zusammenfassung + Kernpunkten | URL `/summary`, Panel sichtbar, KI-Badge vorhanden | AUTO-UI (F) + OUTLOOK |
| **btnCategorize** (Kategorisieren) | Klicken | `POST /categorize`; Kategorie-/Dringlichkeits-Badge | URL `/categorize`; Badge zeigt Kategorie; „hoch" → urgent-Stil | AUTO-UI (G) + OUTLOOK |
| **btnImprove** (Verbessern) | Text im Editor, klicken | `POST /draft` mode=improve + `nutzer_text`; verbesserter Text in Editor, KI-Badge; NICHT auto-freigegeben | mode=improve, nutzer_text=Editortext; Editor aktualisiert; btnInsert disabled | AUTO-UI (E) + OUTLOOK |
| **btnApprove** (Freigeben) | Nach Entwurf klicken | ReleaseGate.approve(); btnInsert frei; Freigabe protokolliert (wer/wann, kein Klartext) | btnInsert.disabled=false; auditLog nennt Freigebenden | AUTO-UI (C) + AUTO-Logik (proof_addin 1c/1g) |
| **btnInsert** (In Antwort einfügen) | Mit Freigabe klicken | Einziger Schreibpfad via `gate.insert` → `displayReplyForm` (Lesen) bzw. `body.setAsync` (Verfassen) | Schreibpfad nur mit gültiger Freigabe; Text=freigegebener Entwurf | AUTO-UI (C4/C5, K3) Logik · **OUTLOOK** (reales Einfügen ins Antwortformular) |
| **btnInsert — Sperre** | Ohne/nach widerrufener Freigabe klicken | Blockiert; KEIN displayReplyForm/setAsync; Fehlermeldung | displayReplyForm NICHT aufgerufen; Fehler „Einfuegen blockiert" | AUTO-UI (A5, D2) + AUTO-Logik (proof_addin 1a/1b/1d) |
| **btnExtractTasks** (Aufgaben erkennen) | Klicken | `POST /tasks`; Vorschläge je mit KI-Badge + Listen-Dropdown; leer → „nichts angelegt" | Leerpfad: Hinweis „Keine Aufgaben"; Nicht-leer: 1 Karte/Task | AUTO-UI (H, Leerpfad) + AUTO-Logik (crmRender) · **OUTLOOK** (Vorschlagskarten-Rendering aus innerHTML + Live-Listen) |
| **btnGraphTest** (Diagnose) | Klicken | NAA-Token → `/me` + `/me/todo/lists`; JSON in Statuszeile | Statuszeile zeigt Graph-Ergebnis | AUTO-UI (I, gestubbt) · **OUTLOOK** (echter NAA-Token + Graph-Call) |
| **btnSettings** (Zahnrad) | Klicken | Öffnet `#panelSettings` (details.open=true) + scrollt hin | Einstellungen-Panel klappt auf | Statisch verdrahtet (Inline-Skript, L2) · **OUTLOOK/Browser** (DOM-Toggle live) |
| **btnApplyBranding** (Übernehmen) | Name/Logo eingeben, klicken | Speichert (roamingSettings + localStorage), wendet Firmenname/Logo in Kopfzeile an | Kopfzeile zeigt neuen Namen/Logo; persistiert | Statisch verdrahtet (L2) · **OUTLOOK/Browser** (FileReader, roamingSettings) |
| **btnResetBranding** (Zurücksetzen) | Klicken | Löscht Branding-Store; Standard-Logo + „Ihr Unternehmen" | Kopfzeile auf Default; Felder leer | Statisch verdrahtet (L2) · **OUTLOOK/Browser** |

## Regler / Selects

| Control | Aktion | Erwartetes Verhalten | Pass-Kriterium | Ebene |
|---|---|---|---|---|
| **optTon** | Wert ändern, Entwurf erstellen | Fließt als `options.ton` ins `/draft` | Payload.options.ton == gewählter Wert | AUTO-UI (B2) |
| **optLaenge** | dito | `options.laenge` | Payload.options.laenge == Wert | AUTO-UI (B2) |
| **optSprache** | dito (auch Summary/Categorize) | `options.sprache` bzw. `sprache` an /summary,/categorize | korrektes Feld im Payload | AUTO-UI (B2, F2) |
| **optVarianten** | „3" wählen, Entwurf | `options.varianten` als **number** (parseInt, Fallback 1) | Payload.options.varianten === 3 (number) | AUTO-UI (B2) |

## Menüs / Panels (`<details class="panel">`)

| Control | Aktion | Erwartetes Verhalten | Pass-Kriterium | Ebene |
|---|---|---|---|---|
| Panel **KI-Antwort** (offen) | — | Standard-offen; enthält Regler + btnCreateDraft/Summary/Categorize | Panel `open` initial | OUTLOOK/Browser (Render) |
| Panel **Entwurf & Freigabe** | Entwurf erzeugen | Auto-Open via Observer, sobald `#draftArea`/`#variants` Inhalt bekommen | Panel klappt auf bei Inhalt | Statisch (L3) · **OUTLOOK/Browser** (MutationObserver live) |
| Panel **Aufgaben aus Mail** | Aufgaben erkennen | Auto-Open bei `#crmProposals`/`#crmArea`-Inhalt | Panel klappt auf | Statisch (L3) · **OUTLOOK/Browser** |
| Panel **Einstellungen** | Zahnrad/Klick | Klappt auf (auch via btnSettings) | Panel `open` | **OUTLOOK/Browser** |
| Panel **Diagnose** | Klick | Enthält btnGraphTest | Sichtbar/aufklappbar | **OUTLOOK/Browser** |
| **Auto-Open-Skript** | Inhalt in einen der 5 Container | `details.open=true` des umschließenden Panels | Observer kennt alle 5 Container | Statisch (L3) · **OUTLOOK/Browser** |

## Dynamische Controls

| Control | Aktion | Erwartetes Verhalten | Pass-Kriterium | Ebene |
|---|---|---|---|---|
| **Varianten-Auswahl** (`.variant-btn[data-variant-index]`) | Variante anklicken | Lädt `varianten[idx].antwort` in Editor; setzt Gate auf „nicht freigegeben"; Entwurfsbereich sichtbar | Editor=gewählte Variante; btnInsert disabled (Auswahl widerruft Freigabe) | AUTO-Logik (render: data-variant-index, Index-Mapping) · **OUTLOOK/jsdom** (Klick auf innerHTML-Kind) |
| **Editor-Änderung** (`#draftEditor` input) | Tippen | `gate.setPending` → Freigabe widerrufen, btnInsert disabled | Nach Eingabe disabled; Insert blockiert | AUTO-UI (D1/D2) |
| **CRM Bestätigen** (`crmTask-i-confirm`) | Liste wählen + klicken | `crmGate.confirm`; ohne Liste Fehler (keine Auto-Wahl); btnCreate frei | Bestätigung nur mit manueller Liste; Audit protokolliert | AUTO-Logik (crmConfirm 1b/1c/1g) · **OUTLOOK/jsdom** (pro-Task-Felder) |
| **CRM Anlegen** (`crmTask-i-create`) | Nach Bestätigung klicken | `crmGate.create` → `createTodoTask` (idempotent); ohne Bestätigung blockiert | Anlage nur hinter Gate; Doppelklick = 1 POST | AUTO-Logik (crmConfirm 1a/1d–1f, taskGraph dedupe) · **OUTLOOK** (echte To-Do-Anlage) |
| **CRM Listenwahl** (`crmTask-i-list`) | Liste wählen / wechseln | Kein Auto-Default (Platzhalter selected); Wechsel widerruft Bestätigung | Dropdown ohne Vorauswahl; Wechsel → revoke | AUTO-Logik (crmRender 2g/2i, crmConfirm 1e) · **OUTLOOK** (Live-Listen via Token A) |

---

## Invarianten — explizit

| Invariante | Wie geprüft | Ebene |
|---|---|---|
| **No-Auto-Send**: btnInsert blockiert bis frische, inhaltsgebundene Freigabe; jede Editor-Änderung widerruft | `gate.insert` einziger Schreibpfad; A5/C/D | AUTO-UI + AUTO-Logik (proof_addin §1, §4a/4b) |
| **No-Auto-Create**: CRM-Anlage nur nach Bestätigung + manueller Listenwahl, kein Auto-Assign | `crmGate.create` einziger Anlage-Pfad; manuelle Liste Pflicht; `zuweisung_vorschlag` hart null | AUTO-Logik (proof_crmtasks §1/§4, taskgraph §5) |
| **KI-Kennzeichnung**: Badge bei /draft, /draft improve, /summary, je Aufgabe (erzwungen, flag-unabhängig) | `buildKiBadge(..., true)` in allen generierten Pfaden | AUTO-UI (B6/E5/F5) + AUTO-Logik (proof_addin 2b2/4c, crmtasks 2a/2b) |

---

## Nur im echten Outlook abnehmbar (Rest-Risiko)
1. **Mail lesen**: `mailbox.item.subject/from/body.getAsync` an realer Mail (Lese- und Verfassen-Surface).
2. **Einfügen**: `displayReplyForm(html)` (Lesen) bzw. `body.setAsync` (Verfassen) erzeugt echtes Antwortformular/Body.
3. **Token**: NAA/MSAL `acquireTokenSilent`→Popup auf `dialog.html` (Token A Graph, Token B Backend).
4. **CRM-Anlage**: realer `POST /me/todo/lists/{id}/tasks` legt Task in Microsoft To Do an; Live-Listen-Laden via Token A.
5. **Branding-Persistenz**: `roamingSettings.saveAsync` ans Postfach; FileReader-Logo-Upload.
6. **Auto-Open/Theme/Dark-Mode/Fokus**: MutationObserver + CSS im echten Pane.

Client-Floor = Outlook Mac (schwächster). Pro Ziel-Client (Web / New Windows / Classic Windows / Mac) den Klick-Pfad btnCreateDraft → Freigeben → Einfügen sowie Aufgaben erkennen → bestätigen → anlegen einmal real durchspielen (vgl. `tests/Phase-2-Client-Matrix.md`).
