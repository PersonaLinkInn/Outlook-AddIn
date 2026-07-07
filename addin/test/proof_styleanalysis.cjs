/* eslint-disable no-console */
/**
 * proof_styleanalysis.cjs -- headless Nachweis der Schreibstil-Analyse aus
 * gesendeten Mails (T15). Kern ist die DSGVO-Anonymisierung, die VOR jedem
 * Versand ans Backend greift.
 *
 *   [1] anonymizeText: E-Mail/URL/Telefon -> Platzhalter.
 *   [2] redactNames: Anzeigenamen (voll + Token) -> [Name].
 *   [3] buildStyleSamples: Graph-Mails -> anonyme Proben; Menge/Groesse gekappt;
 *       KEINE Roh-PII in der Ausgabe.
 *   [4] callStyleProfile: sendet GENAU die Proben an /style-profile.
 *
 * Voraussetzung: `npx tsc --outDir dist-test` (laeuft in `npm run proof`).
 */
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist-test');
const sa = require(path.join(DIST, 'styleAnalysis.js'));
const bc = require(path.join(DIST, 'backendClient.js'));

let failures = 0;
const ok = (n) => console.log(`  PASS  ${n}`);
const fail = (n, d) => {
  failures++;
  console.log(`  FAIL  ${n}  -- ${d || 'Bedingung nicht erfuellt'}`);
};
const assert = (c, n, d) => (c ? ok(n) : fail(n, d));

// --------------------------------------------------------------------------- //
console.log('\n[1] anonymizeText: strukturierte Identifier');
{
  const t = 'Schreiben Sie an max.mustermann@firma.de oder 0170 1234567, Infos: https://firma.de/x';
  const a = sa.anonymizeText(t);
  assert(!a.includes('max.mustermann@firma.de') && a.includes('[E-Mail]'), '1a E-Mail redigiert');
  assert(!a.includes('0170 1234567') && a.includes('[Telefon]'), '1b Telefon redigiert');
  assert(!a.includes('https://firma.de/x') && a.includes('[Link]'), '1c URL redigiert');
}

// --------------------------------------------------------------------------- //
console.log('\n[2] redactNames: Anzeigenamen (voll + Token)');
{
  const t = 'Hallo Max Mustermann, danke. Gruss an Mustermann. Ihr Erika Beispiel';
  const a = sa.redactNames(t, ['Max Mustermann', 'Erika Beispiel']);
  assert(!a.includes('Max Mustermann') && !a.includes('Mustermann'), '2a voller Name + Token weg');
  assert(!a.includes('Erika') && !a.includes('Beispiel'), '2b zweiter Name weg');
  assert(a.includes('[Name]'), '2c Platzhalter gesetzt');
  // Kurz-Token (<3) werden nicht redigiert (kein Wort-Zerfall).
  assert(sa.redactNames('Wir treffen uns', ['Wir']).includes('[Name]'), '2d 3-Zeichen-Token greift');
}

// --------------------------------------------------------------------------- //
console.log('\n[3] buildStyleSamples: Anonymisierung end-to-end, Kappung');
{
  const msgs = [
    {
      subject: 'Angebot fuer Herrn Schmidt',
      body: { content: 'Sehr geehrter Herr Schmidt, erreichbar unter chef@kunde.de. MfG Anna Weber' },
      from: { emailAddress: { name: 'Anna Weber', address: 'anna@uns.de' } },
      toRecipients: [{ emailAddress: { name: 'Herr Schmidt', address: 'chef@kunde.de' } }],
    },
    { subject: '', body: { content: '   ' } },           // leer -> ausgelassen
  ];
  const out = sa.buildStyleSamples(msgs);
  assert(out.length === 1, '3a leere Mail ausgelassen');
  const blob = out.join('\n');
  assert(!blob.includes('chef@kunde.de') && !blob.includes('anna@uns.de'), '3b keine Adressen in Proben');
  assert(!blob.includes('Schmidt') && !blob.includes('Anna') && !blob.includes('Weber'),
    '3c keine Anzeigenamen in Proben');
  assert(blob.includes('[Name]') && blob.includes('[E-Mail]'), '3d Platzhalter vorhanden');
  assert(blob.includes('Betreff:'), '3e Betreff (anonymisiert) enthalten');
}
{
  const many = Array.from({ length: sa.MAX_SAMPLES + 15 }, (_, i) => ({
    subject: `S${i}`, body: { content: `Mail Nummer ${i}` },
  }));
  assert(sa.buildStyleSamples(many).length === sa.MAX_SAMPLES, '3f Probenzahl auf MAX_SAMPLES gekappt');
  const huge = [{ subject: '', body: { content: 'A'.repeat(sa.MAX_SAMPLE_CHARS + 400) } }];
  assert(sa.buildStyleSamples(huge)[0].length <= sa.MAX_SAMPLE_CHARS, '3g Proben-Laenge gekappt');
}

// --------------------------------------------------------------------------- //
console.log('\n[4] callStyleProfile sendet die Proben an /style-profile');
(async () => {
  let captured = null;
  let url = '';
  const resp = await bc.callStyleProfile(
    { samples: ['anonyme Probe 1', 'anonyme Probe 2'], sprache: 'de' },
    {
      fetchImpl: async (u, init) => {
        url = u;
        captured = JSON.parse(init.body);
        return { ok: true, status: 200, json: async () => ({ ki_generiert: true, stil_profil: 'P', analysierte: 2 }) };
      },
      backendConfigured: () => false,
      baseUrl: 'https://backend.test',
      retryDelaysMs: [],
    }
  );
  assert(/\/style-profile$/.test(url), '4a Aufruf geht an /style-profile', url);
  assert(Array.isArray(captured.samples) && captured.samples.length === 2, '4b samples im Payload');
  assert(captured.sprache === 'de', '4c sprache im Payload');
  assert(resp.analysierte === 2 && resp.stil_profil === 'P', '4d Response gemappt');

  console.log('');
  if (failures > 0) {
    console.log(`RESULT: ${failures} FEHLER`);
    process.exit(1);
  }
  console.log('RESULT: alle Schreibstil-Analyse-Proofs gruen');
})().catch((e) => {
  console.error('Proof-Runner-Absturz:', e);
  process.exit(2);
});
