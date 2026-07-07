/* eslint-disable no-console */
/**
 * proof_eventcategorize.cjs -- headless Nachweis (Node) fuer die ereignisbasierte
 * Auto-Kategorisierung (Goal: Auto-Set + Auto-Change, deutsche Outlook-Kategorien).
 *
 * Voraussetzung: vorher `tsc --outDir dist-test` (npm run proof macht das).
 * Prueft OHNE Browser/Outlook den lokal beweisbaren Teil der DoD:
 *   1) Master-Kategorien: 9 deutsche Kategorien, KI-Praefix, korrekte Preset-Farben,
 *      idempotentes Anlegen (computeMasterCategoriesToCreate).
 *   2) Mapping /categorize -> GENAU EINE deutsche Kategorie (deterministische Praezedenz).
 *   3) Uebergangsregeln nach Versand (nextCategoryAfterSend / followUpTransition).
 *   4) KI-Kennzeichnung + Nicht-Ueberschreiben manueller Kategorien
 *      (isKiCategory / computeCategoriesToAdd / computeTransition).
 *   5) Statische Invariante: eventCategorize.ts ist Office-/DOM-/Netz-frei (rein testbar).
 *
 * Der scharfe Live-Weg (echte Outlook-Kategorie via LaunchEvent) braucht echtes Outlook +
 * M365 -> bewusst NICHT gemockt (User-/Deploy-Verifikationsschritt).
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
  console.log(`  FAIL  ${name}  -- ${detail || ''}`);
}
function assert(cond, name, detail) {
  if (cond) ok(name);
  else fail(name, detail);
}

const ec = require(path.join(DIST, 'eventCategorize.js'));

// --------------------------------------------------------------------------- //
console.log('\n[1] Master-Kategorien (deutsch, KI-Praefix, Preset-Farben, idempotent)');
{
  const cats = ec.masterCategories();
  assert(cats.length === 9, '1a genau 9 deutsche Master-Kategorien', `n=${cats.length}`);

  const keys = cats.map((c) => c.key);
  assert(new Set(keys).size === 9, '1b Kategorie-Keys eindeutig');

  const names = cats.map((c) => c.displayName);
  assert(new Set(names).size === 9, '1c Anzeigenamen eindeutig');
  assert(cats.every((c) => c.displayName.startsWith(ec.KI_KATEGORIE_PREFIX)), '1d jede Kategorie traegt KI-Praefix (EU AI Act)');
  assert(cats.every((c) => ec.isKiCategory(c.displayName)), '1e isKiCategory erkennt alle KI-Kategorien');

  // Erwartete Farb-/Preset-Zuordnung (aus Goal).
  const expect = {
    ZU_BEANTWORTEN: ['orange', 'Preset1', 'preset1'],
    BESPRECHUNG: ['rot', 'Preset0', 'preset0'],
    ZUR_KENNTNIS: ['blau', 'Preset7', 'preset7'],
    BENACHRICHTIGUNG: ['tuerkis', 'Preset5', 'preset5'],
    INTERNE_INFO: ['violett', 'Preset8', 'preset8'],
    WARTE_AUF_ANTWORT: ['gelb', 'Preset3', 'preset3'],
    MARKETING: ['gruen', 'Preset4', 'preset4'],
    ERLEDIGT: ['dunkelgruen', 'Preset19', 'preset19'],
    NACHFASSEN: ['hellblau', 'Preset10', 'preset10'],
  };
  let colorOk = true;
  for (const key of Object.keys(expect)) {
    const def = ec.getCategory(key);
    const [farbe, office, graph] = expect[key];
    if (def.farbe !== farbe || def.officeColor !== office || def.graphColor !== graph) {
      colorOk = false;
      fail(`1f Farb-Preset fuer ${key}`, `farbe=${def.farbe} office=${def.officeColor} graph=${def.graphColor}`);
    }
  }
  if (colorOk) ok('1f alle 9 Farb-/Preset-Zuordnungen korrekt (Office + Graph)');
  assert(cats.every((c) => /^Preset\d+$/.test(c.officeColor)), '1g Office-Farben sind gueltige Preset-Werte');
  assert(cats.every((c) => /^preset\d+$/.test(c.graphColor)), '1h Graph-Farben sind gueltige preset-Werte');

  // Idempotentes Anlegen
  const alle = names;
  assert(ec.computeMasterCategoriesToCreate(alle).length === 0, '1i alle vorhanden -> nichts anzulegen (idempotent)');
  assert(ec.computeMasterCategoriesToCreate([]).length === 9, '1j Postfach leer -> alle 9 anlegen');
  const teil = alle.slice(0, 7); // 2 fehlen
  assert(ec.computeMasterCategoriesToCreate(teil).length === 2, '1k nur fehlende Kategorien anlegen');
  // Eine manuelle Nutzer-Kategorie stoert das Anlegen nicht.
  assert(ec.computeMasterCategoriesToCreate(['Wichtig']).length === 9, '1l manuelle Kategorie beeinflusst KI-Anlage nicht');
}

// --------------------------------------------------------------------------- //
console.log('\n[2] Mapping /categorize -> GENAU EINE deutsche Kategorie');
{
  const cases = [
    // [beschreibung, categorizeResponse, erwarteterKey]
    ['Werbung/Newsletter -> Marketing', { kategorie: 'spam', antwort_noetig: false, labels: ['newsletter'] }, 'MARKETING'],
    ['Termin-Einladung -> Besprechung', { kategorie: 'bestandskunde', antwort_noetig: true, labels: ['termin', 'einladung'] }, 'BESPRECHUNG'],
    ['Meeting schlaegt Antwort-noetig -> Besprechung', { kategorie: 'erstanfrage', antwort_noetig: true, labels: ['meeting'] }, 'BESPRECHUNG'],
    ['Internes -> Interne Info', { kategorie: 'sonstiges', antwort_noetig: false, labels: ['intern'] }, 'INTERNE_INFO'],
    ['Kundenanfrage, Antwort noetig -> Zu beantworten', { kategorie: 'erstanfrage', antwort_noetig: true, labels: ['angebot'] }, 'ZU_BEANTWORTEN'],
    ['Reklamation, Antwort noetig -> Zu beantworten', { kategorie: 'reklamation', antwort_noetig: true, labels: ['garantie'] }, 'ZU_BEANTWORTEN'],
    ['System-Benachrichtigung -> Benachrichtigung', { kategorie: 'sonstiges', antwort_noetig: false, labels: ['no-reply', 'tracking'] }, 'BENACHRICHTIGUNG'],
    ['Nur zur Kenntnis -> Zur Kenntnis', { kategorie: 'lieferant', antwort_noetig: false, labels: ['info'] }, 'ZUR_KENNTNIS'],
    ['Leere Labels, keine Antwort -> Zur Kenntnis', { kategorie: 'sonstiges', antwort_noetig: false, labels: [] }, 'ZUR_KENNTNIS'],
  ];
  for (const [desc, res, expKey] of cases) {
    const got = ec.mapCategorizeToCategory(res);
    assert(got && got.key === expKey, `2 ${desc}`, `bekam ${got && got.key}`);
  }
  // Praezedenz: spam gewinnt auch bei antwort_noetig=true.
  const spamWins = ec.mapCategorizeToCategory({ kategorie: 'spam', antwort_noetig: true, labels: ['angebot'] });
  assert(spamWins.key === 'MARKETING', '2z spam hat Vorrang vor antwort_noetig');
  // Immer GENAU EINE Kategorie (nie null).
  assert(ec.mapCategorizeToCategory({}).key === 'ZUR_KENNTNIS', '2y robuster Default bei leerem Input');
}

// --------------------------------------------------------------------------- //
console.log('\n[3] Uebergangsregeln nach Bearbeitung (reine Funktionen)');
{
  assert(ec.nextCategoryAfterSend('ZU_BEANTWORTEN', { erwarteRueckantwort: false }).key === 'ERLEDIGT', '3a Antwort ohne Rueckfrage -> Erledigt');
  assert(ec.nextCategoryAfterSend('ZU_BEANTWORTEN', { erwarteRueckantwort: true }).key === 'WARTE_AUF_ANTWORT', '3b Antwort mit Rueckfrage -> Warte auf Antwort');
  assert(ec.nextCategoryAfterSend(null, { erwarteRueckantwort: false }).key === 'ERLEDIGT', '3c robust ohne Ausgangs-Zustand');
  assert(ec.followUpTransition('WARTE_AUF_ANTWORT').key === 'NACHFASSEN', '3d haengende Wartende -> Nachfassen');
  assert(ec.followUpTransition('ERLEDIGT') === null, '3e Erledigtes wird nicht nachgefasst');
}

// --------------------------------------------------------------------------- //
console.log('\n[4] KI-Kennzeichnung + Nicht-Ueberschreiben manueller Kategorien');
{
  assert(ec.isKiCategory('KI · Zu beantworten') === true, '4a isKiCategory erkennt KI-Kategorie');
  assert(ec.isKiCategory('Wichtig') === false, '4b isKiCategory: manuelle Kategorie ist KEINE KI-Kategorie');

  const desired = ec.getCategory('ZU_BEANTWORTEN');
  // Neu (nur manuelle Kategorie vorhanden) -> KI-Kategorie ergaenzen.
  assert(JSON.stringify(ec.computeCategoriesToAdd(['Wichtig'], desired)) === JSON.stringify([desired.displayName]), '4c ergaenzt KI-Kategorie neben manueller');
  // Bereits KI-triagiert -> nichts hinzufuegen (idempotent, keine Neu-Einordnung).
  assert(ec.computeCategoriesToAdd(['KI · Zur Kenntnis'], desired).length === 0, '4d bereits KI-triagiert -> nichts ergaenzen');
  // Gewuenschte schon da -> nichts.
  assert(ec.computeCategoriesToAdd([desired.displayName], desired).length === 0, '4e gewuenschte Kategorie schon vorhanden -> nichts');

  // Uebergang: alte KI-Kategorie entfernen, neue setzen, manuelle bleibt.
  const next = ec.getCategory('ERLEDIGT');
  const plan = ec.computeTransition(['Wichtig', 'KI · Zu beantworten'], next);
  assert(plan.toRemove.length === 1 && plan.toRemove[0] === 'KI · Zu beantworten', '4f Uebergang entfernt NUR die alte KI-Kategorie');
  assert(!plan.toRemove.includes('Wichtig'), '4g manuelle Kategorie wird NIE entfernt');
  assert(plan.toAdd.length === 1 && plan.toAdd[0] === next.displayName, '4h Uebergang fuegt neue KI-Kategorie hinzu');
  // Ziel schon gesetzt -> nichts hinzufuegen.
  const plan2 = ec.computeTransition([next.displayName], next);
  assert(plan2.toAdd.length === 0 && plan2.toRemove.length === 0, '4i Ziel schon gesetzt -> No-Op');
}

// --------------------------------------------------------------------------- //
console.log('\n[5] Statische Invariante: eventCategorize.ts ist Office-/DOM-/Netz-frei');
{
  const src = fs.readFileSync(path.join(SRC, 'eventCategorize.ts'), 'utf8');
  // Kommentare entfernen -> nur echter Code wird geprueft (Doku darf "Office.js" nennen).
  const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  assert(!/Office\.|document\.|fetch\(|window\./.test(code), '5a eventCategorize.ts hat KEINE Office-/DOM-/Netz-Direktanbindung (rein testbar)');
  // KI-Praefix ist gesetzt und nicht leer (Kennzeichnung nicht wegkonfigurierbar).
  assert(typeof ec.KI_KATEGORIE_PREFIX === 'string' && ec.KI_KATEGORIE_PREFIX.trim().length > 0, '5b KI-Praefix vorhanden (Kennzeichnung erzwungen)');
}

// --------------------------------------------------------------------------- //
console.log('');
if (failures > 0) {
  console.log(`RESULT: ${failures} FEHLER`);
  process.exit(1);
}
console.log('RESULT: alle Auto-Kategorisierungs-Proofs gruen');
