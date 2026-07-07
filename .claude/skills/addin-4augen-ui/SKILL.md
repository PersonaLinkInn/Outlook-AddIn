---
name: addin-4augen-ui
description: Implementierung des 4-Augen-Produktflusses im Add-in — Varianten-Anzeige, KI-Kennzeichnungs-Badge, editierbarer Entwurf, Freigabe→Insert, Freigabe-Protokoll, No-Auto-Send-Invariante. Laden bei Arbeit an der Task-Pane-UI.
---

# Add-in 4-Augen-UI — Produktfluss

Setzt das Vier-Augen-Prinzip als **Produktfunktion** um (vgl. Skill `vier-augen-review` B). MailMaestro-Funktionen,
aber jede mündet in den menschlichen Freigabeschritt.

## Pflicht-Ablauf (technisch nicht umgehbar)
1. Mail lesen: `Office.context.mailbox.item` (`subject`, `body.getAsync(Text)`, `from`/`sender`) — defensiv `isSetSupported`.
2. Backend rufen: `getBackendToken()` (Skill `addin-backend-auth`) → `POST /draft` (+ optional `/summary`, `/categorize`).
3. **Entwurf anzeigen, sichtbar als KI gekennzeichnet** (Badge „KI-generiert / vor Versand prüfen" — EU AI Act).
   Mehrere `varianten` zur Auswahl; Ton/Länge/Sprache-Regler; „Verbessern" = `mode:improve` auf Nutzertext.
4. Mensch **editiert** den Entwurf im Pane (frei editierbar).
5. **Expliziter Freigabe-Button** → erst dann `item.displayReplyForm(html)` bzw. `item.body.setAsync(...)`.
6. **Freigabe protokollieren** (wer/wann) — Haftungs-/Nachweisschutz.

## No-Auto-Send-Invariante (kritisch)
- **Kein** `displayReplyForm`/`setAsync`/Graph-Schreibcall darf ohne gesetztes Freigabe-Flag erreichbar sein.
- Kein „direkt senden" ohne Freigabeschritt; der Schritt darf nicht per Default übersprungen werden.
- Diese Invariante ist Prüfgegenstand von `security-compliance-guard` (WS2-5).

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
