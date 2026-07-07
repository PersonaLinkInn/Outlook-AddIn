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
  'variants', 'draftArea', 'kiBadge', 'draftEditor', 'btnImprove',
  'approvalHint', 'btnApprove', 'auditLog',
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
];

let els = {};

function makeEl(id) {
  const listeners = {};
  return {
    id,
    _text: '',
    _html: '',
    value: '',
    disabled: false,
    style: {},
    dataset: {},
    options: [],
    selectedIndex: 0,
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
  global.document = {
    getElementById: (id) => els[id] || null,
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
    const improve = body && body.options && body.options.mode === 'improve';
    if (improve) {
      return {
        ki_generiert: true, mode: 'improve', ton: 'sachlich', laenge: 'mittel', sprache: 'de',
        kategorie: 'Anfrage', dringlichkeit: 'normal', antwort_noetig: true, zusammenfassung: [],
        varianten: [{ betreff: 'Re: Testbetreff', antwort: IMPROVED }],
        betreff: 'Re: Testbetreff', antwort: IMPROVED,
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
    item.displayReplyForm = (html) => {
      captured.replyHtml = html;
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
}

// --------------------------------------------------------------------------- //
async function main() {
  // ===================================================================== //
  console.log('\n[A] Initialzustand nach Office.onReady (Lesen/Antwort)');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });

  assert(
    /Bitte Entwurf pruefen/.test(getEl('approvalHint').textContent),
    'A1 Initial-Hinweis "Bitte Entwurf pruefen" (nicht freigegeben)'
  );
  assert(getEl('btnApprove')._has('click'), 'A2 btnApprove (Ein-Klick-Freigabe) ist verdrahtet');
  assert(getEl('surfaceInfo').textContent === 'Modus: Lesen (Antwort)', 'A3 Surface = Lesen erkannt');
  assert(
    getEl('requirementWarning').style.display !== 'block',
    'A4 keine Requirement-Warnung wenn Mailbox 1.1 unterstuetzt'
  );

  // A5: Freigabe-Klick mit LEEREM Editor -> abgelehnt, KEIN Office-Schreibpfad ausgeloest.
  await click('btnApprove');
  assert(captured.replyHtml === undefined, 'A5 leerer Entwurf loest displayReplyForm NICHT aus');
  assert(/Leerer Entwurf/i.test(getEl('error').textContent), 'A5 Fehlermeldung "Leerer Entwurf"');
  assert(
    /Bitte Entwurf pruefen/.test(getEl('approvalHint').textContent),
    'A5 weiterhin nicht freigegeben'
  );

  // ===================================================================== //
  console.log('\n[B] btnCreateDraft: Regler -> /draft-Payload, Varianten -> Editor, KI-Badge');
  getEl('optTon').value = 'freundlich';
  getEl('optLaenge').value = 'lang';
  getEl('optSprache').value = 'en';
  getEl('optVarianten').value = '3';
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
  assert(getEl('draftEditor').value === DRAFT_V1, 'B4 erste Variante in den Editor geladen');
  assert(getEl('draftArea').style.display === 'block', 'B5 Entwurfsbereich eingeblendet');
  assert(/KI-generiert/.test(getEl('kiBadge').innerHTML), 'B6 KI-Badge bei /draft sichtbar (EU AI Act)');
  assert(/Dringlichkeit/.test(getEl('catBadge').innerHTML), 'B7 Kategorie-Badge aus /draft befuellt');
  // No-Auto-Send: ein frischer Entwurf ist NICHT automatisch freigegeben/eingefuegt.
  assert(
    /Bitte Entwurf pruefen/.test(getEl('approvalHint').textContent),
    'B8 nach Entwurf weiterhin NICHT freigegeben (kein Auto-Approve)'
  );
  assert(captured.replyHtml === undefined, 'B9 Entwurf-Erzeugung fuegt NICHTS automatisch ein');

  // ===================================================================== //
  console.log('\n[C] Ein-Klick: btnApprove gibt frei UND fuegt via Freigabe-Gate ein');
  await click('btnApprove');
  assert(typeof captured.replyHtml === 'string' && captured.replyHtml.length > 0,
    'C1 Freigabe-Klick ruft displayReplyForm (einziger Schreibpfad)');
  assert(captured.replyHtml.includes('Variante eins'), 'C2 eingefuegter Text = freigegebener Entwurf (als HTML)');
  assert(/Freigegeben und in die Antwort eingefuegt/.test(getEl('approvalHint').textContent),
    'C3 Hinweis "Freigegeben und eingefuegt"');
  assert(/Freigegeben von/.test(getEl('auditLog').innerHTML) && /Test Pruefer/.test(getEl('auditLog').innerHTML),
    'C4 Freigabe protokolliert (wer)');
  assert(/Freigegeben von Test Pruefer/.test(getEl('status').textContent)
      && /selbst senden/.test(getEl('status').textContent),
    'C5 Status nennt Freigebenden + "selbst senden" (kein Auto-Versand)');

  // ===================================================================== //
  console.log('\n[D] Editor-Aenderung nach Freigabe widerruft die Freigabe (ReleaseGate)');
  getEl('draftEditor').value = 'Komplett anderer, nicht freigegebener Text.';
  await fire('draftEditor', 'input');
  assert(
    /Bitte Entwurf pruefen/.test(getEl('approvalHint').textContent),
    'D1 Editor-Aenderung widerruft die Freigabe (Hinweis zurueckgesetzt)'
  );
  // D2: Der geaenderte Text wird erst durch einen NEUEN expliziten Klick freigegeben+eingefuegt.
  captured.replyHtml = undefined;
  await click('btnApprove');
  assert(typeof captured.replyHtml === 'string' && captured.replyHtml.includes('Komplett anderer'),
    'D2 erneuter Klick gibt den GEAENDERTEN Text explizit frei und fuegt ihn ein');

  // ===================================================================== //
  console.log('\n[E] btnImprove: mode=improve + nutzer_text; verbesserter Text wieder ungeprueft');
  getEl('draftEditor').value = 'Mein eigener Rohtext zum Verbessern.';
  await fire('draftEditor', 'input');
  captured.replyHtml = undefined;
  await click('btnImprove');
  assert(new URL(captured.lastUrl).pathname === '/draft', 'E1 Verbessern geht an /draft');
  assert(captured.lastBody.options.mode === 'improve', 'E2 mode = improve');
  assert(captured.lastBody.nutzer_text === 'Mein eigener Rohtext zum Verbessern.', 'E3 nutzer_text = aktueller Editortext');
  assert(getEl('draftEditor').value === IMPROVED, 'E4 verbesserter Text im Editor');
  assert(/KI-generiert/.test(getEl('kiBadge').innerHTML), 'E5 KI-Badge auch bei Verbessern');
  assert(
    /Bitte Entwurf pruefen/.test(getEl('approvalHint').textContent) && captured.replyHtml === undefined,
    'E6 verbesserter Text ist NICHT auto-freigegeben/-eingefuegt'
  );

  // ===================================================================== //
  console.log('\n[F] btnSummary: /summary -> Zusammenfassungs-Panel mit KI-Badge');
  getEl('optSprache').value = 'de';
  await click('btnSummary');
  assert(new URL(captured.lastUrl).pathname === '/summary', 'F1 Aufruf geht an /summary');
  assert(captured.lastBody.sprache === 'de', 'F2 Sprache aus Regler an /summary');
  assert(getEl('summaryPanel').style.display === 'block', 'F3 Zusammenfassungs-Panel eingeblendet');
  assert(getEl('summaryPanel').innerHTML.includes(SUMMARY_TEXT), 'F4 Zusammenfassungstext gerendert');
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
  console.log('\n[J] Requirement-Warnung bei fehlender Mailbox-1.1-Unterstuetzung');
  await loadTaskpane({ surface: 'reply', isSetSupported: false });
  assert(getEl('requirementWarning').style.display === 'block', 'J1 Warnung eingeblendet wenn 1.1 nicht unterstuetzt');

  // ===================================================================== //
  console.log('\n[K] Verfassen-Surface: Insert via body.setAsync statt displayReplyForm');
  await loadTaskpane({ surface: 'compose', isSetSupported: true });
  assert(getEl('surfaceInfo').textContent === 'Modus: Verfassen', 'K1 Surface = Verfassen erkannt');
  await click('btnCreateDraft');
  await click('btnApprove');
  assert(captured.replyHtml === undefined, 'K2 Verfassen nutzt NICHT displayReplyForm');
  assert(typeof captured.setAsyncHtml === 'string' && captured.setAsyncHtml.includes('Variante eins'),
    'K3 Verfassen schreibt via body.setAsync (hinter Freigabe-Gate)');

  // ===================================================================== //
  console.log('\n[M] Schreibstil-Profil: Einstellung -> /draft-Payload (reply + improve)');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });
  assert(/Kein Stilprofil/.test(getEl('styleStatus').textContent),
    'M1 initial: kein Profil -> Standard-Stil-Hinweis');
  getEl('setStyleProfile').value = 'Du-Form, Abschluss: Beste Gruesse';
  await click('btnApplyStyle');
  assert(/aktiv/i.test(getEl('styleStatus').textContent), 'M2 Status zeigt aktives Profil');
  await click('btnCreateDraft');
  assert(captured.lastBody.stil_profil === 'Du-Form, Abschluss: Beste Gruesse',
    'M3 stil_profil im /draft-Payload (reply)');
  await click('btnImprove');
  assert(captured.lastBody.options.mode === 'improve'
      && captured.lastBody.stil_profil === 'Du-Form, Abschluss: Beste Gruesse',
    'M4 stil_profil auch im improve-Payload');
  await click('btnResetStyle');
  assert(/Kein Stilprofil/.test(getEl('styleStatus').textContent), 'M5 Status nach Zuruecksetzen');
  await click('btnCreateDraft');
  assert(!('stil_profil' in captured.lastBody),
    'M6 nach Zuruecksetzen KEIN stil_profil-Feld im Payload');

  // ===================================================================== //
  console.log('\n[N] Signatur: wird an den Entwurf angehaengt + signatur_vorhanden an /draft');
  await loadTaskpane({ surface: 'reply', isSetSupported: true });
  assert(/Keine Signatur/.test(getEl('signatureStatus').textContent),
    'N1 initial: keine Signatur -> Hinweis');
  // Signatur setzen (Store schreibt in localStorage/Office -> im Shim gefangen;
  // die Modul-Variable wird durch den Klick-Handler dennoch gesetzt).
  getEl('setSignature').value = 'Mit freundlichen Gruessen\nMax Mustermann';
  await click('btnApplySignature');
  assert(/Signatur aktiv/.test(getEl('signatureStatus').textContent), 'N2 Status zeigt aktive Signatur');
  await click('btnCreateDraft');
  assert(captured.lastBody.signatur_vorhanden === true, 'N3 signatur_vorhanden im /draft-Payload');
  assert(/Max Mustermann/.test(getEl('draftEditor').value)
      && /Mit freundlichen Gruessen/.test(getEl('draftEditor').value),
    'N4 Signatur an den generierten Entwurf angehaengt');
  assert(getEl('draftEditor').value.trimEnd().endsWith('Max Mustermann'),
    'N5 Entwurf endet mit der Signatur');
  // Zuruecksetzen -> kein Flag mehr, keine Signatur im Editor.
  await click('btnResetSignature');
  await click('btnCreateDraft');
  assert(!('signatur_vorhanden' in captured.lastBody) || captured.lastBody.signatur_vorhanden === undefined,
    'N6 nach Reset kein signatur_vorhanden-Flag');
  assert(!/Mustermann/.test(getEl('draftEditor').value), 'N7 nach Reset keine Signatur im Entwurf');

  // ===================================================================== //
  console.log('\n[L] Statische Verdrahtungs-Invarianten (Audit: kein Control ohne Handler)');
  const html = fs.readFileSync(path.join(SRC, 'taskpane.html'), 'utf8');
  const ts = fs.readFileSync(path.join(SRC, 'taskpane.ts'), 'utf8');

  // L1: jeder taskpane.ts-verdrahtete Button existiert im HTML und wird via wireButton verdrahtet.
  const tsWired = ['btnCreateDraft', 'btnImprove', 'btnSummary', 'btnCategorize', 'btnApprove', 'btnExtractTasks', 'btnGraphTest'];
  for (const id of tsWired) {
    assert(html.includes(`id="${id}"`), `L1 ${id} existiert im HTML`);
    assert(new RegExp(`wireButton\\('${id}'`).test(ts), `L1 ${id} via wireButton verdrahtet`);
  }
  // L1b: JEDER per $('...')-Literal referenzierte Hook aus taskpane.ts existiert im HTML
  // (ersetzt die Hook-Abdeckung der obsoleten proof_theme_views_jsdom.cjs; dynamische
  // taskFieldId-Hooks sind in crmRender-Proofs abgedeckt).
  const hookIds = [...new Set([...ts.matchAll(/\$\('([^']+)'\)/g)].map((m) => m[1]))];
  assert(hookIds.length >= 18, `L1b taskpane.ts referenziert >=18 statische Hooks (ist ${hookIds.length})`);
  for (const id of hookIds) {
    assert(html.includes(`id="${id}"`), `L1b Hook #${id} existiert im HTML`);
  }
  // L2: Branding-/Settings-Buttons sind im Inline-Skript verdrahtet (getElementById im HTML).
  for (const id of ['btnSettings', 'btnSettingsClose', 'btnApplyBranding', 'btnResetBranding']) {
    assert(html.includes(`id="${id}"`), `L2 ${id} existiert im HTML`);
    assert(new RegExp(`getElementById\\('${id}'\\)`).test(html), `L2 ${id} im Branding-Inline-Skript referenziert`);
  }
  // L3: Auto-Open-Observer beobachtet die fuenf Ausgabe-Container.
  for (const id of ['variants', 'crmProposals', 'summaryPanel', 'draftArea', 'crmArea']) {
    assert(new RegExp(`'${id}'`).test(html), `L3 Auto-Open-Observer kennt Container ${id}`);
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
