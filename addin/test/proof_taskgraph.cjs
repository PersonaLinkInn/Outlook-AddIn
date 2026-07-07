/* eslint-disable no-console */
/**
 * proof_taskgraph.cjs -- headless Mock-Nachweis (Node) fuer WS3-2 (graph-integrator).
 *
 * Voraussetzung: vorher `npx tsc --outDir dist-test` (kompiliert src/ → dist-test/).
 * Prueft OHNE Browser/Outlook/echtes Graph-Token den lokal pruefbaren Teil der DoD:
 *   1) Request-Shape To-Do-Anlage (Endpunkt/Methode/Body: title + dueDateTime)
 *   2) Idempotenz/Dedupe (Doppelklick = 1 POST; Retry nach Abschluss = kein POST)
 *   3) 429-Backoff via Retry-After (+ exponentieller Fallback ohne Header)
 *   4) Pagination To-Do-Listen via @odata.nextLink (manuelle Auswahl: nichts auto-gewaehlt)
 *   5) Kein Auto-Assign (Planner-Body ohne `assignments`); Pflichtfelder erzwungen
 *   6) Token NIE in URL; Authorization: Bearer im Header
 *
 * Der SCHARFE Live-Call (echter Task im echten To Do) braucht ein echtes Graph-Token
 * gegen einen Test-Tenant — bewusst NICHT gemockt/erfunden (siehe Bericht).
 *
 * Exit-Code != 0 bei jedem Fehlschlag.
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');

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

const TOKEN = 'GEHEIM_TOKEN_DARF_NICHT_IN_URL';

async function main() {
  const taskGraph = require(path.join(DIST, 'taskGraph.js'));
  const graphClient = require(path.join(DIST, 'graphClient.js'));

  // memory store per Testfall (Isolation gegen den prozessweiten Default-Store).
  function memStore() {
    const m = new Map();
    return { get: (k) => (m.has(k) ? m.get(k) : null), set: (k, v) => m.set(k, v) };
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[1] Request-Shape: To-Do-Anlage (Endpunkt/Methode/Body)');
  {
    const calls = [];
    const fetchImpl = async (url, init) => {
      calls.push({ url, init });
      return res({ json: { id: 'AAMk-1', title: 'Angebot nachfassen' } });
    };
    const r = await taskGraph.createTodoTask(
      TOKEN,
      { listId: 'list-42', title: '  Angebot nachfassen  ', due: '2026-07-03T17:00:00Z', timeZone: 'UTC' },
      { store: memStore(), options: { fetchImpl } }
    );
    assert(calls.length === 1, '1a genau ein POST abgesetzt');
    const c = calls[0];
    assert(
      c.url === 'https://graph.microsoft.com/v1.0/me/todo/lists/list-42/tasks',
      '1b korrekter Endpunkt /me/todo/lists/{id}/tasks',
      c.url
    );
    assert(c.init.method === 'POST', '1c Methode POST');
    const body = JSON.parse(c.init.body);
    assert(body.title === 'Angebot nachfassen', '1d title getrimmt im Body');
    assert(
      body.dueDateTime && body.dueDateTime.dateTime === '2026-07-03T17:00:00' && body.dueDateTime.timeZone === 'UTC',
      '1e dueDateTime als {dateTime,timeZone} ohne Z',
      JSON.stringify(body.dueDateTime)
    );
    assert(c.init.headers['Authorization'] === `Bearer ${TOKEN}`, '1f Authorization: Bearer im Header');
    assert(c.init.headers['Content-Type'] === 'application/json', '1g Content-Type JSON');
    assert(!String(c.url).includes(TOKEN), '1h Token NICHT in der URL');
    assert(r.deduped === false && r.task.id === 'AAMk-1', '1i Ergebnis: angelegt, nicht dedupliziert');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[2] Idempotenz/Dedupe');
  {
    // 2a Doppelklick: zwei gleichzeitige Calls -> nur EIN POST.
    let calls = 0;
    const fetchImpl = async () => {
      calls++;
      await new Promise((r) => setTimeout(r, 5));
      return res({ json: { id: 'dedupe-1', title: 'X' } });
    };
    const store = memStore();
    const input = { listId: 'L', title: 'Rueckruf', due: '2026-07-10' };
    const [a, b] = await Promise.all([
      taskGraph.createTodoTask(TOKEN, input, { store, options: { fetchImpl } }),
      taskGraph.createTodoTask(TOKEN, input, { store, options: { fetchImpl } }),
    ]);
    assert(calls === 1, '2a Doppelklick → nur EIN POST (In-Flight-Dedupe)', `calls=${calls}`);
    assert(a.task.id === b.task.id, '2a beide Calls erhalten denselben Task');

    // 2b Retry NACH Abschluss: dritter Call -> kein weiterer POST (persistenter Cache).
    const c = await taskGraph.createTodoTask(TOKEN, input, { store, options: { fetchImpl } });
    assert(calls === 1, '2b Wiederholung nach Abschluss → KEIN weiterer POST', `calls=${calls}`);
    assert(c.deduped === true, '2b dritter Call meldet deduped=true');

    // 2c Anderer Titel -> anderer Key -> neuer POST.
    await taskGraph.createTodoTask(TOKEN, { ...input, title: 'Anderer Titel' }, { store, options: { fetchImpl } });
    assert(calls === 2, '2c anderer Titel → neuer POST', `calls=${calls}`);
  }
  {
    // 2d Deterministischer Client-Key.
    const k1 = taskGraph.computeClientKey('L', 'Rueckruf', '2026-07-10');
    const k2 = taskGraph.computeClientKey('L', '  rueckruf  ', '2026-07-10');
    const k3 = taskGraph.computeClientKey('L', 'Anderer', '2026-07-10');
    assert(k1 === k2, '2d Client-Key stabil (trim/lowercase-normalisiert)');
    assert(k1 !== k3, '2d Client-Key unterscheidet verschiedene Titel');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[3] 429-Backoff (Retry-After + exponentieller Fallback)');
  {
    // 3a 429 mit Retry-After: 1 -> dann 200. Sleep injiziert (kein echtes Warten).
    const slept = [];
    const sleepImpl = async (ms) => {
      slept.push(ms);
    };
    let n = 0;
    const fetchImpl = async () => {
      n++;
      if (n === 1) return res({ ok: false, status: 429, headers: { 'Retry-After': '1' } });
      return res({ json: { id: 'after-429', title: 'X' } });
    };
    const r = await taskGraph.createTodoTask(
      TOKEN,
      { listId: 'L', title: 'Backoff' },
      { store: memStore(), options: { fetchImpl, sleepImpl } }
    );
    assert(n === 2, '3a genau ein Retry nach 429', `versuche=${n}`);
    assert(slept.length === 1 && slept[0] === 1000, '3a Retry-After=1s respektiert (1000ms)', JSON.stringify(slept));
    assert(r.task.id === 'after-429', '3a nach Backoff erfolgreich angelegt');
  }
  {
    // 3b 429 OHNE Retry-After -> exponentieller Fallback (baseBackoff * 2^attempt).
    const slept = [];
    const sleepImpl = async (ms) => slept.push(ms);
    let n = 0;
    const fetchImpl = async () => {
      n++;
      if (n <= 2) return res({ ok: false, status: 429, headers: {} });
      return res({ json: { id: 'expo', title: 'X' } });
    };
    const r = await taskGraph.createTodoTask(
      TOKEN,
      { listId: 'L', title: 'Expo' },
      { store: memStore(), options: { fetchImpl, sleepImpl, baseBackoffMs: 100 } }
    );
    assert(JSON.stringify(slept) === JSON.stringify([100, 200]), '3b exponentieller Fallback 100,200', JSON.stringify(slept));
    assert(r.task.id === 'expo', '3b nach 2 Retries erfolgreich');
  }
  {
    // 3c maxRetries erschoepft -> GraphError mit Status (kein Endlos-Retry).
    let n = 0;
    const fetchImpl = async () => {
      n++;
      return res({ ok: false, status: 429, headers: {} });
    };
    await expectThrow(
      () =>
        taskGraph.createTodoTask(
          TOKEN,
          { listId: 'L', title: 'Dauerthrottle' },
          { store: memStore(), options: { fetchImpl, sleepImpl: async () => {}, maxRetries: 2 } }
        ),
      '3c dauerhaftes 429 wirft nach maxRetries',
      '429'
    );
    assert(n === 3, '3c 1 Initial + 2 Retries = 3 Versuche', `versuche=${n}`);
  }
  {
    // 3d Retry-After-Parser: Sekunden und HTTP-Date.
    assert(graphClient.retryAfterMs('2', 999) === 2000, '3d Retry-After Sekunden → ms');
    const future = new Date(Date.now() + 5000).toUTCString();
    const ms = graphClient.retryAfterMs(future, 999);
    assert(ms > 3000 && ms <= 5000, '3d Retry-After HTTP-Date → ms', `ms=${ms}`);
    assert(graphClient.retryAfterMs(null, 777) === 777, '3d fehlender Header → Fallback');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[4] Pagination To-Do-Listen (@odata.nextLink) — manuelle Auswahl');
  {
    const urls = [];
    const fetchImpl = async (url) => {
      urls.push(url);
      if (url === 'https://graph.microsoft.com/v1.0/me/todo/lists') {
        return res({
          json: {
            value: [{ id: 'l1', displayName: 'Aufgaben', wellknownListName: 'defaultList' }],
            '@odata.nextLink': 'https://graph.microsoft.com/v1.0/me/todo/lists?$skiptoken=ABC',
          },
        });
      }
      return res({ json: { value: [{ id: 'l2', displayName: 'Projekt X' }] } });
    };
    const lists = await taskGraph.listTodoLists(TOKEN, { fetchImpl });
    assert(lists.length === 2, '4a beide Seiten zusammengefuehrt', `n=${lists.length}`);
    assert(urls.length === 2 && urls[1].includes('$skiptoken=ABC'), '4b @odata.nextLink gefolgt');
    assert(lists[0].id === 'l1' && lists[1].id === 'l2', '4c Listen-IDs fuer manuelle Auswahl');
    assert(
      !urls.some((u) => String(u).includes(TOKEN)),
      '4d Token in keiner (paginierten) URL'
    );
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[5] Kein Auto-Assign + Pflichtfelder');
  {
    // 5a Planner-Body enthaelt KEIN assignments (kein Auto-Assign).
    let captured = null;
    const fetchImpl = async (url, init) => {
      captured = { url, body: JSON.parse(init.body) };
      return res({ json: { id: 'p1', title: 'X' } });
    };
    await taskGraph.createPlannerTask(
      TOKEN,
      { planId: 'plan-1', bucketId: 'bucket-1', title: 'Planner-Aufgabe' },
      { store: memStore(), options: { fetchImpl } }
    );
    assert(captured.url === 'https://graph.microsoft.com/v1.0/planner/tasks', '5a Planner-Endpunkt');
    assert(!('assignments' in captured.body), '5a Planner-Body OHNE assignments (kein Auto-Assign)');
    assert(captured.body.planId === 'plan-1' && captured.body.title === 'Planner-Aufgabe', '5a planId/title gesetzt');
  }
  {
    // 5b Pflichtfelder: keine Auto-Auswahl der Liste, Titel Pflicht.
    await expectThrow(
      () => taskGraph.createTodoTask(TOKEN, { listId: '', title: 'X' }, { store: memStore() }),
      '5b fehlende listId wirft (keine Auto-Auswahl)',
      'listId'
    );
    await expectThrow(
      () => taskGraph.createTodoTask(TOKEN, { listId: 'L', title: '   ' }, { store: memStore() }),
      '5b leerer Titel wirft (Titel Pflicht)',
      'title'
    );
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[6] Fehlerpfad ohne Token-Leak');
  {
    const fetchImpl = async () => res({ ok: false, status: 403, json: { error: { code: 'forbidden' } } });
    let thrown = null;
    try {
      await taskGraph.createTodoTask(TOKEN, { listId: 'L', title: 'Y' }, { store: memStore(), options: { fetchImpl } });
    } catch (e) {
      thrown = e;
    }
    assert(thrown && thrown.status === 403, '6a GraphError traegt HTTP-Status');
    assert(thrown && !String(thrown.message).includes(TOKEN), '6b Fehlermeldung enthaelt KEIN Token');
  }

  // ----------------------------------------------------------------------- //
  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle WS3-2-Proofs gruen');
}

main().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
