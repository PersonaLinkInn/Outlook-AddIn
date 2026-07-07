# 🎨 Front-End: Seiten + Theme-System (Dark/Light/System) — Plan

**Rolle:** Project-Coordinator · **Stand:** 2026-07-01 · **Status:** geplant, Dispatch in Wellen
**Gate (DoD):** Task-Pane hat klare Seiten/Views + einen Theme-Switch **Dark / Light / System** (System =
Outlook-/Office-Farben). Alle bestehenden Funktionen + Compliance-Invarianten unverändert. Funktionaler
Nachweis statt „build OK". **Agenten verifizieren selbst** (Shell-Rechte freigeschaltet).

## 1. Ausgangslage (aus `addin/src/taskpane.html`)
Token-System `:root` (Light) + `@media prefers-color-scheme: dark` (Auto-Dark). Einzelne `.app` mit Header
(Branding + Zahnrad `btnSettings`), 5 `<details class="panel">` (KI-Antwort/Entwurf & Freigabe/Aufgaben/
Einstellungen/Diagnose), Statuszeile. Branding + Auto-Open laufen als **eigenständige Inline-Skripte**
(berühren `taskpane.ts` NICHT). **27 `taskpane.ts`-Hooks** vorhanden.

## 2. Ziel
### Theme-System (Kern)
- **Switch mit 3 Optionen:** Dark · Light · **System**. Auswahl persistent (Office `roamingSettings` +
  `localStorage`-Fallback, Muster wie Branding).
- **Anwendung über `data-theme`:** `:root` = Light-Default; `html[data-theme="dark"]` = Dark-Tokens;
  `[data-theme="light"]` = Light fest; `[data-theme="system"]` → Farben aus **`Office.context.officeTheme`**
  (bodyBackgroundColor/bodyForegroundColor/controlBackgroundColor/controlForegroundColor → `--bg/--surface/
  --text/--accent`…) per JS als CSS-Custom-Properties gesetzt; **`OfficeThemeChanged`-Event** abonnieren →
  live nachziehen; **Fallback** auf `prefers-color-scheme`, falls officeTheme nicht verfügbar. Das bestehende
  `@media prefers-color-scheme: dark` bleibt nur als System-/Fallback-Pfad wirksam (nicht mehr global).
- WCAG-AA-Kontrast in allen 3 Modi; Fokus-Ringe erhalten.

### Seiten/Views
- Klare View-Struktur statt einer langen Panel-Liste: z. B. **Assistent** (KI-Antwort + Entwurf & Freigabe +
  Aufgaben), **Einstellungen** (Theme-Switch + Branding), **Diagnose** (Graph-Test), optional **Über**.
- Leichter client-seitiger **View-Switch** (Tab-/Nav-Leiste; Zahnrad navigiert zu „Einstellungen"). KEIN
  Framework/Routing. Vanilla TS+HTML+CSS.
- **KRITISCH:** ALLE 27 `taskpane.ts`-Hooks müssen weiterhin **im DOM existieren** — Views per **CSS ein/
  ausblenden**, NICHT lazy mounten/entfernen. Sonst bricht `getElementById` zur Laufzeit.

## 3. Skill-Gap
Vorhanden: officejs-addin, addin-4augen-ui, addin-hosting, dsgvo-compliance, vier-augen-review.
**Neu (2026-07-01):** `addin-theme-views` — 3-Modus-Theme (data-theme + Office.context.officeTheme +
OfficeThemeChanged + prefers-color-scheme-Fallback), Token-Mapping, Persistenz; View-Switch-Muster, das alle
`getElementById`-Hooks im DOM hält (CSS show/hide).

## 4. Workstreams (revier-disjunkt)
### WT-1 · Views + Theme-System — **addin-developer** (`addin/` außer auth/graph-Helfer)
- `taskpane.html` zu View-Struktur umbauen (Nav/Tabs + Views; Panels werden View-Inhalte). **Alle 27 Hooks
  bleiben im DOM.** Theme-Switch-UI in „Einstellungen".
- CSS-Token-Refactor auf `data-theme` (Light/Dark fest + System via JS-Vars; prefers-color-scheme als Fallback).
- Neue, **additive** Logik (wie Branding-Inline-Skript ODER neues `theme.ts`/`views.ts`): Theme lesen/anwenden
  (officeTheme + OfficeThemeChanged), Switch + Persistenz, View-Switch. `taskpane.ts`-Hook-Verdrahtung NICHT
  ändern; falls Import nötig, NUR additiv (eine Import-Zeile), Bedarf sonst an Lead. Zahnrad → Einstellungen-View.
- **Optionale Mitnahme** (nur falls ohne Hook-Bruch): KI-Badge auch bei „Kategorisieren"; grünen
  `is-approved`-Zustand toggeln. Beides berührt evtl. `taskpane.ts` → dann als Bedarf an Lead melden, nicht erzwingen.
- **Skills:** addin-theme-views, officejs-addin, addin-4augen-ui, session-coordination.
- **DoD (selbst verifiziert):** `npx tsc --noEmit` + `npm run build` + `npm run proof` grün; alle 27 Hooks im DOM
  belegt; Dark/Light/System nachweisbar (data-theme + JS-Vars; officeTheme-Pfad gemockt); DEV-isDev-Guard erhalten.

### WT-2 · Theme-/View-Tests — **qa-verifier** (`tests/`)
- `proof_taskpane_ui.cjs` erweitern + neue Tests: Switch setzt `data-theme`; System liest officeTheme (Mock) +
  reagiert auf OfficeThemeChanged; Persistenz; **alle 27 Hooks nach Umbau vorhanden + im DOM bei jedem View**;
  View-Switch blendet nur CSS, entfernt nichts. Headless ausführen (Shell frei). Client-Matrix-Ergänzung.
- **Skills:** vier-augen-review, session-coordination.

### WT-3 · Compliance-Gate — **security-compliance-guard** (read-only)
- Hooks vollständig/im DOM, Compliance (KI-Badge, 4-Augen-Block, No-Auto-Send/Create), Kontrast/Barrierefreiheit
  in allen 3 Themes, kein Secret, eigener proof/pytest-Lauf. **Gate vor „fertig".**

## 5. Reihenfolge
1. **Wave 1:** WT-1 (addin-developer) — Views + Theme.
2. **Wave 2:** WT-2 (qa-verifier) Tests; danach **WT-3** (guard) Abschluss-Gate.

## 6. Stehende Blocker (sichtbar halten)
EU-residente Engine (US-Anthropic, eigentlicher Pilot-Blocker); zentrale M365-Bereitstellung. Unberührt von diesem Plan.
