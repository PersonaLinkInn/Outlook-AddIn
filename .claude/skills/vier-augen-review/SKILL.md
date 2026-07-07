---
name: vier-augen-review
description: Das Vier-Augen-Prinzip des Projekts — als Entwicklungs-Gate (Prüfer gibt Scheiben frei) UND als Produkt-Spec (KI-Entwurf -> menschliche Freigabe -> Versand). Laden bei Reviews und beim Bau des Freigabe-Flows.
---

# Vier-Augen-Prinzip

Gilt zweifach: im **Entwicklungsprozess** und als **Produktfunktion**.

## A) Entwicklungs-Gate
Keine Scheibe ist „fertig", bevor eine zweite Instanz (`security-compliance-guard`) sie geprüft hat.
- Prüfung gegen: funktionaler Nachweis, Secrets, DSGVO, AI-Act-Kennzeichnung, tote/abgekoppelte Pfade.
- Funde mit **Schweregrad + Datei:Zeile**. Kritisch sein, nicht schönfärben.
- Prüfer **ändert nicht selbst** — meldet an den Lead, der an den Zuständigen leitet.

## B) Produkt-Spec: KI-Antwort & CRM-Aufgaben
Pflicht-Ablauf im Add-in:
1. KI erzeugt **Entwurf** (Antwort bzw. Aufgabenvorschlag).
2. Entwurf wird einem Menschen **sichtbar als KI-generiert** angezeigt (EU AI Act, Transparenz).
3. Mensch **prüft/bearbeitet** und gibt frei — **kein** automatischer Versand / keine Auto-Zuweisung.
4. Erst nach Freigabe: senden (`displayReplyForm`/`setAsync`) bzw. Task anlegen/zuweisen (Graph).
5. Freigabe-Ereignis protokollieren (wer, wann) — Haftungs- und Nachweis-Schutz.

## Warum
Das menschliche Freigabe-Tor ist Qualitäts-, Compliance- **und** Haftungsschild. Es darf technisch
nicht umgehbar sein (kein „direkt senden" ohne Freigabeschritt).
