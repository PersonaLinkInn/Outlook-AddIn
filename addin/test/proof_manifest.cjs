/* eslint-disable no-console */
/**
 * proof_manifest.cjs -- Nachweis der ADDIN_HOST-Substitution (addin-developer / WS-B).
 *
 * Prueft OHNE Outlook:
 *   1) ADDIN_HOST=meinhost.example.com -> generierte Manifeste enthalten den Host
 *      und KEIN "localhost" und KEINEN Platzhalter __ADDIN_HOST__.
 *   2) Default (kein ADDIN_HOST) -> "localhost:3000".
 *   3) Voll-URL-Eingabe (https://host/) -> Schema/Slash werden gestrippt.
 *   4) GUID ff38b235-... (kanonisch seit 2026-07-03) bleibt in beiden Faellen unveraendert.
 *   5) Stubs public/privacy.html + public/tos.html existieren.
 *   6) Template wickelt das DEV-OVERRIDE in die isDev-EJS-Bedingung
 *      (-> im Prod-Build nicht ausgeliefert).
 *
 * Generiert in ein Temp-Verzeichnis -> die echten Manifeste werden NICHT angefasst.
 * Exit-Code != 0 bei jedem Fehlschlag.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const ADDIN_DIR = path.join(__dirname, '..');
const { generate, substitute, resolveHost, PLACEHOLDER } = require(path.join(
  ADDIN_DIR,
  'scripts',
  'build-manifest.cjs'
));

const GUID = 'ff38b235-7328-4ed1-b327-373c6b42a48b';

let failures = 0;
function ok(name) {
  console.log(`  PASS  ${name}`);
}
function fail(name, detail) {
  failures++;
  console.log(`  FAIL  ${name}  -- ${detail || ''}`);
}
function assert(cond, name, detail) {
  if (cond) ok(name);
  else fail(name, detail);
}

function genInto(host) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'manifest-proof-'));
  generate(host, dir);
  return {
    dir,
    xml: fs.readFileSync(path.join(dir, 'manifest.xml'), 'utf8'),
    json: fs.readFileSync(path.join(dir, 'manifest.json'), 'utf8'),
  };
}

console.log('\n[1] Substitution mit ADDIN_HOST=meinhost.example.com');
{
  const HOST = 'meinhost.example.com';
  const { xml, json } = genInto(HOST);

  assert(xml.includes(HOST), '1a manifest.xml enthaelt meinhost.example.com');
  assert(json.includes(HOST), '1b manifest.json enthaelt meinhost.example.com');
  assert(!/localhost/.test(xml), '1c manifest.xml enthaelt KEIN localhost');
  assert(!/localhost/.test(json), '1d manifest.json enthaelt KEIN localhost');
  assert(!xml.includes(PLACEHOLDER), '1e manifest.xml enthaelt KEINEN Platzhalter');
  assert(!json.includes(PLACEHOLDER), '1f manifest.json enthaelt KEINEN Platzhalter');

  // Konkrete host-abhaengige Felder
  assert(xml.includes(`https://${HOST}/taskpane.html`), '1g xml SourceLocation/Taskpane.Url auf Host');
  assert(xml.includes(`<AppDomain>${HOST}</AppDomain>`), '1h xml AppDomain = Host ohne Schema');
  assert(xml.includes(`https://${HOST}/assets/icon-80.png`), '1i xml Icon-URLs auf Host');
  assert(json.includes(`"https://${HOST}/taskpane.html"`), '1j json code.page auf Host');
  assert(json.includes(`"validDomains": ["${HOST}"]`), '1k json validDomains = Host ohne Schema');
  assert(json.includes(`https://${HOST}/privacy.html`), '1l json privacyUrl auf Host');
  assert(json.includes(`https://${HOST}/tos.html`), '1m json termsOfUseUrl auf Host');

  assert(xml.includes(GUID), '1n GUID in manifest.xml unveraendert');
  assert(json.includes(`"id": "${GUID}"`), '1o GUID(id) in manifest.json unveraendert');
}

console.log('\n[2] Default (kein ADDIN_HOST) -> localhost:3000');
{
  // Leerer String erzwingt im resolveHost deterministisch den Default,
  // unabhaengig davon ob die Umgebung gerade ADDIN_HOST gesetzt hat.
  const { xml, json } = genInto('');
  assert(xml.includes('https://localhost:3000/taskpane.html'), '2a xml Default localhost:3000');
  assert(json.includes('https://localhost:3000/taskpane.html'), '2b json Default localhost:3000');
  assert(!xml.includes(PLACEHOLDER), '2c xml ohne Platzhalter');
  assert(!json.includes(PLACEHOLDER), '2d json ohne Platzhalter');
  assert(xml.includes(GUID) && json.includes(GUID), '2e GUID im Default unveraendert');
}

console.log('\n[3] Voll-URL-Eingabe -> Schema/Slash gestrippt');
{
  assert(resolveHost('https://host.example.net/') === 'host.example.net', '3a resolveHost strippt https:// und /');
  assert(resolveHost('HTTP://Host.Example.net') === 'Host.Example.net', '3b resolveHost strippt http:// (case-insensitive)');
  assert(substitute(`x ${PLACEHOLDER} y`, 'abc') === 'x abc y', '3c substitute ersetzt Platzhalter');
}

console.log('\n[4] Stubs vorhanden');
{
  assert(fs.existsSync(path.join(ADDIN_DIR, 'public', 'privacy.html')), '4a public/privacy.html existiert');
  assert(fs.existsSync(path.join(ADDIN_DIR, 'public', 'tos.html')), '4b public/tos.html existiert');
}

console.log('\n[5] DEV-OVERRIDE prod-sauber (Template-Guard)');
{
  const tpl = fs.readFileSync(path.join(ADDIN_DIR, 'src', 'taskpane.html'), 'utf8');
  assert(
    /<%\s*if\s*\(\s*htmlWebpackPlugin\.options\.isDev\s*\)\s*{\s*%>/.test(tpl),
    '5a taskpane.html wickelt Override in isDev-EJS-Bedingung'
  );
  // Der Override-Global liegt INNERHALB der Bedingung (vor dem schliessenden <% } %>).
  // WICHTIG (Fix 2026-09-05): Es gibt MEHRERE isDev-Bedingungen im Template -- seit
  // 2026-08-25 auch eine in der CSP-Meta ('unsafe-inline' nur im Dev-Build). Die
  // frühere Fassung ankerte auf dem ERSTEN isDev-Vorkommen und mass daher gegen den
  // CSP-Block: der Check war seitdem still rot, unabhaengig vom Override. Jetzt wird
  // auf die Bedingung geankert, die den Override TATSAECHLICH umschliesst.
  const idxGlobal = tpl.indexOf('__EMAILASSISTANT_BACKEND_URL__');
  const openRe = /<%\s*if\s*\(\s*htmlWebpackPlugin\.options\.isDev\s*\)\s*{\s*%>/g;
  let idxIf = -1;
  for (let m = openRe.exec(tpl); m; m = openRe.exec(tpl)) {
    if (m.index < idxGlobal) idxIf = m.index;   // letzte oeffnende Bedingung davor
    else break;
  }
  const idxEnd = tpl.indexOf('<% }', idxGlobal); // erstes Schliessen danach
  assert(
    idxGlobal > 0 && idxIf > -1 && idxEnd > idxGlobal,
    '5b Override-Global steht innerhalb der isDev-Bedingung'
  );
}

console.log('');
if (failures > 0) {
  console.log(`RESULT: ${failures} FEHLER`);
  process.exit(1);
}
console.log('RESULT: alle Manifest-Proofs gruen');
