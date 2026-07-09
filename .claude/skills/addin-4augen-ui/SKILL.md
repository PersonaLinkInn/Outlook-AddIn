---
name: addin-4augen-ui
description: Implementierung des 4-Augen-Produktflusses im Add-in — Varianten-Anzeige, KI-Kennzeichnungs-Badge, editierbarer Entwurf, Freigabe→Insert, Freigabe-Protokoll, No-Auto-Send-Invariante. Laden bei Arbeit an der Task-Pane-UI.
---

# Add-in 4-Augen-UI — Produktfluss

Setzt das Vier-Augen-Prinzip als **Produktfunktion** um (vgl. Skill `vier-augen-review` B). MailMaestro-Funktionen,
aber jede mündet in den menschlichen Freigabeschritt.

## Pflicht-Ablauf — Direkt-Antwortfenster-Flow (seit 2026-07-08)
1. Mail lesen: `Office.context.mailbox.item` (`subject`, `body.getAsync(Text)`, `from`/`sender`) — defensiv `isSetSupported`.
2. Backend rufen: `getBackendToken()` (Skill `addin-backend-auth`) → `POST /draft` (+ optional `/summary`, `/categorize`).
3. Entwurf zusammenbauen: `varianten[0]` + hinterlegte **Signatur** (immer übernehmen, `appendSignature`).
   Leerer Entwurf → **nichts öffnen** (Leer-Check).
4. **Direkt ins Outlook-Antwortfenster öffnen** — AUSSCHLIESSLICH über das ReleaseGate:
   `gate.setPending` → `gate.approve` (protokolliert wer/wann, hash-only) → `gate.insert(insertIntoOutlook, …)`.
   `gate.insert` ist die **einzige** Stelle, die `displayReplyForm`/`setAsync` auslöst. **Keine Vorschau/Editor im Pane.**
5. Gepruft + **gesendet wird im Outlook-Antwortfenster durch den Nutzer** (Send-Klick = finale Freigabe).
6. **Öffnen protokollieren** (wer/wann, `surface`) — Haftungs-/Nachweisschutz. KI-Kennzeichnung als **sichtbarer
   Hinweis** im Pane (kein Marker in den ausgehenden Mailtext).

> **Trade-off (dokumentiert, Compliance-Verdikt 2026-07-08):** Die finale Freigabe/der Versand ist der
> **Send-Klick des Nutzers in Outlook**, den das Add-in NICHT beobachtet/erzwingt. Der frühere separate
> „Freigeben"-Klick im Pane entfällt — getragen durch die Prüf-Surface „Outlook-Antwortfenster".

## No-Auto-Send-Invariante (kritisch)
- **Kein** `displayReplyForm`/`setAsync`/Graph-Schreibcall darf außerhalb von `gate.insert` erreichbar sein
  (`onCreateDraft` ruft `insertIntoOutlook`/`displayReplyForm` NICHT direkt auf).
- `displayReplyForm` **öffnet** nur ein Antwortfenster und **sendet nie** — es existiert kein Sende-API-Pfad
  im Add-in (kein Graph-`sendMail`). No-Auto-Send bleibt so technisch gewahrt.
- **Signatur:** eine einzige Reply-Signaturquelle (Add-in-Signatur); in der Pilot-Einrichtung die
  automatische Outlook-Antwort-Signatur deaktivieren (Doppel-Signatur vermeiden — Office.js kann sie nicht lesen).
- Diese Invariante ist Prüfgegenstand von `security-compliance-guard` (WS2-5) + `test/proof_addin.cjs`/`tests/proof_taskpane_ui.cjs`.

## UI-Bausteine (MailMaestro-Surfacing, review-gated)
| Funktion | UI | Backend |
|---|---|---|
| Compose-Varianten | Varianten-Liste + Auswahl, Ton/Länge/Sprache | `/draft` |
| Improve | „Verbessern" auf getipptem Text | `/draft` `mode:improve` |
| Thread-Summary | Zusammenfassungs-Panel | `/summary` |
| Kategorie/Dringlichkeit | Badge | `/categorize` |
| CRM-Task (später) | Vorschlag + Bestätigen/Zuweisen (4-Augen) | `/tasks` + Graph (client-seitig, Token A) |

## Leitplanken
- KI-Kennzeichnung **immer sichtbar**, nicht versteckt. `ki_generiert` aus der Backend-Antwort widerspiegeln.
- Add-in nach jeder Scheibe **sideload-bar & lauffähig**. Floor = schwächster Client (Mac).
- „fertig" = im **echten Outlook** nachgewiesen (Klick→Entwurf→Freigabe→eingefügt), nicht Build OK.
- Revier: UI/Manifest/Build = addin-developer; Token = graph-integrator (`auth.ts`); Backend = engine-extractor.
