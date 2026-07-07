/* eslint-disable no-console */
/**
 * proof_styleprofile.cjs -- headless Nachweis fuer das Schreibstil-Profil (2026-07-07).
 *
 * Prueft die reine Logik aus src/styleProfile.ts (kompiliert nach dist-test/):
 *   [1] normalizeStyleProfile: trim, CRLF->LF, hartes Kappen auf MAX_STYLE_PROFILE_CHARS.
 *   [2] createRoamingStyleStore: RoamingSettings bevorzugt, localStorage-Fallback,
 *       persist schreibt beide, ''/leer loescht, alle Zugriffe fehlertolerant.
 *   [3] backendClient.callDraft: `stil_profil` wird 1:1 in den /draft-Payload
 *       uebernommen (und fehlt, wenn nicht gesetzt) -- Vertrag mit backend/schemas.py.
 *   [4] Statische Invariante: Limit hier <= Backend-max_length (6000).
 *
 * Voraussetzung: `npx tsc --outDir dist-test` (laeuft in `npm run proof`).
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');
const sp = require(path.join(DIST, 'styleProfile.js'));

let failures = 0;
const ok = (n) => console.log(`  PASS  ${n}`);
const fail = (n, d) => {
  failures++;
  console.log(`  FAIL  ${n}  -- ${d || 'Bedingung nicht erfuellt'}`);
};
const assert = (c, n, d) => (c ? ok(n) : fail(n, d));

// --------------------------------------------------------------------------- //
console.log('\n[1] normalizeStyleProfile');
assert(sp.normalizeStyleProfile('  Hallo \r\nWelt  ') === 'Hallo \nWelt',
  '1a trim + CRLF->LF');
assert(sp.normalizeStyleProfile(null) === '' && sp.normalizeStyleProfile(undefined) === '',
  '1b null/undefined -> leerer String');
const huge = 'x'.repeat(sp.MAX_STYLE_PROFILE_CHARS + 500);
assert(sp.normalizeStyleProfile(huge).length === sp.MAX_STYLE_PROFILE_CHARS,
  '1c hartes Kappen auf MAX_STYLE_PROFILE_CHARS');

// --------------------------------------------------------------------------- //
console.log('\n[2] createRoamingStyleStore (Roaming bevorzugt, localStorage-Fallback)');

function fakeLocal() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
    _map: m,
  };
}
function fakeOffice(initial) {
  const m = new Map(Object.entries(initial || {}));
  let saved = 0;
  return {
    context: {
      roamingSettings: {
        get: (k) => m.get(k),
        set: (k, v) => m.set(k, v),
        remove: (k) => m.delete(k),
        saveAsync: (cb) => { saved++; cb(); },
      },
    },
    _map: m,
    _savedCount: () => saved,
  };
}

// 2a: Roaming hat Vorrang vor localStorage.
{
  const office = fakeOffice({ [sp.STYLE_PROFILE_KEY]: 'AUS-ROAMING' });
  const local = fakeLocal();
  local.setItem(sp.STYLE_PROFILE_KEY, 'AUS-LOCAL');
  const store = sp.createRoamingStyleStore(() => office, () => local);
  assert(store.read() === 'AUS-ROAMING', '2a Roaming hat Vorrang');
}
// 2b: ohne Roaming faellt read auf localStorage zurueck.
{
  const local = fakeLocal();
  local.setItem(sp.STYLE_PROFILE_KEY, 'NUR-LOCAL');
  const store = sp.createRoamingStyleStore(() => undefined, () => local);
  assert(store.read() === 'NUR-LOCAL', '2b localStorage-Fallback');
}
// 2c: persist schreibt BEIDE Speicher + saveAsync; read liefert es zurueck.
{
  const office = fakeOffice();
  const local = fakeLocal();
  const store = sp.createRoamingStyleStore(() => office, () => local);
  store.persist('Mein Stil');
  assert(office._map.get(sp.STYLE_PROFILE_KEY) === 'Mein Stil'
    && local.getItem(sp.STYLE_PROFILE_KEY) === 'Mein Stil'
    && office._savedCount() === 1, '2c persist schreibt Roaming + Local + saveAsync');
  assert(store.read() === 'Mein Stil', '2c read nach persist');
}
// 2d: persist('') loescht beide Speicher.
{
  const office = fakeOffice({ [sp.STYLE_PROFILE_KEY]: 'alt' });
  const local = fakeLocal();
  local.setItem(sp.STYLE_PROFILE_KEY, 'alt');
  const store = sp.createRoamingStyleStore(() => office, () => local);
  store.persist('');
  assert(!office._map.has(sp.STYLE_PROFILE_KEY) && local.getItem(sp.STYLE_PROFILE_KEY) === null,
    '2d Leeres Profil loescht beide Speicher');
  assert(store.read() === '', '2d read nach Loeschen -> leer');
}
// 2e: fehlertolerant -- werfende Quellen crashen nie.
{
  const store = sp.createRoamingStyleStore(
    () => { throw new Error('kein Office'); },
    () => { throw new Error('kein localStorage'); }
  );
  let threw = false;
  try { store.persist('x'); if (store.read() !== '') threw = true; } catch { threw = true; }
  assert(!threw, '2e werfende Speicher-Quellen -> kein Crash, read=\'\'');
}

// --------------------------------------------------------------------------- //
console.log('\n[3] callDraft uebernimmt stil_profil in den /draft-Payload');
const bc = require(path.join(DIST, 'backendClient.js'));

async function captureDraftBody(req) {
  let captured = null;
  await bc.callDraft(req, {
    fetchImpl: async (_url, init) => {
      captured = JSON.parse(init.body);
      return { ok: true, status: 200, json: async () => ({}) };
    },
    backendConfigured: () => false,
    baseUrl: 'https://backend.test',
    retryDelaysMs: [],
  });
  return captured;
}

(async () => {
  const mail = { von: 'k@x.de', betreff: 'B', body: 'T' };
  const options = { ton: 'sachlich', laenge: 'mittel', sprache: 'de', varianten: 1, mode: 'reply' };

  const withStyle = await captureDraftBody({ mail, options, stil_profil: 'Du-Form, kurze Saetze' });
  assert(withStyle.stil_profil === 'Du-Form, kurze Saetze', '3a stil_profil 1:1 im Payload');

  const withoutStyle = await captureDraftBody({ mail, options });
  assert(!('stil_profil' in withoutStyle) || withoutStyle.stil_profil === undefined,
    '3b ohne Profil KEIN stil_profil-Feld im Payload');

  // ------------------------------------------------------------------------- //
  console.log('\n[4] Statische Invariante: UI-Limit <= Backend-max_length (6000)');
  assert(sp.MAX_STYLE_PROFILE_CHARS <= 6000,
    `4a MAX_STYLE_PROFILE_CHARS (${sp.MAX_STYLE_PROFILE_CHARS}) <= 6000`);

  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Schreibstil-Proofs gruen');
})().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
