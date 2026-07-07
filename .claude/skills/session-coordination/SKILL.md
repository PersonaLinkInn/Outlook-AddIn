---
name: session-coordination
description: Regeln für parallele Sitzungen/Teammates in diesem Projekt — Reviere, committer-only-Commit, Hot-File-Lock, funktionaler Nachweis. Laden, bevor mehrere Sitzungen denselben Code anfassen.
---

# Koordination paralleler Sitzungen

Wir teilen denselben Ordner (oft OneDrive). Ohne Abstimmung überschreiben sich Sitzungen gegenseitig.

## Reviere (disjunkte Dateien)
Jede Sitzung/Teammate ändert **nur das eigene Revier**: `engine/`, `backend/`, `graph/`, `addin/`,
`infra/`, `tests/`, `docs/`. Fremdbedarf → als Nachricht an den Lead melden, **nicht** selbst anfassen.

## Commit-Disziplin
- Genau **eine** Committer-Rolle committet. Sonst Git-Korruption (besonders über OneDrive).
- **Kein `git add -A`** — nur die freigegebenen, explizit genannten Pfade stagen.
- Commit erst nach Freigabe + Lauffähigkeits-Check.

## Hot-File-Lock
Eine von mehreren Bahnen gebrauchte Datei = *Hot File*. Nur der Lock-Halter editiert sie, max. ~20 Min.
Freigabe verlangt **funktionalen Nachweis** (s. u.). Dauerhafter Fix: modularisieren → disjunkte Dateien.

## „fertig/bereit" = funktionaler Nachweis
„import OK" / „build OK" ist **kein** Nachweis. Belege: Pfad real ausgeführt, Konfiguration passt zum
genutzten Pfad (z. B. Token-Scopes zum Transport), Test grün, Output mitgeliefert. Erst dann an
`security-compliance-guard` zur 4-Augen-Freigabe.

## Echte Isolation (optional)
Für parallele Implementierung ohne Konflikte: **Git-Worktrees** statt geteiltem Ordner.

## Dauerhaftes Gedächtnis
Agent-Team-Teammates sterben mit der Sitzung. Sitzungsübergreifender Stand gehört in `docs/`
(Plan, Logbuch) — nicht nur in flüchtige Team-Nachrichten.
