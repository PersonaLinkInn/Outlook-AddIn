/* eslint-disable no-console */
/**
 * proof_settingssync.cjs -- headless Nachweis fuer den best-effort Server-Sync der
 * Nutzer-Einstellungen (Schreibstil-Profil + Signatur) -> PUT /settings (L2-Grundlage).
 *
 *   [1] callPutSettings sendet GENAU {stil_profil, signatur} an PUT /settings.
 *       Dev-Pfad (backendConfigured=false) -> KEIN Authorization-Header, kein echtes
 *       Token. Response wird 1:1 durchgereicht.
 *   [2] BEIDE Felder werden immer mitgesendet -- auch leer (Vertrag: nie weglassen).
 *   [3] callGetSettings (optional) -> GET /settings OHNE Body.
 *   [4] Fehlertoleranz: werfender fetch -> callPutSettings lehnt ab (wie die anderen
 *       Calls), aber das fire-and-forget-Muster aus taskpane.ts (void ...catch(()=>{}))
 *       crasht NICHT und erzeugt keine unhandledRejection.
 *
 * Vertrag mit backend/schemas.py: Feldnamen EXAKT `stil_profil` / `signatur`.
 * Voraussetzung: `npx tsc --outDir dist-test` (laeuft in `npm run proof`).
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');
const bc = require(path.join(DIST, 'backendClient.js'));

let failures = 0;
const ok = (n) => console.log(`  PASS  ${n}`);
const fail = (n, d) => {
  failures++;
  console.log(`  FAIL  ${n}  -- ${d || 'Bedingung nicht erfuellt'}`);
};
const assert = (c, n, d) => (c ? ok(n) : fail(n, d));

const DEV = { backendConfigured: () => false, baseUrl: 'https://backend.test', retryDelaysMs: [] };

(async () => {
  // ------------------------------------------------------------------------- //
  console.log('\n[1] callPutSettings -> PUT /settings mit exakt {stil_profil, signatur}');
  {
    let cap = null;
    const resp = await bc.callPutSettings(
      { stil_profil: 'Du-Form, kurze Saetze', signatur: 'MfG\nMax' },
      {
        ...DEV,
        fetchImpl: async (url, init) => {
          cap = { url, method: init.method, headers: init.headers || {}, body: JSON.parse(init.body) };
          return { ok: true, status: 200, json: async () => ({ stil_profil: 'Du-Form, kurze Saetze', signatur: 'MfG\nMax' }) };
        },
      }
    );
    assert(cap && new URL(cap.url).pathname === '/settings', '1a Pfad /settings', cap && cap.url);
    assert(cap && cap.method === 'PUT', '1b Methode PUT', cap && cap.method);
    const keys = cap ? Object.keys(cap.body).sort() : [];
    assert(keys.length === 2 && keys[0] === 'signatur' && keys[1] === 'stil_profil',
      '1c Body hat GENAU die Felder {stil_profil, signatur}', JSON.stringify(keys));
    assert(cap && cap.body.stil_profil === 'Du-Form, kurze Saetze' && cap.body.signatur === 'MfG\nMax',
      '1d Werte 1:1 im Body');
    assert(cap && !('Authorization' in cap.headers),
      '1e Dev-Pfad (nicht konfiguriert): KEIN Authorization-Header');
    assert(resp.stil_profil === 'Du-Form, kurze Saetze' && resp.signatur === 'MfG\nMax',
      '1f Response 1:1 durchgereicht');
  }

  // ------------------------------------------------------------------------- //
  console.log('\n[2] Beide Felder immer im Body -- auch leer');
  {
    let cap = null;
    await bc.callPutSettings(
      { stil_profil: '', signatur: '' },
      { ...DEV, fetchImpl: async (_u, init) => { cap = JSON.parse(init.body); return { ok: true, status: 200, json: async () => ({}) }; } }
    );
    assert(cap && 'stil_profil' in cap && 'signatur' in cap && cap.stil_profil === '' && cap.signatur === '',
      '2a leere Werte werden trotzdem als beide Felder gesendet');
  }

  // ------------------------------------------------------------------------- //
  console.log('\n[3] callGetSettings -> GET /settings ohne Body');
  {
    let cap = null;
    const resp = await bc.callGetSettings({
      ...DEV,
      fetchImpl: async (url, init) => {
        cap = { url, method: init.method, hasBody: init.body !== undefined };
        return { ok: true, status: 200, json: async () => ({ stil_profil: 'X', signatur: 'Y' }) };
      },
    });
    assert(cap && new URL(cap.url).pathname === '/settings' && cap.method === 'GET', '3a GET /settings');
    assert(cap && cap.hasBody === false, '3b GET wird OHNE Body gesendet');
    assert(resp.stil_profil === 'X' && resp.signatur === 'Y', '3c Response 1:1 durchgereicht');
  }

  // ------------------------------------------------------------------------- //
  console.log('\n[4] Fehlertoleranz: werfender fetch -> Sync (fire-and-forget) crasht nicht');
  {
    const throwingFetch = async () => { throw new TypeError('Failed to fetch'); };

    // 4a: callPutSettings selbst lehnt ab (transienter Retry erschoepft) -- wie die anderen Calls.
    let rejected = false;
    try {
      await bc.callPutSettings({ stil_profil: 'a', signatur: 'b' }, { ...DEV, fetchImpl: throwingFetch });
    } catch {
      rejected = true;
    }
    assert(rejected, '4a werfender fetch -> callPutSettings lehnt ab (kein stiller Erfolg)');

    // 4b: das fire-and-forget-Muster aus taskpane.ts (void ...catch(()=>{})) schluckt den Fehler
    //     -> kein synchroner Crash, keine unhandledRejection.
    let crashed = false;
    let unhandled = null;
    const onUnhandled = (r) => { unhandled = r; };
    process.on('unhandledRejection', onUnhandled);
    try {
      void bc
        .callPutSettings({ stil_profil: 'a', signatur: 'b' }, { ...DEV, fetchImpl: throwingFetch })
        .catch(() => { /* best-effort geschluckt (wie syncSettingsToBackend) */ });
    } catch {
      crashed = true;
    }
    // Microtasks austrudeln lassen, damit eine evtl. unhandledRejection feuern koennte.
    await new Promise((r) => setTimeout(r, 20));
    process.removeListener('unhandledRejection', onUnhandled);
    assert(!crashed, '4b fire-and-forget wirft nicht synchron');
    assert(unhandled === null, '4c fire-and-forget erzeugt keine unhandledRejection');
  }

  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Settings-Sync-Proofs gruen');
})().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
