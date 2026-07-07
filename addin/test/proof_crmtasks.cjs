/* eslint-disable no-console */
/**
 * proof_crmtasks.cjs -- headless Nachweis (Node) fuer WS3-3 (addin-developer, CRM-UI).
 *
 * Voraussetzung: vorher `tsc --outDir dist-test` (npm run proof macht das).
 * Prueft OHNE Browser/Outlook/echtes Graph-Token den lokal pruefbaren Teil der DoD:
 *   1) No-Auto-Create-Invariante (crmConfirm.TaskConfirmationGate): kein createFn-Aufruf
 *      ohne Bestaetigung; Bearbeitung/Listenwechsel widerruft; manuelle Listenwahl Pflicht.
 *   2) KI-Badge je Aufgabenvorschlag (erzwungen) + Dropdown ohne Auto-Auswahl + Escaping.
 *   3) /tasks-Request-Shape (Dev ohne Token / scharf mit Bearer; Body {mail:{...}}).
 *   4) Statische Invariante: createTodoTask wird NUR in taskpane.ts und NUR ueber
 *      crmGate.create aufgerufen (einziger Anlage-Pfad hinter dem Bestaetigungs-Gate).
 *
 * Der SCHARFE Live-Call (echter Task im echten To Do nach echtem Outlook-Klick) braucht
 * ein echtes Graph-Token + M365-Konto — bewusst NICHT gemockt (User-Verifikationsschritt).
 *
 * Exit-Code != 0 bei jedem Fehlschlag.
 */
const path = require('path');
const fs = require('fs');

const DIST = path.join(__dirname, '..', 'dist-test');
const SRC = path.join(__dirname, '..', 'src');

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
async function expectThrow(fn, name, mustInclude) {
  try {
    await fn();
    fail(name, 'erwarteter Fehler blieb aus');
  } catch (e) {
    if (mustInclude && !String(e.message).includes(mustInclude)) {
      fail(name, `Fehlertext "${e.message}" enthaelt nicht "${mustInclude}"`);
    } else {
      ok(name);
    }
  }
}

async function main() {
  const { TaskConfirmationGate, taskContentHash } = require(path.join(DIST, 'crmConfirm.js'));
  const crmRender = require(path.join(DIST, 'crmRender.js'));
  const render = require(path.join(DIST, 'render.js'));
  const backend = require(path.join(DIST, 'backendClient.js'));

  // ----------------------------------------------------------------------- //
  console.log('\n[1] No-Auto-Create-Invariante (crmConfirm.TaskConfirmationGate)');

  // 1a Anlage ohne Bestaetigung -> blockiert, createFn NICHT aufgerufen.
  {
    const gate = new TaskConfirmationGate();
    let called = 0;
    const createFn = async () => {
      called++;
      return { task: { id: 'X' }, deduped: false };
    };
    await expectThrow(
      () => gate.create(createFn, 'task-0', 'Angebot nachfassen', '2026-07-03', 'list-1'),
      '1a Anlage ohne Bestaetigung wirft',
      'keine Bestaetigung'
    );
    assert(called === 0, '1a createFn wurde NICHT aufgerufen (kein Auto-Create)');
  }

  // 1b Bestaetigung OHNE Listenwahl -> wirft (keine Auto-Auswahl der Liste).
  {
    const gate = new TaskConfirmationGate();
    await expectThrow(
      () => Promise.resolve(gate.confirm('task-0', 'Anna', 'Titel', undefined, '', '')),
      '1b Bestaetigung ohne Ziel-Liste wirft (manuelle Wahl Pflicht)',
      'Liste'
    );
  }

  // 1c Bestaetigung -> Anlage erlaubt; createFn bekommt exakt die gewaehlte listId.
  {
    const gate = new TaskConfirmationGate();
    let gotListId = null;
    const createFn = async (listId) => {
      gotListId = listId;
      return { task: { id: 'T1' }, deduped: false };
    };
    gate.confirm('task-0', 'Anna', 'Titel', '2026-07-01', 'list-9', 'Arbeit');
    assert(gate.isConfirmed('task-0', 'Titel', '2026-07-01', 'list-9') === true, '1c isConfirmed nach Bestaetigung true');
    const { result, record } = await gate.create(createFn, 'task-0', 'Titel', '2026-07-01', 'list-9');
    assert(gotListId === 'list-9', '1c createFn erhielt die bestaetigte listId');
    assert(result.task.id === 'T1', '1c Anlage-Ergebnis durchgereicht');
    assert(record.approver === 'Anna', '1c Bestaetigungs-Record hat Bestaetigenden');
  }

  // 1d Titel-Bearbeitung nach Bestaetigung -> Anlage blockiert (Hash passt nicht mehr).
  {
    const gate = new TaskConfirmationGate();
    let called = 0;
    const createFn = async () => {
      called++;
      return { task: { id: 'Z' }, deduped: false };
    };
    gate.confirm('task-0', 'Anna', 'Original', '2026-07-01', 'list-1', 'Arbeit');
    await expectThrow(
      () => gate.create(createFn, 'task-0', 'Original GEAENDERT', '2026-07-01', 'list-1'),
      '1d Anlage nach Titel-Aenderung wirft',
      'geaendert'
    );
    assert(called === 0, '1d createFn nach Aenderung NICHT aufgerufen');
  }

  // 1e Listenwechsel nach Bestaetigung -> Anlage blockiert.
  {
    const gate = new TaskConfirmationGate();
    gate.confirm('task-0', 'Anna', 'Titel', undefined, 'list-1', 'Arbeit');
    await expectThrow(
      () => gate.create(async () => ({ task: {}, deduped: false }), 'task-0', 'Titel', undefined, 'list-2'),
      '1e Anlage nach Listenwechsel wirft',
      'geaendert'
    );
  }

  // 1f revoke -> Bestaetigung weg, Anlage blockiert.
  {
    const gate = new TaskConfirmationGate();
    gate.confirm('task-0', 'Anna', 'Titel', undefined, 'list-1', 'Arbeit');
    gate.revoke('task-0');
    assert(gate.isConfirmed('task-0', 'Titel', undefined, 'list-1') === false, '1f isConfirmed nach revoke false');
    await expectThrow(
      () => gate.create(async () => ({ task: {}, deduped: false }), 'task-0', 'Titel', undefined, 'list-1'),
      '1f Anlage nach revoke wirft',
      'keine Bestaetigung'
    );
  }

  // 1g Protokoll: wer/wann/Ziel-Liste/Hash -- KEIN Mail-/Titel-Klartext.
  {
    const gate = new TaskConfirmationGate();
    const secret = 'GEHEIMER AUFGABENTITEL aus der Mail der nicht ins Log darf';
    gate.confirm('task-7', 'Pruefer', secret, '2026-08-01', 'list-5', 'Projekt');
    const log = gate.getAuditLog();
    assert(log.length === 1, '1g genau ein Protokoll-Eintrag');
    const entry = log[0];
    const serialized = JSON.stringify(entry);
    assert(!serialized.includes(secret), '1g Protokoll enthaelt KEINEN Aufgaben-/Mail-Klartext');
    assert(entry.taskHash === taskContentHash(secret, '2026-08-01', 'list-5'), '1g Protokoll speichert Inhalts-Hash');
    assert(entry.listId === 'list-5' && entry.listName === 'Projekt', '1g Protokoll haelt Ziel-Liste fest (wer/wann/Liste)');
    assert(entry.approver === 'Pruefer' && typeof entry.timestampIso === 'string', '1g Protokoll hat Bestaetigenden + Zeitstempel');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[2] Rendering: KI-Badge je Vorschlag + Dropdown ohne Auto-Auswahl + Escaping');
  {
    const tasks = [
      { titel: 'Angebot senden <b>x</b>', faelligkeit: '2026-07-01', quelle: 'bis Freitag', zuweisung_vorschlag: null },
      { titel: 'Rueckruf "Kunde"', faelligkeit: null, quelle: '<img onerror=alert(1)>', zuweisung_vorschlag: null },
    ];
    const html = crmRender.renderTaskProposals(tasks, true);
    const badgeCount = html.split('class="ki-mark"').length - 1;
    assert(badgeCount === 2 && html.includes(render.KI_BADGE_TEXT), '2a KI-Badge je Aufgabenvorschlag (1 pro Task)', `count=${badgeCount}`);

    // Defense-in-Depth: erzwungen auch wenn ki_generiert=false.
    const htmlNoFlag = crmRender.renderTaskProposals(tasks, false);
    assert(htmlNoFlag.includes(render.KI_BADGE_TEXT), '2b KI-Badge ERZWUNGEN trotz ki_generiert=false');

    assert(!html.includes('<img onerror'), '2c Backend-Inhalt (quelle) wird escaped (XSS-Schutz)');
    assert(html.includes('id="crmTask-0-title"') && html.includes('id="crmTask-0-due"'), '2d Titel/Faelligkeit editierbar (Inputs)');
    assert(html.includes('id="crmTask-0-list"'), '2e Ziel-Listen-Dropdown je Aufgabe vorhanden');

    const empty = crmRender.renderTaskProposals([], true);
    assert(empty.includes('Keine Aufgaben'), '2f leere Liste -> Hinweis, nichts wird angelegt');
  }
  {
    const optsHtml = crmRender.renderListOptions([
      { id: 'l1', displayName: 'Aufgaben' },
      { id: 'l2', displayName: '<script>x</script>' },
    ]);
    assert(/<option value=""[^>]*selected[^>]*disabled/.test(optsHtml), '2g Platzhalter ist vorausgewaehlt (KEINE Liste auto-gewaehlt)');
    assert(!optsHtml.includes('<script>x</script>'), '2h Listen-Namen werden escaped');
    const realSelected = /<option value="l[12]"[^>]*selected/.test(optsHtml);
    assert(!realSelected, '2i keine echte Liste ist vorausgewaehlt (manuelle Wahl erzwungen)');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[3] /tasks-Request-Shape (Dev ohne Token / scharf mit Bearer)');
  const tasksResponse = {
    ki_generiert: true,
    tasks: [{ titel: 'X', faelligkeit: null, zuweisung_vorschlag: null, quelle: 'Q' }],
    status: 'ok',
    hinweis: '',
  };
  {
    let captured = null;
    const fakeFetch = async (url, init) => {
      captured = { url, init };
      return { ok: true, json: async () => tasksResponse };
    };
    const res = await backend.callTasks(
      { mail: { von: 'kunde@example.com', betreff: 'Frage', body: 'Bitte bis Freitag liefern.' } },
      {
        fetchImpl: fakeFetch,
        backendConfigured: () => false,
        baseUrl: 'https://localhost:8000',
        getToken: async () => {
          throw new Error('getToken DARF im Dev-Pfad NICHT aufgerufen werden');
        },
      }
    );
    assert(captured.url === 'https://localhost:8000/tasks', '3a korrekte URL /tasks', captured.url);
    assert(captured.init.method === 'POST', '3a Methode POST');
    const headers = captured.init.headers || {};
    const hasAuth = Object.keys(headers).some((k) => k.toLowerCase() === 'authorization');
    assert(!hasAuth, '3a Dev-Pfad sendet KEINEN Authorization-Header');
    const sentBody = JSON.parse(captured.init.body);
    assert(sentBody.mail && sentBody.mail.betreff === 'Frage' && sentBody.mail.body.includes('Freitag'), '3a Body = {mail:{von,betreff,body}}');
    assert(res.tasks.length === 1 && res.ki_generiert === true, '3a Response geparst (tasks/ki_generiert)');
  }
  {
    let captured = null;
    const fakeFetch = async (url, init) => {
      captured = { url, init };
      return { ok: true, json: async () => tasksResponse };
    };
    await backend.callTasks(
      { mail: { von: 'a', betreff: 'b', body: 'c' } },
      { fetchImpl: fakeFetch, backendConfigured: () => true, getToken: async () => 'TESTTOKEN_TASKS', baseUrl: 'https://backend.example.eu' }
    );
    const headers = captured.init.headers || {};
    assert(headers['Authorization'] === 'Bearer TESTTOKEN_TASKS', '3b scharfer Pfad sendet Bearer-Token');
    assert(!captured.url.includes('TESTTOKEN_TASKS'), '3b Token NICHT in der URL');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[4] Statische Invariante: createTodoTask nur in taskpane.ts ueber crmGate.create');
  {
    const files = fs.readdirSync(SRC).filter((f) => f.endsWith('.ts'));
    const offenders = [];
    for (const f of files) {
      if (f === 'taskpane.ts' || f === 'taskGraph.ts') continue; // taskGraph.ts = Definition
      const content = fs.readFileSync(path.join(SRC, f), 'utf8');
      if (/createTodoTask\s*\(/.test(content)) offenders.push(f);
    }
    assert(offenders.length === 0, '4a createTodoTask wird nur in taskpane.ts aufgerufen', `auch in: ${offenders.join(', ')}`);

    const taskpane = fs.readFileSync(path.join(SRC, 'taskpane.ts'), 'utf8');
    assert(/crmGate\.create\s*\(/.test(taskpane), '4b taskpane.ts leitet Anlage ueber crmGate.create (Bestaetigungs-Gate)');

    // Der createTodoTask-Aufruf muss innerhalb des crmGate.create(...)-Arguments stehen.
    const createIdx = taskpane.indexOf('crmGate.create(');
    const callIdx = taskpane.indexOf('createTodoTask(');
    assert(callIdx > createIdx && createIdx !== -1, '4c createTodoTask-Aufruf liegt im crmGate.create-Callback (hinter dem Gate)');

    // crmConfirm.ts darf keine Office/MSAL/Graph-Direktanbindung haben (browserfrei beweisbar).
    const confirmSrc = fs.readFileSync(path.join(SRC, 'crmConfirm.ts'), 'utf8');
    assert(!/Office\.|msal|graphPost|fetch\(/.test(confirmSrc), '4d crmConfirm.ts ist browser-/Office-frei (reine Gate-Logik)');
  }

  // ----------------------------------------------------------------------- //
  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle WS3-3-Proofs gruen');
}

main().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
