/* eslint-disable no-console */
/**
 * build-manifest.cjs -- Manifest-Host-Substitution (addin-developer / WS-B).
 *
 * Single Source of Truth fuer den Add-in-Host ist die env-Variable ADDIN_HOST.
 * Diese Datei ersetzt den Platzhalter __ADDIN_HOST__ in den Templates
 *   manifest.template.xml  -> manifest.xml
 *   manifest.template.json -> manifest.json
 * durch den Host OHNE Schema (z. B. "localhost:3000" oder
 * "emailassistdevweb123.z1.web.core.windows.net").
 *
 * Aufloesung:  ADDIN_HOST (env)  ->  Default "localhost:3000".
 * Default haelt den Dev-Sideload identisch (npm start / npm run build ohne env).
 *
 * Aufruf:
 *   node scripts/build-manifest.cjs                 # Default-Host
 *   ADDIN_HOST=meinhost.example.com node scripts/build-manifest.cjs
 *
 * Wird von `npm run build` und `npm start` VOR webpack ausgefuehrt, damit die
 * frisch generierte manifest.xml/manifest.json ins dist kopiert werden kann.
 *
 * GUID/Id bleibt unveraendert (steht nur im Template, kein Platzhalter).
 */
const fs = require('fs');
const path = require('path');

const PLACEHOLDER = '__ADDIN_HOST__';
const DEFAULT_HOST = 'localhost:3000';
const ADDIN_DIR = path.join(__dirname, '..');

const JOBS = [
  ['manifest.template.xml', 'manifest.xml'],
  ['manifest.template.json', 'manifest.json'],
];

/** Host normalisieren: Schema + abschliessende Slashes entfernen. */
function resolveHost(explicit) {
  const raw = (explicit !== undefined ? explicit : process.env.ADDIN_HOST) || DEFAULT_HOST;
  return String(raw)
    .trim()
    .replace(/^https?:\/\//i, '')
    .replace(/\/+$/, '');
}

/** Reine String-Substitution -- ersetzt ALLE Vorkommen des Platzhalters. */
function substitute(content, host) {
  return content.split(PLACEHOLDER).join(host);
}

/**
 * Generiert die finalen Manifeste in outDir (Default: addin/).
 * Wirft, falls nach der Substitution noch ein Platzhalter verbleibt.
 * Gibt { host, written[] } zurueck.
 */
function generate(explicitHost, outDir) {
  const host = resolveHost(explicitHost);
  const target = outDir || ADDIN_DIR;
  const written = [];
  for (const [tpl, out] of JOBS) {
    const src = fs.readFileSync(path.join(ADDIN_DIR, tpl), 'utf8');
    const result = substitute(src, host);
    if (result.includes(PLACEHOLDER)) {
      throw new Error(`Platzhalter ${PLACEHOLDER} blieb in ${out} stehen.`);
    }
    const outPath = path.join(target, out);
    fs.writeFileSync(outPath, result);
    written.push(outPath);
  }
  return { host, written };
}

if (require.main === module) {
  const r = generate();
  console.log(`[build-manifest] ADDIN_HOST=${r.host}`);
  for (const f of r.written) console.log(`  wrote ${path.relative(ADDIN_DIR, f)}`);
}

module.exports = { substitute, resolveHost, generate, PLACEHOLDER, DEFAULT_HOST };
