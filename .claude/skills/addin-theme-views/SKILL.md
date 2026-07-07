---
name: addin-theme-views
description: Task-Pane Theme-System (Dark/Light/System aus Office.context.officeTheme + OfficeThemeChanged) und View-Switch, der alle taskpane.ts-Hooks im DOM hält. Laden bei Theme-/Seiten-Arbeit am Add-in-Frontend.
---

# Add-in Theme-System & Views

## 3-Modus-Theme (Dark / Light / System)
- **Anwendung über Attribut**, nicht nur Media-Query: `:root` = Light-Default; `html[data-theme="dark"]` =
  Dark-Token-Satz; `html[data-theme="light"]` = Light fest. Switch setzt `document.documentElement.dataset.theme`.
- **System** = Outlook-/Office-Farben: `Office.context.officeTheme` lesen und mappen →
  - `bodyBackgroundColor` → `--bg`, `controlBackgroundColor` → `--surface`, `bodyForegroundColor` → `--text`,
    `controlForegroundColor`/Akzent → `--accent` (die übrigen Token aus diesen ableiten/abdunkeln).
  - Per JS als Inline-CSS-Custom-Properties auf `:root` setzen (`document.documentElement.style.setProperty`).
  - **`Office.context.mailbox`/`Office.onReady`** abwarten; **`Office.context.officeTheme` kann undefined sein**
    → dann **Fallback** auf `prefers-color-scheme` (bestehendes `@media` greift).
  - **`Office.EventType.OfficeThemeChanged`** abonnieren (`Office.context.mailbox.addHandlerAsync` bzw.
    `Office.addin`-Pfad je Requirement-Set) → Farben live neu setzen.
- **Persistenz** der Auswahl: Office `roamingSettings` (Postfach) + `localStorage`-Fallback (eigener Key, z. B.
  `emailassistant.theme`), genau wie das Branding-Inline-Skript. Beim Start gespeicherte Wahl anwenden.
- **WCAG-AA-Kontrast** in allen drei Modi prüfen; Fokus-Ringe (`--focus`) erhalten.

## View-Switch (Seiten) — Hooks NIE aus dem DOM nehmen
- Mehrere Views (z. B. Assistent / Einstellungen / Diagnose / Über) + leichte Nav/Tab-Leiste. Vanilla TS/CSS,
  KEIN Framework/Routing.
- **KRITISCH:** `taskpane.ts` verdrahtet ~27 Elemente per `getElementById` bei `Office.onReady`. ALLE müssen
  **dauerhaft im DOM** sein → Views per **CSS ein/ausblenden** (`hidden`/`display`/`.is-active`), **NICHT** lazy
  mounten oder entfernen. Sonst `getElementById === null` → Laufzeitbruch.
- Bestehende Hooks (nicht ändern): optTon/optLaenge/optSprache/optVarianten · btnCreateDraft/btnSummary/
  btnCategorize/btnImprove/btnApprove/btnInsert/btnExtractTasks/btnGraphTest · draftArea/kiBadge/draftEditor/
  approvalHint/auditLog/catBadge/variants/summaryPanel · crmProposals/crmArea/crmAudit · surfaceInfo/
  requirementWarning/status/error. Branding-IDs (brandCompany/brandLogoImg/btnSettings/panelSettings/set*…).
- Der bestehende **Auto-Open-Observer** (toggelt `details.open` bei Inhalt) muss zum View-Modell passen — ggf.
  „navigiere zur Ergebnis-View" statt nur Panel öffnen.

## Revier & Nicht-invasiv
- UI/Theme/Views = **addin-developer** (`taskpane.html`, neue `theme.ts`/`views.ts` ODER Inline-Skripte wie Branding).
- `taskpane.ts`-Hook-Verdrahtung NICHT umbauen; wenn ein Import nötig ist, nur **additiv** (eine Zeile). Office-
  Theme ist eine reine Office.js-UI-API (kein Graph/Auth) → bleibt im Add-in-Frontend, nicht im graph-integrator-Revier.
- „fertig" = im echten Outlook nachgewiesen (Switch wirkt, System folgt Outlook-Theme live); headless: data-theme/
  Vars gesetzt, Hooks im DOM, Kontrast.
