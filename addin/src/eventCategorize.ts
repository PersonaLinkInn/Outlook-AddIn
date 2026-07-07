/**
 * eventCategorize.ts -- REINE (browser-/Office-/DOM-freie) Logik fuer die
 * ereignisbasierte Auto-Kategorisierung mit deutschen Outlook-Kategorien.
 *
 * Warum browserfrei? Damit die beiden fachlichen Kernstuecke -- (a) das Mapping
 * "/categorize-Ergebnis -> GENAU EINE deutsche Kategorie" und (b) die Uebergangs-
 * regeln nach dem Versand -- headless (Node) beweisbar sind (test/proof_eventcategorize.cjs).
 * Office.js-Anbindungen: manuell via taskpane.ts (Button "Kategorisieren");
 * server-seitig gespiegelt in engine/mailcategory.py (Paritaets-Waechter
 * tests/test_mailcategory_parity.py). Der fruehere LaunchEvents-Runtime-Pfad
 * (eventCategorizeRuntime.ts) wurde entfernt -- das Client-Event
 * OnNewMessageReceived existiert in Office.js nicht (Befund 2026-07-03).
 *
 * KI-Kennzeichnung (EU AI Act, Art. 50 Transparenz):
 *   KI-gesetzte Kategorien tragen den sichtbaren Praefix KI_KATEGORIE_PREFIX. Dadurch
 *   sind sie (1) fuer den Nutzer klar als KI-gesetzt erkennbar und (2) technisch von
 *   manuell vergebenen Nutzer-Kategorien unterscheidbar -> wir fassen bei Auto-Change
 *   NIE eine manuelle Kategorie an. Der Praefix wird NICHT versteckt/verschleiert.
 */

import type { CategorizeResponse } from './backendClient';

// --------------------------------------------------------------------------- //
// KI-Kennzeichnung
// --------------------------------------------------------------------------- //
/**
 * Sichtbarer Praefix jeder KI-gesetzten Kategorie (EU AI Act). Das mittlere
 * Trennzeichen ist U+00B7 (·). Aendern = Migrationsbedarf bestehender Kategorien.
 */
export const KI_KATEGORIE_PREFIX = 'KI · ';

/** true, wenn `name` eine von uns (KI) gesetzte Kategorie ist. */
export function isKiCategory(name: string): boolean {
  return typeof name === 'string' && name.startsWith(KI_KATEGORIE_PREFIX);
}

// --------------------------------------------------------------------------- //
// Master-Kategorien (deutsch, mit Outlook-Preset-Farbe)
// --------------------------------------------------------------------------- //
/**
 * Office.js-Farbwert (Office.MailboxEnums.CategoryColor, "Preset0".."Preset24").
 * Graph nutzt dieselben Presets kleingeschrieben ("preset0"..). Beide werden
 * mitgefuehrt, damit sowohl der Office.js- als auch der Graph-Weg denselben
 * kanonischen Farb-Contract nutzen.
 */
export interface MasterCategoryDef {
  /** Stabiler, sprach-unabhaengiger Schluessel (fuer Mapping/Uebergaenge). */
  key: string;
  /** Deutscher Anzeigename OHNE KI-Praefix (rein informativ/Doku). */
  baseLabel: string;
  /** Tatsaechlicher Outlook-Kategorie-Name = KI_KATEGORIE_PREFIX + baseLabel. */
  displayName: string;
  /** Menschenlesbare Farbe (Doku). */
  farbe: string;
  /** Office.js-Preset (item.categories / masterCategories.addAsync). */
  officeColor: string;
  /** Graph-Preset (POST /me/outlook/masterCategories, color). */
  graphColor: string;
}

/** Interne Roh-Definition (baseLabel + Farbe); displayName wird abgeleitet. */
interface RawDef {
  key: string;
  baseLabel: string;
  farbe: string;
  officeColor: string;
  graphColor: string;
}

// Preset-Zuordnung entspricht der Outlook-Preset-Palette:
//   Preset0=Rot, Preset1=Orange, Preset3=Gelb, Preset4=Gruen, Preset5=Tuerkis(Teal),
//   Preset7=Blau, Preset8=Violett(Purple), Preset10=Stahl(hellblau), Preset19=Dunkelgruen.
const RAW_DEFS: RawDef[] = [
  { key: 'ZU_BEANTWORTEN',    baseLabel: 'Zu beantworten',   farbe: 'orange',     officeColor: 'Preset1',  graphColor: 'preset1' },
  { key: 'BESPRECHUNG',       baseLabel: 'Besprechung',      farbe: 'rot',        officeColor: 'Preset0',  graphColor: 'preset0' },
  { key: 'ZUR_KENNTNIS',      baseLabel: 'Zur Kenntnis',     farbe: 'blau',       officeColor: 'Preset7',  graphColor: 'preset7' },
  { key: 'BENACHRICHTIGUNG',  baseLabel: 'Benachrichtigung', farbe: 'tuerkis',    officeColor: 'Preset5',  graphColor: 'preset5' },
  { key: 'INTERNE_INFO',      baseLabel: 'Interne Info',     farbe: 'violett',    officeColor: 'Preset8',  graphColor: 'preset8' },
  { key: 'WARTE_AUF_ANTWORT', baseLabel: 'Warte auf Antwort', farbe: 'gelb',      officeColor: 'Preset3',  graphColor: 'preset3' },
  { key: 'MARKETING',         baseLabel: 'Marketing',        farbe: 'gruen',      officeColor: 'Preset4',  graphColor: 'preset4' },
  { key: 'ERLEDIGT',          baseLabel: 'Erledigt',         farbe: 'dunkelgruen', officeColor: 'Preset19', graphColor: 'preset19' },
  { key: 'NACHFASSEN',        baseLabel: 'Nachfassen',       farbe: 'hellblau',   officeColor: 'Preset10', graphColor: 'preset10' },
];

const BY_KEY: Record<string, MasterCategoryDef> = {};
const ALL: MasterCategoryDef[] = RAW_DEFS.map((d) => {
  const def: MasterCategoryDef = {
    key: d.key,
    baseLabel: d.baseLabel,
    displayName: KI_KATEGORIE_PREFIX + d.baseLabel,
    farbe: d.farbe,
    officeColor: d.officeColor,
    graphColor: d.graphColor,
  };
  BY_KEY[d.key] = def;
  return def;
});

/** Alle KI-Master-Kategorien (Kopie -> Aufrufer kann nicht mutieren). */
export function masterCategories(): MasterCategoryDef[] {
  return ALL.slice();
}

/** Kategorie per Schluessel (wirft bei unbekanntem Key -> Programmierfehler). */
export function getCategory(key: string): MasterCategoryDef {
  const def = BY_KEY[key];
  if (!def) throw new Error(`Unbekannter Kategorie-Key: ${key}`);
  return def;
}

// --------------------------------------------------------------------------- //
// Funktion A -- Mapping: /categorize-Ergebnis -> GENAU EINE deutsche Kategorie
// --------------------------------------------------------------------------- //
const MEETING_LABELS = ['termin', 'meeting', 'besprechung', 'einladung', 'kalender', 'call', 'zoom'];
const INTERNAL_LABELS = ['intern', 'internal', 'kollege', 'team-intern'];
const NOTIFICATION_LABELS = [
  'benachrichtigung', 'automatisch', 'system', 'no-reply', 'noreply',
  'statusmeldung', 'bestaetigung', 'tracking', 'versandbestaetigung',
];

function labelsHit(labels: string[], needles: string[]): boolean {
  const norm = (labels || []).map((l) => String(l).toLowerCase());
  return norm.some((l) => needles.some((n) => l.includes(n)));
}

/**
 * Reine Abbildung des Backend-Triage-Ergebnisses (/categorize) auf GENAU EINE
 * deutsche KI-Kategorie. Deterministische Praezedenz (erste zutreffende Regel gewinnt):
 *
 *   1. Werbung/Newsletter (kategorie=spam)          -> Marketing
 *   2. Termin/Einladung (Meeting-Label)             -> Besprechung
 *   3. Internes (Intern-Label)                      -> Interne Info
 *   4. Antwort noetig                               -> Zu beantworten
 *   5. Reine Benachrichtigung (System/No-Reply)     -> Benachrichtigung
 *   6. sonst (nur zur Kenntnis)                     -> Zur Kenntnis
 *
 * Hinweis: WARTE_AUF_ANTWORT/ERLEDIGT/NACHFASSEN sind KEINE Eingangs-Kategorien,
 * sondern Bearbeitungs-Zustaende (s. Funktion B).
 */
export function mapCategorizeToCategory(res: CategorizeResponse): MasterCategoryDef {
  const kategorie = String(res?.kategorie ?? '').toLowerCase();
  const labels = res?.labels ?? [];

  if (kategorie === 'spam') return BY_KEY.MARKETING;
  if (labelsHit(labels, MEETING_LABELS)) return BY_KEY.BESPRECHUNG;
  if (labelsHit(labels, INTERNAL_LABELS)) return BY_KEY.INTERNE_INFO;
  if (res?.antwort_noetig === true) return BY_KEY.ZU_BEANTWORTEN;
  if (labelsHit(labels, NOTIFICATION_LABELS)) return BY_KEY.BENACHRICHTIGUNG;
  return BY_KEY.ZUR_KENNTNIS;
}

// --------------------------------------------------------------------------- //
// Funktion B -- Uebergangsregeln nach Bearbeitung (reine Funktionen)
// --------------------------------------------------------------------------- //
export interface OutgoingContext {
  /** true, wenn nach dem Versand noch eine Rueckantwort erwartet wird (wir haben gefragt). */
  erwarteRueckantwort: boolean;
}

/**
 * Uebergang nach dem Versand einer Antwort (OnMessageSend / Reply):
 *   - Rueckantwort erwartet  -> "Warte auf Antwort"
 *   - sonst                  -> "Erledigt"
 *
 * `currentKey` = aktueller KI-Zustand der URSPRUNGS-Mail (oder null). Der Uebergang ist
 * bewusst zustandsarm/deterministisch; `currentKey` ist fuer kuenftige Feinregeln vorgesehen.
 * Gibt die neue Ziel-Kategorie zurueck (nie null -> es gibt immer einen Bearbeitungs-Zustand).
 */
export function nextCategoryAfterSend(
  currentKey: string | null,
  ctx: OutgoingContext
): MasterCategoryDef {
  if (ctx?.erwarteRueckantwort === true) return BY_KEY.WARTE_AUF_ANTWORT;
  return BY_KEY.ERLEDIGT;
}

/**
 * Zeitbasierter Folgeuebergang (NICHT ereignisgetrieben, sondern Runbook/Rule):
 * Eine seit laengerem in "Warte auf Antwort" haengende Mail wird zu "Nachfassen".
 * Reine Funktion, damit die Regel testbar bleibt; der Trigger (Faelligkeit) ist
 * Deploy-/Automations-Sache (dokumentiert).
 */
export function followUpTransition(currentKey: string | null): MasterCategoryDef | null {
  if (currentKey === 'WARTE_AUF_ANTWORT') return BY_KEY.NACHFASSEN;
  return null;
}

// --------------------------------------------------------------------------- //
// Idempotenz- & Nicht-Ueberschreib-Helfer (reine Set-Logik)
// --------------------------------------------------------------------------- //
/**
 * Welche Master-Kategorien fehlen im Postfach? (idempotentes Anlegen)
 * `existingNames` = vorhandene masterCategories-Namen (case-sensitiv, wie Outlook liefert).
 * Rueckgabe: NUR die noch nicht vorhandenen KI-Master-Kategorien.
 */
export function computeMasterCategoriesToCreate(existingNames: string[]): MasterCategoryDef[] {
  const have = new Set(existingNames || []);
  return ALL.filter((d) => !have.has(d.displayName));
}

/**
 * Funktion A -- welche Kategorie(n) am Item ergaenzen? (addAsync fuegt NUR hinzu)
 *   - Ist bereits IRGENDEINE KI-Kategorie gesetzt -> [] (schon triagiert, idempotent,
 *     wir ueberschreiben eine fruehere KI-Einordnung nicht bei jedem Event neu).
 *   - Ist die gewuenschte Kategorie schon da       -> [].
 *   - sonst -> [desired.displayName].
 * Manuelle Nutzer-Kategorien bleiben IMMER unangetastet (wir entfernen hier nie etwas).
 */
export function computeCategoriesToAdd(
  existing: string[],
  desired: MasterCategoryDef
): string[] {
  const names = existing || [];
  if (names.some((n) => isKiCategory(n))) return [];
  if (names.includes(desired.displayName)) return [];
  return [desired.displayName];
}

export interface TransitionPlan {
  /** Zu entfernende Kategorien -- AUSSCHLIESSLICH alte KI-Kategorien (nie manuelle). */
  toRemove: string[];
  /** Hinzuzufuegende Kategorien (die neue Ziel-Kategorie, falls noch nicht vorhanden). */
  toAdd: string[];
}

/**
 * Funktion B -- Umsetzen einer KI-Kategorie am Item: alte KI-Kategorie(n) entfernen,
 * neue setzen. Entfernt NUR KI-praefixierte Kategorien und NUR solche, die nicht die
 * neue Ziel-Kategorie sind. Manuelle Nutzer-Kategorien werden NIE entfernt.
 */
export function computeTransition(
  existing: string[],
  next: MasterCategoryDef
): TransitionPlan {
  const names = existing || [];
  const toRemove = names.filter((n) => isKiCategory(n) && n !== next.displayName);
  const toAdd = names.includes(next.displayName) ? [] : [next.displayName];
  return { toRemove, toAdd };
}
