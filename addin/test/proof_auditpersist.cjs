/* eslint-disable no-console */
/**
 * proof_auditpersist.cjs -- headless Nachweis der Audit-Persistenz (T3, 2026-07-07).
 *
 * Schliesst Phase-2-Fund #3 / Phase-3-Fund #2 nachweisbar:
 *   [1] loadAuditLog/saveAuditLog: Roundtrip, Kappung (letzte MAX), Muell -> [],
 *       fehlender/werfender Storage -> kein Crash.
 *   [2] ReleaseGate: Historie restaurierbar + onLogChanged feuert; eine
 *       FREIGABE wird NIE restauriert (No-Auto-Send unveraendert).
 *   [3] TaskConfirmationGate: Historie restaurierbar; BESTAETIGUNGEN werden
 *       NIE restauriert (No-Auto-Create unveraendert).
 *   [4] Datenminimierung: persistiertes JSON enthaelt keinen Klartext-Entwurf.
 *
 * Voraussetzung: `npx tsc --outDir dist-test` (laeuft in `npm run proof`).
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');
const ap = require(path.join(DIST, 'auditPersist.js'));
const { ReleaseGate } = require(path.join(DIST, 'fourEyes.js'));
const { TaskConfirmationGate } = require(path.join(DIST, 'crmConfirm.js'));

let failures = 0;
const ok = (n) => console.log(`  PASS  ${n}`);
const fail = (n, d) => {
  failures++;
  console.log(`  FAIL  ${n}  -- ${d || 'Bedingung nicht erfuellt'}`);
};
const assert = (c, n, d) => (c ? ok(n) : fail(n, d));

function fakeLocal() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
    _map: m,
  };
}

// --------------------------------------------------------------------------- //
console.log('\n[1] loadAuditLog/saveAuditLog');
{
  const local = fakeLocal();
  const log = [{ approver: 'A', timestampIso: 't', draftHash: 'h', surface: 'reply' }];
  ap.saveAuditLog(ap.AUDIT_KEY_APPROVALS, log, local);
  const back = ap.loadAuditLog(ap.AUDIT_KEY_APPROVALS, local);
  assert(back.length === 1 && back[0].approver === 'A', '1a Roundtrip');
}
{
  const local = fakeLocal();
  const many = Array.from({ length: ap.MAX_AUDIT_ENTRIES + 50 },
    (_, i) => ({ approver: `A${i}`, timestampIso: 't', draftHash: 'h' }));
  ap.saveAuditLog('k', many, local);
  const back = ap.loadAuditLog('k', local);
  assert(back.length === ap.MAX_AUDIT_ENTRIES, '1b Kappung auf MAX_AUDIT_ENTRIES');
  assert(back[back.length - 1].approver === `A${ap.MAX_AUDIT_ENTRIES + 49}`,
    '1c die LETZTEN Eintraege bleiben erhalten');
}
{
  const local = fakeLocal();
  local.setItem('k', 'kein json');
  assert(ap.loadAuditLog('k', local).length === 0, '1d Muell -> leeres Log');
  local.setItem('k', '{"kein":"array"}');
  assert(ap.loadAuditLog('k', local).length === 0, '1e Nicht-Array -> leeres Log');
  assert(ap.loadAuditLog('k', null).length === 0, '1f null-Storage -> leeres Log');
  let threw = false;
  try {
    ap.saveAuditLog('k', [], { setItem() { throw new Error('voll'); }, getItem: () => null, removeItem() {} });
  } catch { threw = true; }
  assert(!threw, '1g werfender Storage -> saveAuditLog wirft nie');
}

// --------------------------------------------------------------------------- //
console.log('\n[2] ReleaseGate: Historie restaurieren, Freigabe NIE restaurieren');
{
  const restored = [{ approver: 'Alt', timestampIso: '2026-07-01T00:00:00Z',
                      draftHash: 'djb2:x:1', surface: 'reply' },
                    { kaputt: true }];               // wird form-validiert verworfen
  const changes = [];
  const gate = new ReleaseGate(restored, (log) => changes.push(log.length));
  assert(gate.getAuditLog().length === 1 && gate.getAuditLog()[0].approver === 'Alt',
    '2a Historie restauriert (invalide Eintraege gefiltert)');
  assert(gate.isApproved() === false, '2b restaurierte Historie ist KEINE Freigabe');
  let blocked = false;
  gate.insert(async () => {}, 'text').catch(() => { blocked = true; });
  // insert ist async -- Ergebnis unten in [4] gesammelt geprueft via Promise.
  gate.setPending('Neuer Entwurf');
  gate.approve('Neu', 'Neuer Entwurf', 'reply');
  assert(changes.length === 1 && changes[0] === 2,
    '2c onLogChanged feuert mit vollem Log (restauriert + neu)');
  setTimeout(() => assert(blocked, '2d insert ohne frische Freigabe bleibt blockiert'), 0);
}

// --------------------------------------------------------------------------- //
console.log('\n[3] TaskConfirmationGate: Historie restaurieren, Bestaetigung NIE');
{
  const restored = [{ taskId: 't-0', approver: 'Alt', timestampIso: 't',
                      taskHash: 'djb2:y:1', listId: 'L1', listName: 'Liste' }];
  const changes = [];
  const gate = new TaskConfirmationGate(restored, (log) => changes.push(log.length));
  assert(gate.getAuditLog().length === 1, '3a Historie restauriert');
  assert(gate.isConfirmed('t-0', 'Titel', undefined, 'L1') === false,
    '3b restaurierte Historie ist KEINE Bestaetigung (No-Auto-Create)');
  gate.confirm('t-1', 'Neu', 'Titel', undefined, 'L2', 'Liste 2');
  assert(changes.length === 1 && changes[0] === 2, '3c onLogChanged feuert (2 Eintraege)');
}

// --------------------------------------------------------------------------- //
console.log('\n[4] Datenminimierung: kein Klartext im persistierten JSON');
{
  const local = fakeLocal();
  const gate = new ReleaseGate([], (log) => ap.saveAuditLog(ap.AUDIT_KEY_APPROVALS, log, local));
  const GEHEIM = 'Streng vertraulicher Entwurfstext mit Kundendaten';
  gate.setPending(GEHEIM);
  gate.approve('Pruefer', GEHEIM, 'reply');
  const raw = local.getItem(ap.AUDIT_KEY_APPROVALS) || '';
  assert(raw.length > 0, '4a Log wurde persistiert');
  assert(!raw.includes('vertraulich') && !raw.includes('Kundendaten'),
    '4b persistiertes JSON enthaelt KEINEN Entwurfs-Klartext (nur Hash)');
}

setTimeout(() => {
  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Audit-Persistenz-Proofs gruen');
}, 10);
