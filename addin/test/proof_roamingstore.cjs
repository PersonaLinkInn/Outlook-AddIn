/* eslint-disable no-console */
/**
 * proof_roamingstore.cjs -- headless Nachweis der sitzungsübergreifenden
 * Persistenz (Goal 1). Kern: saveAsync wird AUSGEWERTET und bei Fehler EINMAL
 * erneut versucht (gegen still verlorene Einstellungen), plus doppelte
 * Speicherung (Roaming geräteübergreifend + localStorage-Fallback).
 *
 * Voraussetzung: `npx tsc --outDir dist-test` (laeuft in `npm run proof`).
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');
const rs = require(path.join(DIST, 'roamingStore.js'));

let failures = 0;
const ok = (n) => console.log(`  PASS  ${n}`);
const fail = (n, d) => {
  failures++;
  console.log(`  FAIL  ${n}  -- ${d || 'Bedingung nicht erfuellt'}`);
};
const assert = (c, n, d) => (c ? ok(n) : fail(n, d));

const KEY = 'emailassistant.test';
const norm = (v) => String(v ?? '').trim();

function fakeLocal() {
  const m = new Map();
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), _map: m };
}
// Fake-Roaming mit steuerbarem saveAsync-Ergebnis + Zähler.
function fakeOffice(saveResults = []) {
  const m = new Map();
  let saveCalls = 0;
  return {
    _office: {
      context: {
        roamingSettings: {
          get: (k) => m.get(k),
          set: (k, v) => m.set(k, v),
          remove: (k) => m.delete(k),
          saveAsync: (cb) => {
            const status = saveResults[saveCalls] ?? 'succeeded';
            saveCalls++;
            cb({ status });
          },
        },
      },
    },
    _map: m,
    _saveCalls: () => saveCalls,
  };
}

// --------------------------------------------------------------------------- //
console.log('\n[1] Roundtrip + doppelte Speicherung (Roaming + localStorage)');
{
  const office = fakeOffice();
  const local = fakeLocal();
  const store = rs.createRoamingStore(KEY, norm, () => office._office, () => local);
  store.persist('Wert A');
  assert(office._map.get(KEY) === 'Wert A' && local.getItem(KEY) === 'Wert A',
    '1a persist schreibt Roaming UND localStorage');
  assert(store.read() === 'Wert A', '1b read liefert den Wert (sitzungsübergreifend)');
  assert(office._saveCalls() === 1, '1c saveAsync bei Erfolg genau 1x');
}

// --------------------------------------------------------------------------- //
console.log('\n[2] saveAsync-Fehler -> EINMAL Retry (kein stiller Verlust)');
{
  const office = fakeOffice(['failed', 'succeeded']); // 1. Versuch scheitert
  const local = fakeLocal();
  const store = rs.createRoamingStore(KEY, norm, () => office._office, () => local);
  store.persist('Wert B');
  assert(office._saveCalls() === 2, '2a fehlgeschlagenes saveAsync wird 1x erneut versucht');
  assert(office._map.get(KEY) === 'Wert B', '2b Wert nach Retry im Roaming');
}
{
  const office = fakeOffice(['failed', 'failed']); // beide scheitern -> genau 1 Retry, kein Endlos
  const store = rs.createRoamingStore(KEY, norm, () => office._office, () => fakeLocal());
  store.persist('Wert C');
  assert(office._saveCalls() === 2, '2c bei dauerhaftem Fehler max. 1 Retry (kein Endlos-Loop)');
}

// --------------------------------------------------------------------------- //
console.log('\n[3] Fallback-Schichten');
{
  // Ohne Roaming -> nur localStorage; read holt aus localStorage.
  const local = fakeLocal();
  const store = rs.createRoamingStore(KEY, norm, () => undefined, () => local);
  store.persist('nur lokal');
  assert(local.getItem(KEY) === 'nur lokal' && store.read() === 'nur lokal', '3a localStorage-Fallback ohne Roaming');
}
{
  // Roaming hat Vorrang vor localStorage beim Lesen (geräteübergreifend).
  const office = fakeOffice(); office._map.set(KEY, 'aus-roaming');
  const local = fakeLocal(); local.setItem(KEY, 'aus-local');
  const store = rs.createRoamingStore(KEY, norm, () => office._office, () => local);
  assert(store.read() === 'aus-roaming', '3b Roaming-Vorrang beim Lesen');
}
{
  // persist('') löscht beide Schichten.
  const office = fakeOffice(); office._map.set(KEY, 'x');
  const local = fakeLocal(); local.setItem(KEY, 'x');
  const store = rs.createRoamingStore(KEY, norm, () => office._office, () => local);
  store.persist('');
  assert(!office._map.has(KEY) && local.getItem(KEY) === null, '3c leerer Wert löscht beide Schichten');
}

// --------------------------------------------------------------------------- //
console.log('\n[4] Fehlertoleranz -> nie Crash');
{
  const store = rs.createRoamingStore(KEY, norm,
    () => { throw new Error('kein Office'); },
    () => { throw new Error('kein localStorage'); });
  let threw = false;
  try { store.persist('z'); if (store.read() !== '') threw = true; } catch { threw = true; }
  assert(!threw, '4a werfende Quellen -> kein Crash, read=\'\'');
}

console.log('');
if (failures > 0) { console.log(`RESULT: ${failures} FEHLER`); process.exit(1); }
console.log('RESULT: alle RoamingStore-Proofs gruen');
