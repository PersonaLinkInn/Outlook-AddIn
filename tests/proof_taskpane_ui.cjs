/* eslint-disable no-console */
/**
 * proof_taskpane_ui.cjs -- headless KLICK-Simulation der Task-Pane-Orchestrierung.
 *
 * NEU (qa-verifier, UI-Redesign-Audit): die bestehenden addin/test/proof_*.cjs decken die
 * REINEN Logik-Module ab (fourEyes, crmConfirm, render, crmRender, backendClient, taskGraph).
 * Hier wird die bisher headless UNGEDECKTE Orchestrierung in `taskpane.ts` real geprueft:
 * die echten, verdrahteten Klick-Handler werden ausgeloest und ihre Wirkung (Backend-Payload,
 * DOM-Wirkung, Gate-/disabled-States, Office-Schreibpfad) gegen die Invarianten geprueft.
 *
 * AKTUALISIERT (Gesamtreview 2026-07-07): an die EIN-KLICK-Freigabe angepasst (btnApprove
 * gibt frei UND fuegt ein; es gibt keinen separaten btnInsert mehr) sowie an das Single-App-
 * Redesign vom 2026-07-02 (Settings-Overlay statt 4 Views; proof_theme_views_jsdom.cjs ist
 * damit obsolet -> tests/_obsolete/). Die No-Auto-Send-Invariante bleibt unveraendert in
 * fourEyes.ReleaseGate technisch erzwungen (Modul-Beweis: addin/test/proof_addin.cjs [1]).
 *
 * KEINE neuen Abhaengigkeiten (kein jsdom): taskpane.ts laedt statisch `./auth`, das
 * `@azure/msal-browser` zieht -> in Node nicht ladbar. Loesung: `./auth` wird via require.cache
 * gestubbt (kein msal). Die DOM-/Office-/fetch-Umgebung ist ein bewusst minimaler, handgerollter
 * Shim, der GENAU die von taskpane.ts genutzten APIs bereitstellt. Die REALE, kompilierte
 * taskpane.js wird geladen und ihre Office.onReady-Verdrahtung ausgefuehrt -> echte Handler.
 *
 * GRENZE (bewusst, -> manuelle Matrix): Controls, deren Wirkung erst durch von innerHTML
 * geparste Kind-Elemente entsteht (Varianten-Buttons .variant-btn, CRM-pro-Aufgabe-Felder),
 * brauchen einen echten HTML-Parser. Deren Erzeugungs-Markup ist in render.ts/crmRender.ts
 * bereits proof-getestet (data-variant-index, ids, KI-Badge je Vorschlag); die DOM-Verdrahtung
 * darauf ist nur im echten Outlook bzw. mit jsdom voll pruefbar (siehe UI-Control-Testmatrix.md).
 *
 * Voraussetzung: vorher `npx tsc --outDir dist-test` im addin/-Ordner (npm run proof macht das).
 * Lauf:  node tests/proof_taskpane_ui.cjs   (Pfade relativ zu diesem File aufgeloest)
 * Exit-Code != 0 bei jedem Fehlschlag.
 */
const path = require('path');
const fs = require('fs');

const ADDIN = path.join(__dirname, '..', 'addin');
const DIST = path.join(ADDIN, 'dist-test');
const SRC = path.join(ADDIN, 'src');
const TASKPANE_JS = path.join(DIST, 'taskpane.js');
const AUTH_JS = path.join(DIST, 'auth.js');

let failures = 0;
function ok(name) {
  console.log(`  PASS  ${name}`);
}
function fail(name, detail) {
  failures++;
  console.log(`  FAIL  ${name}  -- ${detail}`);
}
function assert(cond, name, detail) {
  if (cond) ok(name);
  else fail(name, detail || 'Bedingung nicht erfuellt');
}

if (!fs.existsSync(TASKPANE_JS) || !fs.existsSync(AUTH_JS)) {
  console.error(
    `FEHLER: ${path.relative(process.cwd(), DIST)} fehlt.\n` +
      `Bitte zuerst bauen:  cd addin  &&  npx tsc --outDir dist-test`
  );
  process.exit(2);
}

// --------------------------------------------------------------------------- //
// 1) ./auth stubben (kein msal-browser laden) -- VOR dem Require von taskpane.js.
// --------------------------------------------------------------------------- //
const authResolved = require.resolve(AUTH_JS);
require.cache[authResolved] = {
  id: authResolved,
  filename: authResolved,
  loaded: true,
  exports: {
    testGraph: async () => 'FAKE_GRAPH_JSON',
    acquireGraphToken: async () => 'FAKE_GRAPH_TOKEN_A',
    acquireMailReadToken: async () => 'FAKE_MAILREAD_TOKEN',
    getBackendToken: async () => 'FAKE_BACKEND_TOKEN_B',
  },
};

// --------------------------------------------------------------------------- //
// 2) Minimaler DOM-Shim (nur was taskpane.ts nutzt).
// --------------------------------------------------------------------------- //
// IDs exakt wie in taskpane.html (statisch). Fehlt eine von taskpane.ts referenzierte
// ID hier, wirft $()-aus-taskpane korrekt -> der Test deckt einen echten "Element fehlt"-Bug auf.
const STATIC_IDS = [
  'status', 'error', 'surfaceInfo', 'requirementWarning',
  'optTon', 'optLaenge', 'optSprache', 'optVarianten',
  'btnCreateDraft', 'btnSummary', 'btnCategorize', 'catBadge', 'summaryPanel',
  // Direkt-Antwortfenster-Flow (2026-07-08): KI-Hinweis + Freigabe-Protokoll.
  'draftHint', 'auditLog',
  'btnExtractTasks', 'crmProposals', 'crmArea', 'crmAudit',
  'btnGraphTest',
  // Branding/Settings (von taskpane.ts NICHT angefasst, aber im DOM vorhanden):
  'btnSettings', 'settingsOverlay', 'btnSettingsClose', 'setCompanyName', 'setCompanyLogoUrl',
  'setCompanyLogoFile', 'btnApplyBranding', 'btnResetBranding',
  'brandCompany', 'brandLogoImg',
  // Schreibstil-Profil (2026-07-07, von taskpane.ts verdrahtet):
  'setStyleProfile', 'btnApplyStyle', 'btnResetStyle', 'styleStatus',
  // Schreibstil aus gesendeten Mails (T15):
  'btnGenerateStyle',
  // Signatur (2026-07-07): Entwurf uebernimmt immer die bisherige Signatur.
  'setSignature', 'btnApplySignature', 'btnResetSignature', 'signatureStatus',
  // Design "Signature" (2026-09-05, DESIGN-UMBAU.md): Pane-Wurzel (Tokens/Theme/
  // is-working), Arbeits-Zustand, Toast, Zaehler und die Einstellungs-Leiste.
  'pane', 'workingTitle', 'workingSub', 'toast', 'auditCount', 'taskCount',
  'settingsChanges', 'btnSettingsSave', 'btnSettingsDiscard', 'btnSettingsReset',
  'setBrandbarOn',
  // Erster Start (§4.7) — Zustand wird aus den bestehenden Stores abgeleitet.
  'firstRun', 'btnFirstRunSetup', 'btnFirstRunSkip',
];

let els = {};

function makeEl(id) {
  const listeners = {};
  // classList/Attribute/hidden: gebraucht seit dem Design-Umbau (Theme am .pane,
  // is-working, Settings-Overlay). Bewusst minimal -- nur was taskpane.ts nutzt.
  const classes = new Set();
  const attrs = {};
  return {
    id,
    _text: '',
    _html: '',
    value: '',
    checked: false,
    disabled: false,
    hidden: false,
    files: null,
    style: {},
    dataset: {},
    options: [],
    selectedIndex: 0,
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
      toggle: (c, on) => (on === undefined ? (classes.has(c) ? classes.delete(c) : classes.add(c)) : (on ? classes.add(c) : classes.delete(c))),
    },
    _classes: classes,
    setAttribute(k, v) {
      attrs[k] = String(v);
    },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null;
    },
    removeAttribute(k) {
      delete attrs[k];
    },
    focus() {},
    get textContent() {
      return this._text;
    },
    set textContent(v) {
      this._text = v == null ? '' : String(v);
    },
    get innerHTML() {
      return this._html;
    },
    set innerHTML(v) {
      this._html = v == null ? '' : String(v);
    },
    addEventListener(type, fn) {
      (listeners[type] = listeners[type] || []).push(fn);
    },
    // Kinder aus innerHTML werden bewusst NICHT geparst -> leere Liste (siehe GRENZE oben).
    querySelectorAll() {
      return [];
    },
    closest() {
      return null;
    },
    async _dispatch(type) {
      for (const fn of listeners[type] || []) {
        await fn({ type, preventDefault() {}, stopPropagation() {} });
      }
    },
    _has(type) {
      return !!(listeners[type] && listeners[type].length);
    },
  };
}

function buildDom() {
  els = {};
  for (const id of STATIC_IDS) els[id] = makeEl(id);
  const docListeners = {};
  global.document = {
    getElementById: (id) => els[id] || null,
    // Tabs werden ueber .tabs .tab gesucht; der Shim parst kein Markup ->
    // leere Liste. Die Tab-Verdrahtung ist damit no-op (GRENZE wie oben).
    querySelectorAll: () => [],
    addEventListener: (type, fn) => {
      (docListeners[type] = docListeners[type] || []).push(fn);
    },
    _dispatch: async (type, ev) => {
      for (const fn of docListeners[type] || []) await fn(ev || { type });
    },
  };
  // Sinnvolle Default-Reglerwerte (wie die `selected`-Options in taskpane.html).
  els.optTon.value = 'sachlich';
  els.optLaenge.value = 'mittel';
  els.optSprache.value = 'de';
  els.optVarianten.value = '1';
}

function getEl(id) {
  const el = els[id];
  if (!el) throw new Error(`Test-Shim: Element #${id} nicht vorbereitet`);
  return el;
}
async function click(id) {
  await getEl(id)._dispatch('click');
}
async function fire(id, type) {
  await getEl(id)._dispatch(type);
}

// --------------------------------------------------------------------------- //
// 3) Office-Shim + fetch-Mock.
// --------------------------------------------------------------------------- //
const captured = {};

const DRAFT_V1 = 'Antwort Variante eins — sachlich.';
const DRAFT_V2 = 'Antwort Variante zwei — freundlicher.';
const IMPROVED = 'VERBESSERTER ENTWURFSTEXT.';
const SUMMARY_TEXT = 'Kunde fragt nach Liefertermin.';

function responder(pathname, body) {
  if (pathname.endsWith('/draft')) {
    if (captured._emptyDraft) {
      // Leer-Entwurf-Fall (No-Auto-Send: nichts oeffnen).
      return {
        ki_generiert: true, mode: 'reply', ton: 'sachlich', laenge: 'mittel', sprache: 'de',
        kategorie: 'Anfrage', dringlichkeit: 'normal', antwort_noetig: true, zusammenfassung: [],
        varianten: [{ betreff: 'Re: Testbetreff', antwort: '' }],
        betreff: 'Re: Testbetreff', antwort: '',
      };
    }
    return {
      ki_generiert: true, mode: 'reply', ton: 'sachlich', laenge: 'mittel', sprache: 'de',
      kategorie: 'Anfrage', dringlichkeit: 'hoch', antwort_noetig: true, zusammenfassung: [],
      varianten: [
        { betreff: 'Re: Testbetreff', antwort: DRAFT_V1 },
        { betreff: 'Re: Testbetreff', antwort: DRAFT_V2 },
      ],
      betreff: 'Re: Testbetreff', antwort: DRAFT_V1,
    };
  }
  if (pathname.endsWith('/summary')) {
    return {
      ki_generiert: true, sprache: 'de', zusammenfassung: SUMMARY_TEXT,
      kernpunkte: ['Liefertermin offen', 'Rueckmeldung erbeten'], antwortoptionen: [],
    };
  }
  if (pathname.endsWith('/categorize')) {
    return {
      ki_generiert: true, kategorie: 'Beschwerde', dringlichkeit: 'hoch',
      antwort_noetig: true, labels: ['eskalation'],
    };
  }
  if (pathname.endsWith('/tasks')) {
    // Bewusst LEER: deckt den No-Auto-Create-"nichts erkannt"-Pfad ohne innerHTML-Kinder ab.
    return { ki_generiert: true, tasks: [], status: 'ok', hinweis: '' };
  }
  return {};
}

function installFetch() {
  global.fetch = async (url, init) => {
    const u = new URL(url);
    const body = init && init.body ? JSON.parse(init.body) : {};
    captured.lastUrl = url;
    captured.lastInit = init;
    captured.lastBody = body;
    const json = responder(u.pathname, body);
    return { ok: true, status: 200, json: async () => json };
  };
}

let pendingOnReady = null;
function buildOffice({ surface = 'reply', isSetSupported = true } = {}) {
  captured.replyHtml = undefined;
  captured.setAsyncHtml = undefined;

  const item = {
    subject: 'Testbetreff',
    from: { emailAddress: 'kunde@example.com', displayName: 'Kunde Mueller' },
    body: {
      getAsync: (_coercion, cb) =>
        cb({ status: 'succeeded', value: 'Sehr geehrte Damen und Herren, wann liefern Sie?' }),
      setAsync: (data, _opts, cb) => {
        captured.setAsyncHtml = data;
        cb({ status: 'succeeded' });
      },
    },
  };
  if (surface === 'reply') {
    // Seit 2026-07-09: ReplyFormData-OBJEKT ({ htmlBody }) statt String-Form.
    const extractHtml = (formData) =>
      formData && typeof formData === 'object' ? formData.htmlBody : formData;
    item.displayReplyForm = (formData) => {
      captured.replyHtml = extractHtml(formData);
      captured.replyViaAsync = false;
    };
    // Async-Variante (Mailbox 1.9, mit Erfolg-/Fehler-Callback) -- bevorzugter Pfad.
    item.displayReplyFormAsync = (formData, cb) => {
      captured.replyHtml = extractHtml(formData);
      captured.replyViaAsync = true;
      cb({ status: 'succeeded' });
    };
  }
  // compose: KEIN displayReplyForm -> detectSurface() => 'compose'

  global.Office = {
    HostType: { Outlook: 'Outlook' },
    CoercionType: { Text: 'text', Html: 'html' },
    AsyncResultStatus: { Succeeded: 'succeeded', Failed: 'failed' },
    onReady: (cb) => {
      pendingOnReady = cb;
    },
    context: {
      mailbox: {
        item,
        userProfile: { displayName: 'Test Pruefer', emailAddress: 'pruefer@example.com' },
      },
      requirements: { isSetSupported: () => isSetSupported },
    },
  };
}

// --------------------------------------------------------------------------- //
// 4) Frischer Lauf von taskpane.ts (frischer Modul-Zustand: neues ReleaseGate etc.).
// --------------------------------------------------------------------------- //
/** Laesst offene Microtasks/Timer (z. B. autoSummarizeOnce) austrudeln. */
async function settle() {
  for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0));
}

async function loadTaskpane(opts = {}) {
  buildDom();
  installFetch();
  buildOffice(opts);
  delete require.cache[require.resolve(TASKPANE_JS)];
  pendingOnReady = null;
  require(TASKPANE_JS); // registriert Office.onReady-Callback
  if (typeof pendingOnReady !== 'function') {
    throw new Error('taskpane.js hat keinen Office.onReady-Callback registriert');
  }
  await pendingOnReady({ host: Office.HostType.Outlook, platform: 'PC' });
  await settle(); // autoSummarizeOnce (fire-and-forget) abwarten
}

// --------------------------------------------------------------------------- //
async function main() {
  // ===================================================================== //
  console.log('\n[A] Initialzustand nach Office.onReady (Lesen/Antwort)');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });

  assert(getEl('btnCreateDraft')._has('click'), 'A1 btnCreateDraft ist verdrahtet');
  assert(getEl('surfaceInfo').textContent === 'Modus: Lesen (Antwort)', 'A2 Surface = Lesen erkannt');
  assert(
    getEl('requirementWarning').style.display !== 'block',
    'A3 keine Requirement-Warnung wenn Mailbox 1.1 unterstuetzt'
  );
  // A4: Auto-Zusammenfassung laeuft einmalig beim Laden (deterministisch, ohne Klick).
  assert(getEl('summaryPanel').innerHTML.includes(SUMMARY_TEXT),
    'A4 Auto-Zusammenfassung wurde beim Laden geladen');

  // ===================================================================== //
  console.log('\n[B] btnCreateDraft: Regler -> /draft-Payload UND direktes Antwortfenster');
  getEl('optTon').value = 'freundlich';
  getEl('optLaenge').value = 'lang';
  getEl('optSprache').value = 'en';
  getEl('optVarianten').value = '3';
  captured.replyHtml = undefined;
  await click('btnCreateDraft');

  const u = new URL(captured.lastUrl);
  assert(u.pathname === '/draft', 'B1 Aufruf geht an /draft', captured.lastUrl);
  const opt = captured.lastBody.options || {};
  assert(opt.ton === 'freundlich', 'B2 optTon -> options.ton', JSON.stringify(opt));
  assert(opt.laenge === 'lang', 'B2 optLaenge -> options.laenge');
  assert(opt.sprache === 'en', 'B2 optSprache -> options.sprache');
  assert(opt.varianten === 3 && typeof opt.varianten === 'number', 'B2 optVarianten -> number 3 (parseInt)');
  assert(opt.mode === 'reply', 'B2 mode = reply bei Neu-Entwurf');
  assert(
    captured.lastBody.mail && captured.lastBody.mail.betreff === 'Testbetreff' &&
      captured.lastBody.mail.von === 'kunde@example.com' &&
      /liefern/i.test(captured.lastBody.mail.body),
    'B3 Mail (von/betreff/body) aus Office.item im Payload'
  );
  // Direkt-Flow: das Antwortfenster oeffnet SOFORT (kein Vorschau-Panel).
  assert(typeof captured.replyHtml === 'string' && captured.replyHtml.includes('Variante eins'),
    'B4 Entwurf oeffnet direkt via displayReplyForm (einziger Schreibpfad)');
  assert(captured.replyViaAsync === true,
    'B4b bevorzugt displayReplyFormAsync (Mailbox 1.9, Fehler-Callback) mit { htmlBody }');
  // KI-Kennzeichnung bleibt sichtbar (Hinweiszeile, keine Vorschau-Badge mehr).
  assert(/KI-generiert/.test(getEl('draftHint').textContent), 'B5 sichtbarer KI-Hinweis (EU AI Act)');
  // Freigabe protokolliert (wer/wann, hash-only).
  assert(/Test Pruefer/.test(getEl('auditLog').innerHTML), 'B6 Oeffnen protokolliert (Vier-Augen-Audit)');
  // No-Auto-Send: displayReplyForm OEFFNET nur, Status nennt "selbst senden".
  assert(/selbst senden/.test(getEl('status').textContent) && /Antwortfenster/.test(getEl('status').textContent),
    'B7 Status: im Antwortfenster pruefen + selbst senden (kein Auto-Versand)');

  // ===================================================================== //
  console.log('\n[C] No-Auto-Send: Leerer Entwurf oeffnet NICHTS');
  // Backend liefert leere Variante -> nichts wird geoeffnet.
  captured.replyHtml = undefined;
  const savedResponder = captured._emptyDraft;
  captured._emptyDraft = true; // responder liefert leere antwort
  await click('btnCreateDraft');
  assert(captured.replyHtml === undefined, 'C1 leerer KI-Entwurf loest displayReplyForm NICHT aus');
  assert(/Leerer KI-Entwurf/i.test(getEl('error').textContent), 'C2 Fehlermeldung "Leerer KI-Entwurf"');
  captured._emptyDraft = savedResponder;

  // ===================================================================== //
  console.log('\n[F] btnSummary: /summary -> kurze, stichpunktartige Zusammenfassung (Stichpunkte zuerst)');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });
  getEl('optSprache').value = 'de';
  await click('btnSummary');
  assert(new URL(captured.lastUrl).pathname === '/summary', 'F1 Aufruf geht an /summary');
  assert(captured.lastBody.sprache === 'de', 'F2 Sprache aus Regler an /summary');
  assert(getEl('summaryPanel').style.display === 'block', 'F3 Zusammenfassungs-Panel eingeblendet');
  assert(getEl('summaryPanel').innerHTML.includes('Liefertermin offen'), 'F4 Kernpunkte (Stichpunkte) gerendert');
  assert(/summary-points/.test(getEl('summaryPanel').innerHTML), 'F4b Stichpunkte-Liste (summary-points) zuerst');
  assert(/KI-generiert/.test(getEl('summaryPanel').innerHTML), 'F5 KI-Badge bei Zusammenfassung (EU AI Act)');

  // ===================================================================== //
  console.log('\n[G] btnCategorize: /categorize -> Kategorie-Badge');
  await click('btnCategorize');
  assert(new URL(captured.lastUrl).pathname === '/categorize', 'G1 Aufruf geht an /categorize');
  assert(/Beschwerde/.test(getEl('catBadge').innerHTML), 'G2 Kategorie aus /categorize im Badge');
  assert(/urgent/.test(getEl('catBadge').innerHTML), 'G3 Dringlichkeit "hoch" -> urgent-Markierung');

  // ===================================================================== //
  console.log('\n[H] btnExtractTasks: /tasks leer -> "nichts angelegt" (No-Auto-Create)');
  await click('btnExtractTasks');
  assert(new URL(captured.lastUrl).pathname === '/tasks', 'H1 Aufruf geht an /tasks');
  assert(captured.lastBody.mail && captured.lastBody.mail.betreff === 'Testbetreff', 'H2 Body = {mail:{...}}');
  assert(getEl('crmProposals').innerHTML.includes('Keine Aufgaben'), 'H3 leere Liste -> Hinweis, nichts wird angelegt');
  assert(/Keine Aufgaben erkannt/.test(getEl('status').textContent), 'H4 Status: keine Aufgaben erkannt');

  // ===================================================================== //
  console.log('\n[I] btnGraphTest: Diagnose-Pfad (gestubbtes testGraph)');
  await click('btnGraphTest');
  assert(getEl('status').textContent === 'FAKE_GRAPH_JSON', 'I1 Graph-Test-Ergebnis in Statuszeile');

  // ===================================================================== //
  console.log('\n[J] Requirement-Warnung + Sync-Fallback bei fehlender Mailbox-1.9-Unterstuetzung');
  await loadTaskpane({ surface: 'reply', isSetSupported: false });
  assert(getEl('requirementWarning').style.display === 'block', 'J1 Warnung eingeblendet wenn 1.1 nicht unterstuetzt');
  // Floor-Fallback: ohne Mailbox 1.9 nutzt der Direkt-Flow das synchrone
  // displayReplyForm({ htmlBody }) -- Entwurf oeffnet trotzdem.
  captured.replyHtml = undefined;
  await click('btnCreateDraft');
  assert(typeof captured.replyHtml === 'string' && captured.replyHtml.includes('Variante eins'),
    'J2 Sync-Fallback displayReplyForm({htmlBody}) unter Mailbox <1.9');
  assert(captured.replyViaAsync === false, 'J3 unter 1.9 wird NICHT die Async-Variante genutzt');

  // ===================================================================== //
  console.log('\n[K] Verfassen-Surface: Direkt-Flow schreibt via body.setAsync statt displayReplyForm');
  await loadTaskpane({ surface: 'compose', isSetSupported: true });
  assert(getEl('surfaceInfo').textContent === 'Modus: Verfassen', 'K1 Surface = Verfassen erkannt');
  captured.setAsyncHtml = undefined;
  await click('btnCreateDraft');
  assert(captured.replyHtml === undefined, 'K2 Verfassen nutzt NICHT displayReplyForm');
  assert(typeof captured.setAsyncHtml === 'string' && captured.setAsyncHtml.includes('Variante eins'),
    'K3 Verfassen schreibt via body.setAsync (hinter Freigabe-Gate)');

  // ===================================================================== //
  console.log('\n[M] Schreibstil-Profil: Einstellung -> /draft-Payload');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });
  assert(/Kein Stilprofil/.test(getEl('styleStatus').textContent),
    'M1 initial: kein Profil -> Standard-Stil-Hinweis');
  getEl('setStyleProfile').value = 'Du-Form, Abschluss: Beste Gruesse';
  await click('btnApplyStyle');
  assert(/aktiv/i.test(getEl('styleStatus').textContent), 'M2 Status zeigt aktives Profil');
  await click('btnCreateDraft');
  assert(captured.lastBody.stil_profil === 'Du-Form, Abschluss: Beste Gruesse',
    'M3 stil_profil im /draft-Payload');
  await click('btnResetStyle');
  assert(/Kein Stilprofil/.test(getEl('styleStatus').textContent), 'M4 Status nach Zuruecksetzen');
  await click('btnCreateDraft');
  assert(!('stil_profil' in captured.lastBody),
    'M5 nach Zuruecksetzen KEIN stil_profil-Feld im Payload');

  // ===================================================================== //
  console.log('\n[N] Signatur: an den Entwurf angehaengt + signatur_vorhanden + im geoeffneten Antwortfenster');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });
  assert(/Keine Signatur/.test(getEl('signatureStatus').textContent),
    'N1 initial: keine Signatur -> Hinweis');
  getEl('setSignature').value = 'Mit freundlichen Gruessen\nMax Mustermann';
  await click('btnApplySignature');
  assert(/Signatur aktiv/.test(getEl('signatureStatus').textContent), 'N2 Status zeigt aktive Signatur');
  captured.replyHtml = undefined;
  await click('btnCreateDraft');
  assert(captured.lastBody.signatur_vorhanden === true, 'N3 signatur_vorhanden im /draft-Payload');
  // Signatur landet im DIREKT geoeffneten Antwortfenster (kein Editor mehr).
  assert(/Max Mustermann/.test(captured.replyHtml) && /Mit freundlichen Gruessen/.test(captured.replyHtml),
    'N4 Signatur im geoeffneten Antwortfenster enthalten');
  // Seit 2026-07-09 ist der Body in <div>...</div> gewrappt (New-Outlook-Fix).
  assert(/Max Mustermann<\/div>\s*$/.test(captured.replyHtml.trimEnd()),
    'N5 Antwort endet mit der Signatur (im div-Wrapper)');
  await click('btnResetSignature');
  captured.replyHtml = undefined;
  await click('btnCreateDraft');
  assert(!('signatur_vorhanden' in captured.lastBody) || captured.lastBody.signatur_vorhanden === undefined,
    'N6 nach Reset kein signatur_vorhanden-Flag');
  assert(!/Mustermann/.test(captured.replyHtml || ''), 'N7 nach Reset keine Signatur im Antwortfenster');

  // ===================================================================== //
  console.log('\n[L] Statische Verdrahtungs-Invarianten (Audit: kein Control ohne Handler)');
  const html = fs.readFileSync(path.join(SRC, 'taskpane.html'), 'utf8');
  const ts = fs.readFileSync(path.join(SRC, 'taskpane.ts'), 'utf8');

  // L1: jeder taskpane.ts-verdrahtete Button existiert im HTML und wird via wireButton verdrahtet.
  const tsWired = ['btnCreateDraft', 'btnSummary', 'btnCategorize', 'btnExtractTasks', 'btnGraphTest'];
  for (const id of tsWired) {
    assert(html.includes(`id="${id}"`), `L1 ${id} existiert im HTML`);
    assert(new RegExp(`wireButton\\('${id}'`).test(ts), `L1 ${id} via wireButton verdrahtet`);
  }
  // L1b: JEDER per $('...')-Literal referenzierte Hook aus taskpane.ts existiert im HTML.
  const hookIds = [...new Set([...ts.matchAll(/\$\('([^']+)'\)/g)].map((m) => m[1]))];
  assert(hookIds.length >= 15, `L1b taskpane.ts referenziert >=15 statische Hooks (ist ${hookIds.length})`);
  for (const id of hookIds) {
    assert(html.includes(`id="${id}"`), `L1b Hook #${id} existiert im HTML`);
  }
  // L1c: Der EINZIGE Office-Schreibpfad (displayReplyForm/setAsync) laeuft NUR ueber
  // gate.insert -- onCreateDraft ruft ihn NICHT direkt auf (Vier-Augen-Auflage #1).
  assert(/gate\.insert\(insertIntoOutlook/.test(ts), 'L1c Schreibpfad laeuft ueber gate.insert');
  assert((ts.match(/insertIntoOutlook/g) || []).length <= 3,
    'L1c insertIntoOutlook nur an der Gate-Stelle referenziert (Definition + gate.insert)');
  // L2: Branding-/Settings-Buttons sind verdrahtet.
  // NACHGEZOGEN 2026-09-05 (Design-Umbau): Die Verdrahtung lag frueher in einem
  // Inline-<script> der taskpane.html. Das war im PROD-Build wirkungslos, weil die
  // CSP dort script-src 'self' OHNE 'unsafe-inline' setzt -- der Block wurde nie
  // ausgefuehrt (Zahnrad ohne Funktion, Branding nie angewendet). Die Logik liegt
  // jetzt gebuendelt in taskpane.ts; geprueft wird weiterhin, DASS jeder Hook
  // existiert und verdrahtet ist -- nur eben an der richtigen Stelle.
  assert(!/<script>[\s\S]*getElementById[\s\S]*<\/script>/.test(html),
    'L2 keine Anwendungslogik als Inline-<script> (CSP blockt sie im Prod-Build)');
  for (const id of ['btnSettings', 'btnSettingsClose', 'btnApplyBranding', 'btnResetBranding']) {
    assert(html.includes(`id="${id}"`), `L2 ${id} existiert im HTML`);
    assert(new RegExp(`['\`]${id}['\`]`).test(ts), `L2 ${id} in taskpane.ts verdrahtet`);
  }
  // L3: Die Ausgabe-Container existieren und werden von taskpane.ts befuellt.
  // Der fruehere "Auto-Open-Observer" (Inline-Skript, klappte <details class="panel">
  // auf) ist mit dem Design-Umbau ENTFALLEN: die Uebersicht hat keine zugeklappten
  // Panels mehr -- Zusammenfassung und Aufgaben stehen direkt im Fluss (§4.1).
  for (const id of ['crmProposals', 'summaryPanel', 'crmArea']) {
    assert(html.includes(`id="${id}"`), `L3 Ausgabe-Container ${id} existiert im HTML`);
  }
  // L4: alle vier Regler-Selects existieren.
  for (const id of ['optTon', 'optLaenge', 'optSprache', 'optVarianten']) {
    assert(html.includes(`id="${id}"`), `L4 Regler ${id} im HTML`);
    assert(new RegExp(`'${id}'`).test(ts), `L4 Regler ${id} in taskpane.ts gelesen`);
  }
  // L5: Office-Schreibpfade tauchen NUR in taskpane.ts auf (Defense-in-Depth, redundanter Gegencheck).
  const others = fs.readdirSync(SRC).filter((f) => f.endsWith('.ts') && f !== 'taskpane.ts');
  const offenders = others.filter((f) => {
    const c = fs.readFileSync(path.join(SRC, f), 'utf8');
    return /displayReplyForm\s*\(/.test(c) || /\.setAsync\s*\(/.test(c);
  });
  assert(offenders.length === 0, 'L5 displayReplyForm/setAsync nur in taskpane.ts', `auch in: ${offenders.join(', ')}`);

  // ===================================================================== //
  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Task-Pane-UI-Proofs gruen');
}

main().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
