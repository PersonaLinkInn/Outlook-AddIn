/* eslint-disable no-console */
/**
 * proof_signature.cjs -- headless Nachweis: der KI-Entwurf uebernimmt IMMER die
 * bisherige Signatur (2026-07-07).
 *
 *   [1] normalizeSignature: CRLF->LF, trim, Kappung.
 *   [2] Store: Roaming bevorzugt, localStorage-Fallback, persist/loeschen, robust.
 *   [3] extractSignatureFromSent: Grussformel-Erkennung + haeufigster Block.
 *   [4] appendSignature (idempotent) + stripSignature (Gegenstueck).
 *   [5] callDraft sendet signatur_vorhanden.
 *
 * Voraussetzung: `npx tsc --outDir dist-test` (laeuft in `npm run proof`).
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');
const sig = require(path.join(DIST, 'signature.js'));
const bc = require(path.join(DIST, 'backendClient.js'));

let failures = 0;
const ok = (n) => console.log(`  PASS  ${n}`);
const fail = (n, d) => {
  failures++;
  console.log(`  FAIL  ${n}  -- ${d || 'Bedingung nicht erfuellt'}`);
};
const assert = (c, n, d) => (c ? ok(n) : fail(n, d));

// --------------------------------------------------------------------------- //
console.log('\n[1] normalizeSignature');
assert(sig.normalizeSignature('  A \r\nB  ') === 'A\nB', '1a CRLF->LF + trim');
assert(sig.normalizeSignature(null) === '', '1b null -> leer');
assert(sig.normalizeSignature('x'.repeat(sig.MAX_SIGNATURE_CHARS + 50)).length === sig.MAX_SIGNATURE_CHARS,
  '1c Kappung auf MAX_SIGNATURE_CHARS');

// --------------------------------------------------------------------------- //
console.log('\n[2] createRoamingSignatureStore');
function fakeLocal() {
  const m = new Map();
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), _map: m };
}
function fakeOffice(init) {
  const m = new Map(Object.entries(init || {}));
  let saved = 0;
  return { context: { roamingSettings: { get: (k) => m.get(k), set: (k, v) => m.set(k, v), remove: (k) => m.delete(k), saveAsync: (cb) => { saved++; cb(); } } }, _map: m, _saved: () => saved };
}
{
  const office = fakeOffice({ [sig.SIGNATURE_KEY]: 'AUS-ROAMING' });
  const local = fakeLocal(); local.setItem(sig.SIGNATURE_KEY, 'AUS-LOCAL');
  assert(sig.createRoamingSignatureStore(() => office, () => local).read() === 'AUS-ROAMING', '2a Roaming-Vorrang');
}
{
  const local = fakeLocal(); local.setItem(sig.SIGNATURE_KEY, 'NUR-LOCAL');
  assert(sig.createRoamingSignatureStore(() => undefined, () => local).read() === 'NUR-LOCAL', '2b localStorage-Fallback');
}
{
  const office = fakeOffice(); const local = fakeLocal();
  const store = sig.createRoamingSignatureStore(() => office, () => local);
  store.persist('Meine Signatur');
  assert(office._map.get(sig.SIGNATURE_KEY) === 'Meine Signatur' && local.getItem(sig.SIGNATURE_KEY) === 'Meine Signatur' && office._saved() === 1, '2c persist schreibt beide + saveAsync');
  store.persist('');
  assert(!office._map.has(sig.SIGNATURE_KEY) && local.getItem(sig.SIGNATURE_KEY) === null, '2d leer loescht beide');
}
{
  const store = sig.createRoamingSignatureStore(() => { throw new Error('x'); }, () => { throw new Error('y'); });
  let threw = false;
  try { store.persist('z'); if (store.read() !== '') threw = true; } catch { threw = true; }
  assert(!threw, '2e werfende Quellen -> kein Crash');
}

// --------------------------------------------------------------------------- //
console.log('\n[3] extractSignatureFromSent');
{
  const S = 'Mit freundlichen Grüßen\nMax Mustermann\nMuster Bau GmbH';
  const msgs = [
    { body: { content: `Sehr geehrte Damen und Herren, anbei das Angebot.\n\n${S}` } },
    { body: { content: `Danke fuer Ihre Nachricht.\n\n${S}` } },
    { body: { content: `Kurze Rueckfrage noch.\n\nViele Grüße\nMax` } },
  ];
  const detected = sig.extractSignatureFromSent(msgs);
  assert(detected.includes('Max Mustermann') && detected.startsWith('Mit freundlichen'),
    '3a haeufigster Signatur-Block erkannt (ab Grussformel)', detected);
  assert(sig.extractSignatureFromSent([]) === '', '3b leere Eingabe -> leer');
  // Ohne Grussformel: letzte nicht-leere Zeilen als Fallback.
  const fallback = sig.extractSignatureFromSent([{ body: { content: 'Text ohne Gruss\nNur eine Zeile' } }]);
  assert(fallback.includes('Nur eine Zeile'), '3c Fallback ohne Grussformel');
}

// --------------------------------------------------------------------------- //
console.log('\n[4] appendSignature / stripSignature');
{
  const S = 'Mit freundlichen Grüßen\nMax';
  const body = 'Danke, gerne.';
  const withSig = sig.appendSignature(body, S);
  assert(withSig === `${body}\n\n${S}`, '4a append mit Leerzeile');
  assert(sig.appendSignature(withSig, S) === withSig, '4b idempotent (kein Doppel)');
  assert(sig.appendSignature(body, '') === body, '4c leere Signatur -> unveraendert');
  assert(sig.stripSignature(withSig, S) === body, '4d strip entfernt Signatur wieder');
  assert(sig.stripSignature(body, S) === body, '4e strip ohne Signatur -> unveraendert');
}

// --------------------------------------------------------------------------- //
console.log('\n[5] callDraft sendet signatur_vorhanden');
(async () => {
  let captured = null;
  await bc.callDraft(
    {
      mail: { von: 'k@x.de', betreff: 'B', body: 'T' },
      options: { ton: 'sachlich', laenge: 'mittel', sprache: 'de', varianten: 1, mode: 'reply' },
      signatur_vorhanden: true,
    },
    {
      fetchImpl: async (_u, init) => { captured = JSON.parse(init.body); return { ok: true, status: 200, json: async () => ({}) }; },
      backendConfigured: () => false, baseUrl: 'https://backend.test', retryDelaysMs: [],
    }
  );
  assert(captured.signatur_vorhanden === true, '5a signatur_vorhanden im /draft-Payload');

  console.log('');
  if (failures > 0) { console.log(`RESULT: ${failures} FEHLER`); process.exit(1); }
  console.log('RESULT: alle Signatur-Proofs gruen');
})().catch((e) => { console.error('Proof-Runner-Absturz:', e); process.exit(2); });
