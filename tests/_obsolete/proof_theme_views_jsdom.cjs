/* OBSOLET seit 2026-07-02 (UI-Redesign: Single-App + Settings-Overlay statt 4 Views,
 * kein __EA_THEME__/__EA_VIEWS__ mehr in src/taskpane.html). Diese Suite prueft die
 * ENTFERNTE Theme/Views-Architektur und schlaegt gegen das aktuelle UI fehl.
 * Hook-Abdeckung ersetzt durch proof_taskpane_ui.cjs Abschnitt L1b (Gesamtreview 2026-07-07).
 * Aufbewahrt nur als Referenz - NICHT ausfuehren. */
/* eslint-disable no-console */
/**
 * proof_theme_views_jsdom.cjs -- WT-2 (qa-verifier): headless Verifikation des
 * Theme-Systems (Dark/Light/System) und der View-Struktur gegen das ECHTE
 * src/taskpane.html, geladen in jsdom (realistisches DOM + reale Inline-Skripte).
 *
 * Warum jsdom statt vm-Shim (wie proof_theme_views.cjs von WT-1):
 *   - Lädt die echte HTML-Struktur (alle 4 Views, alle Hooks im DOM) und FÜHRT die
 *     drei realen Inline-Skripte (Branding/Theme/Views) im selben Dokument aus.
 *   - getElementById/classList/style.setProperty/data-theme sind echte DOM-APIs,
 *     kein handgerollter Shim -> näher am Outlook-Webview-Verhalten.
 *   - Office wird per beforeParse(window) injiziert, BEVOR die Inline-Skripte laufen,
 *     inkl. mutierbarem officeTheme + addHandlerAsync (OfficeThemeChanged) + roamingSettings.
 *
 * GETESTET:
 *   [1] 27 taskpane.ts-Hooks (zur Laufzeit aus src/taskpane.ts abgeleitet) sind in
 *       JEDEM der 4 Views per getElementById erreichbar (reiner CSS-Toggle, kein Mount/Remove).
 *   [2] View-Switch: showView toggelt .view.is-active + nav-tab aria-selected, ohne DOM-Abbau.
 *   [3] Theme-Switch: applyChoice + reales Radio-change setzen html[data-theme] korrekt.
 *   [4] System: mapOfficeThemeToVars(officeTheme-Mock) -> erwartete --bg/--surface/--text/--accent auf :root.
 *   [5] OfficeThemeChanged: registrierten Handler aufrufen -> Vars live neu gesetzt (Light<->Dark).
 *   [6] Fallback: officeTheme undefined -> keine Inline-Vars (prefers-color-scheme / [data-theme=system] greift).
 *   [7] Persistenz: roamingSettings + localStorage (Key emailassistant.theme) speichern UND laden die Wahl.
 *
 * Lauf:  cd tests  &&  node proof_theme_views_jsdom.cjs   (jsdom als devDependency in tests/)
 * Exit-Code != 0 bei jedem Fehlschlag.
 */
const path = require('path');
const fs = require('fs');
const { JSDOM } = require('jsdom');

const ADDIN = path.join(__dirname, '..', 'addin');
const HTML_PATH = path.join(ADDIN, 'src', 'taskpane.html');
const TS_PATH = path.join(ADDIN, 'src', 'taskpane.ts');
const html = fs.readFileSync(HTML_PATH, 'utf8');
const ts = fs.readFileSync(TS_PATH, 'utf8');

let failures = 0;
function ok(name) { console.log(`  PASS  ${name}`); }
function fail(name, detail) { failures++; console.log(`  FAIL  ${name}  -- ${detail || ''}`); }
function assert(cond, name, detail) { if (cond) ok(name); else fail(name, detail || 'Bedingung nicht erfuellt'); }

// ------------------------------------------------------------------------- //
// Die 27 Hooks ZUR LAUFZEIT aus taskpane.ts ableiten (nicht hartkodiert):
//   - $('id')            -> alle direkt gelesenen Elemente
//   - wireButton('id')   -> alle verdrahteten Buttons
// taskFieldId(...)-IDs (per-Task, via innerHTML gerendert) sind KEINE statischen
// DOM-Hooks und daher bewusst ausgenommen.
// ------------------------------------------------------------------------- //
function deriveHooks(src) {
  const set = new Set();
  const reDollar = /\$\(\s*'([A-Za-z0-9_]+)'\s*\)/g;
  const reWire = /wireButton\(\s*'([A-Za-z0-9_]+)'/g;
  let m;
  while ((m = reDollar.exec(src))) set.add(m[1]);
  while ((m = reWire.exec(src))) set.add(m[1]);
  return [...set];
}
const HOOKS = deriveHooks(ts);

const VIEWS = ['assistent', 'einstellungen', 'diagnose', 'ueber'];

// ------------------------------------------------------------------------- //
// DOM-Fabrik: echtes taskpane.html in jsdom, Office vor den Inline-Skripten injiziert.
// ------------------------------------------------------------------------- //
function makeDom({ officeTheme = null, roamingSeed = null, localStorageSeed = null } = {}) {
  const ctrl = {
    officeTheme,                 // mutierbar (OfficeThemeChanged-Simulation)
    handlers: {},                // erfasste Event-Handler (addHandlerAsync)
    readyCbs: [],                // erfasste Office.onReady-Callbacks
    roamingStore: roamingSeed ? { ...roamingSeed } : null,
    lsStore: { ...(localStorageSeed || {}) },
  };

  const dom = new JSDOM(html, {
    runScripts: 'dangerously',
    url: 'https://localhost/',
    beforeParse(window) {
      // localStorage deterministisch + inspizierbar (umgeht about:blank-Restriktionen).
      Object.defineProperty(window, 'localStorage', {
        configurable: true,
        value: {
          getItem: (k) => (k in ctrl.lsStore ? ctrl.lsStore[k] : null),
          setItem: (k, v) => { ctrl.lsStore[k] = String(v); },
          removeItem: (k) => { delete ctrl.lsStore[k]; },
        },
      });

      const roamingSettings = ctrl.roamingStore
        ? {
            get: (k) => (k in ctrl.roamingStore ? ctrl.roamingStore[k] : undefined),
            set: (k, v) => { ctrl.roamingStore[k] = v; },
            remove: (k) => { delete ctrl.roamingStore[k]; },
            saveAsync: (cb) => { if (typeof cb === 'function') cb({ status: 'succeeded' }); },
          }
        : null;

      window.Office = {
        context: {
          get officeTheme() { return ctrl.officeTheme; },
          roamingSettings,
          mailbox: {
            addHandlerAsync: (evt, handler, cb) => {
              ctrl.handlers[evt] = handler;
              if (typeof cb === 'function') cb({ status: 'succeeded' });
            },
          },
        },
        EventType: { OfficeThemeChanged: 'officeThemeChanged' },
        onReady: (cb) => { ctrl.readyCbs.push(cb); },
      };
    },
  });

  const window = dom.window;
  const document = window.document;
  const de = document.documentElement;

  return {
    dom, window, document, ctrl,
    theme: () => window.__EA_THEME__,
    views: () => window.__EA_VIEWS__,
    dataTheme: () => de.getAttribute('data-theme'),
    getVar: (name) => de.style.getPropertyValue(name),
    flushReady: () => ctrl.readyCbs.forEach((cb) => cb({ host: 'Outlook', platform: 'PC' })),
    setOfficeTheme: (ot) => { ctrl.officeTheme = ot; },
    fireThemeChanged: () => {
      const h = ctrl.handlers['officeThemeChanged'];
      if (typeof h === 'function') h({});
      return typeof h === 'function';
    },
  };
}

// Office-Theme-Mocks (Hex aus den CSS-Token, damit das Mapping deterministisch ist).
const DARK_OT = {
  bodyBackgroundColor: '#201f1e',
  bodyForegroundColor: '#f3f2f1',
  controlBackgroundColor: '#252423',
  controlForegroundColor: '#3aa0f3',
};
const LIGHT_OT = {
  bodyBackgroundColor: '#ffffff',
  bodyForegroundColor: '#201f1e',
  controlBackgroundColor: '#faf9f8',
  controlForegroundColor: '#0078d4',
};

// ========================================================================= //
console.log('\n[0] Setup: echtes src/taskpane.html in jsdom geladen, Inline-Skripte aktiv');
{
  const h = makeDom({ officeTheme: DARK_OT });
  assert(typeof h.theme() === 'object' && typeof h.theme().applyChoice === 'function',
    '0 window.__EA_THEME__ (applyChoice/mapOfficeThemeToVars) vorhanden');
  assert(typeof h.views() === 'object' && typeof h.views().showView === 'function',
    '0 window.__EA_VIEWS__.showView vorhanden');
  assert(h.document.querySelectorAll('.view').length === 4, '0 genau 4 .view-Sektionen im DOM');
  assert(h.document.querySelectorAll('.nav-tab').length === 4, '0 genau 4 Nav-Tabs im DOM');
}

// ========================================================================= //
console.log('\n[1] 27 taskpane.ts-Hooks aus Quelle abgeleitet + in JEDEM View erreichbar');
assert(HOOKS.length === 27, `1 aus taskpane.ts abgeleitete Hook-Anzahl = 27 (ist ${HOOKS.length}: ${HOOKS.join(',')})`);
{
  const h = makeDom({ officeTheme: DARK_OT });
  const doc = h.document;
  for (const view of VIEWS) {
    const shown = h.views().showView(view);
    assert(shown === view, `1 showView('${view}') aktiviert ${view}`);
    // aktiver View ist is-active, die anderen nicht (CSS-Toggle, kein Abbau)
    const active = doc.querySelector(`.view[data-view="${view}"]`);
    assert(active && active.classList.contains('is-active'), `1 ${view}: Sektion ist .is-active`);
    const others = [...doc.querySelectorAll('.view')].filter((s) => s.getAttribute('data-view') !== view);
    assert(others.every((s) => !s.classList.contains('is-active')), `1 ${view}: andere Views NICHT aktiv`);
    // ALLE 27 Hooks bleiben per getElementById erreichbar, unabhängig vom aktiven View
    const missing = HOOKS.filter((id) => doc.getElementById(id) === null);
    assert(missing.length === 0, `1 ${view}: alle 27 Hooks im DOM erreichbar`, `fehlend: ${missing.join(',')}`);
  }
  // Gegenprobe: Hooks bleiben dieselben Knoten (kein Re-Mount) -> Identität ueber View-Wechsel stabil
  h.views().showView('assistent');
  const before = h.document.getElementById('draftEditor');
  h.views().showView('ueber');
  const after = h.document.getElementById('draftEditor');
  assert(before === after, '1 Hook-Knoten ist nach View-Wechsel identisch (kein Remount/Remove)');
}

// ========================================================================= //
console.log('\n[2] View-Switch: nav-tab aria-selected + is-active gespiegelt, Default = Assistent');
{
  const h = makeDom({ officeTheme: DARK_OT });
  const doc = h.document;
  // Default nach Skript-Init
  const defActive = [...doc.querySelectorAll('.view')].filter((s) => s.classList.contains('is-active'));
  assert(defActive.length === 1 && defActive[0].getAttribute('data-view') === 'assistent',
    '2 Default-View ist Assistent (genau einer aktiv)');
  // Tab-Klick navigiert + setzt aria-selected
  h.views().showView('diagnose');
  const tabDiag = doc.querySelector('.nav-tab[data-view-target="diagnose"]');
  const tabAssi = doc.querySelector('.nav-tab[data-view-target="assistent"]');
  assert(tabDiag.classList.contains('is-active') && tabDiag.getAttribute('aria-selected') === 'true',
    '2 aktiver Tab diagnose: is-active + aria-selected=true');
  assert(!tabAssi.classList.contains('is-active') && tabAssi.getAttribute('aria-selected') === 'false',
    '2 inaktiver Tab assistent: aria-selected=false');
  // Zahnrad-Klick navigiert zu Einstellungen
  doc.getElementById('btnSettings').dispatchEvent(new h.window.Event('click', { bubbles: true }));
  const einst = doc.querySelector('.view[data-view="einstellungen"]');
  assert(einst.classList.contains('is-active'), '2 Zahnrad (btnSettings) navigiert zu Einstellungen-View');
}

// ========================================================================= //
console.log('\n[3] Theme-Switch: applyChoice + reales Radio-change setzen html[data-theme]');
{
  const h = makeDom({ officeTheme: DARK_OT });
  h.theme().applyChoice('dark');
  assert(h.dataTheme() === 'dark', '3 applyChoice("dark") -> html[data-theme="dark"]');
  h.theme().applyChoice('light');
  assert(h.dataTheme() === 'light', '3 applyChoice("light") -> html[data-theme="light"]');
  h.theme().applyChoice('system');
  assert(h.dataTheme() === 'system', '3 applyChoice("system") -> html[data-theme="system"]');

  // Reales Radio-change-Event (UI-Verdrahtung, kein direkter API-Aufruf)
  const radioDark = h.document.getElementById('themeChoiceDark');
  radioDark.checked = true;
  radioDark.dispatchEvent(new h.window.Event('change', { bubbles: true }));
  assert(h.dataTheme() === 'dark', '3 Radio "Dunkel" change -> data-theme="dark"');
  assert(h.theme().getChoice() === 'dark', '3 getChoice() spiegelt aktive Wahl (dark)');
}

// ========================================================================= //
console.log('\n[4] System: mapOfficeThemeToVars(officeTheme-Mock) -> CSS-Custom-Properties auf :root');
{
  const h = makeDom({ officeTheme: DARK_OT }); // Default-Choice "system" -> Vars schon gesetzt
  const vars = h.theme().mapOfficeThemeToVars(DARK_OT);
  assert(vars['--bg'] === '#201f1e', '4 Mapping --bg = bodyBackgroundColor');
  assert(vars['--surface'] === '#252423', '4 Mapping --surface = controlBackgroundColor');
  assert(vars['--text'] === '#f3f2f1', '4 Mapping --text = bodyForegroundColor');
  assert(vars['--accent'] === '#3aa0f3', '4 Mapping --accent = controlForegroundColor');
  assert(vars['color-scheme'] === 'dark', '4 color-scheme aus Hintergrund-Helligkeit (dark)');

  // Live auf :root gesetzt (Start im System-Modus)
  assert(h.dataTheme() === 'system', '4 Start-Modus System -> data-theme="system"');
  assert(h.getVar('--bg') === '#201f1e', '4 :root --bg = officeTheme bodyBackgroundColor (Inline-Var)');
  assert(h.getVar('--surface') === '#252423', '4 :root --surface = officeTheme controlBackgroundColor');
  assert(h.getVar('--text') === '#f3f2f1', '4 :root --text = officeTheme bodyForegroundColor');
  assert(h.getVar('--accent') === '#3aa0f3', '4 :root --accent = officeTheme controlForegroundColor');

  // Wechsel weg von System raeumt die Inline-Vars wieder ab (CSS-Token uebernehmen)
  h.theme().applyChoice('dark');
  assert(h.getVar('--bg') === '', '4 Wechsel zu Dark raeumt System-Inline-Vars (--bg leer)');
}

// ========================================================================= //
console.log('\n[5] OfficeThemeChanged: registrierter Handler -> Live-Neusetzen der Vars');
{
  const h = makeDom({ officeTheme: DARK_OT });
  h.flushReady(); // Office.onReady -> subscribeOfficeThemeChanged registriert Handler
  assert(h.dataTheme() === 'system', '5 nach onReady weiterhin System-Modus');
  assert(h.getVar('--bg') === '#201f1e', '5 Vars zunaechst aus DARK officeTheme');

  // Outlook wechselt das Design -> officeTheme aendert sich, Event feuert
  h.setOfficeTheme(LIGHT_OT);
  const fired = h.fireThemeChanged();
  assert(fired === true, '5 OfficeThemeChanged-Handler war registriert (addHandlerAsync)');
  assert(h.getVar('--bg') === '#ffffff', '5 Live-Neusetzen: --bg folgt neuem officeTheme (#ffffff)');
  assert(h.getVar('--text') === '#201f1e', '5 Live-Neusetzen: --text folgt neuem officeTheme');
  assert(h.getVar('--accent') === '#0078d4', '5 Live-Neusetzen: --accent folgt neuem officeTheme');
  assert(h.theme().mapOfficeThemeToVars(LIGHT_OT)['color-scheme'] === 'light',
    '5 helles officeTheme -> color-scheme light');

  // Im NICHT-System-Modus ignoriert der Handler den Wechsel (kein Override fester Themes)
  h.theme().applyChoice('dark');
  h.setOfficeTheme(DARK_OT);
  h.fireThemeChanged();
  assert(h.dataTheme() === 'dark' && h.getVar('--bg') === '',
    '5 im Dark-Modus ignoriert OfficeThemeChanged (feste CSS-Token bleiben)');
}

// ========================================================================= //
console.log('\n[6] Fallback: officeTheme undefined -> keine Inline-Vars (prefers-color-scheme greift)');
{
  const h = makeDom({ officeTheme: undefined });
  h.flushReady();
  assert(h.dataTheme() === 'system', '6 System ohne officeTheme -> data-theme="system"');
  assert(h.getVar('--bg') === '', '6 keine Inline-Vars gesetzt -> CSS [data-theme=system]/@media uebernimmt');
  assert(h.theme().mapOfficeThemeToVars(undefined) === null, '6 Mapping liefert null bei fehlendem officeTheme');
  // CSS-Fallback-Pfad existiert weiterhin im Stylesheet
  assert(/@media \(prefers-color-scheme: dark\)/.test(html), '6 @media prefers-color-scheme bleibt im CSS');
  assert(/html\[data-theme="system"\]/.test(html), '6 CSS-Regel html[data-theme="system"] vorhanden (System-Fallback)');
}

// ========================================================================= //
console.log('\n[7] Persistenz: roamingSettings + localStorage (Key emailassistant.theme) speichern + laden');
{
  // 7a) Speichern: reale Radio-Wahl schreibt in BEIDE Speicher.
  const h = makeDom({ officeTheme: DARK_OT, roamingSeed: {} });
  const radioLight = h.document.getElementById('themeChoiceLight');
  radioLight.checked = true;
  radioLight.dispatchEvent(new h.window.Event('change', { bubbles: true }));
  assert(h.dataTheme() === 'light', '7a Wahl "Hell" angewandt (data-theme=light)');
  assert(h.ctrl.lsStore['emailassistant.theme'] === 'light', '7a localStorage[emailassistant.theme] = light');
  assert(h.ctrl.roamingStore['emailassistant.theme'] === 'light', '7a roamingSettings[emailassistant.theme] = light');

  // 7b) Laden aus roamingSettings (Vorrang vor Default) bei frischem Start.
  const h2 = makeDom({ officeTheme: DARK_OT, roamingSeed: { 'emailassistant.theme': 'dark' } });
  assert(h2.dataTheme() === 'dark', '7b frischer Start laedt gespeicherte Wahl aus roamingSettings (dark)');
  assert(h2.theme().getChoice() === 'dark', '7b getChoice() = geladene Wahl (dark)');

  // 7c) Laden aus localStorage (Fallback, wenn kein roamingSettings).
  const h3 = makeDom({ officeTheme: DARK_OT, roamingSeed: null, localStorageSeed: { 'emailassistant.theme': 'light' } });
  assert(h3.dataTheme() === 'light', '7c frischer Start laedt Wahl aus localStorage-Fallback (light)');

  // 7d) Default ist System, wenn nichts gespeichert ist.
  const h4 = makeDom({ officeTheme: DARK_OT });
  assert(h4.theme().getChoice() === 'system', '7d ohne gespeicherte Wahl Default = system');
}

// ========================================================================= //
console.log('');
if (failures > 0) {
  console.log(`RESULT: ${failures} FEHLER`);
  process.exit(1);
}
console.log('RESULT: alle Theme/View-jsdom-Proofs gruen');
