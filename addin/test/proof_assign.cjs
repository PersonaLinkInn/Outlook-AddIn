/* eslint-disable no-console */
/**
 * proof_assign.cjs -- headless Nachweis (Node) fuer das Goal "Aufgaben an andere Nutzer
 * zuweisen/weiterleiten (Planner + Vier-Augen, No-Auto-Assign)".
 *
 * Voraussetzung: vorher `tsc --outDir dist-test` (npm run proof macht das).
 * Prueft OHNE Browser/Outlook/echtes Graph-Token den lokal pruefbaren Teil der DoD:
 *   1) No-Auto-Assign-Invariante (assignConfirm.AssignConfirmationGate): keine Zuweisung
 *      ohne Bestaetigung; Bestaetigung ohne MANUELL gewaehlten Empfaenger/Plan wirft;
 *      Bearbeitung von Titel/Plan/Empfaenger widerruft; Protokoll ohne Inhalt (wer/wem/wann).
 *   2) Transport (plannerAssign): POST /planner/tasks mit korrektem assignments-Block
 *      (orderHint + @odata.type), assigneeId Pflicht, Idempotenz, Token nie in URL/Bearer-Header.
 *   3) Mitglieder-Pagination + Empfaenger-/Plan-Dropdown ohne Auto-Auswahl + Escaping.
 *   4) Leichte Variante: buildForwardDescriptor (Mail-Weiterleitung, kein Auto-Send/keine Auswahl).
 *   5) Statische Invarianten: createAssignedPlannerTask nur hinter dem Gate; assignConfirm.ts
 *      browser-/Office-frei; zuweisung_vorschlag der Engine bleibt null.
 *
 * Der SCHARFE Live-Call (echte zugewiesene Planner-Task gegen einen Test-Tenant / synthetische
 * Testnutzer) braucht ein echtes Graph-Token + neue Scopes mit Admin-Consent -- bewusst NICHT
 * gemockt/erfunden (User/Azure-Verifikationsschritt, siehe docs/Aufgaben-Zuweisung-Plan-Status.md).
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

/** Minimaler Response-Stub. */
function res({ ok = true, status = 200, json = {}, headers = {} }) {
  return {
    ok,
    status,
    json: async () => json,
    text: async () => JSON.stringify(json),
    headers: { get: (h) => headers[h] ?? headers[h.toLowerCase()] ?? null },
  };
}

const TOKEN = 'GEHEIM_ASSIGN_TOKEN_DARF_NICHT_IN_URL';

function memStore() {
  const m = new Map();
  return { get: (k) => (m.has(k) ? m.get(k) : null), set: (k, v) => m.set(k, v) };
}

async function main() {
  const { AssignConfirmationGate, assignContentHash } = require(path.join(DIST, 'assignConfirm.js'));
  const planner = require(path.join(DIST, 'plannerAssign.js'));
  const assignRender = require(path.join(DIST, 'assignRender.js'));

  // ----------------------------------------------------------------------- //
  console.log('\n[1] No-Auto-Assign-Invariante (assignConfirm.AssignConfirmationGate)');

  // 1a Zuweisung ohne Bestaetigung -> blockiert, createFn NICHT aufgerufen.
  {
    const gate = new AssignConfirmationGate();
    let called = 0;
    const createFn = async () => {
      called++;
      return { task: { id: 'X' }, deduped: false };
    };
    await expectThrow(
      () => gate.create(createFn, 'task-0', 'Angebot pruefen', 'plan-1', 'user-9'),
      '1a Zuweisung ohne Bestaetigung wirft',
      'keine Bestaetigung'
    );
    assert(called === 0, '1a createFn wurde NICHT aufgerufen (kein Auto-Assign)');
  }

  // 1b Bestaetigung OHNE Empfaenger -> wirft (No-Auto-Assign: keine Personen-Vorauswahl).
  {
    const gate = new AssignConfirmationGate();
    await expectThrow(
      () => Promise.resolve(gate.confirm('task-0', 'Anna', 'Titel', 'plan-1', '', '')),
      '1b Bestaetigung ohne Empfaenger wirft (manuelle Wahl Pflicht)',
      'Empfaenger'
    );
  }

  // 1c Bestaetigung OHNE Ziel-Plan -> wirft (keine Auto-Auswahl des Plans).
  {
    const gate = new AssignConfirmationGate();
    await expectThrow(
      () => Promise.resolve(gate.confirm('task-0', 'Anna', 'Titel', '', 'user-9', 'Bob')),
      '1c Bestaetigung ohne Ziel-Plan wirft',
      'Plan'
    );
  }

  // 1d Bestaetigung -> Zuweisung erlaubt; createFn bekommt exakt planId + assigneeId.
  {
    const gate = new AssignConfirmationGate();
    let got = null;
    const createFn = async (planId, assigneeId) => {
      got = { planId, assigneeId };
      return { task: { id: 'T1' }, deduped: false };
    };
    gate.confirm('task-0', 'Anna', 'Titel', 'plan-9', 'user-5', 'Bob Beispiel');
    assert(
      gate.isConfirmed('task-0', 'Titel', 'plan-9', 'user-5') === true,
      '1d isConfirmed nach Bestaetigung true'
    );
    const { result, record } = await gate.create(createFn, 'task-0', 'Titel', 'plan-9', 'user-5');
    assert(got.planId === 'plan-9' && got.assigneeId === 'user-5', '1d createFn erhielt Plan + Empfaenger');
    assert(result.task.id === 'T1', '1d Zuweisungs-Ergebnis durchgereicht');
    assert(record.approver === 'Anna' && record.assigneeName === 'Bob Beispiel', '1d Record: wer/wem');
  }

  // 1e Empfaengerwechsel nach Bestaetigung -> Zuweisung blockiert (Hash passt nicht mehr).
  {
    const gate = new AssignConfirmationGate();
    let called = 0;
    const createFn = async () => {
      called++;
      return { task: { id: 'Z' }, deduped: false };
    };
    gate.confirm('task-0', 'Anna', 'Titel', 'plan-1', 'user-1', 'Bob');
    await expectThrow(
      () => gate.create(createFn, 'task-0', 'Titel', 'plan-1', 'user-2'),
      '1e Zuweisung nach Empfaengerwechsel wirft',
      'geaendert'
    );
    assert(called === 0, '1e createFn nach Empfaengerwechsel NICHT aufgerufen');
  }

  // 1f Titel-/Plan-Aenderung nach Bestaetigung -> blockiert.
  {
    const gate = new AssignConfirmationGate();
    gate.confirm('task-0', 'Anna', 'Original', 'plan-1', 'user-1', 'Bob');
    await expectThrow(
      () => gate.create(async () => ({}), 'task-0', 'GEAENDERT', 'plan-1', 'user-1'),
      '1f Zuweisung nach Titel-Aenderung wirft',
      'geaendert'
    );
    gate.confirm('task-1', 'Anna', 'Titel', 'plan-1', 'user-1', 'Bob');
    await expectThrow(
      () => gate.create(async () => ({}), 'task-1', 'Titel', 'plan-2', 'user-1'),
      '1f Zuweisung nach Plan-Wechsel wirft',
      'geaendert'
    );
  }

  // 1g revoke -> Bestaetigung weg, Zuweisung blockiert.
  {
    const gate = new AssignConfirmationGate();
    gate.confirm('task-0', 'Anna', 'Titel', 'plan-1', 'user-1', 'Bob');
    gate.revoke('task-0');
    assert(
      gate.isConfirmed('task-0', 'Titel', 'plan-1', 'user-1') === false,
      '1g isConfirmed nach revoke false'
    );
    await expectThrow(
      () => gate.create(async () => ({}), 'task-0', 'Titel', 'plan-1', 'user-1'),
      '1g Zuweisung nach revoke wirft',
      'keine Bestaetigung'
    );
  }

  // 1h Protokoll: wer/wem/wann/Ziel-Plan/Hash -- KEIN Mail-/Titel-Klartext.
  {
    const gate = new AssignConfirmationGate();
    const secret = 'GEHEIMER AUFGABENTITEL aus der Mail der nicht ins Log darf';
    gate.confirm('task-7', 'Pruefer', secret, 'plan-5', 'user-3', 'Carla');
    const log = gate.getAuditLog();
    assert(log.length === 1, '1h genau ein Protokoll-Eintrag');
    const entry = log[0];
    const serialized = JSON.stringify(entry);
    assert(!serialized.includes(secret), '1h Protokoll enthaelt KEINEN Aufgaben-/Mail-Klartext');
    assert(
      entry.assignHash === assignContentHash('plan-5', secret, 'user-3'),
      '1h Protokoll speichert Inhalts-Hash'
    );
    assert(
      entry.planId === 'plan-5' && entry.assigneeId === 'user-3' && entry.assigneeName === 'Carla',
      '1h Protokoll haelt Ziel-Plan + Empfaenger fest (wer/wem)'
    );
    assert(
      entry.approver === 'Pruefer' && typeof entry.timestampIso === 'string',
      '1h Protokoll hat Zuweisenden + Zeitstempel'
    );
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[2] Transport: Planner-Assignment-Shape + Pflichtfelder + Idempotenz');

  // 2a Request-Shape: /planner/tasks mit assignments-Block.
  {
    const calls = [];
    const fetchImpl = async (url, init) => {
      calls.push({ url, init });
      return res({ json: { id: 'plan-task-1', title: 'Angebot pruefen' } });
    };
    const r = await planner.createAssignedPlannerTask(
      TOKEN,
      { planId: 'plan-42', title: '  Angebot pruefen  ', assigneeId: 'user-77', bucketId: 'bucket-1' },
      { store: memStore(), options: { fetchImpl } }
    );
    assert(calls.length === 1, '2a genau ein POST abgesetzt');
    const c = calls[0];
    assert(c.url === 'https://graph.microsoft.com/v1.0/planner/tasks', '2a Endpunkt /planner/tasks', c.url);
    assert(c.init.method === 'POST', '2a Methode POST');
    const body = JSON.parse(c.init.body);
    assert(body.planId === 'plan-42' && body.title === 'Angebot pruefen', '2a planId + getrimmter Titel');
    assert(body.bucketId === 'bucket-1', '2a bucketId durchgereicht');
    assert(body.assignments && body.assignments['user-77'], '2a assignments-Block fuer den Empfaenger');
    const a = body.assignments['user-77'];
    assert(
      a['@odata.type'] === '#microsoft.graph.plannerAssignment' && typeof a.orderHint === 'string',
      '2a Assignment hat @odata.type + orderHint',
      JSON.stringify(a)
    );
    assert(
      Object.keys(body.assignments).length === 1,
      '2a genau EIN Empfaenger (kein Massen-/Auto-Assign)'
    );
    assert(c.init.headers['Authorization'] === `Bearer ${TOKEN}`, '2a Authorization: Bearer im Header');
    assert(!String(c.url).includes(TOKEN), '2a Token NICHT in der URL');
    assert(r.deduped === false && r.task.id === 'plan-task-1', '2a Ergebnis: angelegt, nicht dedupliziert');
  }

  // 2b Pflichtfelder: planId, title, assigneeId -- alle erzwungen (kein Auto-Assign).
  {
    await expectThrow(
      () => planner.createAssignedPlannerTask(TOKEN, { planId: '', title: 'X', assigneeId: 'u' }, { store: memStore() }),
      '2b fehlende planId wirft',
      'planId'
    );
    await expectThrow(
      () => planner.createAssignedPlannerTask(TOKEN, { planId: 'p', title: '  ', assigneeId: 'u' }, { store: memStore() }),
      '2b leerer Titel wirft',
      'title'
    );
    await expectThrow(
      () => planner.createAssignedPlannerTask(TOKEN, { planId: 'p', title: 'X', assigneeId: '' }, { store: memStore() }),
      '2b fehlender Empfaenger wirft (No-Auto-Assign, Transport-Guard)',
      'assigneeId'
    );
  }

  // 2c buildAssignments wirft ohne Empfaenger (Defense-in-Depth).
  {
    await expectThrow(
      () => Promise.resolve(planner.buildAssignments('   ')),
      '2c buildAssignments ohne Empfaenger wirft',
      'assigneeId'
    );
  }

  // 2d Idempotenz: Doppelklick -> 1 POST; Wiederholung -> kein POST; anderer Empfaenger -> neuer POST.
  {
    let calls = 0;
    const fetchImpl = async () => {
      calls++;
      await new Promise((r) => setTimeout(r, 5));
      return res({ json: { id: 'dedupe-1', title: 'X' } });
    };
    const store = memStore();
    const input = { planId: 'P', title: 'Rueckruf', assigneeId: 'user-1' };
    const [a, b] = await Promise.all([
      planner.createAssignedPlannerTask(TOKEN, input, { store, options: { fetchImpl } }),
      planner.createAssignedPlannerTask(TOKEN, input, { store, options: { fetchImpl } }),
    ]);
    assert(calls === 1, '2d Doppelklick → nur EIN POST (In-Flight-Dedupe)', `calls=${calls}`);
    assert(a.task.id === b.task.id, '2d beide Calls erhalten denselben Task');
    const c = await planner.createAssignedPlannerTask(TOKEN, input, { store, options: { fetchImpl } });
    assert(calls === 1 && c.deduped === true, '2d Wiederholung nach Abschluss → KEIN weiterer POST');
    await planner.createAssignedPlannerTask(
      TOKEN,
      { ...input, assigneeId: 'user-2' },
      { store, options: { fetchImpl } }
    );
    assert(calls === 2, '2d anderer Empfaenger → neuer POST (Empfaenger im Idempotenz-Key)', `calls=${calls}`);
  }

  // 2e Fehlerpfad ohne Token-Leak.
  {
    const fetchImpl = async () => res({ ok: false, status: 403, json: { error: { code: 'forbidden' } } });
    let thrown = null;
    try {
      await planner.createAssignedPlannerTask(
        TOKEN,
        { planId: 'P', title: 'Y', assigneeId: 'u' },
        { store: memStore(), options: { fetchImpl } }
      );
    } catch (e) {
      thrown = e;
    }
    assert(thrown && thrown.status === 403, '2e GraphError traegt HTTP-Status');
    assert(thrown && !String(thrown.message).includes(TOKEN), '2e Fehlermeldung enthaelt KEIN Token');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[3] Mitglieder-Pagination + Dropdowns ohne Auto-Auswahl + Escaping');
  {
    const urls = [];
    const fetchImpl = async (url) => {
      urls.push(url);
      if (url.includes('$select') && !url.includes('$skiptoken')) {
        return res({
          json: {
            value: [{ id: 'u1', displayName: 'Alice' }],
            '@odata.nextLink':
              'https://graph.microsoft.com/v1.0/groups/g1/members?$select=id&$skiptoken=ABC',
          },
        });
      }
      return res({ json: { value: [{ id: 'u2', displayName: 'Bob' }] } });
    };
    const members = await planner.listGroupMembers(TOKEN, 'g1', { fetchImpl });
    assert(members.length === 2, '3a beide Mitglieder-Seiten zusammengefuehrt', `n=${members.length}`);
    assert(urls.length === 2 && urls[1].includes('$skiptoken=ABC'), '3b @odata.nextLink gefolgt');
    assert(urls[0].includes('$select='), '3c $select minimiert Personendaten (Datenminimierung)');
    assert(!urls.some((u) => String(u).includes(TOKEN)), '3d Token in keiner (paginierten) URL');
  }
  {
    await expectThrow(
      () => planner.listGroupMembers(TOKEN, '  '),
      '3e listGroupMembers ohne groupId wirft',
      'groupId'
    );
  }
  {
    const membersHtml = assignRender.renderMemberOptions([
      { id: 'u1', displayName: 'Alice' },
      { id: 'u2', displayName: '<script>x</script>' },
    ]);
    assert(
      /<option value=""[^>]*selected[^>]*disabled/.test(membersHtml),
      '3f Empfaenger-Platzhalter vorausgewaehlt (KEINE Person auto-gewaehlt)'
    );
    assert(!membersHtml.includes('<script>x</script>'), '3g Empfaenger-Namen werden escaped');
    assert(!/<option value="u[12]"[^>]*selected/.test(membersHtml), '3h keine echte Person vorausgewaehlt');

    const plansHtml = assignRender.renderPlanOptions([{ id: 'p1', title: 'Vertrieb' }]);
    assert(/<option value=""[^>]*selected[^>]*disabled/.test(plansHtml), '3i Plan-Platzhalter vorausgewaehlt');
    assert(!/<option value="p1"[^>]*selected/.test(plansHtml), '3j kein echter Plan vorausgewaehlt');

    const audit = assignRender.renderAssignAuditEntry('Anna', 'Bob', '2026-07-02T10:00:00Z');
    assert(audit.includes('Anna') && audit.includes('Bob') && audit.includes('zugewiesen'), '3k Protokollzeile wer/wem');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[4] Leichte Variante: Mail-Weiterleitung (kein Auto-Send/keine Auswahl)');
  {
    const fwd = planner.buildForwardDescriptor('kollege@example.com', '  Angebot nachfassen  ', 'bis Freitag');
    assert(fwd.to === 'kollege@example.com', '4a Empfaenger uebernommen');
    assert(fwd.subject.includes('Angebot nachfassen'), '4b Betreff enthaelt (getrimmten) Titel');
    assert(fwd.body.includes('Angebot nachfassen') && fwd.body.includes('bis Freitag'), '4c Body enthaelt Aufgabe + Hinweis');
    await expectThrow(
      () => Promise.resolve(planner.buildForwardDescriptor('', 'Titel')),
      '4d Weiterleitung ohne Empfaenger wirft (keine Auto-Auswahl)',
      'Empfaenger'
    );
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[5] Statische Invarianten');
  {
    // 5a createAssignedPlannerTask nur in plannerAssign.ts (Definition) — nirgends sonst
    //    ausser (kuenftig) taskpane.ts hinter dem Gate. Solange taskpane es noch nicht
    //    verdrahtet (Koordinator-Merge), darf es in KEINER anderen src-Datei aufgerufen werden.
    const files = fs.readdirSync(SRC).filter((f) => f.endsWith('.ts'));
    const offenders = [];
    for (const f of files) {
      if (f === 'plannerAssign.ts' || f === 'taskpane.ts') continue;
      const content = fs.readFileSync(path.join(SRC, f), 'utf8');
      if (/createAssignedPlannerTask\s*\(/.test(content)) offenders.push(f);
    }
    assert(offenders.length === 0, '5a createAssignedPlannerTask nur in plannerAssign.ts/taskpane.ts', `auch in: ${offenders.join(', ')}`);

    // 5b assignConfirm.ts ist browser-/Office-/Graph-frei (reine Gate-Logik, headless beweisbar).
    const confirmSrc = fs.readFileSync(path.join(SRC, 'assignConfirm.ts'), 'utf8');
    assert(!/Office\.|msal|graphPost|fetch\(/.test(confirmSrc), '5b assignConfirm.ts ist browser-/Office-frei');

    // 5c Wenn taskpane.ts createAssignedPlannerTask nutzt, dann NUR hinter assignGate.create.
    const taskpane = fs.readFileSync(path.join(SRC, 'taskpane.ts'), 'utf8');
    if (/createAssignedPlannerTask\s*\(/.test(taskpane)) {
      const gateIdx = taskpane.indexOf('assignGate.create(');
      const callIdx = taskpane.indexOf('createAssignedPlannerTask(');
      assert(gateIdx !== -1 && callIdx > gateIdx, '5c taskpane: Zuweisung liegt hinter assignGate.create');
    } else {
      ok('5c taskpane verdrahtet Zuweisung noch nicht (Koordinator-Merge) — Invariante n/a');
    }
  }
  {
    // 5d Engine-/Backend-Vertrag: zuweisung_vorschlag bleibt hart null (keine KI-Empfaengerwahl).
    const schemas = fs.readFileSync(
      path.join(__dirname, '..', '..', 'backend', 'schemas.py'),
      'utf8'
    );
    assert(
      /zuweisung_vorschlag:\s*Optional\[str\]\s*=\s*None/.test(schemas),
      '5d Schema: zuweisung_vorschlag Default None (keine KI-Personen-Vorauswahl)'
    );
  }

  // ----------------------------------------------------------------------- //
  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Zuweisungs-Proofs gruen');
}

main().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
