---
name: crm-task-4augen
description: CRM-light 4-Augen-Flow — Aufgaben aus Mail extrahieren → KI-Vorschlag → menschliche Bestätigung → client-seitige Anlage als To Do/Planner via Graph. No-Auto-Create, Idempotenz, To-Do-Vorzug, manuelle Zuweisung. Laden bei Phase-3-Task-Arbeit.
---

# CRM-light 4-Augen — Aufgaben aus Mails

Setzt das Vier-Augen-Prinzip (Skill `vier-augen-review` B) für **Aufgaben** um. Analog zur Phase-2-Antwort-UI,
aber Ziel ist ein To-Do/Planner-Task statt einer gesendeten Mail.

## Zwei Verarbeitungsorte (NICHT vermischen)
- **Extraktion = Backend/Engine:** `POST /tasks` → `engine/tasks.py extract_tasks` (LLM, gegroundet).
  Liefert `titel`/`faelligkeit`/`quelle`, `ki_generiert:true`. **Kein** Personen-Vorschlag im MVP.
- **Anlage = Add-in client-seitig:** Graph direkt mit **Token A** (`Tasks.ReadWrite`). Backend ruft **kein**
  Graph (Token-Contract §3.2) → kein OBO, kein Backend-Secret.

## Pflicht-Ablauf (No-Auto-Create-Invariante)
1. Pane ruft `POST /tasks` → Aufgabenvorschläge.
2. Vorschläge anzeigen, **sichtbar als KI gekennzeichnet** (Badge), jede Aufgabe **editierbar** (Titel/Fälligkeit).
3. **Explizite Bestätigung pro Aufgabe** + **manuelle Auswahl der Ziel-To-Do-Liste** (kein Default-Anlegen).
4. Erst nach Bestätigung: Graph-`POST` (`/me/todo/lists/{id}/tasks`).
5. **Kein Graph-POST ohne Bestätigung** — technisch erzwingen (einziger Anlage-Pfad hinter einem Bestätigungs-Gate,
   analog Phase-2-`fourEyes.ts`). Default überspringt die Bestätigung nie.
6. Bestätigung protokollieren (wer/wann/Ziel-Liste) — **kein Mail-Klartext**, nur Hash/Referenz (DSGVO).

## Zuweisung: manuell jetzt, KI später
- MVP: **der Mensch wählt** Liste und (optional) Zuweisung. Die KI schlägt **keine** konkrete Person vor
  (`zuweisung_vorschlag` bleibt `null`).
- **BetrVG §87:** Aufgabenverteilung kann Leistungs-/Verhaltensüberwachung sein → mitbestimmungspflichtig.
  Bei manueller Zuweisung entschärft; **wird scharf, sobald KI-Zuweisungsvorschläge folgen** → vorher mit
  Pilotfirma/Betriebsrat klären.

## Graph-Robustheit (Skill `graph-api-reference`)
- **To Do bevorzugen** (`Tasks.ReadWrite`). **Planner** (`POST /planner/tasks`) braucht `Group.ReadWrite.All`
  (deutlich breiter) → nur wenn wirklich gebraucht (Least-Privilege).
- **Idempotenz/Dedupe:** Client-Key gegen Doppelanlage (Retry/Doppelklick). **429:** `Retry-After` + Backoff.
  **Pagination:** `@odata.nextLink`. Token nie loggen.

## Leitplanken
- „fertig" = **realer Task im echten To Do/Planner** (4-Augen), nicht „Build OK".
- KI-Kennzeichnung immer sichtbar. Nichts erfinden: keine Aufgabe erkannt → leere Liste.
- Revier: Extraktion = engine-extractor (`engine/`); Graph-Anlage = graph-integrator (`addin/src/` Graph-Helfer);
  UI/Bestätigung = addin-developer (`addin/` UI).
