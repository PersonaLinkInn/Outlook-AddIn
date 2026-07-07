/* eslint-disable no-console */
/**
 * proof_theme_views.cjs -- headless Nachweis (Node) fuer WT-1 (Views + Theme-System).
 *
 * [OBSOLET seit 2026-07-02] Aus dem `proof`-npm-Skript entfernt. Die Task-Pane-UI
 * (src/taskpane.html) wurde auf native <details>-Panels + Settings-Overlay +
 * CSS-`prefers-color-scheme` umgestellt (Handoff-UI). Das hier gepruefte 4-Views-/
 * JS-Theme-Design (`__EA_THEME__`, data-view, panelSettings) existiert nicht mehr;
 * `taskpane.ts` haengt nicht davon ab. Datei bewusst behalten (Referenz/Historie).
 *
 * Prueft OHNE Browser/Outlook, rein gegen src/taskpane.html:
 *   1) Alle ~27 taskpane.ts-getElementById-Hooks + Branding-Hooks sind im DOM (Markup).
 *   2) View-Struktur: 4 Views, CSS show/hide (.view / .view.is-active), Views werden
 *      NIE aus dem DOM entfernt (kein removeChild/innerHTML im View-Skript).
 *   3) DEV-isDev-EJS-Guard erhalten (Override im Prod-Build gestrippt).
 *   4) Theme-Mechanik (vm + DOM-Shim):
 *        - data-theme-Switch: applyChoice('dark'/'light'/'system') setzt data-theme.
 *        - System-Pfad: Office.context.officeTheme -> CSS-Custom-Properties auf :root.
 *        - Fallback: officeTheme undefined -> KEINE Inline-Vars (prefers-color-scheme greift).
 *        - Wechsel weg von System raeumt die Inline-Vars wieder ab.
 *
 * Exit-Code != 0 bei jedem Fehlschlag.
 */
const path = require('path');
const fs = require('fs');
const vm = require('vm');

const ADDIN = path.join(__dirname, '..');
const HTML_PATH = path.join(ADDIN, 'src', 'taskpane.html');
const html = fs.readFileSync(HTML_PATH, 'utf8');

let failures = 0;
function ok(name) { console.log(`  PASS  ${name}`); }
function fail(name, detail) { failures++; console.log(`  FAIL  ${name}  -- ${detail || ''}`); }
function assert(cond, name, detail) { if (cond) ok(name); else fail(name, detail || 'Bedingung nicht erfuellt'); }

// ------------------------------------------------------------------------- //
console.log('\n[1] Alle taskpane.ts-Hooks (27) + Branding-Hooks im DOM (Markup)');

// Die maßgebliche Hook-Liste (getElementById in taskpane.ts):
const HOOKS_27 = [
  'status', 'error',
  'optTon', 'optLaenge', 'optSprache', 'optVarianten',
  'btnCreateDraft', 'btnSummary', 'btnCategorize', 'btnImprove',
  'btnApprove', 'btnInsert', 'btnExtractTasks', 'btnGraphTest',
  'draftArea', 'kiBadge', 'draftEditor', 'approvalHint', 'auditLog',
  'catBadge', 'variants', 'summaryPanel',
  'crmProposals', 'crmArea', 'crmAudit',
  'surfaceInfo', 'requirementWarning',
];
assert(HOOKS_27.length === 27, `Hook-Liste hat 27 Eintraege (ist ${HOOKS_27.length})`);
for (const id of HOOKS_27) {
  assert(new RegExp(`id="${id}"`).test(html), `Hook im DOM: #${id}`);
}

// Branding-/Header-Hooks (Inline-Branding-Skript + Skill-Liste):
const BRANDING_HOOKS = [
  'brandCompany', 'brandLogoImg', 'btnSettings', 'panelSettings',
  'setCompanyName', 'setCompanyLogoUrl', 'setCompanyLogoFile',
  'btnApplyBranding', 'btnResetBranding',
];
for (const id of BRANDING_HOOKS) {
  assert(new RegExp(`id="${id}"`).test(html), `Branding-Hook im DOM: #${id}`);
}

// ------------------------------------------------------------------------- //
console.log('\n[2] View-Struktur (Seiten) + CSS show/hide, Hooks bleiben im DOM');
for (const v of ['assistent', 'einstellungen', 'diagnose', 'ueber']) {
  assert(new RegExp(`data-view="${v}"`).test(html), `View vorhanden: ${v}`);
  assert(new RegExp(`data-view-target="${v}"`).test(html), `Nav-Tab vorhanden: ${v}`);
}
assert(/\.view\s*\{[^}]*display:\s*none/.test(html), '2 .view default display:none (ausgeblendet)');
assert(/\.view\.is-active\s*\{[^}]*display:\s*flex/.test(html), '2 .view.is-active display:flex (eingeblendet)');

// View-Skript blendet NUR per CSS-Klasse, entfernt nichts aus dem DOM.
const viewScript = html.slice(html.indexOf('Inline-Skript 3'));
assert(/classList\.toggle\('is-active'/.test(viewScript), '2 showView toggelt is-active (CSS show/hide)');
assert(!/\.removeChild\(/.test(viewScript) && !/\.remove\(\)/.test(viewScript),
  '2 View-Skript entfernt KEINE Knoten (removeChild/remove)');
assert(!/\.innerHTML\s*=/.test(viewScript), '2 View-Skript setzt KEIN innerHTML (keine Hook-Zerstoerung)');

// Auto-Open-Observer ans View-Modell angepasst (navigiert zur Ergebnis-View).
assert(/showView\(vn\)/.test(viewScript), '2 Auto-Open-Observer navigiert zur Ergebnis-View');
// Optionale Mitnahme: is-approved-Zustand wird gespiegelt (presentational).
assert(/is-approved/.test(viewScript) && /Freigegeben/.test(viewScript),
  '2 is-approved-Zustand wird presentational gespiegelt');

// ------------------------------------------------------------------------- //
console.log('\n[3] DEV-isDev-EJS-Guard erhalten (Override prod-sauber)');
assert(/<%\s*if\s*\(\s*htmlWebpackPlugin\.options\.isDev\s*\)\s*\{\s*%>/.test(html),
  '3 taskpane.html wickelt Override in isDev-EJS-Bedingung');
const idxIf = html.indexOf('isDev');
const idxGlobal = html.indexOf('__EMAILASSISTANT_BACKEND_URL__');
assert(idxIf >= 0 && idxGlobal > idxIf, '3 Override-Global steht innerhalb der isDev-Bedingung');

// ------------------------------------------------------------------------- //
console.log('\n[4] Theme-Mechanik (vm + DOM-Shim)');

// Theme-Inline-Skript zwischen den Markern extrahieren.
const begin = html.indexOf('EA-THEME-SCRIPT-BEGIN');
const end = html.indexOf('EA-THEME-SCRIPT-END');
assert(begin >= 0 && end > begin, '4 Theme-Skript-Marker (BEGIN/END) vorhanden');
const afterBegin = html.indexOf('<script>', begin);
const scriptOpen = afterBegin + '<script>'.length;
const scriptClose = html.indexOf('</script>', scriptOpen);
const themeScript = html.slice(scriptOpen, scriptClose);
assert(themeScript.includes('window.__EA_THEME__'), '4 Theme-Skript exponiert __EA_THEME__');

// --- DOM-/Office-Shim -----------------------------------------------------
function makeSandbox(officeThemeMock) {
  const styleStore = {};
  const documentElement = {
    style: {
      setProperty: (k, v) => { styleStore[k] = String(v); },
      removeProperty: (k) => { delete styleStore[k]; },
      getPropertyValue: (k) => (k in styleStore ? styleStore[k] : ''),
    },
    _attrs: {},
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return k in this._attrs ? this._attrs[k] : null; },
  };
  const radios = {};
  for (const id of ['themeChoiceLight', 'themeChoiceDark', 'themeChoiceSystem']) {
    radios[id] = { checked: false, addEventListener() {} };
  }
  const documentObj = {
    documentElement,
    getElementById: (id) => radios[id] || null,
    querySelectorAll: () => [],
    addEventListener() {},
  };
  const win = {
    matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  };
  const lsStore = {};
  const localStorage = {
    getItem: (k) => (k in lsStore ? lsStore[k] : null),
    setItem: (k, v) => { lsStore[k] = String(v); },
    removeItem: (k) => { delete lsStore[k]; },
  };
  const Office = {
    context: {
      get officeTheme() { return officeThemeMock; },
      roamingSettings: null,
      mailbox: { addHandlerAsync() {} },
    },
    EventType: { OfficeThemeChanged: 'officeThemeChanged' },
    onReady: () => {}, // deterministisch: kein Auto-Lauf im Test
  };
  const sandbox = { window: win, document: documentObj, Office, localStorage, console };
  sandbox.globalThis = sandbox;
  win.document = documentObj;
  vm.createContext(sandbox);
  vm.runInContext(themeScript, sandbox);
  return { api: win.__EA_THEME__, styleStore, documentElement, radios };
}

// 4a) System-Pfad: officeTheme -> CSS-Custom-Properties (pure Mapping).
{
  const mock = {
    bodyBackgroundColor: '#201f1e',
    bodyForegroundColor: '#f3f2f1',
    controlBackgroundColor: '#252423',
    controlForegroundColor: '#3aa0f3',
  };
  const { api, styleStore, documentElement } = makeSandbox(mock);
  assert(typeof api === 'object' && typeof api.mapOfficeThemeToVars === 'function',
    '4a __EA_THEME__.mapOfficeThemeToVars verfuegbar');
  const vars = api.mapOfficeThemeToVars(mock);
  assert(vars['--bg'] === '#201f1e', '4a --bg = bodyBackgroundColor');
  assert(vars['--text'] === '#f3f2f1', '4a --text = bodyForegroundColor');
  assert(vars['--surface'] === '#252423', '4a --surface = controlBackgroundColor');
  assert(vars['--accent'] === '#3aa0f3', '4a --accent = controlForegroundColor');
  assert(vars['color-scheme'] === 'dark', '4a color-scheme aus Hintergrund-Helligkeit (dark)');

  // Beim Start (Default 'system') wurden die Vars bereits live auf :root gesetzt.
  assert(documentElement.getAttribute('data-theme') === 'system', '4a Start im System-Modus -> data-theme="system"');
  assert(styleStore['--bg'] === '#201f1e', '4a System-Pfad setzt --bg auf :root (Inline-Var)');
  assert(styleStore['--text'] === '#f3f2f1', '4a System-Pfad setzt --text auf :root (Inline-Var)');
}

// 4b) data-theme-Switch: Dark/Light setzen data-theme + raeumen System-Vars.
{
  const mock = {
    bodyBackgroundColor: '#201f1e', bodyForegroundColor: '#f3f2f1',
    controlBackgroundColor: '#252423', controlForegroundColor: '#3aa0f3',
  };
  const { api, styleStore, documentElement, radios } = makeSandbox(mock);

  api.applyChoice('dark');
  assert(documentElement.getAttribute('data-theme') === 'dark', '4b applyChoice("dark") setzt data-theme="dark"');
  assert(styleStore['--bg'] === undefined, '4b Dark raeumt System-Inline-Vars (CSS-Token greifen)');
  assert(radios.themeChoiceDark.checked === true, '4b Radio "dark" synchron gesetzt');

  api.applyChoice('light');
  assert(documentElement.getAttribute('data-theme') === 'light', '4b applyChoice("light") setzt data-theme="light"');
  assert(styleStore['--bg'] === undefined, '4b Light raeumt System-Inline-Vars');

  api.applyChoice('system');
  assert(documentElement.getAttribute('data-theme') === 'system', '4b zurueck zu System -> data-theme="system"');
  assert(styleStore['--bg'] === '#201f1e', '4b System setzt Inline-Vars erneut');
}

// 4c) Fallback: officeTheme undefined -> KEINE Inline-Vars (prefers-color-scheme greift).
{
  const { api, styleStore, documentElement } = makeSandbox(undefined);
  api.applyChoice('system');
  assert(documentElement.getAttribute('data-theme') === 'system', '4c System ohne officeTheme -> data-theme="system"');
  assert(styleStore['--bg'] === undefined,
    '4c Fallback: keine Inline-Vars gesetzt (Media-Query prefers-color-scheme uebernimmt)');
  assert(api.mapOfficeThemeToVars(undefined) === null, '4c Mapping liefert null bei fehlendem officeTheme');
}

// 4d) Persistenz-Muster vorhanden (roamingSettings + localStorage, Key emailassistant.theme).
{
  assert(/emailassistant\.theme/.test(themeScript), '4d Theme-Persistenz-Key emailassistant.theme');
  assert(/roamingSettings/.test(themeScript) && /localStorage/.test(themeScript),
    '4d Persistenz via roamingSettings + localStorage-Fallback');
  assert(/OfficeThemeChanged/.test(themeScript) && /addHandlerAsync/.test(themeScript),
    '4d OfficeThemeChanged wird abonniert (live)');
  assert(/prefers-color-scheme/.test(html), '4d prefers-color-scheme bleibt als System-/Fallback-Pfad im CSS');
}

// ------------------------------------------------------------------------- //
console.log('');
if (failures > 0) {
  console.log(`RESULT: ${failures} FEHLER`);
  process.exit(1);
}
console.log('RESULT: alle Theme/View-Proofs gruen');
