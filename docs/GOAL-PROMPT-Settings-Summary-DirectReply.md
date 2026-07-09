# 🎯 GOAL-PROMPT — Persistenz · schnellere Kurz-Zusammenfassung · Direkt-Antwortfenster

> Sitzung **im Ordner `Outlook-Add-In EmailAssistant/` starten** (Projekt-Skills/-Agenten verfügbar).
> **Rolle:** Du bist **Supervisor** (project-coordinator). Du zerlegst die Goals in Reviere, delegierst
> disjunkte Arbeit an **Subagents mit allen nötigen Rechten** (general-purpose = Vollzugriff), koordinierst
> die **Hot-File** `addin/src/taskpane.ts` als Single-Writer und verlangst je Scheibe **funktionalen
> Nachweis** (pytest / `npm run proof` / UI-Proof), nicht nur Build. Skills laden, wo einschlägig
> (`session-coordination`, `vier-augen-review`, `addin-4augen-ui`, `officejs-addin`, `backend-api-design`,
> `dsgvo-compliance`). Invarianten (No-Auto-Send/-Create/-Assign, KI-Kennzeichnung, EU-Datenresidenz-Sperre)
> bleiben unantastbar. Deploy nur nach Freigabe; Doku (SESSION-HANDOFF, Pilot-Restliste) am Ende nachziehen.

---

## Goal 1 — Einstellungen über mehrere Sitzungen speichern (persistent)
Die im Add-in getroffenen Einstellungen (**Schreibstil-Profil**, **Signatur**, Firmen-Branding) müssen über
Sitzungs- und Client-Wechsel hinweg erhalten bleiben.
- Speicher = **Office `RoamingSettings`** (roamt mit dem Postfach über alle Outlook-Clients) + `localStorage`-Fallback.
- **Härten:** `saveAsync` ist aktuell fire-and-forget → ein fehlgeschlagenes Speichern bleibt still und die
  Einstellung ist in der nächsten Sitzung weg. Fehler auswerten, bei Bedarf 1× erneut versuchen, und den
  `localStorage`-Fallback als zweite Persistenzschicht garantieren. Ladepfad (`read()` bei `Office.onReady`)
  gegen Race prüfen.
- **Nachweis:** headless Proof (Store-Roundtrip inkl. saveAsync-Fehlerfall → kein Datenverlust) + im UI-Proof
  belegen, dass ein neu geladenes Add-in die gespeicherten Werte wieder zeigt.
- Revier: `addin/src/styleProfile.ts`, `addin/src/signature.ts`, `addin/src/auditPersist.ts` (+ Proofs).

## Goal 2 — Zusammenfassung: sauberer + schneller laden, kürzer & stichpunktartig
- **Inhalt:** kürzer und stichpunktartig — Kernpunkte als knappe Stichpunkte in den Vordergrund; die
  Fließtext-„zusammenfassung" auf max. 1–2 Sätze (oder ganz zugunsten der Stichpunkte reduzieren).
  `engine/summary.py`-Prompt + `max_tokens` (kleiner = schneller). `tests/test_engine_summary.py` nachziehen.
- **Ladeverhalten „sauberer + schneller":** Der aktuelle Auto-Summary-Weg im `taskpane.html`-Inline-Skript
  löst die Zusammenfassung über einen **simulierten `btnSummary`-Klick mit Polling** (bis zu 2 Versuche,
  900 ms Wartezeit) aus — fragil und langsam. Ersetzen durch einen **direkten, einmaligen Aufruf** beim
  Laden (deterministisch, sauberer Spinner, kein Doppel-Trigger), ohne die 27 Hooks/Invarianten zu brechen.
- Revier: `engine/summary.py` + Test (Subagent), `addin/src/taskpane.ts` + `taskpane.html`-Glue (Supervisor).

## Goal 3 — Antwort-Entwurf öffnet direkt das Outlook-Antwortfenster (statt Add-in-Vorschau)
- **Verhalten:** Klick „KI-Antwort erzeugen" → Entwurf wird generiert (inkl. bestehender **Signatur**) und
  **direkt im Outlook-Antwortfenster** geöffnet (`displayReplyForm`), **ohne** vorherige Vorschau/Editier-Panel
  im Add-in. Geprüft/gesendet wird im Outlook-Fenster durch den Nutzer.
- **🔒 Compliance-PRÜFUNG (Pflicht, security-compliance-guard + Skill `vier-augen-review`):** Gilt das
  **Vier-Augen-Prinzip** weiter, wenn der Entwurf im Outlook-Antwortfenster geprüft wird? Erwartete Analyse:
  **No-Auto-Send bleibt gewahrt**, weil `displayReplyForm` nur ein Antwortfenster ÖFFNET und **niemals sendet**
  — der Mensch prüft im Fenster und klickt selbst „Senden". Der Guard muss verbindlich klären:
  (a) es wird nachweislich KEIN Sende-API-Pfad aufgerufen (nur `displayReplyForm`/`setAsync`);
  (b) KI-Kennzeichnung (EU AI Act) — wie bleibt für den Nutzer erkennbar, dass der Entwurf KI-generiert ist,
     wenn die Add-in-Badge-Vorschau entfällt (der Nutzer löst die KI-Erzeugung bewusst aus → Kennzeichnung ggf.
     über Status/Hinweis statt Badge);
  (c) Audit-Folge: die bisherige In-Add-in-Freigabe-Protokollierung entfällt für diesen Flow (die „Freigabe"
     = der Send-Klick in Outlook, den das Add-in nicht sieht) → als dokumentierten Trade-off festhalten,
     nicht als Blocker;
  (d) Doppel-Signatur-Risiko (Outlook-Reply-Signatur + angehängte Add-in-Signatur) benennen und lösen.
  Der Guard liefert ein **Verdikt mit Auflagen**; erst danach wird Goal 3 im `taskpane.ts` umgesetzt.
- Revier: Review = Subagent (read-only); Umsetzung `addin/src/taskpane.ts` + `fourEyes.ts`/`taskpane.html`
  = Supervisor, nach dem Verdikt.

---

## Supervisions-Struktur (Reviere disjunkt halten)
- **Subagent E** (general-purpose, Vollzugriff): Goal 2 Engine — `engine/summary.py` + `tests/test_engine_summary.py`.
- **Subagent G** (general-purpose, read-only): Goal 3 Compliance-Verdikt (Skills `vier-augen-review`,
  `addin-4augen-ui`, `dsgvo-compliance`).
- **Supervisor (ich):** Goal 1 (Store-Härtung) + Goal 2-Frontend + Goal 3-Umsetzung (nach Verdikt) als
  Single-Writer auf `taskpane.ts`; Gesamtnachweis, Commit, Deploy nach Freigabe.
