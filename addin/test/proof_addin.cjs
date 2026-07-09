/* eslint-disable no-console */
/**
 * proof_addin.cjs -- headless Nachweis (Node) fuer WS2-1.
 *
 * Voraussetzung: vorher `tsc --outDir dist-test` (npm run proof macht das).
 * Prueft OHNE Browser/Outlook:
 *   1) No-Auto-Send-Invariante (fourEyes.ReleaseGate)
 *   2) KI-Badge + Varianten-Rendering + HTML-Escaping (render.ts)
 *   3) Dev-Pfad: Backend-Call OHNE Authorization-Header; scharfer Pfad MIT Bearer
 *   4) Statische Invariante: Office-Schreibpfad (displayReplyForm/setAsync) nur in taskpane.ts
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
  // ----------------------------------------------------------------------- //
  console.log('\n[1] No-Auto-Send-Invariante (fourEyes.ReleaseGate)');
  const { ReleaseGate, contentHash } = require(path.join(DIST, 'fourEyes.js'));

  // 1a) Einfuegen ohne Freigabe -> blockiert.
  {
    const gate = new ReleaseGate();
    let inserted = false;
    const insertFn = async () => {
      inserted = true;
    };
    gate.setPending('Entwurf A');
    await expectThrow(
      () => gate.insert(insertFn, 'Entwurf A'),
      '1a Einfuegen ohne Freigabe wirft',
      'keine Freigabe'
    );
    assert(inserted === false, '1a insertFn wurde NICHT aufgerufen');
  }

  // 1b) Default (kein setPending, keine Freigabe) -> blockiert (Freigabe nie uebersprungen).
  {
    const gate = new ReleaseGate();
    await expectThrow(
      () => gate.insert(async () => {}, 'irgendwas'),
      '1b Default ohne jegliche Freigabe wirft',
      'keine Freigabe'
    );
  }

  // 1c) Freigabe -> Einfuegen erlaubt, insertFn bekommt exakt den Text.
  {
    const gate = new ReleaseGate();
    let captured = null;
    const insertFn = async (t) => {
      captured = t;
    };
    gate.setPending('Hallo Welt');
    const rec = gate.approve('Max Mustermann', 'Hallo Welt', 'reply');
    assert(gate.isApproved() === true, '1c isApproved nach Freigabe true');
    await gate.insert(insertFn, 'Hallo Welt');
    assert(captured === 'Hallo Welt', '1c insertFn erhielt den freigegebenen Text');
    assert(rec.approver === 'Max Mustermann', '1c Freigabe-Record hat Freigebenden');
  }

  // 1d) Bearbeitung nach Freigabe -> Freigabe ungueltig, Einfuegen blockiert.
  {
    const gate = new ReleaseGate();
    gate.setPending('Original');
    gate.approve('Anna', 'Original', 'reply');
    // Nutzer aendert Text und versucht einzufuegen, ohne neu freizugeben:
    await expectThrow(
      () => gate.insert(async () => {}, 'Original GEAENDERT'),
      '1d Einfuegen von geaendertem Text wirft',
      'geaendert'
    );
  }

  // 1e) setPending nach Freigabe widerruft Freigabe.
  {
    const gate = new ReleaseGate();
    gate.setPending('X');
    gate.approve('Anna', 'X', 'reply');
    gate.setPending('Y'); // erneute Bearbeitung gemeldet
    assert(gate.isApproved() === false, '1e setPending widerruft Freigabe');
  }

  // 1f) approve fuer abweichenden Text -> abgelehnt (keine Phantom-Freigabe).
  {
    const gate = new ReleaseGate();
    gate.setPending('sichtbarer Text');
    let threw = false;
    try {
      gate.approve('Anna', 'anderer Text', 'reply');
    } catch (e) {
      threw = String(e.message).includes('weicht');
    }
    assert(threw, '1f approve fuer abweichenden Text abgelehnt');
  }

  // 1g) Audit-Log: wer/wann/hash -- KEIN Klartext-Inhalt gespeichert.
  {
    const gate = new ReleaseGate();
    const secret = 'GEHEIMER MAILTEXT der nicht ins Log darf';
    gate.setPending(secret);
    gate.approve('Pruefer', secret, 'compose');
    const log = gate.getAuditLog();
    assert(log.length === 1, '1g genau ein Log-Eintrag');
    const entry = log[0];
    const serialized = JSON.stringify(entry);
    assert(!serialized.includes(secret), '1g Log enthaelt KEINEN Mail-Klartext');
    assert(entry.draftHash === contentHash(secret), '1g Log speichert Inhalts-Hash');
    assert(typeof entry.timestampIso === 'string' && entry.timestampIso.length > 0, '1g Log hat Zeitstempel');
    assert(entry.approver === 'Pruefer', '1g Log hat Freigebenden');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[2] Rendering: KI-Badge + Varianten + Escaping (render.ts)');
  const render = require(path.join(DIST, 'render.js'));

  assert(
    render.buildKiBadge(true).includes(render.KI_BADGE_TEXT),
    '2a KI-Badge sichtbar wenn ki_generiert=true'
  );
  assert(render.buildKiBadge(false) === '', '2b kein KI-Badge wenn ki_generiert=false (Default, Flag gespiegelt)');

  // Fund #2 (WS2-5): Defense-in-Depth. Generierte Ausgaben SIND KI-generiert -> Badge MUSS
  // erscheinen, auch wenn das Flag (vertragswidrig) false ist oder fehlt.
  assert(
    render.buildKiBadge(false, true).includes(render.KI_BADGE_TEXT),
    '2b2 KI-Badge ERZWUNGEN sichtbar trotz ki_generiert=false (Defense-in-Depth)'
  );
  assert(
    render.buildKiBadge(undefined, true).includes(render.KI_BADGE_TEXT),
    '2b3 KI-Badge ERZWUNGEN sichtbar trotz fehlendem ki_generiert-Flag (Defense-in-Depth)'
  );

  {
    const html = render.renderVariantsList([
      { betreff: 'Re: A', antwort: 'Antwort eins' },
      { betreff: 'Re: B', antwort: 'Antwort zwei' },
    ]);
    assert(html.includes('Variante 1') && html.includes('Variante 2'), '2c beide Varianten gerendert');
    assert(html.includes('data-variant-index="0"'), '2c Varianten-Index fuer Auswahl vorhanden');
  }

  assert(
    render.escapeHtml('<script>alert(1)</script>') === '&lt;script&gt;alert(1)&lt;/script&gt;',
    '2d HTML-Escaping (XSS-Schutz) wirkt'
  );
  {
    const xssVariant = render.renderVariantsList([{ betreff: '<img onerror=x>', antwort: '<b>x</b>' }]);
    assert(!xssVariant.includes('<img onerror'), '2e Variante-Inhalt wird escaped');
  }
  assert(
    render.buildCategoryBadge('Anfrage', 'hoch').includes('urgent'),
    '2f Dringlichkeit "hoch" -> urgent-Klasse'
  );

  // ----------------------------------------------------------------------- //
  console.log('\n[3] Backend-Aufruf: Dev-Pfad ohne Token / scharfer Pfad mit Bearer');
  const backend = require(path.join(DIST, 'backendClient.js'));

  const sampleReq = {
    mail: { von: 'kunde@example.com', betreff: 'Frage', body: 'Text' },
    options: { ton: 'sachlich', laenge: 'mittel', sprache: 'de', varianten: 1, mode: 'reply' },
  };
  const fakeDraftResponse = {
    ki_generiert: true,
    mode: 'reply',
    ton: 'sachlich',
    laenge: 'mittel',
    sprache: 'de',
    kategorie: 'Anfrage',
    dringlichkeit: 'normal',
    antwort_noetig: true,
    zusammenfassung: [],
    varianten: [{ betreff: 'Re: Frage', antwort: 'Antwort' }],
    betreff: 'Re: Frage',
    antwort: 'Antwort',
  };

  // 3a) Dev-Pfad: backendConfigured=false -> KEIN Authorization-Header.
  {
    let captured = null;
    const fakeFetch = async (url, init) => {
      captured = { url, init };
      return { ok: true, json: async () => fakeDraftResponse };
    };
    const res = await backend.callDraft(sampleReq, {
      fetchImpl: fakeFetch,
      backendConfigured: () => false,
      baseUrl: 'https://localhost:8000',
      getToken: async () => {
        throw new Error('getToken DARF im Dev-Pfad NICHT aufgerufen werden');
      },
    });
    assert(captured.url === 'https://localhost:8000/draft', '3a korrekte URL /draft');
    assert(captured.init.method === 'POST', '3a Methode POST');
    const headers = captured.init.headers || {};
    const hasAuth = Object.keys(headers).some((k) => k.toLowerCase() === 'authorization');
    assert(!hasAuth, '3a Dev-Pfad sendet KEINEN Authorization-Header');
    const sentBody = JSON.parse(captured.init.body);
    assert(sentBody.mail.betreff === 'Frage', '3a Request-Body enthaelt Mail');
    assert(res.ki_generiert === true, '3a Response geparst (ki_generiert)');
  }

  // 3b) Scharfer Pfad: backendConfigured=true -> Authorization: Bearer <token>.
  {
    let captured = null;
    const fakeFetch = async (url, init) => {
      captured = { url, init };
      return { ok: true, json: async () => fakeDraftResponse };
    };
    await backend.callDraft(sampleReq, {
      fetchImpl: fakeFetch,
      backendConfigured: () => true,
      getToken: async () => 'TESTTOKEN123',
      baseUrl: 'https://backend.example.eu',
    });
    const headers = captured.init.headers || {};
    assert(headers['Authorization'] === 'Bearer TESTTOKEN123', '3b scharfer Pfad sendet Bearer-Token');
    assert(!captured.url.includes('TESTTOKEN123'), '3b Token NICHT in der URL');
  }

  // 3c) Fehlerpfad: nicht-2xx -> BackendError ohne Token-Leak.
  {
    const fakeFetch = async () => ({
      ok: false,
      status: 401,
      json: async () => ({ error: { code: 'unauthorized', message: 'Token ungueltig' } }),
    });
    await expectThrow(
      () => backend.callDraft(sampleReq, { fetchImpl: fakeFetch, backendConfigured: () => false }),
      '3c nicht-2xx wirft BackendError',
      'Token ungueltig'
    );
  }

  // 3d) Cold-Start-Absicherung: transienter Retry (Netzwerk/5xx), KEIN Retry bei 4xx.
  {
    // (i) Netzwerkfehler ("Failed to fetch") -> Retry -> Erfolg
    let calls = 0;
    const flakyNet = async () => {
      calls++;
      if (calls < 3) throw new TypeError('Failed to fetch');
      return { ok: true, json: async () => fakeDraftResponse };
    };
    const resNet = await backend.callDraft(sampleReq, {
      fetchImpl: flakyNet, backendConfigured: () => false, retryDelaysMs: [0, 0, 0],
    });
    assert(calls === 3 && resNet.ki_generiert === true,
      '3d Netzwerkfehler ("Failed to fetch") -> Retry -> Erfolg', `calls=${calls}`);

    // (ii) 5xx (Cold-Start-Gateway) -> Retry -> Erfolg
    let calls5 = 0;
    const flaky5xx = async () => {
      calls5++;
      if (calls5 < 2) return { ok: false, status: 503, json: async () => ({}) };
      return { ok: true, json: async () => fakeDraftResponse };
    };
    const res5 = await backend.callDraft(sampleReq, {
      fetchImpl: flaky5xx, backendConfigured: () => false, retryDelaysMs: [0, 0, 0],
    });
    assert(calls5 === 2 && res5.ki_generiert === true, '3d 5xx -> Retry -> Erfolg', `calls=${calls5}`);

    // (iii) 4xx -> KEIN Retry (deterministisch), genau 1 Aufruf
    let calls4 = 0;
    const const4xx = async () => {
      calls4++;
      return { ok: false, status: 422, json: async () => ({ error: { code: 'x', message: 'ungueltig' } }) };
    };
    await expectThrow(
      () => backend.callDraft(sampleReq, {
        fetchImpl: const4xx, backendConfigured: () => false, retryDelaysMs: [0, 0, 0],
      }),
      '3d 4xx wirft ohne Retry', 'ungueltig'
    );
    assert(calls4 === 1, '3d 4xx -> KEIN Retry (genau 1 Aufruf)', `calls=${calls4}`);

    // (iv) Warm-up: fire-and-forget GET /health; schluckt Fehler, wirft nie.
    let warmUrl = null;
    backend.warmupBackend({
      fetchImpl: async (url) => { warmUrl = url; return { ok: true, json: async () => ({}) }; },
      baseUrl: 'https://backend.example.eu',
    });
    assert(warmUrl === 'https://backend.example.eu/health', '3d warmupBackend ruft anonymes /health', String(warmUrl));
    let threw = false;
    try {
      backend.warmupBackend({ fetchImpl: () => { throw new Error('net down'); }, baseUrl: 'https://x' });
    } catch { threw = true; }
    assert(!threw, '3d warmupBackend schluckt Fehler (stoert die UI nie)');
  }

  // ----------------------------------------------------------------------- //
  console.log('\n[4] Statische Invariante: Office-Schreibpfad nur in taskpane.ts');
  {
    const files = fs.readdirSync(SRC).filter((f) => f.endsWith('.ts'));
    const offenders = [];
    for (const f of files) {
      if (f === 'taskpane.ts') continue;
      const content = fs.readFileSync(path.join(SRC, f), 'utf8');
      // Echte AUFRUFE (mit Klammer), nicht blosse Doku-Erwaehnungen in Kommentaren.
      if (/displayReplyForm\s*\(/.test(content) || /setAsync\s*\(/.test(content)) {
        offenders.push(f);
      }
    }
    assert(
      offenders.length === 0,
      '4a displayReplyForm/setAsync nur in taskpane.ts',
      `auch in: ${offenders.join(', ')}`
    );
    const taskpane = fs.readFileSync(path.join(SRC, 'taskpane.ts'), 'utf8');
    assert(
      taskpane.includes('gate.insert(insertIntoOutlook'),
      '4b taskpane.ts leitet Insert ueber gate.insert (Freigabe-Gate)'
    );

    // Fund #2 (WS2-5): jeder KI-Badge in den generierten Render-Pfaden muss erzwungen sein
    // (zweites Argument true), damit die Pflicht-Kennzeichnung nicht vom Flag abhaengt.
    // Seit dem Direkt-Antwortfenster-Flow (2026-07-08) traegt der KI-Entwurf seine
    // Kennzeichnung als sichtbaren Text-Hinweis (draftHint), Summary/Categorize weiter als Badge.
    const badgeCalls = taskpane.match(/buildKiBadge\([^)]*\)/g) || [];
    assert(badgeCalls.length >= 2, '4c taskpane.ts hat KI-Badge in den generierten Render-Pfaden (Summary/Categorize)');
    const unforced = badgeCalls.filter((c) => !/,\s*true\s*\)/.test(c));
    assert(
      unforced.length === 0,
      '4c jeder buildKiBadge-Aufruf in taskpane.ts erzwingt die Kennzeichnung (alwaysShow=true)',
      `nicht erzwungen: ${unforced.join(' | ')}`
    );
    // Direkt-Flow: KI-Kennzeichnung bleibt sichtbar als Hinweiszeile (Vier-Augen-Auflage #5).
    assert(
      /setDraftHint\(/.test(taskpane) && /KI-generiert/.test(taskpane),
      '4d Direkt-Antwortfenster-Flow zeigt sichtbaren KI-Hinweis (EU AI Act)'
    );
  }

  // ----------------------------------------------------------------------- //
  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Proofs gruen');
}

main().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
